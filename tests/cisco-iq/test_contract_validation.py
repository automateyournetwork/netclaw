"""Spec 226 (#445): RPC validation, protocol handling, extractor coverage and evidence boundaries.

Synthetic loopback fixtures exercise protocol handling; they are not observed Cisco IQ traffic.
"""
import io
import json
import unittest
import urllib.error
from email.message import Message
from pathlib import Path

import extract_openapi_fields as extractor
import mock_server
from common import CANARY, ROOT, cisco_iq, fixture_home, run

FIELDS = json.loads((Path(__file__).parent / "fixtures/openapi-fields.json").read_text())
DOCS = (ROOT / "docs/CISCO-IQ.md").read_text()


def enabled():
    home = fixture_home()
    assert run(["enable", "--region", "us", "--key-stdin"], CANARY, home).rc == 0
    return home


def diag(**kw):
    srv, url, seen = mock_server.make(**kw)
    try:
        r = run(["diagnose", "--live", "--json", "--endpoint-override", url], None, enabled())
    finally:
        srv.shutdown()
    return json.loads(r.out), seen


class Classification(unittest.TestCase):
    def test_tools_list_rpc_error_is_not_zero_tools(self):
        rep, _ = diag(tools=mock_server.DOCUMENTED,
                      method_errors={"tools/list": {"code": -32603, "message": "synthetic"}})
        self.assertEqual(rep["status"], "RPC_ERROR")
        self.assertIn("-32603", rep["detail"])

    def test_valid_empty_list_is_zero_tools(self):
        rep, _ = diag(tools=[])
        self.assertEqual(rep["status"], "ZERO_TOOLS")

    def test_missing_result_is_malformed(self):
        rep, _ = diag(raw_replies={"tools/list": {"jsonrpc": "2.0", "id": 2}})
        self.assertEqual(rep["status"], "MALFORMED_RESPONSE")

    def test_empty_describe_envelope_is_not_ok(self):
        rep, _ = diag(tools=mock_server.DOCUMENTED, raw_replies={"describe": {"jsonrpc": "2.0", "id": 3, "result": {}}})
        self.assertEqual(rep["status"], "MALFORMED_RESPONSE")
        rep, _ = diag(tools=mock_server.DOCUMENTED, raw_replies={"describe": {}})
        self.assertEqual(rep["status"], "MALFORMED_RESPONSE")

    def test_valid_success_and_not_found_are_labelled(self):
        rep, _ = diag(tools=mock_server.DOCUMENTED)
        self.assertEqual(rep["status"], "OK")
        self.assertIn("name resolution not checked", rep["probe"]["evidence"])
        nf = {"isError": True, "structuredContent": {"code": "NOT_FOUND", "message": "no such name"}}
        for result in (nf, mock_server.as_text_block(nf)):
            rep, _ = diag(tools=mock_server.DOCUMENTED, tool_results={"describe": result})
            self.assertEqual(rep["status"], "OK")
            self.assertEqual(rep["probe"]["evidence"], "connectivity only: the name was not resolved")


class Lifecycle(unittest.TestCase):
    def test_initialize_error_stops_before_any_other_call(self):
        rep, seen = diag(tools=mock_server.DOCUMENTED,
                         method_errors={"initialize": {"code": -32600, "message": "synthetic"}})
        self.assertEqual(rep["status"], "RPC_ERROR")
        self.assertEqual(seen["methods"], ["initialize"])

    def test_incompatible_protocol_rejected(self):
        rep, seen = diag(tools=mock_server.DOCUMENTED, protocol="1999-01-01")
        self.assertEqual(rep["status"], "INCOMPATIBLE_PROTOCOL")
        self.assertEqual(seen["methods"], ["initialize"])

    def test_sse_notification_before_response_is_skipped(self):
        rep, _ = diag(tools=mock_server.DOCUMENTED, sse=True, sse_notification_first=True)
        self.assertEqual(rep["status"], "OK")

    def test_sse_parser_matches_id(self):
        body = ('data: {"jsonrpc":"2.0","method":"notifications/message"}\n\n'
                'data: {"jsonrpc":"2.0","id":7,"result":{"ok":1}}\n\n').encode()
        self.assertEqual(cisco_iq._parse_body(body, "text/event-stream", 7)["id"], 7)
        self.assertIsNone(cisco_iq._parse_body(body, "text/event-stream", 8))

    def test_tool_pages_are_consumed_before_classification(self):
        d, q, ds = mock_server.DOCUMENTED
        rep, seen = diag(tool_pages=[([d], "c-1"), ([ds, q], None)])
        self.assertEqual(rep["status"], "OK")
        self.assertEqual(seen["cursors"], [None, "c-1"])

    def test_repeated_cursor_is_failure(self):
        d = mock_server.DOCUMENTED[0]
        rep, _ = diag(tool_pages=[([d], "c-1"), ([d], "c-1")])
        self.assertEqual(rep["status"], "MALFORMED_RESPONSE")
        self.assertIn("repeated a cursor", rep["detail"])

    def test_session_id_is_carried(self):
        _, seen = diag(tools=mock_server.DOCUMENTED)
        self.assertTrue(all(h.get("Mcp-Session-Id") == "sess-1" for h in seen["headers"][1:]))


    def test_protocol_and_unique_ids_on_paginated_stateless_or_sessionful_transport(self):
        for session_id in ("sess", None):
            rep, seen = diag(tool_pages=[(mock_server.DOCUMENTED[:1], "c-1"),
                                         (mock_server.DOCUMENTED[1:], None)],
                             protocol="2025-06-18", session_id=session_id)
            self.assertEqual(rep["status"], "OK")
            self.assertEqual(seen["ids"], [1, None, 2, 3, 4])
            for headers in seen["headers"][1:]:
                self.assertEqual(headers.get("Mcp-Protocol-Version"), "2025-06-18")
                self.assertEqual(headers.get("Mcp-Session-Id"), session_id)

    def test_identity_and_envelope_for_json_and_sse(self):
        for sse in (False, True):
            for method, reply in (
                ("initialize", {"jsonrpc": "2.0", "id": True, "result": {"protocolVersion": "2025-06-18"}}),
                ("tools/list", {"jsonrpc": "2.0", "id": "2", "result": {"tools": []}}),
                ("tools/list", {"jsonrpc": "1.0", "id": 2, "result": {"tools": []}}),
                ("describe", {"jsonrpc": "2.0", "id": 3, "result": {"content": []}, "error": {}}),
                ("describe", {"jsonrpc": "2.0", "id": 2, "result": {"content": []}}),
            ):
                with self.subTest(sse=sse, method=method, reply=reply):
                    rep, _ = diag(tools=mock_server.DOCUMENTED, sse=sse, raw_replies={method: reply})
                    self.assertEqual(rep["status"], "MALFORMED_RESPONSE")

    def test_multiline_sse_and_duplicate_matches(self):
        body = b'data: {"jsonrpc":"2.0",\r\ndata: "id": 4, "result":{}}\r\n\r\n'
        self.assertEqual(cisco_iq._parse_body(body, "text/event-stream", 4)["id"], 4)
        self.assertIsNone(cisco_iq._parse_body(body + body, "text/event-stream", 4))


class ToolInputs(unittest.TestCase):
    def test_mock_requires_intent_for_discover_and_name_for_describe(self):
        srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED)
        try:
            s = cisco_iq.open_session(url, CANARY)
            self.assertIn("error", cisco_iq.call_tool(url, CANARY, s, "discover", {"name": "x"}))
            self.assertNotIn("error", cisco_iq.call_tool(url, CANARY, s, "discover", {"intent": "find assets"}))
            self.assertIn("error", cisco_iq.call_tool(url, CANARY, s, "describe", {"intent": "x"}))
        finally:
            srv.shutdown()

    def test_probe_skipped_when_describe_requires_more_than_name(self):
        tool = {"name": "describe", "inputSchema": {"properties": {"name": {}, "kind": {}}, "required": ["name", "kind"]}}
        self.assertIsNone(cisco_iq.probe_arguments(tool))
        self.assertEqual(cisco_iq.probe_arguments(mock_server.DOCUMENTED[1]), {"name": "assessment.finding"})


class HttpEvidence(unittest.TestCase):
    def err(self, code, ctype="application/problem+json", trace=None):
        h = Message()
        h["Content-Type"] = ctype
        if trace:
            h["traceparent"] = trace
        return urllib.error.HTTPError("https://x/mcp", code, "x", h, io.BytesIO(b"<html>denied</html>"))

    ST = {"region": "us", "registration": None, "host": "regional", "key_prefix_ok": True}

    def test_traceparent_preserved_and_never_fabricated(self):
        t = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
        self.assertEqual(cisco_iq.http_finding(self.err(401, trace=t), self.ST, None)["trace_id"],
                         "0af7651916cd43dd8448eb211c80319c")
        self.assertIsNone(cisco_iq.http_finding(self.err(401), self.ST, None)["trace_id"])

    def test_pre_api_html_403(self):
        f = cisco_iq.http_finding(self.err(403, "text/html"), self.ST, None)
        self.assertEqual(f["status"], "TRANSPORT_FAILURE")
        self.assertTrue(f["before_api"]); self.assertIsNone(f["trace_id"])

    def test_tool_error_in_http_200_is_not_success_and_not_replayed(self):
        bad = {"isError": True, "structuredContent": {"code": "VALIDATION_FAILED", "suggestedRequest": {"from": "x"}}}
        rep, seen = diag(tools=mock_server.DOCUMENTED, tool_results={"describe": bad})
        self.assertEqual(rep["status"], "TOOL_ERROR")
        self.assertEqual(len(seen["calls"]), 1)        # the suggestedRequest is never sent automatically


class Extractor(unittest.TestCase):
    def test_published_namespaces_and_hyphenated_actions(self):
        self.assertEqual(set(FIELDS["files"]), set(extractor.NAMES))
        self.assertEqual(len(extractor.NAMES), 5)
        self.assertIn("fieldLabels", FIELDS["types"]["system.QueryRequest"])
        for name in ("asset.uploadJob", "asset.uploadRow", "iam.consentNotice", "iam.consentRecord"):
            self.assertIn(name, FIELDS["listable_entities"])
        doc = {"paths": {"/a": {"get": {"x-actions": ["list:service-delivery.workspace", "read:x.y"]}}}}
        self.assertEqual(extractor.list_actions(doc), {"service-delivery.workspace"})

    def test_variant_annotations_survive_both_orders(self):
        annotated = {"components": {"schemas": {"iam.X": {"properties": {"items": {
            "type": "array", "items": {"$ref": "#/r", "x-relationship-targets": ["iam.Thing"]}}}}}}}
        plain = {"components": {"schemas": {"iam.X": {"properties": {"items": {"type": "array", "items": {"$ref": "#/t"}}}}}}}
        for docs in ([("a", annotated), ("iam", plain)], [("iam", plain), ("a", annotated)]):
            schemas, variants = extractor.merge_schemas(docs)
            self.assertEqual(extractor.property_targets(schemas["iam.X"]["properties"]["items"]), ["iam.Thing"])
            self.assertEqual(variants["iam.X"]["a"], {"items": ["iam.Thing"]})

    def test_published_variants_recorded(self):
        v = FIELDS["relationship_variants"]
        self.assertEqual(v["iam.EntitlementTierListResponse"]["assessment"]["items"], ["iam.EntitlementTier"])
        self.assertEqual(v["iam.FeatureAccessOverrideListResponse"]["asset"]["items"], ["iam.FeatureAccessOverride"])

    def test_discriminator_mappings_exact(self):
        self.assertIn("system.securityAdvisoryProcedureDetails", FIELDS["procedure_detail_types"])

    def test_unfamiliar_coverage_line_status_kept_raw(self):
        asset = {"id": "a", "effectiveEntitlementTier": None, "coverages": [
            {"id": "1", "status": "ACTIVE", "startDate": "2026-01-01", "endDate": "2027-01-01",
             "source": {"coverageLineStatus": "PENDING_RENEWAL"}},
            {"id": "2", "status": "ACTIVE", "startDate": "2026-01-01", "endDate": "2027-01-01",
             "source": {"coverageLineStatus": "ACTIVE", "status": "ACTIVE"}}]}
        rows = cisco_iq.coverage_assessment(asset, "2026-12-15")["rows"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["in_force"], "unknown")
        self.assertEqual(rows[0]["unclassified"], ["source.coverageLineStatus=PENDING_RENEWAL"])
        self.assertFalse(rows[0]["contributes_tier"])


class Documentation(unittest.TestCase):
    def test_partner_viewer_row(self):
        self.assertRegex(DOCS, r"\| Partner Viewer \|")

    def test_evidence_levels(self):
        for level in ("Documented", "Static inspection", "Offline execution", "Authenticated live"):
            self.assertIn(level, DOCS)
        self.assertIn("skipped, never passed", DOCS)


if __name__ == "__main__":
    unittest.main()

"""Spec 215 (issue #393): the documented MCP tool-error model (isError + problems[]).

Offline: loopback mock only. Error fixtures follow the documented members but their wire nesting
is unverified-wire-shape (no real error response has been captured; no live key).
"""
import json
import re
import unittest

import mock_server
from common import CANARY, ROOT, cisco_iq, fixture_home, run

SKILL = (ROOT / "workspace/skills/cisco-iq/SKILL.md").read_text()
ERRREF = (ROOT / "workspace/skills/cisco-iq/references/tool-errors.md").read_text()
QUERY_ERR = mock_server.fixture("tool-error-query-problems.json")
CODES = json.loads((mock_server.FIXTURES / "tool-error-codes.json").read_text())
DOCUMENTED_CODES = ("REQUIRED_FIELD", "FORBIDDEN", "NOT_FOUND", "BAD_USER_INPUT", "VALIDATION_FAILED",
                    "CONFLICT", "RATE_LIMITED", "TIMEOUT", "DATA_FETCH_ERROR", "SERVICE_UNAVAILABLE")


def enabled():
    home = fixture_home()
    assert run(["enable", "--region", "us", "--key-stdin"], CANARY, home).rc == 0
    return home


def diag(url, *extra):
    r = run(["diagnose", "--live", "--json", "--endpoint-override", url, *extra], None, enabled())
    return json.loads(r.out), r


class FixtureTests(unittest.TestCase):
    def test_fixtures_are_marked_unverified_wire_shape(self):
        for name in ("tool-error-query-problems.json", "tool-error-codes.json"):
            data = json.loads((mock_server.FIXTURES / name).read_text())
            self.assertEqual(data["_wire_shape"], "unverified-wire-shape", name)
        self.assertIn("unverified-wire-shape", (ROOT / "tests/cisco-iq/mock_server.py").read_text())

    def test_problem_members_are_the_documented_set(self):
        self.assertEqual(set(cisco_iq.PROBLEM_MEMBERS),
                         {"code", "severity", "at", "span", "found", "message", "validValues", "closest",
                          "fix", "alternatives", "source", "traceId"})
        for p in QUERY_ERR["structuredContent"]["problems"]:
            self.assertTrue(set(p) <= set(cisco_iq.PROBLEM_MEMBERS), set(p) - set(cisco_iq.PROBLEM_MEMBERS))
            for op in p["fix"]:
                self.assertIn(op["op"], ("add", "remove", "replace", "move", "copy", "test"))   # JSON Patch

    def test_worked_example_matches_the_guide(self):
        rows = {(p["code"], p["at"], p["found"]) for p in QUERY_ERR["structuredContent"]["problems"]}
        self.assertEqual(rows, {("query.aggregate_alias_prefix", "/apply/count", "count"),
                                ("query.aggregate_source_unsupported", "/apply/count/source", "asset"),
                                ("query.member_not_accessible", "/filter", "severty"),
                                ("filter.invalid_enum_value", "/filter", "FAILED")})
        self.assertEqual(QUERY_ERR["structuredContent"]["suggestedRequest"],
                         {"from": "entity:assessment.finding",
                          "filter": "severity == 'CRITICAL' && result == 'FAIL'",
                          "expand": {"asset": {}},
                          "apply": {"_count": {"fn": "COUNT_DISTINCT", "source": "asset.id"}}})


class ParseAndActionTests(unittest.TestCase):
    def test_parse_both_nestings(self):
        for result in (QUERY_ERR, mock_server.as_text_block(QUERY_ERR)):
            e = cisco_iq.parse_tool_error(result)
            self.assertEqual(len(e["problems"]), 4)
            self.assertIsNotNone(e["suggestedRequest"])
        self.assertEqual(cisco_iq.parse_tool_error(QUERY_ERR)["wire"], "structuredContent")
        self.assertEqual(cisco_iq.parse_tool_error(mock_server.as_text_block(QUERY_ERR))["wire"], "content-text-json")

    def test_success_and_warning_results_are_not_errors(self):
        self.assertIsNone(cisco_iq.parse_tool_error({"content": [], "structuredContent": {"items": [], "after": None}}))
        self.assertIsNone(cisco_iq.parse_tool_error(CODES["warning_only"]))
        warn = {"problems": [{"code": "query.note", "severity": "warning", "at": "/max"}]}
        self.assertEqual(cisco_iq.error_action(warn)["action"], "continue_with_note")

    def test_missing_approval_requires_review(self):
        e = cisco_iq.parse_tool_error(QUERY_ERR)
        self.assertEqual(cisco_iq.error_action(e)["action"], "review_suggested_request")
        without = dict(e, suggestedRequest=None)
        self.assertEqual(cisco_iq.error_action(without)["action"], "review_suggested_request")

    def test_same_code_same_at_twice_requires_review_then_stop(self):
        e = cisco_iq.parse_tool_error(QUERY_ERR)
        first = ("query.member_not_accessible", "/filter")
        self.assertEqual(cisco_iq.error_action(e, [first])["action"], "review_suggested_request")
        self.assertEqual(cisco_iq.error_action(e, [first, first])["action"], "stop_report")
        other_at = ("query.member_not_accessible", "/select/0")
        self.assertEqual(cisco_iq.error_action(e, [other_at])["action"], "review_suggested_request")

    def test_code_table_actions(self):
        expected = {"FORBIDDEN": "stop_admin", "RATE_LIMITED": "wait", "TIMEOUT": "wait_and_shrink",
                    "SERVICE_UNAVAILABLE": "wait_and_shrink", "DATA_FETCH_ERROR": "shrink_once",
                    "VALIDATION_FAILED": "describe", "BAD_USER_INPUT": "describe", "REQUIRED_FIELD": "add_field",
                    "NOT_FOUND": "close_name_or_discover", "CONFLICT": "reread",
                    "INTERNAL_SERVER_ERROR": "stop_report"}
        for code, action in expected.items():
            e = cisco_iq.parse_tool_error(CODES["results"][code])
            self.assertEqual(e["code"], code)
            self.assertEqual(cisco_iq.error_action(e)["action"], action, code)
        self.assertEqual(cisco_iq.parse_tool_error(CODES["results"]["REQUIRED_FIELD"])["details"], {"field": "name"})
        self.assertEqual(set(cisco_iq.ERROR_CODES), set(DOCUMENTED_CODES))

    def test_forbidden_is_terminal_even_when_repeated_or_fixable(self):
        e = {"code": "FORBIDDEN", "problems": [{"code": "FORBIDDEN", "at": "/", "fix": [{"op": "remove", "path": "/x"}]}],
             "suggestedRequest": {"from": "x"}}
        self.assertEqual(cisco_iq.error_action(e)["action"], "stop_admin")
        self.assertEqual(cisco_iq.error_action(e, [("FORBIDDEN", "/")] * 3)["action"], "stop_admin")

    def test_gateway_problem_keeps_trace_id(self):
        e = cisco_iq.parse_tool_error(CODES["gateway_problem"])
        self.assertEqual(e["problems"][0]["source"], "gateway")
        self.assertIn("traceId", e["problems"][0])
        self.assertEqual(cisco_iq.error_action(e)["action"], "describe")

    def test_explain_error_cli(self):
        home = fixture_home(); f = home / "r.json"
        f.write_text(json.dumps({"jsonrpc": "2.0", "id": 9, "result": QUERY_ERR}))
        out = json.loads(run(["explain-error", "--file", str(f), "--json"], None, home).out)
        self.assertEqual(out["action"], "review_suggested_request"); self.assertIs(out["suggestedRequest"], True)
        out = json.loads(run(["explain-error", "--file", str(f), "--json", "--seen",
                              '[["filter.invalid_enum_value", "/filter"]]'], None, home).out)
        self.assertEqual(out["action"], "review_suggested_request")
        f.write_text(json.dumps({"content": [], "structuredContent": {"items": []}}))
        out = json.loads(run(["explain-error", "--file", str(f), "--json"], None, home).out)
        self.assertIs(out["isError"], False); self.assertIn("coverage statement", out["reason"])


class DiagnoseLiveTests(unittest.TestCase):
    """issue #393: transport, HTTP auth, tool-list drift and tool-level isError are distinct statuses."""

    def test_ok_runs_read_only_describe_probe(self):
        srv, url, seen = mock_server.make(tools=mock_server.DOCUMENTED)
        rep, r = diag(url); srv.shutdown()
        self.assertEqual(rep["status"], "OK", r.text)
        self.assertEqual(seen["calls"], [{"name": "describe", "arguments": {"name": "assessment.finding"}}])
        self.assertNotIn(CANARY, r.text)

    def test_no_tool_probe_flag(self):
        srv, url, seen = mock_server.make(tools=mock_server.DOCUMENTED)
        rep, _ = diag(url, "--no-tool-probe"); srv.shutdown()
        self.assertEqual(rep["status"], "OK"); self.assertEqual(seen["calls"], [])

    def test_tool_list_drift(self):
        srv, url, seen = mock_server.make(tools=[{"name": "discover"}, {"name": "query"}, {"name": "export_all"}])
        rep, _ = diag(url); srv.shutdown()
        self.assertEqual(rep["status"], "TOOL_LIST_DRIFT")
        self.assertEqual(rep["drift"]["missing"], ["describe"]); self.assertEqual(rep["drift"]["unexpected"], ["export_all"])
        self.assertEqual(seen["calls"], [])          # no probe when the documented set is not there

    def test_mutate_exposed_is_not_drift_but_noted(self):
        srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED + [{"name": "mutate"}])
        rep, _ = diag(url); srv.shutdown()
        self.assertEqual(rep["status"], "OK")
        self.assertIn("exposes mutate", " ".join(rep["hints"]))

    def test_tool_error_is_distinct_for_both_nestings(self):
        forbidden = CODES["results"]["FORBIDDEN"]
        for result in (forbidden, mock_server.as_text_block(forbidden)):
            srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED, tool_results={"describe": result})
            rep, r = diag(url); srv.shutdown()
            self.assertEqual(rep["status"], "TOOL_ERROR", r.text)
            self.assertEqual(rep["probe"]["code"], "FORBIDDEN")
            self.assertIn("terminal", " ".join(rep["hints"]))
            self.assertIn("not an HTTP or transport failure", " ".join(rep["hints"]))

    def test_probe_not_found_means_tool_path_works(self):
        srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED,
                                       tool_results={"describe": CODES["results"]["NOT_FOUND"]})
        rep, _ = diag(url); srv.shutdown()
        self.assertEqual(rep["status"], "OK"); self.assertEqual(rep["probe"]["code"], "NOT_FOUND")

    def test_jsonrpc_error_on_probe(self):
        srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED,
                                       rpc_errors={"describe": {"code": -32602, "message": "Invalid params"}})
        rep, _ = diag(url); srv.shutdown()
        self.assertEqual(rep["status"], "TOOL_ERROR")

    def test_four_classes_are_distinct(self):
        statuses = {}
        srv, url, _ = mock_server.make(); srv.shutdown(); srv.server_close()
        statuses["transport"] = diag(url)[0]["status"]
        srv, url, _ = mock_server.make(require_key="other-key"); statuses["http_auth"] = diag(url)[0]["status"]; srv.shutdown()
        srv, url, _ = mock_server.make(tools=[{"name": "query"}]); statuses["drift"] = diag(url)[0]["status"]; srv.shutdown()
        srv, url, _ = mock_server.make(tools=mock_server.DOCUMENTED,
                                       tool_results={"describe": CODES["results"]["SERVICE_UNAVAILABLE"]})
        statuses["tool_error"] = diag(url)[0]["status"]; srv.shutdown()
        self.assertEqual(statuses, {"transport": "TRANSPORT_FAILURE", "http_auth": "AUTH_FAILURE",
                                    "drift": "TOOL_LIST_DRIFT", "tool_error": "TOOL_ERROR"})


class SkillErrorTextTests(unittest.TestCase):
    def test_skill_errors_section_rules(self):
        s = SKILL
        self.assertIn("## Errors (rules)", s)
        self.assertIn("`isError`", s); self.assertIn("`problems[]`", s)
        self.assertIn("`suggestedRequest`", s)
        self.assertRegex(s, r"same `code` at the same `at` (two times|twice)")
        self.assertIn("call `describe`", s)
        self.assertRegex(s, r"`FORBIDDEN` is terminal")
        self.assertRegex(s.lower(), r"wait.{0,40}(smaller|shrink)")
        self.assertIn("never a tight retry loop", s)
        self.assertIn("references/tool-errors.md", s)

    def test_reference_has_full_code_table_and_members(self):
        for code in DOCUMENTED_CODES:
            self.assertRegex(ERRREF, r"\| `" + code + r"` \|", code)
        for member in cisco_iq.PROBLEM_MEMBERS:
            self.assertIn("`" + member + "`", ERRREF, member)
        self.assertIn("JSON Patch", ERRREF)
        self.assertIn("unverified-wire-shape", ERRREF)
        self.assertIn("The agent sends it", ERRREF)

    def test_error_is_coverage_state_c(self):
        self.assertRegex(SKILL, r"error.{0,80}state \*\*C\*\*|state \*\*C\*\*.{0,80}error")

    def test_docs_list_new_statuses(self):
        d = (ROOT / "docs/CISCO-IQ.md").read_text()
        for status in ("TOOL_LIST_DRIFT", "TOOL_ERROR"):
            self.assertIn("`" + status + "`", d)
        self.assertIn("explain-error", d)


if __name__ == "__main__":
    unittest.main()

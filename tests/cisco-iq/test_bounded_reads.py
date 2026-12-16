"""Spec 232. Inspect actual dispatches to loopback, including nested and delegated work."""
import copy
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from common import CANARY, cisco_iq as iq, run
import mock_server
from test_runtime_security import enabled

ASSET = "asset.physicalAsset"
ROOT = "entity:" + ASSET
ACCOUNT = "acct-A"
ACCOUNT_ROW = {"items": [{"id": ACCOUNT}], "after": None}
SCOPE = {"from": ROOT, "filter": "id == 'asset-A'", "select": ["id"], "max": 1, "orderby": "id asc"}
DISCOVER = {"name": "discover", "arguments": {"intent": "resolve physical inventory"}, "focus": [ASSET]}
DESCRIBE = {"name": "describe", "arguments": {"name": ASSET}}
QUERY = {"name": "query", "arguments": SCOPE}
PAGE = {"items": [{"id": "asset-A"}], "after": None}


def result(data):
    return {"structuredContent": data}


def description(name):
    return {"kind": "entity", "name": name, "urn": "entity:" + name, "fields": ["id"]}


def plan(*calls, limit=10, **opts):
    return copy.deepcopy({"account": ACCOUNT, "maxCalls": limit, "calls": list(calls), **opts})


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.home = enabled()
        self.pages = [result(PAGE)]
        self.accounts = result(ACCOUNT_ROW)
        self.discovery = result({"entities": [description(ASSET)], "noise": ["large" * 80] * 300})
        self.schema = result(description(ASSET))
        tools = {"query": lambda args: self.accounts if args["from"] == "entity:iam.account" else self.pages.pop(0),
                 "discover": lambda _: self.discovery, "describe": lambda _: self.schema}
        server, self.url, self.seen = mock_server.make(tools=mock_server.DOCUMENTED, tool_results=tools)
        self.addCleanup(server.shutdown)
        self.local = []

    def runner(self, *calls, **opts):
        return iq.ReadRun(self.home, plan(*calls, **opts), endpoint_override=self.url,
                          retain=lambda record: self.local.append(record))

    def test_one_call_stops_before_discovery_even_in_concurrent_batch(self):
        owner = self.runner(DISCOVER, DESCRIBE, QUERY, limit=1)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: owner.step(), range(15)))
        self.assertEqual(self.seen["calls"], [{"name": "query", "arguments": iq.ACCOUNT_PROBE}])
        self.assertEqual(owner.report()["status"], "BUDGET_EXHAUSTED")
        self.assertEqual(owner.report()["backendCalls"], 1)

    def test_exact_input_and_no_raw_schema_or_ids_in_summary(self):
        packet = plan(DISCOVER, DESCRIBE, QUERY)
        owner = iq.ReadRun(self.home, packet, endpoint_override=self.url, retain=self.local.append)
        packet["calls"][-1]["arguments"]["filter"] = "true"
        report = owner.execute()
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(self.seen["calls"][-1]["arguments"], SCOPE)
        self.assertEqual(self.seen["ids"], [1, None, 2, 3, 4, 5, 6])
        self.assertEqual([r["name"] for r in self.local], ["discover", "describe", "query"])
        self.assertEqual(self.local[-1]["payload"], PAGE)
        self.assertIn("retrievedAt", self.local[-1])
        for value in ("large", CANARY, "asset-A"):
            self.assertNotIn(value, json.dumps(report))
        self.assertLess(len(json.dumps(report)), 2000)
        self.assertEqual(owner.execute(), report)
        self.assertEqual(len(self.seen["calls"]), 4)

    def test_credit_is_consumed_on_first_error_including_suggested_retry(self):
        self.pages = [{"isError": True, "structuredContent": {"code": "query.expand_not_selected",
                                                              "suggestedRequest": SCOPE}}]
        report = self.runner(DESCRIBE, QUERY, DISCOVER).execute()
        self.assertEqual(report["status"], "TOOL_ERROR")
        self.assertEqual(report["backendCalls"], 3)
        self.assertEqual(len(self.seen["calls"]), 3)

    def test_approved_throttle_retries_only_identical_request_within_budget(self):
        self.pages.insert(0, {"isError": True, "structuredContent": {"code": "RATE_LIMITED"}})
        owner = self.runner(DESCRIBE, QUERY, stopOnError=False, retryAfterSeconds=1)
        with patch.object(iq.time, "sleep") as wait:
            report = owner.execute()
        wait.assert_called_once_with(1)
        self.assertEqual((report["status"], report["backendCalls"], report["retries"]), ("COMPLETE", 4, 1))
        self.assertEqual(self.seen["calls"][-2], self.seen["calls"][-1])

    def test_forbidden_wins_over_authorized_retry(self):
        self.pages = [{"isError": True, "structuredContent": {"code": "RATE_LIMITED",
                                                              "problems": [{"code": "FORBIDDEN"}]}}]
        report = self.runner(DESCRIBE, QUERY, DISCOVER, stopOnError=False, retryAfterSeconds=1).execute()
        self.assertEqual(report["status"], "FORBIDDEN")
        self.assertEqual(len(self.seen["calls"]), 3)

    def test_local_reference_failure_is_terminal_before_any_dispatch(self):
        owner = self.runner(DISCOVER, DESCRIBE)
        owner.stop_local()
        self.assertEqual(owner.execute()["status"], "LOCAL_RESULT_UNAVAILABLE")
        self.assertEqual(self.seen["methods"], [])

    def test_new_run_requalifies_and_old_run_cannot_use_rotated_key(self):
        owner = self.runner(DISCOVER)
        owner.step()
        self.assertEqual(run(["rotate", "--key-stdin"], "new-fake-key", self.home).rc, 0)
        self.assertEqual(owner.execute()["status"], "BINDING_CHANGED")
        self.assertEqual(len(self.seen["calls"]), 1)
        self.assertNotEqual(self.runner(DISCOVER).execute()["status"], "COMPLETE")
        self.assertEqual(self.seen["methods"].count("initialize"), 2)
        self.assertEqual(len(self.seen["calls"]), 1)

    def test_incomplete_or_ambiguous_discovery_never_negates_an_entity(self):
        for payload in ({"entities": [description(ASSET)], "truncated": True}, {"entities": []},
                        {"entities": [description(ASSET)] * 2}, {"entities": [description(ASSET.upper())]},
                        {"entities": [description(ASSET)], "notice": "[display capped]"}):
            before = len(self.seen["calls"])
            self.discovery = result(payload)
            report = self.runner(DISCOVER, DESCRIBE, QUERY).execute()
            self.assertEqual(report["status"], "INCOMPLETE_SCHEMA")
            self.assertEqual(len(self.seen["calls"]) - before, 2)

    def test_described_type_is_not_a_callable_root(self):
        self.schema = result({"kind": "type", "name": ASSET, "urn": ROOT})
        self.assertEqual(self.runner(DESCRIBE, QUERY).execute()["status"], "INCOMPLETE_SCHEMA")
        self.assertEqual(len(self.seen["calls"]), 2)

    def test_wrong_or_ambiguous_account_yields_zero_business_calls(self):
        self.accounts = result({"items": [{"id": "acct-B"}], "after": None})
        self.assertEqual(self.runner(DISCOVER).execute()["status"], "ACCOUNT_MISMATCH")
        self.assertEqual(len(self.seen["calls"]), 1)
        self.accounts = result(dict(ACCOUNT_ROW, after="more"))
        self.assertEqual(self.runner(DISCOVER).execute()["status"], "ACCOUNT_UNVERIFIED")
        self.assertEqual([c["arguments"] for c in self.seen["calls"]], [iq.ACCOUNT_PROBE] * 2)

    def test_invalid_approval_or_alternate_route_never_starts(self):
        for packet in (plan(DISCOVER, limit=True), plan(DISCOVER, limit=0), plan(DISCOVER, account="acct-B"),
                       plan(DISCOVER, stopOnError=True, retryAfterSeconds=1), plan(DISCOVER, url=self.url),
                       plan(DISCOVER, {"name": "mutate", "arguments": {}}), plan({"name": "other"}),
                       plan(dict(DESCRIBE, arguments={"name": ROOT})), plan(QUERY),
                       plan(DESCRIBE, dict(QUERY, arguments=dict(SCOPE, after="arbitrary"))),
                       plan(DESCRIBE, dict(QUERY, arguments=dict(SCOPE, action="other")))):
            with self.subTest(packet=packet), self.assertRaises(iq.AdminError):
                iq.ReadRun(self.home, packet, endpoint_override=self.url)
        self.assertEqual(self.seen["methods"], [])

    def test_pagination_preserves_count_rules_and_detects_cycle(self):
        query = dict(QUERY, arguments={**SCOPE, "count": True})
        self.pages = [result(dict(PAGE, count=4, after="a")),
                      result({"items": [{"id": "second"}], "after": "b"}),
                      result({"items": [{"id": "third"}], "after": "a"})]
        report = self.runner(DESCRIBE, query).execute()
        self.assertEqual(report["status"], "INCOMPLETE_PAGE")
        self.assertEqual(len(self.seen["calls"]), 5)
        self.assertNotIn("count", self.seen["calls"][-1]["arguments"])

    def test_grouped_preserves_count(self):
        grouped = {"from": ROOT, "groupby": {"s": "status"}, "apply": {"_n": {"fn": "COUNT"}},
                   "count": True, "max": 1}
        self.pages = [result({"items": [{"s": k, "_n": 2}], "after": c, "count": 2})
                      for k, c in (("x", "p2"), ("y", None))]
        report = self.runner(DESCRIBE, dict(QUERY, arguments=grouped)).execute()
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(self.seen["calls"][-1]["arguments"], dict(grouped, after="p2"))

    def test_nested_pages_require_approved_parent_and_consistent_rows(self):
        body = dict(SCOPE, select=["id", "coverages"], expand={"coverages": {"max": 1, "count": True}})
        self.pages = [result({"items": [{"id": "asset-A", "coverages": child}], "after": None})
                      for child in ({"items": [{"id": "c1"}], "count": 2, "next": "child"},
                                    {"items": [{"id": "c2"}], "next": None})]
        report = self.runner(DESCRIBE, dict(QUERY, arguments=body, followRelationship="coverages")).execute()
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(self.seen["calls"][-1]["arguments"],
                         dict(body, expand={"coverages": {"max": 1, "after": "child"}}))

    def test_cli_private_evidence_and_no_implicit_overwrite(self):
        work, private = self.home / "work.json", self.home / "evidence"
        work.write_text(json.dumps(plan(DESCRIBE, QUERY)))
        argv = ["read", "--file", str(work), "--endpoint-override", self.url, "--json", "--evidence-dir", str(private)]
        result_cli = run(argv, home=self.home)
        self.assertEqual(result_cli.rc, 0, result_cli.text)
        self.assertEqual(json.loads(result_cli.out)["backendCalls"], 3)
        self.assertEqual(private.stat().st_mode & 0o777, 0o700)
        self.assertEqual(len(list(private.glob("*.json"))), 2)
        for f in private.glob("*.json"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(run(argv, home=self.home).rc, 0)
        self.assertEqual(len(self.seen["calls"]), 3)

    def test_missing_projection_truncation_or_deeper_child_pages_do_not_complete(self):
        for i, child in enumerate((
                {"items": [{"id": "c1"}], "count": 2},
                {"items": [{"id": "c1"}], "next": "pending"},
                [{"id": "c1", "children": {"items": [{"id": "sub"}], "next": "pending"}}],
                ["/coverage/references/only"],
                [{"id": "c1"}, {"id": "c1"}])):
            with self.subTest(case=i):
                body = {**SCOPE, "select": ["id", "coverages"],
                        "expand": {"coverages": {"select": ["id", "children"], "max": 5,
                                                 "expand": {"children": {"max": 10}}}}}
                self.pages = [result({"items": [{"id": "asset-A", "coverages": child}], "after": None})]
                self.assertEqual(self.runner(DESCRIBE, dict(QUERY, arguments=body)).execute()["status"],
                                 "INCOMPLETE_PAGE")

    def test_missing_parent_or_nested_cursor_with_no_count(self):
        body = dict(SCOPE, select=["id", "coverages"], expand={"coverages": {"max": 1}})
        for rows in ([{"id": "asset-A"}], [{"id": "asset-A", "coverages": [{"id": "c1"}]}]):
            self.pages = [result({"items": rows, "after": None})]
            self.assertEqual(self.runner(DESCRIBE, dict(QUERY, arguments=body)).execute()["status"],
                             "INCOMPLETE_PAGE")

    def test_schema_field_extraction_is_exact_and_bounded(self):
        self.schema = result({**description(ASSET), "fields": [{"name": "id", "type": "string"},
                              {"name": "product", "target": "product.Product", "description": "bulk" * 10000}]})
        call = dict(DESCRIBE, fields=["product"])
        report = self.runner(call, QUERY).execute()
        self.assertEqual(report["status"], "COMPLETE")
        self.assertEqual(report["evidence"][0]["matches"][0]["fields"],
                         [{"name": "product", "target": "product.Product"}])
        self.assertNotIn("bulk", json.dumps(report))
        rpt = self.runner(dict(DESCRIBE, fields=["Product"]), QUERY).execute()
        self.assertEqual(rpt["status"], "INCOMPLETE_SCHEMA")

    def test_bad_error_or_masked_refusal_never_retries(self):
        for payload in ({"isError": True, "structuredContent": {"code": "RATE_LIMITED", "problems": 7}},
                        {"isError": True, "structuredContent": {"code": "RATE_LIMITED"},
                         "content": [{"type": "text", "text": '{"code":"FORBIDDEN"}'}]}):
            self.pages = [payload]
            outcome = self.runner(DESCRIBE, QUERY, stopOnError=False, retryAfterSeconds=1).execute()
            self.assertEqual(outcome["backendCalls"], 3)
            self.assertIn(outcome["status"], ("FORBIDDEN", "TOOL_ERROR", "MALFORMED_RESPONSE"))

    def test_text_only_or_structured_capped_preview_is_not_evidence(self):
        for payload in ({"structuredContent": PAGE, "content": [{"type": "text", "text": "[display capped]"}]},
                        {"structuredContent": PAGE, "truncated": True},
                        {"structuredContent": PAGE, "content": [{"type": "text", "text": '{"items":[]}'}]}):
            self.pages = [payload]
            self.assertEqual(self.runner(DESCRIBE, QUERY, DISCOVER).execute()["status"], "INCOMPLETE_PAGE")

    def test_duplicate_group_or_changed_count_stops_before_extra_work(self):
        grouped = {"from": ROOT, "groupby": {"s": "status"}, "apply": {"_n": {"fn": "COUNT"}},
                   "count": True, "max": 1}
        for last in ({"items": [{"s": "x", "_n": 1}], "count": 2},
                     {"items": [{"s": "y", "_n": 1}], "count": 9}):
            self.pages = [result({"items": [{"s": "x", "_n": 2}], "after": "g", "count": 2}),
                          result(dict(last, after=None))]
            self.assertEqual(self.runner(DESCRIBE, dict(QUERY, arguments=grouped)).execute()["status"],
                             "INCOMPLETE_PAGE")

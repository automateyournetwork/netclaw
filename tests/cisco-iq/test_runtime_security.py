"""Spec 225 (#444): policy verification, read-only readiness, account binding and scope-keeping.

Offline, loopback mocks, synthetic accounts. Vendor-side enforcement stays unverified (no live key).
"""
import json
import os
import unittest

import mock_server
from common import CANARY, cisco_iq, fixture_home, run

READ = mock_server.DOCUMENTED
WITH_MUTATE = READ + [{"name": "mutate", "inputSchema": {"type": "object"}}]


def accounts(*ids):
    return {"query": {"content": [{"type": "text", "text": "{}"}],
                      "structuredContent": {"items": [{"id": i} for i in ids], "after": None}}}


def enabled(account="acct-A"):
    home = fixture_home()
    args = ["enable", "--region", "us", "--key-stdin"] + (["--account", account] if account else [])
    r = run(args, CANARY, home)
    assert r.rc == 0, r.text
    return home


class Classification(unittest.TestCase):
    def setUp(self):
        self.p = cisco_iq.load_policy()

    def test_verified_unverified_unknown_denied(self):
        self.p["allow"].append({"name": "list_x", "verified": False})
        c = cisco_iq.classify(["discover", "list_x", "mystery", "mutate", "delete_y"], self.p)
        self.assertEqual(c, {"allowed": ["discover"], "denied": ["mutate", "delete_y"],
                             "unverified": ["list_x"], "unlisted": ["mystery"]})

    def test_name_only_mode_for_netapi(self):
        # scripts/netapi.py imports classify; its policy has no verified field (regression found on main).
        p = {"allow": [{"name": "lookup_ip"}], "deny": [], "deny_patterns": ["^get_download"]}
        self.assertEqual(cisco_iq.classify(["lookup_ip", "get_download_url", "x"], p, require_verified=False),
                         {"allowed": ["lookup_ip"], "denied": ["get_download_url"], "unlisted": ["x"]})

    def test_deny_beats_verified_allow(self):
        self.p["allow"].append({"name": "update_z", "verified": True})
        self.assertEqual(cisco_iq.classify(["update_z"], self.p)["denied"], ["update_z"])

    def test_readiness_separate_from_connectivity(self):
        ok = cisco_iq.read_only_readiness(cisco_iq.classify(["discover", "describe", "query"], self.p))
        self.assertTrue(ok["read_only_ready"])
        for names in (["discover", "describe", "query", "mutate"], ["discover", "mystery"], []):
            with self.subTest(names):
                self.assertFalse(cisco_iq.read_only_readiness(cisco_iq.classify(names, self.p))["read_only_ready"])
        self.assertIn("instructions only", ok["enforcement"])

    def test_policy_check_reports_readiness(self):
        r = run(["policy-check", "--documented"])
        self.assertIn("read-only ready: no", r.out)
        self.assertIn("unverified: -", r.out)


class QualificationFixture:

    def q(self, home, tools=READ, results=None, extra=()):
        srv, url, seen = mock_server.make(tools=tools, tool_results=results or {})
        try:
            r = run(["qualify", "--json", "--endpoint-override", url, *extra], None, home)
        finally:
            srv.shutdown()
        return r, json.loads(r.out), seen


class Qualify(QualificationFixture, unittest.TestCase):
    def test_bound(self):
        r, out, seen = self.q(enabled(), results=accounts("acct-A"))
        self.assertEqual((r.rc, out["binding"], out["ready"]), (0, "BOUND", True))
        self.assertEqual([c["arguments"]["from"] for c in seen["calls"]], ["entity:iam.account"])
        self.assertNotIn(CANARY, r.text)

    def test_mismatch_fails_before_business_query(self):
        r, out, seen = self.q(enabled(), results=accounts("acct-B"))
        self.assertEqual((r.rc, out["binding"]), (1, "ACCOUNT_MISMATCH"))
        self.assertEqual(len(seen["calls"]), 1)            # only the account read; no business query

    def test_two_accounts_visible_is_mismatch(self):
        _, out, _ = self.q(enabled(), results=accounts("acct-A", "acct-B"))
        self.assertEqual(out["binding"], "ACCOUNT_MISMATCH")

    def test_forbidden_account_read_is_unverified(self):
        forbidden = {"query": {"isError": True, "structuredContent": {"code": "FORBIDDEN", "message": "no"}}}
        r, out, _ = self.q(enabled(), results=forbidden)
        self.assertEqual((r.rc, out["binding"], out["ready"]), (1, "ACCOUNT_UNVERIFIED", False))

    def test_no_expected_account(self):
        r, out, seen = self.q(enabled(account=None), results=accounts("acct-A"))
        self.assertEqual((r.rc, out["binding"]), (1, "BINDING_UNKNOWN"))
        self.assertEqual(seen["calls"], [])

    def test_write_capable_key_is_not_ready_and_reads_nothing(self):
        r, out, seen = self.q(enabled(), tools=WITH_MUTATE, results=accounts("acct-A"))
        self.assertEqual((r.rc, out["read_only"]), (1, False))
        self.assertEqual(seen["calls"], [])

    def test_conflicting_config_override(self):
        home, other = enabled(), fixture_home()
        os.environ["OPENCLAW_CONFIG_PATH"] = str(other / "openclaw.json")
        try:
            r, out, seen = self.q(home, results=accounts("acct-A"))
        finally:
            del os.environ["OPENCLAW_CONFIG_PATH"]
        self.assertEqual((r.rc, out["binding"]), (1, "CONFIG_OVERRIDE_CONFLICT"))
        self.assertEqual(seen["methods"], [])

    def test_expect_account_flag_cannot_replace_an_existing_binding(self):
        _, out, seen = self.q(enabled(), results=accounts("acct-C"), extra=("--expect-account", "acct-C"))
        self.assertEqual(out["binding"], "ACCOUNT_MISMATCH")
        self.assertEqual(seen["methods"], [])
        _, out, _ = self.q(enabled(None), results=accounts("acct-C"), extra=("--expect-account", "acct-C"))
        self.assertEqual(out["binding"], "BOUND")


class Isolation(unittest.TestCase):
    def test_two_same_region_members_keep_their_accounts_through_rotation(self):
        a, b = enabled("acct-A"), enabled("acct-B")
        before = {p: (b / p).read_bytes() for p in (".env", "openclaw.json")}
        self.assertEqual(run(["rotate", "--key-stdin"], "test-canary-key-rotated-999", a).rc, 0)
        self.assertEqual({p: (b / p).read_bytes() for p in before}, before)
        self.assertEqual(cisco_iq.dotenv_get(a / ".env", cisco_iq.ACCOUNT_VAR), "acct-A")
        self.assertEqual(cisco_iq.dotenv_get(b / ".env", cisco_iq.ACCOUNT_VAR), "acct-B")

    def test_account_value_validated(self):
        r = run(["enable", "--region", "us", "--key-stdin", "--account", "bad id;rm"], CANARY, fixture_home())
        self.assertNotEqual(r.rc, 0)


class ScopeKeeping(unittest.TestCase):
    ORIG = {"from": "entity:assessment.finding", "select": ["id", "result"],
            "filter": "(asset.id == 'a1' || asset.id == 'a2') && result == 'FAILED'"}

    def err(self, suggested):
        return {"code": "VALIDATION_FAILED", "problems": [{"code": "filter.invalid_enum_value", "at": "/filter",
                                                           "severity": "error"}], "suggestedRequest": suggested}

    def test_enum_change_needs_review(self):
        sugg = {**self.ORIG, "filter": "(asset.id == 'a1' || asset.id == 'a2') && result == 'FAIL'"}
        self.assertEqual(cisco_iq.error_action(self.err(sugg), [], self.ORIG)["action"], "review_suggested_request")

    def test_dropped_asset_predicate_is_not_sent(self):
        sugg = {**self.ORIG, "filter": "result == 'FAIL'"}
        a = cisco_iq.error_action(self.err(sugg), [], self.ORIG)
        self.assertEqual(a["action"], "review_suggested_request")
        self.assertNotIn("a1", a["reason"])

    def test_widened_projection_and_changed_root_are_not_sent(self):
        for sugg in ({**self.ORIG, "select": ["id", "result", "evidenceLogs"]},
                     {**self.ORIG, "from": "entity:asset.physicalAsset"}):
            with self.subTest(sugg):
                self.assertEqual(cisco_iq.error_action(self.err(sugg), [], self.ORIG)["action"],
                                 "review_suggested_request")

    def test_skill_requires_scope_check(self):
        from common import ROOT
        skill = (ROOT / "workspace/skills/cisco-iq/SKILL.md").read_text()
        self.assertIn("keeps the approved account, scope, projection and purpose", skill)
        self.assertNotIn("If `suggestedRequest` is present, send it (", skill)


class FailClosed(QualificationFixture, unittest.TestCase):
    """Use the shared loopback setup with hostile or incomplete evidence."""

    def test_partial_duplicate_malformed_and_inconsistent_pages(self):
        good = {"id": "acct-A"}
        valid = {"items": [good], "after": None}
        for payload in ({"items": [good]}, dict(valid, after="more"), dict(valid, after=0),
                        dict(valid, count=2), dict(valid, count=True), dict(valid, truncated=True),
                        dict(valid, next="more"), dict(valid, errors=["partial"]),
                        dict(valid, items=[good, good]), dict(valid, items=[good, 1]),
                        dict(valid, items=[good, {}]), dict(valid, items=[good, {"id": None}]),
                        dict(valid, items=[{"id": 12}]), dict(valid, items=[{"id": ""}])):
            with self.subTest(payload=payload):
                result = {"query": {"structuredContent": payload}}
                r, out, _ = self.q(enabled(), results=result)
                self.assertEqual(r.rc, 1)
                self.assertFalse(out["ready"])
                self.assertNotIn(CANARY, r.text)
        for extra in ({"isError": 0}, {"content": [{"type": "text", "text": '{"items":[],"after":null}'}]}):
            result = {"query": {"structuredContent": valid, **extra}}
            _, out, _ = self.q(enabled(), results=result)
            self.assertFalse(out["ready"])

    def test_complete_text_only_is_accepted(self):
        result = {"query": {"content": [{"type": "text", "text": json.dumps(
            {"items": [{"id": "acct-A"}], "after": None, "count": 1})}]}}
        self.assertTrue(self.q(enabled(), results=result)[1]["ready"])

    def test_query_must_be_advertised_and_catalog_unambiguous(self):
        for names in (READ[:2], READ + [READ[0]], READ + [None], READ + [{}], READ + [{"name": 123}],
                      READ[:2] + [{"name": "query", "inputSchema": {"type": "string"}}]):
            with self.subTest(names=names):
                r, out, seen = self.q(enabled(), tools=names, results=accounts("acct-A"))
                self.assertFalse(out["ready"])
                self.assertEqual(seen["calls"], [])
                self.assertEqual(r.rc, 1)

    def test_local_failures_open_no_session(self):
        for change in ("permissions", "duplicate", "missing", "literal", "wrong-region", "wrong-host",
                       "blocked", "repeated-key", "disabled", "wrong-transport"):
            home = enabled()
            path = home / "openclaw.json"
            cfg = json.loads(path.read_text())
            reg = cfg["mcpServers"][cisco_iq.SERVER_KEY]
            if change == "permissions":
                (home / ".env").chmod(0o644)
            elif change == "repeated-key":
                with (home / ".env").open("a") as f:
                    f.write("CISCO_IQ_API_KEY=" + CANARY + "\n")
            elif change == "duplicate":
                reg["headers"]["authorization"] = "duplicate"
            elif change == "missing":
                reg["headers"].clear()
            elif change == "literal":
                reg["headers"]["Authorization"] = "Bearer " + CANARY
            elif change == "wrong-region":
                reg["url"] = cisco_iq.REGIONS["emea"]
            elif change == "blocked":
                reg["toolFilter"] = {"include": ["discover", "describe"]}
            elif change == "disabled":
                reg["enabled"] = False
            elif change == "wrong-transport":
                reg["transport"] = "sse"
            else:
                reg["url"] = "https://invalid.invalid/mcp"
            path.write_text(json.dumps(cfg))
            with self.subTest(change=change):
                r, out, seen = self.q(home, results=accounts("acct-A"))
                self.assertFalse(out["ready"])
                self.assertEqual(seen["methods"], [])
                self.assertNotIn(CANARY, r.text)


class NativeLayout(unittest.TestCase):
    def test_native_lifecycle_preserves_existing_policy(self):
        home = fixture_home(False)
        path = home / "openclaw.json"
        config = {"agents": {"entries": {"other": {"skills": ["other"]}}},
                  "mcp": {"servers": {"other": {"url": "https://example.invalid"}}}}
        path.write_text(json.dumps(config))
        self.assertEqual(run(["enable", "--region", "us", "--key-stdin", "--account", "A"], CANARY, home).rc, 0)
        data = json.loads(path.read_text())
        entry = data["mcp"]["servers"][cisco_iq.SERVER_KEY]
        self.assertEqual(entry["toolFilter"]["include"], list(cisco_iq.READ_TOOLS))
        entry["toolFilter"]["include"] = ["describe"]
        entry["headers"]["X-Custom"] = "keep"
        entry["enabled"] = False
        path.write_text(json.dumps(data))
        self.assertEqual(run(["update", "--host", "global"], home=home).rc, 0)
        reg = cisco_iq.state(home)["registration"]
        self.assertEqual(reg["toolFilter"]["include"], ["describe"])
        self.assertEqual(reg["headers"]["X-Custom"], "keep")
        self.assertIs(reg["enabled"], False)
        self.assertIn("X-IQ-Region", reg["headers"])
        self.assertEqual(run(["disable", "--purge-credential"], home=home).rc, 0)
        self.assertEqual(json.loads(path.read_text()), config)
        self.assertNotIn("CISCO_IQ", (home / ".env").read_text())

    def test_unknown_ambiguous_or_invalid_inputs_do_not_mutate(self):
        for config, account in (({"mcpServers": {}, "mcp": {"servers": {}}}, "A"),
                                ({"mcp": {"servers": []}}, "A"), ({"mcpServers": {}}, "bad id"),
                                ({"mcp": {"servers": {cisco_iq.SERVER_KEY: []}}}, "A")):
            home = fixture_home(False)
            path = home / "openclaw.json"
            original = json.dumps(config)
            path.write_text(original)
            r = run(["enable", "--region", "us", "--key-stdin", "--account", account], CANARY, home)
            self.assertNotEqual(r.rc, 0)
            self.assertFalse((home / ".env").exists())
            self.assertEqual(path.read_text(), original)

    def test_foreign_writes_and_non_loopback_overrides_refused(self):
        from unittest.mock import patch
        home, other = enabled(), enabled()
        files = [d / f for d in (home, other) for f in (".env", "openclaw.json")]
        before = [p.read_bytes() for p in files]
        with patch.dict(os.environ, OPENCLAW_CONFIG_PATH=str(other / "openclaw.json")):
            for op in (["enable", "--region", "us", "--key-stdin"], ["update", "--region", "apjc"],
                       ["disable", "--purge-credential"], ["rotate", "--key-stdin"]):
                self.assertNotEqual(run(op, "rotated", home).rc, 0)
        self.assertEqual([p.read_bytes() for p in files], before)
        for url in ("https://example.invalid/mcp", "https://a@127.0.0.1:4/mcp", "http://127.0.0.1.invalid"):
            with self.assertRaises(cisco_iq.AdminError):
                cisco_iq.check_endpoint(url, allow_loopback_http=True)


if __name__ == "__main__":
    unittest.main()

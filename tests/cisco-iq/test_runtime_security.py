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


class Qualify(unittest.TestCase):
    def q(self, home, tools=READ, results=None, extra=()):
        srv, url, seen = mock_server.make(tools=tools, tool_results=results or {})
        try:
            r = run(["qualify", "--json", "--endpoint-override", url, *extra], None, home)
        finally:
            srv.shutdown()
        return r, json.loads(r.out), seen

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

    def test_expect_account_flag_overrides_env(self):
        _, out, _ = self.q(enabled(), results=accounts("acct-C"), extra=("--expect-account", "acct-C"))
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


if __name__ == "__main__":
    unittest.main()

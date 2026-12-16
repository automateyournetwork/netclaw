"""Spec 213 (issue #391): contract drift against the official Cisco IQ guide (read 2026-12-08).

Offline only: loopback mocks, no network, no credentials.
"""
import json
import re
import subprocess
import unittest

import mock_server
from common import CANARY, ROOT, cisco_iq, fixture_home, run

# Phrases of the inverted rule that spec 191 shipped. None may appear in a shipped file.
OLD_RULE = re.compile(
    r"must be owned by a \**user principal|user principal is required|requires? a user principal"
    r"|service-account(?:-owned)? keys? (?:receives?|exposes?|gets?) no (?:mcp )?tools"
    r"|service-account keys (?:expose|receive|get) no", re.I)
SCAN_EXCLUDE = ("specs/213-cisco-iq-contract-drift/", "tests/cisco-iq/test_contract_drift.py")


def enabled(region="us", host=None, key=CANARY):
    home = fixture_home()
    argv = ["enable", "--region", region, "--key-stdin"] + (["--host", host] if host else [])
    assert run(argv, key, home).rc == 0
    return home


def diag(home, url):
    return json.loads(run(["diagnose", "--live", "--json", "--endpoint-override", url], None, home).out)


def set_registration(home, mutate):
    cfg = json.loads((home / "openclaw.json").read_text())
    mutate(cfg["mcpServers"]["cisco-iq-mcp"])
    (home / "openclaw.json").write_text(json.dumps(cfg))


class KeyOwnershipTests(unittest.TestCase):
    def test_no_shipped_file_carries_the_inverted_rule(self):
        files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        hits = []
        for rel in files.splitlines():
            if rel.startswith(SCAN_EXCLUDE) or not rel.endswith((".env.example", ".md", ".py", ".sh", ".json", ".js", ".txt", ".yaml", ".yml")):
                continue
            try:
                text = (ROOT / rel).read_text(errors="ignore")
            except OSError:
                continue
            if OLD_RULE.search(text):
                hits.append(rel)
        self.assertEqual(hits, [], "old key-ownership rule still present")

    def test_enable_output_gives_documented_guidance(self):
        r = run(["enable", "--region", "us", "--key-stdin"], CANARY, fixture_home())
        self.assertIn("service-account-owned key", r.out)
        self.assertIn("never mutate", r.out)
        self.assertNotIn(CANARY, r.text)

    def test_docs_carry_role_matrix(self):
        d = (ROOT / "docs/CISCO-IQ.md").read_text()
        for role in ("Customer Account Administrator", "Customer Viewer", "Customer Partner Resell Administrator",
                     "Customer Partner Resell Viewer", "Partner Partner Administrator"):
            self.assertIn(role, d)
        self.assertIn("2026-12-08", d)


class PolicyTests(unittest.TestCase):
    def test_documented_set_allows_exactly_the_read_tools(self):
        r = run(["policy-check", "--documented", "--json"], None, fixture_home())
        self.assertEqual(r.rc, 0, r.text)
        out = json.loads(r.out)
        self.assertEqual({k: out[k] for k in ("allowed", "denied", "unverified", "unlisted")},
                         {"allowed": ["discover", "describe", "query"], "denied": ["mutate"],
                          "unverified": [], "unlisted": []})
        self.assertFalse(out["readiness"]["read_only_ready"])  # mutate advertised (spec 225)
        self.assertEqual(set(cisco_iq.DOCUMENTED_TOOLS), {"discover", "describe", "query", "mutate"})

    def test_allow_entries_are_verified_with_source_and_date(self):
        for e in cisco_iq.load_policy()["allow"]:
            self.assertIs(e["verified"], True)
            self.assertIn("iq.cisco.com/apidocs/mcp-server", e["source"])
            self.assertEqual(e["verified_at"], "2026-12-08")

    def test_mutate_denied_by_name_and_by_pattern(self):
        p = cisco_iq.load_policy()
        no_names = dict(p, deny=[])
        for name in ("mutate", "mutate_asset", "bulk-mutate", "asset.mutate", "deactivate_key"):
            self.assertEqual(cisco_iq.classify([name], no_names)["denied"], [name], name)
        # by name even if someone allowlists it
        tampered = dict(p, allow=p["allow"] + [{"name": "mutate", "verified": True}], deny_patterns=[])
        self.assertEqual(cisco_iq.classify(["mutate"], tampered)["denied"], ["mutate"])

    def test_run_apply_scoped_to_leading_verb(self):
        p = cisco_iq.load_policy()
        c = cisco_iq.classify(["get_run_history", "query_apply_summary", "list.run.results",
                               "run_job", "apply_config", "run", "apply"], p)
        self.assertEqual(set(c["denied"]), {"run_job", "apply_config", "run", "apply"})
        self.assertEqual(set(c["unlisted"]), {"get_run_history", "query_apply_summary", "list.run.results"})

    def test_read_tools_not_matched_by_any_pattern(self):
        p = cisco_iq.load_policy()
        for pat in p["deny_patterns"]:
            for name in cisco_iq.READ_TOOLS:
                self.assertIsNone(re.search(pat, name, re.I), (pat, name))

    def test_policy_matches_schema_members(self):
        schema = json.loads((ROOT / "specs/191-cisco-iq-mcp/contracts/policy.schema.json").read_text())
        p = cisco_iq.load_policy()
        self.assertTrue(set(p) <= set(schema["properties"]))
        for e in p["allow"]:
            self.assertTrue(set(e) <= set(schema["properties"]["allow"]["items"]["properties"]))
        for e in p["deny"]:
            self.assertTrue(set(e) <= set(schema["properties"]["deny"]["items"]["properties"]))


class DiagnoseStatusTests(unittest.TestCase):
    def test_400_region_signal(self):
        srv, url, _ = mock_server.make(status_override=400, override_body=mock_server.REGION_400)
        rep = diag(enabled(), url); srv.shutdown()
        self.assertEqual(rep["status"], "REGION_SIGNAL_MISSING"); self.assertEqual(rep["http_status"], 400)

    def test_other_400_is_not_guessed_on_regional_host(self):
        srv, url, _ = mock_server.make(status_override=400, override_body={"error": "something else"})
        rep = diag(enabled(), url); srv.shutdown()
        self.assertEqual(rep["status"], "TRANSPORT_FAILURE")

    def test_401_lists_documented_causes_and_invalid_token(self):
        srv, url, _ = mock_server.make(require_key="someone-elses-key")
        rep = diag(enabled(), url); srv.shutdown()
        self.assertEqual(rep["status"], "AUTH_FAILURE")
        self.assertIs(rep["invalid_token"], True)
        self.assertIn('error="invalid_token"', rep["www_authenticate"])
        hints = " ".join(rep["hints"])
        for needle in ("expired", "key assignment", "region", "more than one Authorization header"):
            self.assertIn(needle, hints)

    def test_401_without_invalid_token_points_at_missing_header(self):
        srv, url, _ = mock_server.make(require_key="x-other", www_authenticate='Bearer realm="Cisco IQ", Session realm="Cisco IQ"')
        rep = diag(enabled(), url); srv.shutdown()
        self.assertEqual(rep["status"], "AUTH_FAILURE"); self.assertIs(rep["invalid_token"], False)
        self.assertIn("strips the header", " ".join(rep["hints"]))

    def test_403_is_missing_header(self):
        srv, url, _ = mock_server.make(status_override=403)
        rep = diag(enabled(), url); srv.shutdown()
        self.assertEqual(rep["status"], "AUTH_HEADER_MISSING"); self.assertEqual(rep["http_status"], 403)

    def test_duplicate_authorization_header_offline(self):
        home = enabled()
        set_registration(home, lambda reg: reg["headers"].update({"authorization": "Bearer ${CISCO_IQ_API_KEY}"}))
        rep = json.loads(run(["diagnose", "--json"], None, home).out)
        self.assertEqual(rep["status"], "DUPLICATE_AUTH_HEADER")
        self.assertEqual(run(["update"], None, home).rc, 0)
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "OK")

    def test_global_host_without_region_header_offline(self):
        home = enabled("emea", "global")
        set_registration(home, lambda reg: reg["headers"].pop("X-IQ-Region"))
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "REGION_SIGNAL_MISSING")
        set_registration(home, lambda reg: reg["headers"].update({"X-IQ-Region": "MARS"}))
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "REGION_SIGNAL_MISSING")

    def test_every_status_is_distinct_and_documented(self):
        doc = (ROOT / "docs/CISCO-IQ.md").read_text()
        self.assertEqual(len(set(cisco_iq.FINDINGS)), len(cisco_iq.FINDINGS))
        for status in cisco_iq.FINDINGS:
            self.assertIn("`" + status + "`", doc, status)


class PrefixHostTransportTests(unittest.TestCase):
    def test_prefix_warning_never_prints_key(self):
        r = run(["enable", "--region", "us", "--key-stdin"], CANARY, fixture_home())
        self.assertIn("documented prefix 'iqb_'", r.out); self.assertNotIn(CANARY, r.text)
        good = "iqb_" + "a" * 24
        home = fixture_home()
        r = run(["enable", "--region", "us", "--key-stdin"], good, home)
        self.assertNotIn("documented prefix", r.out); self.assertNotIn(good, r.text)
        self.assertIs(json.loads(run(["diagnose", "--json"], None, home).out)["key_prefix_ok"], True)
        r = run(["rotate", "--key-stdin"], "zzz-not-prefixed-123", home)
        self.assertEqual(r.rc, 0); self.assertIn("documented prefix", r.out); self.assertNotIn("zzz-not-prefixed-123", r.text)

    def test_global_host_registration(self):
        home = enabled("emea", "global")
        reg = json.loads((home / "openclaw.json").read_text())["mcpServers"]["cisco-iq-mcp"]
        self.assertEqual(reg["url"], "https://iq.cisco.com/mcp")
        self.assertEqual(reg["headers"]["X-IQ-Region"], "EMEA")
        self.assertEqual(reg["headers"]["Authorization"], "Bearer ${CISCO_IQ_API_KEY}")
        st = json.loads(run(["status", "--json"], None, home).out)
        self.assertEqual(st["host"], "global")
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "OK")

    def test_global_host_sends_region_header_live(self):
        srv, url, seen = mock_server.make(tools=mock_server.DOCUMENTED)
        rep = diag(enabled("apjc", "global"), url); srv.shutdown()
        self.assertEqual(rep["status"], "OK")
        sent = {k.lower(): v for k, v in seen["headers"][0].items()}
        self.assertEqual(sent.get("x-iq-region"), "APJC")

    def test_update_switches_host_and_keeps_region(self):
        home = enabled("us", "global")
        self.assertEqual(run(["update", "--host", "regional"], None, home).rc, 0)
        reg = json.loads((home / "openclaw.json").read_text())["mcpServers"]["cisco-iq-mcp"]
        self.assertEqual(reg["url"], cisco_iq.REGIONS["us"]); self.assertNotIn("X-IQ-Region", reg["headers"])
        self.assertEqual(run(["update", "--host", "moon"], None, home).rc, 2)
        self.assertEqual(run(["enable", "--region", "us", "--host", "moon"], None, fixture_home()).rc, 2)

    def test_transport_in_every_registration_and_update_repairs_2_0_0(self):
        for host in ("regional", "global"):
            reg = cisco_iq.registration("us", host)
            self.assertEqual(reg["transport"], "streamable-http")
        home = enabled()
        set_registration(home, lambda reg: reg.pop("transport"))   # a 2.0.0 registration
        self.assertEqual(run(["update"], None, home).rc, 0)
        reg = json.loads((home / "openclaw.json").read_text())["mcpServers"]["cisco-iq-mcp"]
        self.assertEqual(reg["transport"], "streamable-http"); self.assertEqual(reg["url"], cisco_iq.REGIONS["us"])

    def test_registration_contract_mentions_transport(self):
        t = (ROOT / "specs/191-cisco-iq-mcp/contracts/registration.md").read_text()
        self.assertIn('"transport": "streamable-http"', t)


if __name__ == "__main__":
    unittest.main()

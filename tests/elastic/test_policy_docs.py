import json
import re
import unittest

from common import CANARY, ROOT, elastic_mcp, enabled, fixture_home, fixture_tools, run

TEXT = lambda p: (ROOT / p).read_text()


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = elastic_mcp.load_policy()

    def test_schema_and_defaults(self):
        p = self.policy
        self.assertEqual((p["mode"], p["read_only"], p["schema_version"]), ("deny-by-default", True, 1))
        self.assertEqual(len(p["allow"]), 15)
        for e in p["allow"]:
            self.assertEqual(e["name"], e["elastic_id"].replace(".", "_"))
            self.assertTrue(e["verified"])
        self.assertEqual(len(p["known_tools"]), 85)

    def test_allowlist_is_read_only_on_960(self):
        tools = {t["name"]: t for t in fixture_tools()}
        deny = [re.compile(x) for x in self.policy["deny_patterns"]]
        for e in self.policy["allow"]:
            self.assertIn(e["name"], tools)
            self.assertIs(tools[e["name"]]["annotations"]["readOnlyHint"], True, e["name"])
            self.assertFalse(any(d.search(e["name"]) for d in deny), e["name"])

    def test_every_write_tool_on_960_is_denied(self):
        c = elastic_mcp.classify(fixture_tools(), self.policy)
        writes = [t["name"] for t in fixture_tools() if t["annotations"].get("readOnlyHint") is False]
        self.assertEqual(len(writes), 25)
        self.assertTrue(set(writes) <= set(c["denied"]))
        self.assertIn("platform_core_generate_workflow", c["denied"])      # conservative: docs say it writes
        self.assertEqual(len(c["allowed"]), 15)

    def test_deny_patterns_cover_documented_writes(self):
        for name in ("execute_api", "platform_core_execute_connector_sub_action", "platform_core_create_visualization",
                     "platform_core_cases_manage", "security_link_entities", "platform_streams_delete_stream",
                     "platform_workflows_workflow_execute_step", "security_set_resolution_rules"):
            c = elastic_mcp.classify([{"name": name}], self.policy)
            self.assertEqual(c["denied"], [name])

    def test_classification_precedence(self):
        p = dict(self.policy, allow=self.policy["allow"] + [{"name": "platform_core_delete_all"}])
        c = elastic_mcp.classify([{"name": "platform_core_delete_all"},
                                  {"name": "x_read", "annotations": {"readOnlyHint": False}},
                                  {"name": "x_unknown"}], p)
        self.assertEqual(c, {"allowed": [], "denied": ["platform_core_delete_all", "x_read"], "unlisted": ["x_unknown"]})

    def test_policy_check_cli(self):
        home = fixture_home()
        tf = home / "tools.json"
        tf.write_text(json.dumps({"tools": fixture_tools("tools-list-9.6.0-default-namespaces.json")}))
        r = run(["policy-check", "--tools-file", str(tf), "--json"], None, home)
        d = json.loads(r.out)
        self.assertEqual((len(d["allowed"]), len(d["denied"]), len(d["unlisted"])), (15, 3, 13))
        r = run(["policy-check", "--tools-file", str(tf)], None, home)
        self.assertIn("defenseclaw tool block platform_core_execute_workflow", r.out)

    def test_bad_policy_rejected(self):
        home = fixture_home(); bad = home / "p.json"
        bad.write_text(json.dumps({"mode": "allow-all", "read_only": False, "allow": [], "deny_patterns": []}))
        self.assertEqual(run(["policy-check", "--policy", str(bad), "--tools-file", str(bad)], None, home).rc, 1)


class DocTests(unittest.TestCase):
    def test_skill_contract(self):
        s = TEXT("workspace/skills/elastic-observability/SKILL.md")
        self.assertTrue(s.startswith("---\nname: elastic-observability\n"))
        low = s.lower()
        for needle in ("read-only", "untrusted data", "no findings", "not assessed", "not visible", "incomplete",
                       "limit 50", "now() - 24 hours", "@timestamp", "_id", "pyats", "netbox", "servicenow",
                       "deprecated", "9.6.0", "no connector available", "ipsec", "recurring"):
            self.assertIn(needle, low, needle)
        policy = elastic_mcp.load_policy()
        for e in policy["allow"]:
            self.assertIn(e["name"], s)
        for t in re.findall(r"`((?:platform|observability|security)_[a-z_]+)`", s):
            self.assertIn(t, {e["name"] for e in policy["allow"]}, f"skill names non-allowlisted tool {t}")

    def test_docs_state_versions_and_key_facts(self):
        d = TEXT("docs/ELASTIC.md")
        for needle in ("9.6.0", "9.3", "9.2", "Serverless", "8.x", "feature_agentBuilder.read", "streamable-http",
                       "ApiKey ${ELASTIC_API_KEY}", "/s/", "namespace", "deprecated", "diagnose", "rotate",
                       "disable", "DefenseClaw", "REGISTRATION_STALE", "TOOL_DRIFT", "trial"):
            self.assertIn(needle, d, needle)

    def test_endpoint_path_agrees(self):
        for path in ("docs/ELASTIC.md", "workspace/skills/elastic-observability/SKILL.md", "TOOLS.md"):
            self.assertIn("/api/agent_builder/mcp", TEXT(path), path)
        self.assertEqual(elastic_mcp.MCP_PATH, "/api/agent_builder/mcp")

    def test_not_pre_seeded_and_no_standalone_dependency(self):
        cfg = json.loads(TEXT("config/openclaw.json"))
        self.assertNotIn("elastic-mcp", cfg["mcpServers"])
        for path in ("scripts/elastic_mcp.py", "workspace/skills/elastic-observability/SKILL.md"):
            self.assertNotIn("docker.elastic.co/mcp/elasticsearch", TEXT(path))
        self.assertNotIn("elasticsearch-mcp\"", TEXT("scripts/elastic_mcp.py"))

    def test_no_key_like_values_or_home_paths_committed(self):
        for path in ("config/elastic-policy.json", "scripts/elastic_mcp.py", "docs/ELASTIC.md", ".env.example",
                     "workspace/skills/elastic-observability/SKILL.md", "tests/elastic/lab/docker-compose.yml",
                     "specs/212-elastic-agent-builder-mcp/verification.md"):
            t = TEXT(path)
            self.assertNotRegex(t, r"(?i)ApiKey\s+(?!\$\{)[A-Za-z0-9+/=]{20,}", path)
            if path != ".env.example":          # pre-existing unrelated examples there
                self.assertNotRegex(t, r"/(Users|home)/[a-z]", path)
        self.assertNotIn(CANARY, TEXT("docs/ELASTIC.md"))

    def test_enable_end_to_end_registration_matches_docs(self):
        reg = json.loads((enabled() / "openclaw.json").read_text())["mcpServers"]["elastic-mcp"]
        d = TEXT("docs/ELASTIC.md")
        self.assertIn(json.dumps(reg["headers"]["Authorization"]), d)
        self.assertIn('"transport": "streamable-http"', d)


if __name__ == "__main__":
    unittest.main()

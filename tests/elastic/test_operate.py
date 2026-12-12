import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

import mock_server
from common import CANARY, elastic_mcp, enabled, fixture_home, fixture_tools, mode, run

MCP = "/api/agent_builder/mcp"
NS = "?namespace=platform.core,observability"


def diag(home, url, *extra):
    return run(["diagnose", "--live", "--json", "--endpoint-override", url, *extra], None, home)


class DiagnoseTests(unittest.TestCase):
    def test_not_enabled_key_unset_permissions(self):
        r = run(["diagnose", "--json"], None, fixture_home())
        self.assertEqual(json.loads(r.out)["status"], "NOT_ENABLED"); self.assertEqual(r.rc, 1)
        home = enabled()
        (home / ".env").write_text("ELASTIC_KIBANA_URL=https://k.example.test\n"); (home / ".env").chmod(0o600)
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "KEY_UNSET")
        home = enabled(); (home / ".env").chmod(0o644)
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "ENV_PERMISSIONS")

    def test_registration_without_transport_is_stale(self):
        home = enabled()
        cfg = json.loads((home / "openclaw.json").read_text())
        del cfg["mcpServers"]["elastic-mcp"]["transport"]
        (home / "openclaw.json").write_text(json.dumps(cfg))
        r = run(["diagnose", "--json"], None, home)
        self.assertEqual(json.loads(r.out)["status"], "REGISTRATION_STALE")
        self.assertEqual(run(["update"], None, home).rc, 0)
        self.assertEqual(json.loads(run(["diagnose", "--json"], None, home).out)["status"], "OK")

    def test_offline_ok_makes_no_network_claim(self):
        r = run(["diagnose"], None, enabled())
        self.assertEqual(r.rc, 0); self.assertIn("No network check", r.out)

    def test_live_ok_json_and_sse_with_namespace_filter(self):
        for sse in (False, True):
            srv, base, seen = mock_server.make(tools=fixture_tools(), sse=sse,
                                               filtered=fixture_tools("tools-list-9.6.0-default-namespaces.json"))
            r = diag(enabled(), base + MCP + NS)
            srv.shutdown()
            rep = json.loads(r.out)
            self.assertEqual(rep["status"], "OK", r.text)
            self.assertEqual(rep["tool_count"], 31)
            self.assertEqual(seen["auth"][0], "ApiKey " + CANARY)
            self.assertNotIn(CANARY, r.text)
            self.assertEqual(seen["methods"][:3], ["initialize", "notifications/initialized", "tools/list"])
            self.assertEqual(seen["calls"], [])          # diagnose never calls a tool

    def test_unfiltered_ok(self):
        srv, base, _ = mock_server.make(tools=fixture_tools())
        rep = json.loads(diag(enabled(), base + MCP).out); srv.shutdown()
        self.assertEqual((rep["status"], rep["tool_count"]), ("OK", 85))

    def test_zero_tools(self):
        srv, base, _ = mock_server.make(tools=[])
        rep = json.loads(diag(enabled(), base + MCP + NS).out); srv.shutdown()
        self.assertEqual(rep["status"], "ZERO_TOOLS")

    def test_new_tool_is_drift_and_missing_is_warning(self):
        tools = [t for t in fixture_tools() if t["name"] != "observability_get_logs"]
        tools.append({"name": "platform_core_purge_index", "annotations": {"readOnlyHint": False}})
        tools.append({"name": "observability_get_new_thing", "annotations": {"readOnlyHint": True}})
        srv, base, _ = mock_server.make(tools=tools)
        rep = json.loads(diag(enabled(), base + MCP).out); srv.shutdown()
        self.assertEqual(rep["status"], "TOOL_DRIFT")
        self.assertIn("platform_core_purge_index", rep["detail"])
        self.assertIn("observability_get_new_thing", rep["detail"])
        self.assertIn("observability_get_logs", " ".join(rep["warnings"]))

    def test_missing_allowlisted_tool_alone_is_a_warning(self):
        tools = [t for t in fixture_tools() if t["name"] != "observability_get_logs"]
        srv, base, _ = mock_server.make(tools=tools)
        r = diag(enabled(), base + MCP); srv.shutdown()
        rep = json.loads(r.out)
        self.assertEqual(rep["status"], "OK"); self.assertEqual(r.rc, 0)
        self.assertTrue(rep["warnings"])

    def test_namespace_filter_scopes_missing_check(self):
        tools = [t for t in fixture_tools() if t["name"].startswith("platform_core_")]
        srv, base, _ = mock_server.make(tools=tools)
        rep = json.loads(diag(enabled(), base + MCP + "?namespace=platform.core").out); srv.shutdown()
        self.assertEqual((rep["status"], rep["warnings"]), ("OK", []))

    def test_allowlisted_tool_turning_writable_is_policy_gap(self):
        tools = [dict(t) for t in fixture_tools()]
        for t in tools:
            if t["name"] == "platform_core_execute_esql":
                t["annotations"] = {"readOnlyHint": False}
        srv, base, _ = mock_server.make(tools=tools)
        rep = json.loads(diag(enabled(), base + MCP).out); srv.shutdown()
        self.assertEqual(rep["status"], "POLICY_GAP")

    def test_auth_forbidden_not_found_transport(self):
        srv, base, _ = mock_server.make(require_key="someone-elses-key")
        r = diag(enabled(), base + MCP); srv.shutdown()
        self.assertEqual(json.loads(r.out)["status"], "AUTH_FAILURE"); self.assertNotIn(CANARY, r.text)
        srv, base, _ = mock_server.make(tools=fixture_tools(), allowed_spaces=(None,))
        rep = json.loads(diag(enabled(), base + "/s/netops" + MCP).out); srv.shutdown()
        self.assertEqual(rep["status"], "FORBIDDEN"); self.assertIn("feature_agentBuilder.read", " ".join(rep["hints"]))
        srv, base, _ = mock_server.make()
        rep = json.loads(diag(enabled(), base + "/api/agent_builder/mcp_wrong").out); srv.shutdown()
        self.assertEqual(rep["status"], "ENDPOINT_NOT_FOUND"); self.assertIn("9.2", " ".join(rep["hints"]))
        srv, base, _ = mock_server.make(); srv.shutdown(); srv.server_close()
        self.assertEqual(json.loads(diag(enabled(), base + MCP).out)["status"], "TRANSPORT_FAILURE")
        srv, base, _ = mock_server.make(status_override=500)
        self.assertEqual(json.loads(diag(enabled(), base + MCP).out)["status"], "TRANSPORT_FAILURE"); srv.shutdown()

    def test_basic_license_is_distinct_from_privilege_403(self):
        srv, base, _ = mock_server.make(tools=fixture_tools(), basic_license=True)
        rep = json.loads(diag(enabled(), base + MCP + NS).out); srv.shutdown()
        self.assertEqual(rep["status"], "LICENSE_REQUIRED")
        self.assertIn("Enterprise", rep["detail"]); self.assertIn("elasticsearch-logs", " ".join(rep["hints"]))

    def test_namespace_rejected_hint(self):
        srv, base, _ = mock_server.make(tools=fixture_tools(), reject_namespace=True)
        rep = json.loads(diag(enabled(), base + MCP + NS).out); srv.shutdown()
        self.assertEqual(rep["status"], "TRANSPORT_FAILURE"); self.assertIn("--namespaces all", " ".join(rep["hints"]))

    def test_override_must_be_loopback(self):
        self.assertEqual(run(["diagnose", "--live", "--endpoint-override", "http://example.com/x"], None, enabled()).rc, 2)


class LifecycleTests(unittest.TestCase):
    def test_rotate_only_changes_key_keeps_backup(self):
        home = enabled(); cfg = (home / "openclaw.json").read_text()
        with open(home / ".env", "a") as fh:
            fh.write("UNRELATED=keepme\n")
        new = "cm90YXRlZDpzZWNyZXQtOTg3NjU="
        r = run(["rotate", "--key-stdin"], new, home)
        self.assertEqual(r.rc, 0, r.text); self.assertNotIn(new, r.text); self.assertNotIn(CANARY, r.text)
        env = (home / ".env").read_text()
        self.assertIn(new, env); self.assertNotIn(CANARY, env); self.assertIn("UNRELATED=keepme", env)
        self.assertEqual((home / "openclaw.json").read_text(), cfg)
        baks = list(home.glob(".env.elastic-*.bak"))
        self.assertEqual(len(baks), 1)                # enable created .env (nothing to back up); rotate backed it up
        for b in baks:
            self.assertEqual(mode(b), 0o600)
            self.assertNotIn(CANARY, b.with_name(b.name + ".state.json").read_text())

    def test_rotate_requires_key_input(self):
        self.assertEqual(run(["rotate", "--key-stdin"], "", enabled()).rc, 2)

    def test_update_space_keeps_key_and_url(self):
        home = enabled()
        r = run(["update", "--space", "netops"], None, home)
        self.assertEqual(r.rc, 0, r.text)
        url = json.loads((home / "openclaw.json").read_text())["mcpServers"]["elastic-mcp"]["url"]
        self.assertEqual(url, "https://kibana.example.test/s/netops/api/agent_builder/mcp?namespace=platform.core,observability")
        self.assertIn(CANARY, (home / ".env").read_text())
        self.assertEqual(run(["update", "--space", "BAD SPACE"], None, home).rc, 2)
        self.assertEqual(run(["update"], None, fixture_home()).rc, 2)

    def test_disable_keeps_key_then_purge(self):
        home = enabled()
        self.assertEqual(run(["disable"], None, home).rc, 0)
        servers = json.loads((home / "openclaw.json").read_text())["mcpServers"]
        self.assertNotIn("elastic-mcp", servers); self.assertIn("other", servers)
        self.assertIn(CANARY, (home / ".env").read_text())
        self.assertIn("already absent", run(["disable"], None, home).out)
        self.assertEqual(run(["disable", "--purge-credential"], None, home).rc, 0)
        self.assertNotIn("ELASTIC_", (home / ".env").read_text())

    def test_status_never_shows_value(self):
        r = run(["status", "--json"], None, enabled("--space", "netops"))
        self.assertNotIn(CANARY, r.text); d = json.loads(r.out)
        self.assertTrue(d["key_set"]); self.assertEqual(d["space"], "netops")
        self.assertEqual(d["transport"], "streamable-http"); self.assertEqual(d["env_mode"], "0o600")


class LiveCheckScriptTests(unittest.TestCase):
    """tests/elastic/live_check.py against the mock: bounded, allowlisted, redacted."""

    def _run(self, env):
        import live_check
        elastic_mcp._known_secrets.clear()
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=False), redirect_stdout(out):
            rc = live_check.main()
        return rc, out.getvalue()

    def test_needs_credentials_without_env(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            rc, out = self._run({})
        self.assertEqual(rc, 0); self.assertIn("NEEDS_LIVE_CREDENTIALS", out)

    def test_bounded_read_only_calls(self):
        srv, base, seen = mock_server.make(tools=fixture_tools())
        rc, out = self._run({"ELASTIC_KIBANA_URL": base, "ELASTIC_API_KEY": CANARY,
                             "ELASTIC_LIVE_INDEX": "netclaw-lab-syslog", "ELASTIC_LIVE_HOURS": "9999",
                             "ELASTIC_LIVE_LIMIT": "9999"})
        srv.shutdown()
        self.assertEqual(rc, 0, out); self.assertIn("LIVE CHECK: PASS", out)
        self.assertNotIn(CANARY, out)
        names = [c[0] for c in seen["calls"]]
        self.assertEqual(names, ["platform_core_list_indices", "platform_core_execute_esql"])
        esql = seen["calls"][1][1]["query"]
        self.assertIn("NOW() - 168 hours", esql); self.assertIn("LIMIT 50", esql)   # clamped
        self.assertIn("untrusted data", out)


if __name__ == "__main__":
    unittest.main()

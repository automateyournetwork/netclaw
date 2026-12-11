"""Offline tests for the allowlisting launcher around the real qualys-cli-mcp package (spec 216).

Needs the pinned package (installed by `run-contract-tests.py --suite qualys --prepare`,
or any venv holding qualys-cli-mcp==1.0.0). The qualys-cli binary is replaced by
tests/qualys/stub_qualys_cli.py, so no request leaves the host.
Mock-tested, not live-validated.
"""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SERVER_DIR = REPO / "mcp-servers" / "qualys-mcp"
sys.path.insert(0, str(SERVER_DIR))

try:
    import qualys_mcp  # noqa: F401
    from fastmcp import Client
    HAVE_PKG = True
except ImportError:  # pragma: no cover - reported by run-tests.sh as BLOCKED_DEPENDENCY
    HAVE_PKG = False

import qualys_assess as qa  # noqa: E402

TMP = tempfile.mkdtemp(prefix="qualys-tests-")
STUB_LOG = os.path.join(TMP, "stub.jsonl")
POLICY = json.loads((REPO / "config" / "qualys-policy.json").read_text())


def _env_for_tests():
    os.environ["HOME"] = TMP
    os.environ["QUALYS_MCP_AUDIT_LOG"] = os.path.join(TMP, "audit.jsonl")
    os.environ["QUALYS_MCP_MAX_RETRIES"] = "0"
    os.environ["QUALYS_STUB_LOG"] = STUB_LOG
    os.environ["QUALYS_PASSWORD"] = "must-be-stripped"
    os.environ["QUALYS_MCP_DENY_WRITE"] = "0"          # launcher must override this
    os.environ["QUALYS_MCP_ALLOWED_MODULES"] = ""       # and this
    os.environ["QUALYS_PC_POLICY_IDS"] = "1001,abc"


SERVER = None


def server():
    global SERVER
    if SERVER is None:
        _env_for_tests()
        import netclaw_qualys_server as launcher
        SERVER = launcher.build_server(cli_path=str(HERE / "stub_qualys_cli.py"))
    return SERVER


def call(name, args=None, scenario="normal", fail_on="all"):
    os.environ["QUALYS_STUB_SCENARIO"] = scenario
    os.environ["QUALYS_STUB_FAIL_ON"] = fail_on

    async def go():
        async with Client(server().mcp) as c:
            res = await c.call_tool(name, args or {}, raise_on_error=False)
            if res.is_error:
                return {"tool_error": " ".join(getattr(b, "text", "") for b in res.content)}
            return res.structured_content if res.structured_content is not None else json.loads(res.content[0].text)
    return asyncio.run(go())


def stub_calls():
    if not os.path.exists(STUB_LOG):
        return []
    with open(STUB_LOG) as fh:
        return [json.loads(line) for line in fh if line.strip()]


@unittest.skipUnless(HAVE_PKG, "qualys-cli-mcp not installed (BLOCKED_DEPENDENCY)")
class Surface(unittest.TestCase):
    def test_tools_list_equals_allowlist(self):
        names = sorted(t.name for t in asyncio.run(server().mcp.list_tools()))
        self.assertEqual(names, sorted(POLICY["allowed_tools"]))
        for forbidden in ("qualys_cli", "qualys_cli_help", "vm_scan_list", "pm_job_list", "csam_asset_count"):
            self.assertNotIn(forbidden, names)

    def test_generic_tool_cannot_be_called(self):
        out = call("qualys_cli", {"command": "vm scan launch --ip 10.0.0.1"})
        self.assertIn("tool_error", out)
        self.assertFalse(any("launch" in c["argv"] for c in stub_calls()))

    def test_write_guard_and_module_allowlist_forced(self):
        up = server()
        self.assertTrue(up._DENY_WRITE)
        self.assertEqual(up._ALLOWED_MODULES, {"vm", "pc", "doctor"})
        self.assertIn("denied", up._validate_command(["vm", "scan", "launch", "--ip", "10.0.0.1"]))
        self.assertIn("denied", up._validate_command(["pc", "scan", "launch"]))
        self.assertIn("not in allowed list", up._validate_command(["was", "finding", "list"]))
        self.assertIn("not in allowed list", up._validate_command(["ca", "agent", "uninstall"]))

    def test_credentials_stripped_and_cli_pinned(self):
        server()
        self.assertNotIn("QUALYS_PASSWORD", os.environ)
        self.assertTrue(os.environ["QUALYS_CLI_PATH"].endswith("stub_qualys_cli.py"))
        call("qualys_status")
        self.assertFalse(any(c["password_in_env"] for c in stub_calls()))

    def test_scope_tool(self):
        scope = call("netclaw_qualys_scope")
        self.assertEqual(scope["approved_pc_policy_ids"], ["1001"])
        self.assertEqual(scope["validation"], "mock-tested, not live-validated")
        self.assertNotIn("qualys_cli", scope["tools"])

    def test_version_pin_enforced(self):
        import netclaw_qualys_server as launcher
        bad = json.loads(json.dumps(POLICY))
        bad["package"]["version"] = "9.9.9"
        with self.assertRaises(SystemExit):
            launcher.check_versions(bad)


@unittest.skipUnless(HAVE_PKG, "qualys-cli-mcp not installed (BLOCKED_DEPENDENCY)")
class Workflows(unittest.TestCase):
    def test_scan_coverage_argv_is_fixed_and_bounded(self):
        call("netclaw_vm_scan_coverage", {"ips": "10.0.0.1,10.0.0.2", "limit": 99999})
        argv = stub_calls()[-1]["argv"]
        self.assertEqual(argv[argv.index("--qids") + 1], "45038")
        self.assertIn("--show-igs", argv)
        self.assertEqual(argv[argv.index("--limit") + 1], str(POLICY["limits"]["detection_host_limit"]))
        self.assertIn("error", call("netclaw_vm_scan_coverage", {"ips": "10.0.0.1; rm -rf /"}))
        too_many = ",".join(f"10.1.0.{i}" for i in range(1, 60))
        self.assertIn("At most", call("netclaw_vm_scan_coverage", {"ips": too_many})["error"])

    def test_end_to_end_report_from_tool_responses(self):
        inv = qa.normalize_inventory(json.loads((HERE / "fixtures" / "inventory.json").read_text()))
        ips = ",".join(d["ip"] for d in inv)
        responses = {
            "host_list": [call("vm_host_list", {"ips": ips, "limit": 50})],
            "scan_coverage": [call("netclaw_vm_scan_coverage", {"ips": ips})],
            "detections": [call("vm_host_detection", {"ips": ips, "limit": 50})],
            "kb": [call("vm_kb_by_qid", {"qids": "316160,316247,316287"})],
            "posture": {"1001": [call("pc_posture_list", {"policy_id": "1001", "limit": 500})]},
        }
        self.assertTrue(all(r["ok"] for r in responses["host_list"] + responses["detections"]))
        from datetime import datetime, timezone
        rep = qa.build_report(inv, responses, now=datetime(2026, 12, 11, 12, tzinfo=timezone.utc), policy_ids=["1001"])
        by = {d["name"]: d for d in rep["devices"]}
        self.assertEqual(by["rtr-core-01"]["vm"]["findings"][0]["cves"][0], "CVE-2023-20198")
        self.assertEqual(by["rtr-core-01"]["pc"]["policies"][0]["failed_controls"][0]["control_id"], "1071")
        self.assertEqual(by["sw-dist-01"]["vm"]["result"], "assessed, no matching vulnerability findings")
        self.assertEqual(by["fw-edge-01"]["vm"]["state"], "stale")
        self.assertEqual(by["rtr-branch-09"]["vm"]["state"], "unmatched")
        self.assertEqual(rep["failures"], [])

    def test_pagination_warning_survives_the_package(self):
        env = call("netclaw_vm_scan_coverage", {"ips": "10.0.0.1-10.0.0.20"}, scenario="paged")
        cls = qa.classify(env)
        self.assertTrue(cls["incomplete"])
        self.assertEqual(cls["next_page"]["id_min"], "1003")

    def test_permission_denial_through_the_package(self):
        env = call("pc_posture_list", {"policy_id": "1001"}, scenario="permission", fail_on="pc")
        self.assertFalse(env["ok"])
        self.assertEqual(env["error_type"], "auth_error")
        self.assertEqual(qa.classify(env)["status"], "permission_denied")
        self.assertTrue(call("vm_host_list", {"ips": "10.0.0.1"}, scenario="permission", fail_on="pc")["ok"])

    def test_service_failure_through_the_package(self):
        env = call("vm_host_detection", {"ips": "10.0.0.1"}, scenario="outage", fail_on="vm")
        self.assertFalse(env["ok"])
        self.assertEqual(qa.classify(env)["status"], "service_failure")

    def test_empty_response_through_the_package(self):
        env = call("vm_host_detection", {"ips": "10.0.0.1"}, scenario="empty")
        self.assertTrue(env["ok"])
        rep = qa.build_report([{"name": "rtr-core-01", "ip": "10.0.0.1", "role": "router"}],
                              {"scan_coverage": [env], "detections": [env], "host_list": [env]}, policy_ids=[])
        self.assertEqual(rep["devices"][0]["vm"]["state"], "unmatched")

    def test_audit_log_written_without_secrets(self):
        call("qualys_status")
        text = Path(os.environ["QUALYS_MCP_AUDIT_LOG"]).read_text()
        self.assertIn("qualys_status", text)
        self.assertNotIn("must-be-stripped", text)


@unittest.skipUnless(HAVE_PKG, "qualys-cli-mcp not installed (BLOCKED_DEPENDENCY)")
class RegisteredCommand(unittest.TestCase):
    def test_stdio_launch_lists_only_allowlisted_tools(self):
        """Start the launcher the way config/openclaw.json does and read tools/list over stdio."""
        from fastmcp.client.transports import StdioTransport
        env = {"HOME": TMP, "PATH": os.environ.get("PATH", ""), "QUALYS_MCP_AUDIT_LOG": "off"}
        transport = StdioTransport(command=sys.executable, args=["-u", str(SERVER_DIR / "netclaw_qualys_server.py")], env=env)

        async def go():
            async with Client(transport) as c:
                return sorted(t.name for t in await c.list_tools())
        self.assertEqual(asyncio.run(go()), sorted(POLICY["allowed_tools"]))


if __name__ == "__main__":
    unittest.main()

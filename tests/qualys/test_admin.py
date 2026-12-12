"""Offline tests for scripts/qualys_netclaw.py (spec 216): report, diagnose, policy. Stdlib only."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ADMIN = REPO / "scripts" / "qualys_netclaw.py"
FIX = HERE / "fixtures"


def run(args, env_extra=None, home=None):
    env = {"PATH": os.environ.get("PATH", ""), "HOME": home or tempfile.mkdtemp(prefix="qualys-admin-")}
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-I", str(ADMIN), *args], capture_output=True, text=True, env=env, timeout=120)


def envelope_dir(**override):
    d = Path(tempfile.mkdtemp(prefix="qualys-env-"))
    names = {"host_list": "host_list", "scan_coverage": "scan_coverage", "detections": "detections", "kb": "kb",
             "posture_1001": "posture_1001"}
    names.update(override)
    for target, src in names.items():
        if src is None:
            continue
        body = src if isinstance(src, dict) else {"ok": True, "data": json.loads((FIX / f"{src}.json").read_text()),
                                                  "exit_code": 0, "error": None, "command": target}
        (d / f"{target}.json").write_text(json.dumps(body))
    return d


def fake_venv(tmp: Path) -> Path:
    v = tmp / "venv"
    (v / "bin").mkdir(parents=True)
    os.symlink(HERE / "stub_qualys_cli.py", v / "bin" / "qualys-cli")
    return v


class Report(unittest.TestCase):
    def test_report_from_saved_tool_responses(self):
        p = run(["report", "--inventory", str(FIX / "inventory.json"), "--from-dir", str(envelope_dir()), "--policy-ids", "1001"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("mock-tested, not live-validated", p.stdout)
        self.assertIn("QID 316160 sev 4 Active", p.stdout)
        self.assertIn("CVE-2023-20198", p.stdout)
        self.assertIn("FAILED control 1071", p.stdout)
        self.assertIn("assessed, no matching vulnerability findings", p.stdout)

    def test_permission_denied_report_exits_nonzero_once(self):
        denied = {"ok": False, "data": None, "exit_code": 3, "error": "HTTP 403 permission", "error_type": "auth_error", "command": "pc"}
        p = run(["report", "--inventory", str(FIX / "inventory.json"), "--from-dir", str(envelope_dir(posture_1001=denied)),
                 "--policy-ids", "1001", "--json"])
        self.assertEqual(p.returncode, 1)
        rep = json.loads(p.stdout)
        self.assertEqual(len(rep["failures"]), 1)
        self.assertEqual(rep["summary"]["pc"], {"not_visible": 7})

    def test_empty_inventory_is_a_failure_not_a_pass(self):
        inv = Path(tempfile.mkdtemp()) / "inv.json"
        inv.write_text("[]")
        p = run(["report", "--inventory", str(inv), "--from-dir", str(envelope_dir())])
        self.assertEqual(p.returncode, 1)
        self.assertIn("not a pass", p.stdout)

    def test_live_report_through_stub_cli_and_single_failure(self):
        tmp = Path(tempfile.mkdtemp(prefix="qualys-live-"))
        venv = fake_venv(tmp)
        log = tmp / "stub.jsonl"
        base = {"QUALYS_VENV": str(venv), "QUALYS_STUB_LOG": str(log), "QUALYS_PASSWORD": "never-forwarded"}
        p = run(["report", "--inventory", str(FIX / "inventory.json"), "--live", "--policy-ids", "1001", "--json"], base)
        self.assertEqual(p.returncode, 0, p.stderr)
        rep = json.loads(p.stdout)
        self.assertEqual({d["name"]: d["vm"]["state"] for d in rep["devices"]}["rtr-core-01"], "assessed")
        calls = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertFalse(any(c["password_in_env"] for c in calls))
        for c in calls:  # only fixed read verbs ever reach the CLI
            self.assertTrue(any(v in c["argv"] for v in ("list", "detection")), c["argv"])
            self.assertFalse(set(c["argv"]) & {"launch", "create", "delete", "update", "cancel"})
        log.unlink()
        p = run(["report", "--inventory", str(FIX / "inventory.json"), "--live", "--policy-ids", "1001", "--json"],
                {**base, "QUALYS_STUB_SCENARIO": "outage", "QUALYS_STUB_FAIL_ON": "vm"})
        self.assertEqual(p.returncode, 1)
        rep = json.loads(p.stdout)
        vm_calls = [c for c in (json.loads(x) for x in log.read_text().splitlines()) if c["argv"][2] == "vm"]
        self.assertEqual(len(vm_calls), 1, "a failing service must not be called again per batch or per device")
        self.assertEqual(len([f for f in rep["failures"] if f["service"] == "vm"]), 1)
        self.assertEqual(rep["summary"]["pc"].get("assessed"), 2)


class Diagnose(unittest.TestCase):
    def _home(self, password_in_config=False, mode=0o600, envfile=None):
        home = Path(tempfile.mkdtemp(prefix="qualys-home-"))
        cfg = home / ".config" / "qualys-cli" / "config.toml"
        cfg.parent.mkdir(parents=True)
        body = '[profiles."default"]\nusername = "netclaw_ro"\noutput_mode = "agentic"\n'
        if password_in_config:
            body += 'password = "plaintext"\n'
        cfg.write_text(body)
        os.chmod(cfg, mode)
        if envfile is not None:
            (home / ".openclaw").mkdir()
            (home / ".openclaw" / ".env").write_text(envfile)
        return home

    def test_plaintext_password_and_env_secret_fail(self):
        home = self._home(password_in_config=True, mode=0o644, envfile="QUALYS_PASSWORD=x\nOTHER=1\n")
        p = run(["diagnose"], {"QUALYS_VENV": str(home / "novenv")}, home=str(home))
        self.assertEqual(p.returncode, 1)
        self.assertIn("plaintext 'password'", p.stdout)
        self.assertIn("mode 0o644", p.stdout)
        self.assertIn("QUALYS_PASSWORD", p.stdout)
        self.assertNotIn("plaintext\"", p.stdout)
        self.assertNotIn("=x", p.stdout)

    def test_registration_must_use_launcher(self):
        home = self._home()
        oc = home / ".openclaw"
        oc.mkdir(exist_ok=True)
        (oc / "openclaw.json").write_text(json.dumps({"mcp": {"servers": {"qualys-mcp": {"command": "qualys-cli-mcp", "args": []}}}}))
        p = run(["diagnose"], {"QUALYS_VENV": str(home / "novenv")}, home=str(home))
        self.assertIn("exposes qualys_cli", p.stdout)

    def test_missing_config_points_to_configure(self):
        p = run(["diagnose"], {"QUALYS_VENV": "/nonexistent"})
        self.assertEqual(p.returncode, 1)
        self.assertIn("configure --profile default", p.stdout)


class Policy(unittest.TestCase):
    def test_policy_denies_generic_tool(self):
        pol = json.loads((REPO / "config" / "qualys-policy.json").read_text())
        self.assertIn("qualys_cli", pol["denied_tools"])
        self.assertNotIn("qualys_cli", pol["allowed_tools"])
        self.assertEqual(pol["write_guard"]["QUALYS_MCP_DENY_WRITE"], "1")
        p = run(["policy-check"], {"QUALYS_VENV": "/nonexistent"})
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_policy_findings_detect_bad_policy(self):
        sys.path.insert(0, str(REPO / "scripts"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("qn", ADMIN)
        qn = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qn)
        bad = {"allowed_tools": {"qualys_cli": ""}, "denied_tools": {}, "write_guard": {"QUALYS_MCP_DENY_WRITE": "0",
               "QUALYS_MCP_ALLOWED_MODULES": "vm,was"}}
        self.assertGreaterEqual(len(qn.policy_findings(bad)), 3)


if __name__ == "__main__":
    unittest.main()

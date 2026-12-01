import json
import os
import shutil
import unittest

from common import fixture, navigator_enable, profile, run


class EnableTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture()

    def tearDown(self):
        shutil.rmtree(self.fx["tmp"], ignore_errors=True)

    def cfg(self):
        return json.loads((self.fx["oc"] / "openclaw.json").read_text())

    def test_enable_writes_exact_registration_and_keeps_others(self):
        r = run(self.fx, "enable")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = self.cfg()
        self.assertEqual(c["mcpServers"]["navigator"], {
            "command": str(self.fx["cmd"]), "args": [], "transport": "stdio",
            "env": {"NAVIGATOR_BOOTSTRAP": str(self.fx["boot"])}})
        self.assertIn("pyats-mcp", c["mcpServers"])
        self.assertEqual(oct((self.fx["oc"] / "openclaw.json").stat().st_mode & 0o777), "0o600")
        backups = list(self.fx["oc"].glob("openclaw.json.bak-navigator-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(oct(backups[0].stat().st_mode & 0o777), "0o600")

    def test_enable_is_idempotent(self):
        run(self.fx, "enable")
        r = run(self.fx, "enable")
        self.assertIn("already enabled", r.stdout)
        self.assertEqual(len(list(self.fx["oc"].glob("openclaw.json.bak-navigator-*"))), 1)

    def test_dry_run_changes_nothing(self):
        before = (self.fx["oc"] / "openclaw.json").read_text()
        r = run(self.fx, "enable", "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertIn('"navigator"', r.stdout)
        self.assertEqual((self.fx["oc"] / "openclaw.json").read_text(), before)

    def test_refuses_without_navigator_or_settings(self):
        self.fx["cmd"].unlink()
        r = run(self.fx, "enable")
        self.assertEqual(r.returncode, 2)
        self.assertIn("navigator-mcp not found", r.stderr)
        self.assertNotIn("navigator", self.cfg()["mcpServers"])
        fx2 = fixture()
        fx2["boot"].unlink()
        r = run(fx2, "enable")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no NAVIGATOR settings", r.stderr)
        shutil.rmtree(fx2["tmp"], ignore_errors=True)

    def test_refuses_relative_paths_and_bad_json(self):
        r = run(self.fx, "enable", "--command", "navigator-mcp")
        self.assertEqual(r.returncode, 2)
        (self.fx["oc"] / "openclaw.json").write_text("{not json")
        r = run(self.fx, "enable")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not valid JSON", r.stderr)
        self.assertEqual((self.fx["oc"] / "openclaw.json").read_text(), "{not json")

    def test_refuses_symlinked_config(self):
        real = self.fx["tmp"] / "elsewhere.json"
        real.write_text("{}")
        (self.fx["oc"] / "openclaw.json").unlink()
        os.symlink(real, self.fx["oc"] / "openclaw.json")
        r = run(self.fx, "enable")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(real.read_text(), "{}")

    def test_disable_removes_only_navigator(self):
        run(self.fx, "enable")
        r = run(self.fx, "disable")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(list(self.cfg()["mcpServers"]), ["pyats-mcp"])
        self.assertIn("nothing to do", run(self.fx, "disable").stdout)

    def test_registration_holds_no_secret_fields(self):
        reg = navigator_enable.registration(self.fx["cmd"], self.fx["boot"])
        self.assertEqual(set(reg["env"]), {"NAVIGATOR_BOOTSTRAP"})
        self.assertNotRegex(json.dumps(reg).lower(), r"password|token|secret|api_key")

    def test_hermes_refuses_same_profile_and_dry_runs(self):
        r = run(self.fx, "hermes", "--profile", "netclaw", "--approvals", "netclaw")
        self.assertEqual(r.returncode, 2)
        self.assertIn("different profile", r.stderr)
        r = run(self.fx, "hermes", "--profile", "netclaw", "--approvals", "approvals", "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertIn("connect hermes --profile netclaw --approvals approvals", r.stdout)


class DiagnoseTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture()
        run(self.fx, "enable")

    def tearDown(self):
        shutil.rmtree(self.fx["tmp"], ignore_errors=True)

    def test_live_ok_with_navigator_tools(self):
        r = run(self.fx, "diagnose", "--live", "--timeout", "20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[OK] 4 tools, including change, device, inventory", r.stdout)
        self.assertIn("no tool can approve", r.stdout)

    def test_live_fails_on_an_approve_tool(self):
        for name in ("approve_change", "pushok", "change_approve", "grant_consent"):
            r = run(self.fx, "diagnose", "--live", "--timeout", "20",
                    env={"FAKE_TOOLS": json.dumps(["inventory", "device", "change", name])})
            self.assertEqual(r.returncode, 1, name)
            self.assertIn(f"a tool can approve: {name}", r.stdout)

    def test_live_fails_on_missing_tools(self):
        r = run(self.fx, "diagnose", "--live", "--timeout", "20", env={"FAKE_TOOLS": '["inventory"]'})
        self.assertEqual(r.returncode, 1)
        self.assertIn("tools missing: change, device", r.stdout)

    def test_offline_reports_broken_paths(self):
        self.fx["boot"].unlink()
        r = run(self.fx, "diagnose")
        self.assertEqual(r.returncode, 1)
        self.assertIn("settings file", r.stdout)

    def test_hermes_pair_ok(self):
        profile(self.fx, "netclaw", servers=["pyats-mcp", "navigator"], enabled=["navigator-guard", "navigator-reply"])
        profile(self.fx, "approvals", enabled=["push-approve"], dirs=["push-approve"])
        r = run(self.fx, "diagnose", "--hermes-profile", "netclaw", "--approvals", "approvals")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("push-approve not enabled (the chat bot cannot approve)", r.stdout)
        self.assertIn("approval profile approvals: push-approve enabled", r.stdout)

    def test_hermes_chat_profile_that_can_approve_fails(self):
        profile(self.fx, "netclaw", servers=["navigator"], enabled=["navigator-guard", "push-approve"])
        r = run(self.fx, "diagnose", "--hermes-profile", "netclaw")
        self.assertEqual(r.returncode, 1)
        self.assertIn("push-approve plugin is enabled", r.stdout)

    def test_hermes_disabled_plugin_folder_is_a_warning(self):
        profile(self.fx, "netclaw", servers=["navigator"], enabled=["navigator-guard", "navigator-reply"],
                dirs=["push-approve"])
        r = run(self.fx, "diagnose", "--hermes-profile", "netclaw")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("[WARN]", r.stdout)

    def test_hermes_approval_profile_with_agent_tools_fails(self):
        profile(self.fx, "netclaw", servers=["navigator"], enabled=["navigator-guard", "navigator-reply"])
        profile(self.fx, "approvals", servers=["navigator"], enabled=["push-approve"])
        r = run(self.fx, "diagnose", "--hermes-profile", "netclaw", "--approvals", "approvals")
        self.assertEqual(r.returncode, 1)
        self.assertIn("the approval bot needs no agent tools", r.stdout)

    def test_hermes_missing_server_and_same_profile(self):
        profile(self.fx, "netclaw", servers=["pyats-mcp"], enabled=[])
        r = run(self.fx, "diagnose", "--hermes-profile", "netclaw", "--approvals", "netclaw")
        self.assertEqual(r.returncode, 1)
        self.assertIn("mcp_servers.navigator missing", r.stdout)
        self.assertIn("approval profile is the chat profile", r.stdout)


class YamlReaderTests(unittest.TestCase):
    def test_keys_and_lists(self):
        text = ("mcp_servers:\n  # note\n  pyats-mcp:\n    command: x\n    env:\n      navigator: no\n"
                "  navigator:\n    command: y\nplugins:\n  enabled:\n    - a\n    - 'b'  # c\n  disabled: [d, e]\n"
                "other:\n  enabled:\n    - push-approve\n")
        self.assertEqual(navigator_enable.yaml_keys(text, "mcp_servers"), ["pyats-mcp", "navigator"])
        self.assertEqual(navigator_enable.yaml_list(text, "plugins", "enabled"), ["a", "b"])
        self.assertEqual(navigator_enable.yaml_list(text, "plugins", "disabled"), ["d", "e"])
        self.assertEqual(navigator_enable.yaml_list(text, "plugins", "missing"), [])
        self.assertEqual(navigator_enable.yaml_keys("model: x\n", "mcp_servers"), [])


if __name__ == "__main__":
    unittest.main()

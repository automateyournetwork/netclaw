import json
import os
import unittest

from common import HOLDDOWN_TOOLS, JUNOS_TOOLS, Case, executable


class LocalTests(Case):
    def test_enable_changes_only_command_and_args(self):
        before = self.read()
        self.run_script("enable")
        self.assertEqual(self.entry(), {**self.original, "command": str(self.holddown), "args": ["proxy"]})
        after = self.read()
        after["mcp"]["servers"]["junos-mcp"] = self.original
        self.assertEqual(after, before)
        for path in (self.config, self.record, *self.backups()):
            self.assertEqual(self.mode(path), "0o600", path)
        self.assertEqual(json.loads(self.backups()[0].read_text()), before)

    def test_round_trip(self):
        before = self.read()
        self.run_script("enable")
        self.run_script("disable")
        self.assertEqual(self.read(), before)
        self.assertFalse(self.record.exists())
        self.assertIn("nothing to do", self.run_script("disable"))

    def test_disable_keeps_what_was_added_since(self):
        self.run_script("enable")
        data = self.read()
        data["mcp"]["servers"]["new-mcp"] = {"command": "x"}
        self.write(data)
        self.run_script("disable")
        self.assertEqual(self.entry(), self.original)
        self.assertIn("new-mcp", self.read()["mcp"]["servers"])

    def test_older_layout(self):
        self.write({"mcpServers": {"junos-mcp": self.original}})
        self.run_script("enable")
        self.assertEqual(self.read()["mcpServers"]["junos-mcp"]["args"], ["proxy"])
        self.assertNotIn("mcp", self.read())

    def test_policy_option(self):
        other = self.policy.with_name("netclaw.yaml")
        self.policy.rename(other)
        self.run_script("enable", "--policy", str(other))
        self.assertEqual(self.entry()["env"], {**self.original["env"], "HOLDDOWN_POLICY": str(other)})
        self.assertIn(f"[OK] policy {other}", self.run_script("diagnose"))

    def test_idempotent_and_other_options_refused(self):
        self.run_script("enable")
        self.assertIn("already enabled", self.run_script("enable"))
        self.assertEqual(len(self.backups()), 1)
        self.refuses("run disable first", "enable", "--policy", str(self.policy))

    def test_dry_run_changes_nothing(self):
        before = self.config.read_bytes()
        self.assertIn('"proxy"', self.run_script("enable", "--dry-run"))
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(self.record.exists())

    def test_without_a_policy_prints_the_init_command(self):
        self.policy.unlink()
        out = self.run_script("enable", code=2)
        self.assertIn(f"{self.holddown} init --adapter junos --lab <lab-router> --upstream "
                      f"{self.original['command']} -u {self.original['args'][1]}", out)
        self.assertEqual(self.entry(), self.original)

    def test_refuses_a_policy_that_cannot_work(self):
        self.write_policy(adapter="junos_netconf")
        self.refuses("adapter junos_netconf", "enable")
        self.write_policy(command="~/.local/bin/holddown")
        self.refuses("Holddown itself", "enable")

    def test_refuses_without_holddown(self):
        self.holddown.unlink()
        self.refuses("holddown not found", "enable")

    def test_refuses_without_the_junos_entry_or_with_two(self):
        self.write({"mcp": {"servers": {"gait-mcp": {}}}})
        self.refuses("no junos-mcp entry", "enable")
        self.write({"mcp": {"servers": {"junos-mcp": self.original}}, "mcpServers": {"junos-mcp": self.original}})
        self.refuses("under both", "enable")

    def test_refuses_bad_json_and_a_symlink(self):
        self.config.write_text("{not json")
        self.refuses("not valid JSON", "enable")
        real = self.tmp / "elsewhere.json"
        self.config.rename(real)
        os.symlink(real, self.config)
        self.refuses("not a regular file", "enable")

    def test_an_entry_edited_by_hand_is_left_alone(self):
        self.run_script("enable")
        data = self.read()
        data["mcp"]["servers"]["junos-mcp"]["args"] = ["proxy", "--user", "alice"]
        self.write(data)
        self.refuses("changed by hand", "disable")
        self.refuses("changed by hand", "enable")
        self.assertIn("[WARN] junos-mcp was changed by hand", self.run_script("diagnose"))

    def test_an_entry_set_up_by_hand_is_left_alone(self):
        data = self.read()
        data["mcp"]["servers"]["junos-mcp"] = {"command": str(self.holddown), "args": ["proxy"]}
        self.write(data)
        self.refuses("set up without this script", "enable")
        self.refuses("no record", "disable")
        self.run_script("diagnose", "--live")


class BastionTests(Case):
    def setUp(self):
        super().setUp()
        self.identity = self.tmp / "agent-identity"
        self.identity.write_text("a stand-in\n")
        self.options = ("enable", "--bastion", "holddown@bastion.example.net", "--identity", str(self.identity))

    def test_entry(self):
        self.policy.unlink()       # the policy is on the bastion
        self.run_script(*self.options)
        self.assertEqual(self.entry(), {"command": "ssh", "args": [
            "-T", "-i", str(self.identity), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "holddown@bastion.example.net"]})
        self.run_script("disable")
        self.assertEqual(self.entry(), self.original)

    def test_refusals(self):
        for bad in ("-oProxyCommand=x@h", "bastion", "a@-h", "a@h b", "a@h\n"):
            self.refuses("user@host", "enable", f"--bastion={bad}", "--identity", str(self.identity))
        self.refuses("go together", "enable", "--bastion", "holddown@b")
        self.refuses("for this machine", *self.options, "--policy", "/x")
        self.identity.unlink()
        self.refuses("no key at", *self.options)

    def test_diagnose(self):
        self.run_script(*self.options)
        self.assertNotIn("take the router logins", self.run_script("diagnose"))
        self.devices.write_text('{"edge-1": {}}\n')
        self.assertIn("take the router logins off this machine", self.run_script("diagnose"))
        self.identity.unlink()
        self.assertIn("[FAIL] agent key", self.run_script("diagnose", code=1))

    def test_live_tells_what_answers(self):
        self.run_script(*self.options)
        executable(self.bin / "ssh", HOLDDOWN_TOOLS)
        self.assertIn("[OK] Holddown answers", self.run_script("diagnose", "--live"))
        executable(self.bin / "ssh", JUNOS_TOOLS)
        self.assertIn("none is Holddown's", self.run_script("diagnose", "--live", code=1))


class DiagnoseTests(Case):
    def test_direct_server_fails(self):
        self.assertIn("starts the Junos server directly", self.run_script("diagnose", code=1))
        out = self.run_script("diagnose", "--live", code=1)
        self.assertIn("4 tools and none is Holddown's", out)
        self.run_script("status")

    def test_live(self):
        self.run_script("enable")
        out = self.run_script("diagnose", "--live")
        self.assertIn("6 tools, its own: holddown_wait_for_approval, holddown_change_set", out)
        self.assertIn("no tool can approve", out)
        self.assertIn("go round Holddown", out)

    def test_live_fails_on_a_tool_that_could_approve(self):
        self.run_script("enable")
        for name in ("holddown_approve", "approve_change", "holddown_allow_signer"):
            out = self.run_script("diagnose", "--live", code=1, FAKE_TOOLS=json.dumps(HOLDDOWN_TOOLS + [name]))
            self.assertIn(f"may approve a change: {name}", out)

    def test_live_when_nothing_answers(self):
        self.run_script("enable")
        self.holddown.write_text("#!/bin/sh\nexit 1\n")
        self.assertIn("[FAIL] live check", self.run_script("diagnose", "--live", code=1))
        self.holddown.write_text("#!/bin/sh\nexec sleep 30\n")
        self.assertIn("no answer within 1 s", self.run_script("diagnose", "--live", "--timeout", "1", code=1))

    def test_other_ways_to_a_router_are_named(self):
        data = self.read()
        data["mcp"]["servers"].update({"pyats-mcp": {"command": "x"},
                                       "gnmi-mcp": {"command": "x", "enabled": False}})
        self.write(data)
        self.run_script("enable")
        self.assertIn("also registered: pyats-mcp. ", self.run_script("diagnose"))

    def test_policy_gone(self):
        self.run_script("enable")
        self.policy.unlink()
        self.assertIn("[FAIL] no Holddown policy", self.run_script("diagnose", code=1))


if __name__ == "__main__":
    unittest.main()

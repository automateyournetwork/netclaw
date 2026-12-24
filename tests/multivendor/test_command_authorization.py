"""Spec 292. Synthetic inventory only. No device sessions or live provider calls."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-servers/multivendor-cli-mcp"))

from inventory.sources import Device, Resolution, Source
from policy.filter import DenyRule, Mode, evaluate
from tools import change, fleet, raw


class CommandAuthorization(unittest.TestCase):
    def test_supported_reads(self):
        for platform, command in (
            ("arista_eos", "show running-config | include bgp"),
            ("nokia_srl", "show interface brief"),
            ("juniper_junos", "show interfaces | match ge-0/0/0"),
            ("cisco_ios", "SHOW  VERSION | INCLUDE uptime"),
            ("frr", 'vtysh -c "show ip route"'),
            ("linux", "vtysh   -c   'show running-config'"),
            ("cumulus_linux", "cli -c 'show interface eth0'"),
            ("linux", "birdc show protocols"),
            ("edgecore_sonic", "show version"),
            ("vyos", "show ipv6 route"),
        ):
            with self.subTest(platform=platform, command=command):
                self.assertTrue(evaluate(command, platform).allowed)

    def test_single_native_display_stage_only(self):
        for command in ("show version |", "show version | unknown", "show version | save output",
                        "show version | include value | count", "show version | include",
                        "show version | no-more extra", "show version | include value\t"):
            with self.subTest(command=command):
                self.assertEqual(evaluate(command, "arista_eos").rule, DenyRule.CHAINING)
        for platform in (None, "new-vendor", "linux", "vyos", "edgecore_sonic"):
            self.assertFalse(evaluate("show version | include value", platform).allowed)
        self.assertFalse(evaluate("show version | include value", "arista_eos", Mode.WRITE_ENABLED).allowed)

    def test_reject_control_characters_and_unrecognised_modes(self):
        for control in ("\x00", "\x08", "\x1b", "\x7f", "\u2028", "\u202e"):
            for mode in Mode:
                verdict = evaluate("show " + control + "version", "arista_eos", mode)
                self.assertEqual(verdict.rule, DenyRule.CHAINING)
        self.assertFalse(evaluate("configure terminal", "arista_eos", "write_enabled").allowed)

    def test_shell_queries_are_literal(self):
        for platform in ("linux", "frr", "cumulus_linux", "edgecore_sonic"):
            for command in ("cat example", "who extra", "vtysh -c show version",
                            'vtysh -c "show version" -c "show ip route"',
                            'vtysh -c "show version" extra', "birdc show $VARIABLE",
                            "vtysh -c 'show version", 'cli -c "show version | count"',
                            "vtysh -c 'show version' | include text", "show *",
                            'vtysh -c "show  "', "birdc show --other"):
                with self.subTest(platform=platform, command=command):
                    self.assertFalse(evaluate(command, platform).allowed)
        self.assertFalse(evaluate("vtysh -c 'show version'", "arista_eos").allowed)

    def test_every_mapped_driver_has_an_authorized_readiness_probe(self):
        for platform in raw.NETMIKO_DRIVER:
            inventory = Resolution([Device("device", "fixture.invalid", platform)], Source.OPERATOR)
            with self.subTest(platform=platform), patch.object(raw.inv, "resolve", return_value=inventory), \
                 patch.object(raw, "run_command", return_value={"status": "ok"}) as run:
                result = raw.check_reachability("device")
                run.assert_called_once_with("device", result["probe"])
                self.assertTrue(evaluate(result["probe"], platform, Mode.READ_ONLY).allowed)
                if platform == "cumulus_linux":
                    self.assertEqual(result["probe"], "uptime")

    def test_denied_probe_does_not_claim_tcp_reachability(self):
        inventory = Resolution([Device("device", "fixture.invalid", "cumulus_linux")], Source.OPERATOR)
        with patch.object(raw.inv, "resolve", return_value=inventory), \
             patch.object(raw, "run_command", return_value={"status": "denied"}):
            result = raw.check_reachability("device")
            self.assertFalse(result["tcp"])
            self.assertFalse(result["auth"])

    def test_denied_fleet_does_not_resolve_credentials_or_connect(self):
        inventory = Resolution([Device("a", "a.invalid", "frr"),
                                Device("b", "b.invalid", "arista_eos")], Source.OPERATOR)
        with patch.dict(os.environ, {"MULTIVENDOR_WRITE_ENABLED": "true"}), \
             patch.object(raw.inv, "resolve", return_value=inventory), \
             patch.object(raw, "resolve_credential") as credentials, \
             patch("netmiko.ConnectHandler") as connect:
            result = fleet.run_fleet("all", command="show version | unknown")
            self.assertEqual(result["summary"], {"denied": 2})
            credentials.assert_not_called()
            connect.assert_not_called()

    def test_preview_matches_raw_even_when_change_tool_is_enabled(self):
        from server import check_command_policy
        with patch.dict(os.environ, {"MULTIVENDOR_WRITE_ENABLED": "true"}):
            verdict = check_command_policy("hostname fixture", "arista_eos")
            self.assertEqual(verdict["mode"], "read_only")
            self.assertFalse(verdict["allowed"])

    def test_shell_configuration_and_rollback_blocked_before_credentials(self):
        device = Device("fixture", "fixture.invalid", "frr")
        inventory = Resolution([device], Source.OPERATOR)
        with patch.dict(os.environ, {"MULTIVENDOR_WRITE_ENABLED": "true"}), \
             patch.object(change.inv, "resolve", return_value=inventory), \
             patch.object(change, "_audit"), patch.object(change, "check_change_request") as cr, \
             patch.object(change, "resolve_credential") as credentials, \
             patch("netmiko.ConnectHandler") as connect:
            result = change.apply_config("fixture", "hostname private-marker", approved_by="fixture")
            self.assertEqual(result["status"], "denied")
            self.assertNotIn("private-marker", str(result))
            self.assertFalse(change._send_config(device, "hostname fixture", 2)["ok"])
            cr.assert_not_called()
            credentials.assert_not_called()
            connect.assert_not_called()

    def test_empty_configuration_or_blank_approval_stops_before_baseline(self):
        inventory = Resolution([Device("lab", "lab.invalid", "nokia_srl")], Source.OPERATOR)
        with patch.dict(os.environ, {"MULTIVENDOR_WRITE_ENABLED": "true"}), \
             patch.object(change.inv, "resolve", return_value=inventory), \
             patch.object(change, "is_lab", return_value=True), patch.object(change, "_audit"), \
             patch.object(raw, "run_command") as baseline:
            self.assertEqual(change.apply_config("lab", " \n")["status"], "denied")
            result = change.apply_config("lab", "set / system information location lab", approved_by=" ")
            self.assertEqual(result["status"], change.Stage.AWAITING_APPROVAL.value)
            baseline.assert_not_called()


if __name__ == "__main__":
    unittest.main()

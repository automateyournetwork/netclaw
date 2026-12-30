"""Read-only mode of scripts/integrations/unifi-enable.sh (spec 305, T007, contracts/registration.md and data-model.md).

Fails until the script exists (commit 5). `RUNTIME_HOME` locates `.env` and the `unifi/` tree; the server binary and
`systemctl` are fakes that log their argv; the fake binary prints a bare token line for `token` subcommands
(the real one prints exactly one line, the secret).
"""
import json
import re
import shutil
import unittest

import common
from common import AGENT_TOKEN, CHANGE_SET_TOOLS, OPS_TOOLS, READ_TOOLS, UNIT_V091, ScriptCase

# Directives the user form takes verbatim from the tarball's hardening block; everything else in the unit is NetClaw's.
NETCLAW_LINES = ("Description=", "After=", "ExecStart=", "WantedBy=", "Restart=", "[", "    --")


def service_lines(text):
    """Non-empty lines of a unit's [Service] section after the ExecStart continuation, minus NetClaw's own."""
    return [line for line in text.splitlines() if line and not line.startswith(NETCLAW_LINES) and not line.startswith("#")]


class ReadOnlyModeTest(ScriptCase):
    def unit_text(self):
        (unit,) = self.units()
        return unit.read_text()

    def controllers(self):
        return json.loads((self.unifi_root() / "controllers.json").read_text())

    def test_configure_renders_private_files_without_the_key_in_controllers_json(self):
        self.write_env()
        self.run_script("configure")
        root = self.unifi_root()
        inventory = self.controllers()
        entry = inventory["devices"]["unifi"]
        self.assertEqual(inventory["version"], 1)
        self.assertEqual((entry["endpoint"], entry["site"]), ("https://unifi.example.org", "default"))
        self.assertEqual(entry["api_key_file"], str(root / "secrets" / "unifi.key"))
        self.assertNotIn("k3y-value-for-tests", (root / "controllers.json").read_text())
        self.assertNotIn("allow_cloud", entry)
        key = root / "secrets" / "unifi.key"
        self.assertEqual(key.read_text().strip(), "k3y-value-for-tests")
        self.assertEqual((self.mode(root), self.mode(key.parent), self.mode(key), self.mode(root / "controllers.json")),
                         (0o700, 0o700, 0o600, 0o600))
        self.assertRegex((self.runtime / ".env").read_text(), r"(?m)^UNIFI_MCP_TOKEN=\S+")

    def test_the_key_and_the_token_never_reach_output_the_unit_or_the_server_argv(self):
        self.write_env()
        out = self.run_script("configure") + self.run_script("status") + self.run_script("diagnose", code=5)
        for secret in ("k3y-value-for-tests", AGENT_TOKEN):
            self.assertNotIn(secret, out)
            self.assertNotIn(secret, self.unit_text())
            self.assertNotIn(secret, self.server_log())
            self.assertNotIn(secret, (self.unifi_root() / "controllers.json").read_text())

    def test_custom_controller_name_site_and_private_ca(self):
        ca = self.tmp / "ca.pem"
        ca.write_text("-----BEGIN CERTIFICATE-----\nZmFrZQ==\n-----END CERTIFICATE-----\n")
        self.write_env(UNIFI_CONTROLLER_NAME="lab-1", UNIFI_SITE="branch", UNIFI_CA_PATH=str(ca))
        self.run_script("configure")
        entry = self.controllers()["devices"]["lab-1"]
        self.assertEqual(entry["site"], "branch")
        self.assertEqual(entry["api_key_file"], str(self.unifi_root() / "secrets" / "lab-1.key"))
        self.assertEqual(self.mode(entry["ca_pem_path"]), 0o600)
        self.assertEqual(self.token_calls("add")[0]["--devices"], "lab-1")

    def test_missing_ca_file_and_bad_names_are_refused(self):
        for values, text in (({"UNIFI_CA_PATH": "/nonexistent/ca.pem"}, "UNIFI_CA_PATH"),
                             ({"UNIFI_CONTROLLER_NAME": "bad name"}, "UNIFI_CONTROLLER_NAME"),
                             ({"UNIFI_SITE": "a b"}, "UNIFI_SITE"), ({"UNIFI_API_KEY": None}, "UNIFI_API_KEY"),
                             ({"UNIFI_MCP_PORT": "80"}, "UNIFI_MCP_PORT")):
            self.write_env(**values)
            self.assertIn(text, self.run_script("configure", code=2), values)
            self.assertFalse((self.unifi_root() / "controllers.json").exists())
            self.assertEqual(self.units(), [])

    def test_non_https_endpoint_refused_before_anything_is_written(self):
        for endpoint in ("http://unifi.example.org", "unifi.example.org", "https://user:pw@unifi.example.org", "https://"):
            self.write_env(UNIFI_ENDPOINT=endpoint)
            self.assertIn("UNIFI_ENDPOINT", self.run_script("configure", code=2), endpoint)
            self.assertFalse((self.unifi_root() / "controllers.json").exists())
            self.assertFalse((self.unifi_root() / "secrets").exists())
            self.assertEqual(self.units(), [])

    def test_approver_variables_refused(self):
        self.write_env(UNIFI_APPROVER_TOKEN="x")
        self.assertIn("UNIFI_APPROVER", self.run_script("configure", code=2))
        self.assertFalse((self.unifi_root() / "controllers.json").exists())

    def test_controllers_file_overrides_single_controller_variables(self):
        other = self.tmp / "controllers.json"
        other.write_text(json.dumps({"version": 1, "devices": {"far": {"endpoint": "https://far.example.org", "site": "default",
                         "api_key_file": str(self.tmp / "far.key"), "allow_private_api": False}}}))
        self.write_env(UNIFI_CONTROLLERS_FILE=str(other), UNIFI_ENDPOINT=None, UNIFI_API_KEY=None)
        self.run_script("configure")
        self.assertIn(f"--controllers-file {other}", self.unit_text())
        self.assertFalse((self.unifi_root() / "controllers.json").exists())
        self.assertEqual(self.token_calls("add")[0]["--devices"], "far")

    def test_controllers_file_entries_get_the_single_controller_checks(self):
        base = {"endpoint": "https://far.example.org", "site": "default", "api_key_file": str(self.tmp / "far.key")}
        for entry, text in (({"endpoint": "http://far.example.org"}, "https://"), ({"api_key": "inline"}, "inline"),
                            ({"api_key_file": ""}, "api_key_file"), ({"api_key_env": "FAR_KEY"}, "api_key_env"),
                            ({"api_key_file": "far.key"}, "absolute")):
            bad = self.tmp / "multi.json"
            bad.write_text(json.dumps({"version": 1, "devices": {"good": base, "bad": {**base, **entry}}}))
            self.write_env(UNIFI_CONTROLLERS_FILE=str(bad))
            out = self.run_script("configure", code=2)
            self.assertIn("controller bad", out)
            self.assertIn(text, out)
            self.assertEqual(self.units(), [])

    def test_agent_token_is_the_eleven_read_tools_plus_the_two_ops_tools(self):
        self.write_env()
        self.run_script("configure")
        (added,) = self.token_calls("add")
        self.assertEqual((added["--name"], added["--actor-type"], added["--devices"], added["--tools"]),
                         ("netclaw-agent", "agent", "unifi", "*"))
        self.assertNotIn("--allow-self-approval", self.server_log())
        scope = self.token_calls("set-scope")[-1]
        tools = scope["--tools"].split(",")
        self.assertEqual(scope["--devices"], "unifi")
        self.assertIn("--yes", self.server_log())
        self.assertEqual(sorted(tools), sorted(READ_TOOLS + OPS_TOOLS))  # 13: `*` cannot be mixed with names
        self.assertEqual(len(tools), 13)
        self.assertNotIn("unifi_client_action", tools)
        self.assertEqual([t for t in tools if t in CHANGE_SET_TOOLS or t in ("unifi_approve_change_set", "unifi_add_controller")], [])

    def test_a_second_configure_keeps_the_token_and_rotates_only_when_the_env_lost_it(self):
        self.write_env()
        self.run_script("configure")
        (self.unifi_root() / "tokens.json").write_text('{"version":1,"tokens":[{"name":"netclaw-agent"}]}')
        self.run_script("configure")
        self.assertEqual((len(self.token_calls("add")), len(self.token_calls("rotate"))), (1, 0))
        (self.runtime / ".env").write_text("".join(l + "\n" for l in (self.runtime / ".env").read_text().splitlines()
                                                  if not l.startswith("UNIFI_MCP_TOKEN")))
        self.run_script("configure")
        self.assertEqual(len(self.token_calls("rotate")), 1)
        self.assertRegex((self.runtime / ".env").read_text(), r"(?m)^UNIFI_MCP_TOKEN=\S+")

    def test_unit_is_loopback_plain_http_with_no_lab_tls_or_insecure_flags(self):
        self.write_env()
        self.run_script("configure")
        text = self.unit_text()
        for wanted in ("--host 127.0.0.1", "--port 30033", "--transport streamable-http", "--audit-format json",
                       f"--controllers-file {self.unifi_root()}/controllers.json", f"--tokens-file {self.unifi_root()}/tokens.json",
                       f"--state-file {self.unifi_root()}/changesets.json", f"--audit-hmac-key-file {self.unifi_root()}/audit-hmac.key",
                       f"--audit-log-file {self.unifi_root()}/audit.jsonl"):
            self.assertIn(wanted, text)
        for forbidden in ("--lab-mode", "--allow-direct-commit", "--allow-self-approval", "--allowed-host", "--allowed-origin",
                          "--allow-insecure-bind", "--allow-no-auth", "--tls-cert", "--tls-key"):
            self.assertNotIn(forbidden, text)

    def test_approval_timeout_is_always_passed_and_overridable(self):
        self.write_env()
        self.run_script("configure")
        self.assertIn("--approval-timeout-secs 900", self.unit_text())
        self.write_env(UNIFI_APPROVAL_TIMEOUT_SECS="600")
        self.run_script("configure")
        self.assertIn("--approval-timeout-secs 600", self.unit_text())
        for bad in ("0", "abc", "-5"):
            self.write_env(UNIFI_APPROVAL_TIMEOUT_SECS=bad)
            self.assertIn("UNIFI_APPROVAL_TIMEOUT_SECS", self.run_script("configure", code=2), bad)

    def test_private_api_is_off_unless_explicitly_set(self):
        for value, wanted in ((None, False), ("", False), ("true", True), ("false", False)):
            self.write_env(UNIFI_ALLOW_PRIVATE_API=value)
            self.run_script("configure")
            self.assertIs(self.controllers()["devices"]["unifi"]["allow_private_api"], wanted, value)
        self.write_env(UNIFI_ALLOW_PRIVATE_API="yes")
        self.assertIn("UNIFI_ALLOW_PRIVATE_API", self.run_script("configure", code=2))
        self.write_env(UNIFI_ALLOW_PRIVATE_API="true")
        self.assertIn("private API: on", self.run_script("status"))

    def test_rendered_unit_has_no_placeholder_and_only_tarball_hardening_lines(self):
        self.write_env()
        self.run_script("configure")
        text = self.unit_text()
        self.assertIsNone(re.search(r"@[A-Z_]+@", text))
        shipped = set(UNIT_V091.splitlines())
        extra = [line for line in service_lines(text) if line not in shipped]
        self.assertEqual(extra, [], "a directive the tarball's unit does not carry")
        for directive in ("UMask=0077", "NoNewPrivileges=yes", "SystemCallErrorNumber=EPERM", "SystemCallArchitectures=native",
                          "SystemCallFilter=~@privileged @obsolete @mount @swap @reboot @module"):  # enforced under a user manager (T042)
            self.assertIn(directive, text.splitlines())
        for system_only in ("User=unifimcp", "ProtectHome=yes", "ProtectSystem=strict", "ReadWritePaths=", "IPAddressAllow", "EnvironmentFile"):
            self.assertNotIn(system_only, text)

    def test_the_user_unit_is_named_for_netclaw(self):
        self.write_env()
        self.run_script("configure")
        (unit,) = self.units()
        self.assertEqual(unit.name, "netclaw-unifi-mcp.service")

    def test_without_a_service_manager_exit_4_with_the_fix(self):
        self.write_env()
        # PATH holds only what the script needs, so the host's /usr/bin/systemctl cannot be found.
        minimal = self.tmp / "minbin"
        minimal.mkdir()
        for tool in ("python3", "dirname"):
            (minimal / tool).symlink_to(shutil.which(tool))
        out = self.run_script("start", code=4, PATH=str(minimal))
        self.assertIn("systemd", out)
        self.assertIn("enable-linger", out)

    def test_two_person_needs_the_system_form_and_unknown_modes_are_refused(self):
        self.write_env(UNIFI_WRITE_MODE="two-person")
        self.run_script("configure", code=6)
        self.write_env(UNIFI_WRITE_MODE="bogus")
        self.assertIn("UNIFI_WRITE_MODE", self.run_script("configure", code=2))
        self.assertFalse((self.unifi_root() / "controllers.json").exists())

    def test_configure_writes_the_port_next_to_the_token_and_enable_starts_the_unit(self):
        self.write_env()
        self.run_script("configure")
        self.assertRegex((self.runtime / ".env").read_text(), r"(?m)^UNIFI_MCP_PORT=30033$")
        self.run_script("enable")
        self.assertIn("start netclaw-unifi-mcp.service", self.systemctl_log())
        self.run_script("disable")
        self.assertIn("disable netclaw-unifi-mcp.service", self.systemctl_log())
        self.assertTrue((self.unifi_root() / "controllers.json").exists())

    def test_configure_signals_a_running_server_and_restarts_it_only_when_the_unit_or_inventory_changed(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("configure")
        self.assertIn("kill -s HUP netclaw-unifi-mcp.service", self.systemctl_log())
        (self.logs / "systemctl.log").write_text("")
        self.run_script("configure")
        self.assertNotIn("try-restart", self.systemctl_log())
        self.write_env(UNIFI_SITE="other")
        self.run_script("configure")
        self.assertIn("try-restart netclaw-unifi-mcp.service", self.systemctl_log())

    def test_enable_restarts_an_already_active_service(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("enable")
        log = self.systemctl_log()
        self.assertIn("restart netclaw-unifi-mcp.service", log)
        self.assertNotIn(" start netclaw", log)

    def test_status_reports_the_effective_settings_without_secrets(self):
        self.write_env()
        out = self.run_script("status")
        for wanted in ("mode: read-only", "listen: 127.0.0.1:30033", "approval window: 900", "private API: off", "version: rustunifimcp 0.10.1"):
            self.assertIn(wanted, out)

    def test_relative_controllers_file_or_binary_refused(self):
        for key in ("UNIFI_CONTROLLERS_FILE", "UNIFI_MCP_BIN"):
            self.write_env(**{key: "relative/path"})
            self.assertIn("absolute", self.run_script("configure", code=2))
            self.assertEqual(self.units(), [])

    def test_remove_refuses_when_the_service_will_not_stop(self):
        self.write_env()
        self.run_script("configure")
        common.px.executable(self.bin / "systemctl", '#!/bin/sh\ncase "$*" in *stop*) exit 1;; *is-active*) echo active;; esac\n')
        self.assertIn("nothing was removed", self.run_script("remove", "--purge", code=5))
        self.assertNotEqual(self.units(), [])
        self.assertTrue((self.unifi_root() / "secrets" / "unifi.key").exists())

    def test_remove_keeps_credentials_unless_purged(self):
        self.write_env()
        self.run_script("configure")
        self.run_script("remove")
        self.assertEqual(self.units(), [])
        self.assertFalse((self.unifi_root() / "bin").exists())
        self.assertTrue((self.unifi_root() / "controllers.json").exists())
        self.assertTrue((self.unifi_root() / "secrets" / "unifi.key").exists())
        self.run_script("remove", "--purge")
        self.assertFalse(self.unifi_root().exists())

    def test_diagnose_offline_passes_after_configure_and_flags_loose_modes_and_self_approval(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        (self.unifi_root() / "secrets" / "unifi.key").chmod(0o644)
        self.assertIn("not private", self.run_script("diagnose", code=5))
        (self.unifi_root() / "secrets" / "unifi.key").chmod(0o600)
        (self.unifi_root() / "tokens.json").write_text(json.dumps(
            {"version": 1, "tokens": [{"name": "netclaw-agent", "grant": {"self_approval": True}}]}))
        self.assertIn("self-approval", self.run_script("diagnose", code=5))
        self.fake_tokens_file()
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace("--host 127.0.0.1", "--host 0.0.0.0 --allow-insecure-bind"))
        self.assertIn("127.0.0.1", self.run_script("diagnose", code=5))

    def test_diagnose_offline_flags_a_placeholder_and_a_missing_agent_token(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        unit = self.units()[0]
        unit.write_text(unit.read_text() + "# @UNIFIMCP_BIND_HOST@\n")
        self.assertIn("placeholder", self.run_script("diagnose", code=5))
        unit.write_text(unit.read_text().replace("# @UNIFIMCP_BIND_HOST@\n", ""))
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text().replace("UNIFI_MCP_TOKEN=", "#UNIFI_MCP_TOKEN="))
        self.assertIn("UNIFI_MCP_TOKEN", self.run_script("diagnose", code=5))


class LabModeTest(ScriptCase):
    """T021: UNIFI_WRITE_MODE=lab waives the second approver only; the token, unit and inventory follow."""

    def configure_lab(self, **values):
        self.write_env(UNIFI_WRITE_MODE="lab", **values)
        return self.run_script("configure")

    def unit_text(self):
        (unit,) = self.units()
        return unit.read_text()

    def test_lab_renders_lab_mode_and_never_self_approval_or_direct_commit(self):
        self.configure_lab()
        text = self.unit_text()
        self.assertIn("--lab-mode", text)
        self.assertIn("--approval-timeout-secs 900", text)
        for forbidden in ("--allow-self-approval", "--allow-direct-commit"):
            self.assertNotIn(forbidden, text)
            self.assertNotIn(forbidden, self.server_log())
        self.assertIn("mode: lab", self.run_script("status"))
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_read_only_never_renders_lab_mode_and_diagnose_flags_a_stray_one(self):
        self.write_env()
        self.run_script("configure")
        self.assertNotIn("--lab-mode", self.unit_text())
        self.fake_tokens_file()
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace("--host 127.0.0.1", "--host 127.0.0.1 --lab-mode"))
        self.assertIn("unit contains --lab-mode", self.run_script("diagnose", code=5))

    def test_diagnose_flags_a_lab_unit_that_lost_its_flag(self):
        self.configure_lab()
        self.fake_tokens_file()
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace(" --lab-mode", ""))
        self.assertIn("no --lab-mode", self.run_script("diagnose", code=5))

    def test_lab_agent_token_adds_the_seven_change_set_tools_and_never_approve_or_add_controller(self):
        self.configure_lab()
        tools = self.token_calls("set-scope")[-1]["--tools"].split(",")
        self.assertEqual(sorted(tools), sorted(READ_TOOLS + OPS_TOOLS + CHANGE_SET_TOOLS))
        self.assertEqual(len(tools), 20)
        for withheld in ("unifi_approve_change_set", "unifi_add_controller", "unifi_client_action"):
            self.assertNotIn(withheld, tools)
        self.assertEqual(self.token_calls("add")[0]["--tools"], "*")  # minted read-only, widened by set-scope

    def test_private_api_is_derived_on_in_lab_and_an_explicit_false_wins_with_a_warning(self):
        for value, wanted in ((None, True), ("", True), ("true", True)):
            out = self.configure_lab(UNIFI_ALLOW_PRIVATE_API=value)
            self.assertIs(json.loads((self.unifi_root() / "controllers.json").read_text())["devices"]["unifi"]["allow_private_api"], wanted, value)
            self.assertNotIn("warning", out.lower(), value)
        self.assertIn("private API: on", self.run_script("status"))
        out = self.configure_lab(UNIFI_ALLOW_PRIVATE_API="false")
        self.assertIs(json.loads((self.unifi_root() / "controllers.json").read_text())["devices"]["unifi"]["allow_private_api"], False)
        self.assertIn("warning", out.lower())
        self.assertIn("private", out)

    def test_a_controllers_file_is_used_as_is_in_lab(self):
        other = self.tmp / "controllers.json"
        other.write_text(json.dumps({"version": 1, "devices": {"far": {"endpoint": "https://far.example.org", "site": "default",
                         "api_key_file": str(self.tmp / "far.key"), "allow_private_api": False}}}))
        self.configure_lab(UNIFI_CONTROLLERS_FILE=str(other), UNIFI_ENDPOINT=None, UNIFI_API_KEY=None)
        self.assertIn(f"--controllers-file {other}", self.unit_text())
        self.assertFalse((self.unifi_root() / "controllers.json").exists())
        self.assertEqual(self.token_calls("set-scope")[-1]["--devices"], "far")

    def test_agent_sites_become_the_token_sites_and_empty_leaves_it_unrestricted(self):
        self.configure_lab()
        self.assertNotIn("--sites", self.token_calls("set-scope")[-1])
        self.configure_lab(UNIFI_AGENT_SITES="default, branch")
        self.assertEqual(self.token_calls("set-scope")[-1]["--sites"], "default,branch")
        self.configure_lab(UNIFI_AGENT_SITES="*")
        self.assertEqual(self.token_calls("set-scope")[-1]["--sites"], "*")
        self.write_env(UNIFI_WRITE_MODE="lab", UNIFI_AGENT_SITES="bad site")
        self.assertIn("UNIFI_AGENT_SITES", self.run_script("configure", code=2))

    def test_a_mode_switch_is_applied_by_set_scope_yes_and_sighup_and_read_only_narrows_the_token(self):
        common.px.executable(self.bin / "systemctl", '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\n'
                             '[ "$2" = is-active ] && echo active\n[ "$2" = show ] && echo MainPID=4242\nexit 0\n')
        self.configure_lab()
        lab_scope = self.token_calls("set-scope")[-1]
        self.assertEqual(len(lab_scope["--tools"].split(",")), 20)
        self.write_env()
        self.run_script("configure")
        back = self.token_calls("set-scope")[-1]
        self.assertEqual(sorted(back["--tools"].split(",")), sorted(READ_TOOLS + OPS_TOOLS))
        self.assertIn("--yes", self.server_log())
        self.assertIn("kill -s HUP", (self.logs / "systemctl.log").read_text())
        self.assertNotIn("--lab-mode", self.unit_text())


class LiveDiagnoseTest(ScriptCase):
    """T014: `diagnose --live` against the stand-in server."""

    def configured(self, **status):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        server = common.start_unifi_server(token=AGENT_TOKEN)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        if status:
            server.change_sets[None]["controllers"][0].update(status)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"UNIFI_MCP_PORT={server.server_address[1]}\n")
        return server

    def test_live_passes_with_a_reachable_current_controller(self):
        server = self.configured()
        out = self.run_script("diagnose", "--live")
        self.assertIn("13 tools", out)
        self.assertIn("controller unifi 10.5.67", out)
        self.assertIn("diagnose ok", out)
        calls = [(r["method"], (r["params"] or {}).get("name")) for r in server.requests if r["method"] != "notifications/initialized"]
        self.assertEqual(calls, [("initialize", None), ("tools/list", None), ("tools/call", "unifimcp_status")])
        self.assertEqual({r["auth"] for r in server.requests}, {f"Bearer {AGENT_TOKEN}"})

    def test_live_halts_on_a_rejected_token(self):
        server = self.configured()
        server.token = "other"
        self.assertIn("HALT: the server rejected the agent token (401)", self.run_script("diagnose", "--live", code=5))

    def test_live_halts_when_the_server_is_unreachable(self):
        server = self.configured()
        server.shutdown()
        server.server_close()
        self.assertIn("HALT: cannot reach", self.run_script("diagnose", "--live", code=5))

    def test_live_halts_when_a_controller_is_unreachable_or_old(self):
        self.configured(reachable=False)
        self.assertRegex(self.run_script("diagnose", "--live", code=5), r"HALT: controller unifi is not reachable")
        self.configured(reachable=True, controller_version="10.5.66")
        self.assertRegex(self.run_script("diagnose", "--live", code=5), r"HALT: controller unifi reports 10\.5\.66.*10\.5\.67")

    def test_live_flags_a_tool_list_that_is_not_the_read_only_thirteen(self):
        server = self.configured()
        server.tools = READ_TOOLS + OPS_TOOLS + ["unifi_approve_change_set", "unifi_add_controller"]
        out = self.run_script("diagnose", "--live", code=5)
        self.assertIn("unifi_approve_change_set", out)
        self.assertIn("unifi_add_controller", out)
        server.tools = READ_TOOLS
        self.assertIn("unifi_device_action", self.run_script("diagnose", "--live", code=5))

    def test_live_flags_lab_mode_disagreeing_with_the_configured_mode_both_ways(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.run_script("configure")
        self.fake_tokens_file()
        server = common.start_unifi_server(token=AGENT_TOKEN, mode="lab")
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"UNIFI_MCP_PORT={server.server_address[1]}\n")
        out = self.run_script("diagnose", "--live")
        self.assertIn("20 tools", out)
        self.assertIn("diagnose ok", out)
        server.change_sets[None]["lab_mode"] = False
        self.assertIn("lab_mode=false", self.run_script("diagnose", "--live", code=5))

    def test_live_flags_lab_mode_reported_by_the_server_in_read_only(self):
        server = self.configured()
        server.change_sets[None]["lab_mode"] = True
        self.assertIn("lab_mode", self.run_script("diagnose", "--live", code=5))


class DirectCommitTest(ScriptCase):
    """T037: UNIFI_ALLOW_DIRECT_COMMIT adds --allow-direct-commit and exactly unifi_client_action; never locate or backups."""

    def scoped_tools(self):
        return self.token_calls("set-scope")[-1]["--tools"].split(",")

    def unit_text(self):
        (unit,) = self.units()
        return unit.read_text()

    def test_off_keeps_the_flag_and_client_action_out_and_device_and_backup_in(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.run_script("configure")
        self.assertNotIn("--allow-direct-commit", self.unit_text())
        tools = self.scoped_tools()
        self.assertNotIn("unifi_client_action", tools)
        self.assertTrue({"unifi_device_action", "unifi_backup_action"} <= set(tools))
        self.assertIn("direct-commit: off", self.run_script("status"))

    def test_on_adds_the_flag_and_exactly_client_action(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.run_script("configure")
        before = self.scoped_tools()
        self.write_env(UNIFI_WRITE_MODE="lab", UNIFI_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.assertIn("--lab-mode --allow-direct-commit", self.unit_text())
        self.assertEqual(sorted(set(self.scoped_tools()) - set(before)), ["unifi_client_action"])
        self.assertEqual(set(before) - set(self.scoped_tools()), set())  # locate and backups never depend on the flag
        self.assertEqual(len(self.scoped_tools()), 21)
        self.assertIn("direct-commit: on", self.run_script("status"))
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_ignored_in_read_only(self):
        self.write_env(UNIFI_ALLOW_DIRECT_COMMIT="true")
        self.assertIn("ignored in read-only", self.run_script("configure"))
        self.assertNotIn("--allow-direct-commit", self.unit_text())
        self.assertNotIn("unifi_client_action", self.scoped_tools())
        self.assertIn("direct-commit: off", self.run_script("status"))

    def test_refuses_a_value_that_is_not_true_or_false(self):
        self.write_env(UNIFI_WRITE_MODE="lab", UNIFI_ALLOW_DIRECT_COMMIT="yes")
        self.assertIn("UNIFI_ALLOW_DIRECT_COMMIT", self.run_script("configure", code=2))

    def test_diagnose_flags_the_unit_disagreeing_with_the_flag_both_ways(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.run_script("configure")
        self.fake_tokens_file()
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace(" --lab-mode", " --lab-mode --allow-direct-commit"))
        self.assertIn("unit contains --allow-direct-commit", self.run_script("diagnose", code=5))
        self.write_env(UNIFI_WRITE_MODE="lab", UNIFI_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.fake_tokens_file()
        unit.write_text(unit.read_text().replace(" --allow-direct-commit", ""))
        self.assertIn("no --allow-direct-commit", self.run_script("diagnose", code=5))

    def test_live_counts_21_tools_with_the_flag_and_flags_a_missing_client_action(self):
        self.write_env(UNIFI_WRITE_MODE="lab", UNIFI_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.fake_tokens_file()
        for mode, code, wanted in (("lab-direct", 0, "21 tools"), ("lab", 5, "cannot see: unifi_client_action")):
            server = common.start_unifi_server(token=AGENT_TOKEN, mode=mode)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            env = self.runtime / ".env"
            env.write_text("".join(line for line in env.read_text().splitlines(True) if not line.startswith("UNIFI_MCP_PORT="))
                           + f"UNIFI_MCP_PORT={server.server_address[1]}\n")
            self.assertIn(wanted, self.run_script("diagnose", "--live", code=code))


if __name__ == "__main__":
    unittest.main()

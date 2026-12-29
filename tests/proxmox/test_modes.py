"""Read-only mode of scripts/integrations/proxmox-enable.sh (spec 286, FR-001/FR-004/FR-012, contracts/registration.md).

Active once the script exists. Interface assumed from the contract: `RUNTIME_HOME` locates `.env` and the
`proxmox/` tree; the server binary and `systemctl` are fakes that log their argv. The fake binary prints a bare
token line for `token` subcommands; adjust `FAKE_SERVER` if the real output format differs.
"""
import json
import shutil
import subprocess
import sys
import unittest

from common import SCRIPT, ScriptCase, executable, start_mcp_server


LIFECYCLE = ["plan_proxmox_destroy", "get_proxmox_change_set", "apply_proxmox_change_set", "plan_restore_new_vmid",
             "apply_restore_new_vmid", "plan_firewall_change", "get_firewall_change_set", "apply_firewall_change",
             "plan_ha_rule_change", "get_ha_rule_change_set", "apply_ha_rule_change"]
DIRECT = ["stop_vm", "shutdown_vm", "reset_vm", "stop_container", "restart_container", "stop_task", "clone_vm", "create_vm",
          "create_container", "resize_disk", "create_backup", "start_vm", "start_container", "create_snapshot", "download_iso",
          "update_container_resources"]


@unittest.skipUnless(SCRIPT.exists(), "until commit 5 (scripts/integrations/proxmox-enable.sh)")
class ReadOnlyModeTest(ScriptCase):
    def test_configure_renders_private_files_without_a_secret_in_clusters_json(self):
        self.write_env()
        self.run_script("configure")
        root = self.proxmox_root()
        clusters = json.loads((root / "clusters.json").read_text())
        entry = clusters["devices"]["lab"]
        self.assertEqual((clusters["version"], entry["endpoint"], entry["token_id"]),
                         (1, "https://pve.example.org:8006", "netclaw@pve!agent"))
        self.assertIn("protected", entry["protected_tags"])
        self.assertNotIn("s3cr3t-value", (root / "clusters.json").read_text())
        secret = root / "secrets" / "lab.token"
        self.assertEqual(secret.read_text().strip(), "s3cr3t-value")
        self.assertEqual(self.mode(root / "clusters.json"), 0o600)
        self.assertEqual(self.mode(secret), 0o600)
        self.assertEqual(self.mode(secret.parent), 0o700)
        self.assertRegex((self.runtime / ".env").read_text(), r"(?m)^PROXMOX_MCP_TOKEN=\S+")

    def test_unit_is_loopback_read_only_and_never_protectedtag(self):
        self.write_env()
        self.run_script("configure")
        (unit,) = self.units()
        text = unit.read_text()
        self.assertIn("--host 127.0.0.1", text)
        self.assertIn("--port 30031", text)
        self.assertIn("--transport streamable-http", text)
        for forbidden in ("--lab-mode", "--allow-direct-commit", "--protectedtag", "--allowed-host", "--allowed-origin"):
            self.assertNotIn(forbidden, text)

    def test_agent_token_is_read_only_with_every_tool(self):
        self.write_env()
        self.run_script("configure")
        scopes = [line for line in self.server_log().splitlines() if "set-scopes" in line]
        self.assertTrue(scopes, self.server_log())
        self.assertIn("*", scopes[-1])
        self.assertRegex(scopes[-1], r"actions?[ =]read(\s|$)")
        self.assertNotIn("destructive", scopes[-1])

    def test_root_at_pam_refused_before_anything_is_written(self):
        self.write_env(PROXMOX_TOKEN_ID="root@pam!x")
        self.assertIn("root@pam", self.run_script("configure", code=2))
        self.assertFalse((self.proxmox_root() / "clusters.json").exists())
        self.assertEqual(self.units(), [])

    def test_approver_variables_refused(self):
        self.write_env(PROXMOX_APPROVER_TOKEN="x")
        self.assertIn("PROXMOX_APPROVER", self.run_script("configure", code=2))
        self.assertFalse((self.proxmox_root() / "clusters.json").exists())

    def test_clusters_file_overrides_single_cluster_variables(self):
        other = self.tmp / "clusters.json"
        other.write_text(json.dumps({"version": 1, "devices": {"far": {"endpoint": "https://far.example.org:8006",
                         "token_id": "u@pve!t", "token_secret_file": str(self.tmp / "far.token"), "protected_vmids": [],
                         "protected_tags": ["protected"]}}}))
        self.write_env(PROXMOX_CLUSTERS_FILE=str(other))
        self.run_script("configure")
        self.assertIn(f"--clusters-file {other}", self.units()[0].read_text())

    def test_without_a_service_manager_exit_4_with_the_fix(self):
        self.write_env()
        # PATH holds only what the script needs, so the host's /usr/bin/systemctl cannot be found.
        minimal = self.tmp / "minbin"
        minimal.mkdir()
        for tool in ("python3", "dirname"):
            (minimal / tool).symlink_to(shutil.which(tool))
        self.assertIn("systemd", self.run_script("start", code=4, PATH=str(minimal)))

    def test_two_person_is_refused_without_the_system_form(self):
        self.write_env(PROXMOX_WRITE_MODE="two-person")
        self.run_script("configure", code=6)
        self.assertFalse((self.proxmox_root() / "clusters.json").exists())

    def test_configure_writes_the_port_next_to_the_token_and_start_uses_the_unit(self):
        self.write_env()
        self.run_script("configure")
        self.assertRegex((self.runtime / ".env").read_text(), r"(?m)^PROXMOX_MCP_PORT=30031$")
        self.run_script("enable")
        self.assertIn("start netclaw-proxmox-mcp.service", (self.logs / "systemctl.log").read_text())

    def test_remove_keeps_credentials_unless_purged(self):
        self.write_env()
        self.run_script("configure")
        self.run_script("remove")
        self.assertEqual(self.units(), [])
        self.assertFalse((self.proxmox_root() / "bin").exists())
        self.assertTrue((self.proxmox_root() / "clusters.json").exists())
        self.run_script("remove", "--purge")
        self.assertFalse(self.proxmox_root().exists())

    def test_diagnose_offline_passes_after_configure_and_flags_a_loose_mode(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        (self.proxmox_root() / "clusters.json").chmod(0o644)
        self.assertIn("not private", self.run_script("diagnose", code=5))

    def test_diagnose_live_against_the_stand_in_server(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        server = start_mcp_server(token="pmcp_fake_agent_token_0123456789", tools=["get_vms"])
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={port}\n")
        self.assertIn("1 tools", self.run_script("diagnose", "--live"))
        server.token = "other"
        self.assertIn("HALT", self.run_script("diagnose", "--live", code=5))

    def test_diagnose_live_halts_when_a_cluster_does_not_answer(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        server = start_mcp_server(token="pmcp_fake_agent_token_0123456789", tools=["get_cluster_status"])
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={server.server_address[1]}\n")
        self.assertIn("cluster lab answered", self.run_script("diagnose", "--live"))
        self.assertEqual([r["params"]["arguments"] for r in server.requests if r["method"] == "tools/call"], [{"cluster": "lab"}])
        server.cluster_errors["lab"] = "http: failed to connect: Connection refused"
        out = self.run_script("diagnose", "--live", code=5)
        self.assertRegex(out, r"HALT: cluster lab did not answer.*Connection refused")

    def test_configure_signals_a_running_server_after_minting_the_token(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("configure")
        self.assertIn("kill -s HUP netclaw-proxmox-mcp.service", self.systemctl_log())

    def test_configure_restarts_a_running_server_when_the_protection_pins_change(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("configure")
        (self.logs / "systemctl.log").write_text("")
        self.run_script("configure")
        self.assertNotIn("try-restart", self.systemctl_log())  # unchanged clusters.json: the SIGHUP is enough
        self.write_env(PROXMOX_PROTECTED_VMIDS="604")
        self.run_script("configure")
        self.assertIn("try-restart netclaw-proxmox-mcp.service", self.systemctl_log())

    def test_configure_does_not_signal_a_stopped_server(self):
        self.write_env()
        self.run_script("configure")
        self.assertNotIn("kill", self.systemctl_log())

    def test_enable_restarts_an_already_active_service(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("enable")
        log = self.systemctl_log()
        self.assertIn("restart netclaw-proxmox-mcp.service", log)
        self.assertNotIn(" start netclaw", log)

    def clusters_file(self, **entry):
        base = {"endpoint": "https://far.example.org:8006", "token_id": "u@pve!t", "token_secret_file": str(self.tmp / "far.token"),
                "protected_vmids": [], "protected_tags": ["protected"]}
        path = self.tmp / "multi.json"
        path.write_text(json.dumps({"version": 1, "devices": {"good": base, "bad": {**base, **entry}}}))
        return path

    def test_clusters_file_entries_get_the_single_cluster_checks(self):
        for entry, text in ({"token_id": "root@pam!x"}, "root@pam"), ({"endpoint": "http://far.example.org:8006"}, "https://"), \
                ({"token_secret": "inline", "token_secret_file": ""}, "never inline"):
            self.write_env(PROXMOX_CLUSTERS_FILE=str(self.clusters_file(**entry)))
            out = self.run_script("configure", code=2)
            self.assertIn("cluster bad", out)
            self.assertIn(text, out)
            self.assertEqual(self.units(), [])


class LabModeTest(ScriptCase):
    def lab_env(self, **extra):
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", **extra)

    def scopes(self):
        """The argv of the last `token set-scopes` call, as a dict of flag -> value."""
        line = [l for l in self.server_log().splitlines() if "set-scopes" in l][-1].split()
        return {flag: line[i + 1] for i, flag in enumerate(line) if flag.startswith("--") and i + 1 < len(line)}

    def unit_text(self):
        return self.units()[0].read_text()

    def test_lab_unit_has_lab_mode_and_never_protectedtag(self):
        self.lab_env()
        self.run_script("configure")
        text = self.unit_text()
        self.assertIn("--lab-mode", text)
        for forbidden in ("--protectedtag", "--allow-direct-commit", "--allowed-host", "--allowed-origin"):
            self.assertNotIn(forbidden, text)

    def test_writes_need_a_valid_guest_selector(self):
        for guests, text in (("host:x", "selector"), ("vmid:700-600", "selector"), ("vmid:abc", "selector"), ("tag:", "selector"), ("type:vm", "selector")):
            self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS=guests)
            self.assertIn(text, self.run_script("configure", code=2), guests)
            self.assertEqual(self.units(), [])
            self.assertFalse((self.proxmox_root() / "clusters.json").exists())

    def test_lab_without_a_selector_writes_all_guests_and_star_is_accepted(self):
        for guests in (None, "", "*"):
            self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS=guests)
            self.run_script("configure")
            self.assertEqual(self.scopes()["--guests"], "*", guests)
            self.assertNotIn("--protectedtag", self.unit_text())

    def test_accepted_selectors_reach_the_token_grant(self):
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="vmid:600-699, tag:disposable,type:lxc")
        self.run_script("configure")
        self.assertEqual(self.scopes()["--guests"], "vmid:600-699,tag:disposable,type:lxc")

    def test_agent_token_gets_lifecycle_tools_and_no_approve_or_direct_tool(self):
        self.lab_env()
        self.run_script("configure")
        scopes = self.scopes()
        tools = scopes["--tools"].split(",")
        self.assertEqual((scopes["--actions"], scopes["--guests"], "--yes" in self.server_log()),
                         ("read,low,destructive", "tag:disposable", True))
        self.assertIn("get_vms", tools)
        self.assertNotIn("*", tools)
        self.assertNotIn("*", scopes["--tools"])  # a wildcard would also match the direct-commit tools
        for tool in LIFECYCLE + ["rollback_snapshot", "delete_vm", "delete_snapshot"]:
            self.assertIn(tool, tools)
        self.assertEqual([t for t in tools if t.startswith("approve_") or t in DIRECT], [])

    def test_direct_commit_off_keeps_the_flag_and_the_tools_out(self):
        for value in (None, "false", "FALSE", ""):
            self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT=value)
            self.run_script("configure")
            self.assertNotIn("--allow-direct-commit", self.unit_text(), value)
            self.assertEqual([t for t in self.scopes()["--tools"].split(",") if t in DIRECT], [], value)
        self.assertIn("direct-commit: off", self.run_script("status"))

    def test_direct_commit_on_adds_the_flag_and_exactly_the_sixteen_tools(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.assertIn("--lab-mode --allow-direct-commit", self.unit_text())
        scopes = self.scopes()
        tools = scopes["--tools"].split(",")
        self.assertEqual(len(DIRECT), 16)
        self.assertEqual(sorted(t for t in tools if t in DIRECT), sorted(DIRECT))
        self.assertEqual(len(tools), len(set(tools)))
        self.assertEqual([t for t in tools if t.startswith("approve_") or t == "*"], [])
        self.assertEqual((scopes["--actions"], scopes["--guests"]), ("read,low,destructive", "tag:disposable"))
        self.assertIn("direct-commit: on", self.run_script("status"))

    def test_direct_commit_value_must_be_true_or_false(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="maybe")
        self.assertIn("PROXMOX_ALLOW_DIRECT_COMMIT", self.run_script("configure", code=2))
        self.assertEqual(self.units(), [])

    def test_direct_commit_is_ignored_with_a_notice_in_read_only(self):
        self.write_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.assertIn("ignored", self.run_script("configure"))
        self.assertNotIn("--allow-direct-commit", self.unit_text())
        self.assertEqual((self.scopes()["--tools"], self.scopes()["--actions"]), ("*", "read"))
        self.assertIn("direct-commit: off", self.run_script("status"))

    def test_switching_direct_commit_off_narrows_scopes_and_restarts_the_unit(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.active_systemctl()
        self.run_script("configure")
        self.lab_env()
        self.run_script("configure")
        self.assertNotIn("--allow-direct-commit", self.unit_text())
        self.assertEqual([t for t in self.scopes()["--tools"].split(",") if t in DIRECT], [])
        log = self.systemctl_log()
        self.assertIn("kill -s HUP netclaw-proxmox-mcp.service", log)
        self.assertIn("try-restart netclaw-proxmox-mcp.service", log)

    def test_diagnose_requires_the_flag_to_match_the_setting(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace(" --allow-direct-commit", ""))
        self.assertIn("--allow-direct-commit", self.run_script("diagnose", code=5))
        self.lab_env()
        unit.write_text(unit.read_text().replace("--lab-mode", "--lab-mode --allow-direct-commit"))
        self.assertIn("--allow-direct-commit", self.run_script("diagnose", code=5))

    def running_with(self, *flags):
        """Make the fake manager report a main process whose command line carries `flags` (mocked /proc/<pid>/cmdline)."""
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *flags])
        self.addCleanup(process.kill)
        executable(self.bin / "systemctl", f'#!/bin/sh\n[ "$2" = show ] && echo MainPID={process.pid}\nexit 0\n')

    def test_diagnose_flags_a_running_server_that_lacks_a_required_flag(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.fake_tokens_file()
        self.running_with("--lab-mode")
        out = self.run_script("diagnose", code=5)
        self.assertIn("restart needed", out)
        self.assertIn("--allow-direct-commit", out)
        self.running_with("--allow-direct-commit")
        out = self.run_script("diagnose", code=5)
        self.assertIn("restart needed", out)
        self.assertIn("--lab-mode", out)
        self.running_with("--lab-mode", "--allow-direct-commit")
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_diagnose_flags_a_running_server_that_still_has_a_flag_that_was_switched_off(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.running_with("--lab-mode", "--allow-direct-commit")
        self.assertIn("--allow-direct-commit", self.run_script("diagnose", code=5))

    def test_live_diagnose_checks_the_direct_tools_against_the_setting(self):
        self.lab_env(PROXMOX_ALLOW_DIRECT_COMMIT="true")
        self.run_script("configure")
        self.fake_tokens_file()
        server = start_mcp_server(token="pmcp_fake_agent_token_0123456789", tools=["get_cluster_status"] + LIFECYCLE)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={server.server_address[1]}\n")
        self.assertIn("stop_vm", self.run_script("diagnose", "--live", code=5))
        server.tools += DIRECT
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))
        self.lab_env(PROXMOX_MCP_PORT=server.server_address[1], PROXMOX_MCP_TOKEN="pmcp_fake_agent_token_0123456789")
        self.run_script("configure")
        self.assertIn("direct-commit tool", self.run_script("diagnose", "--live", code=5))

    def test_a_running_server_is_signalled_after_the_scopes_change(self):
        self.lab_env()
        self.active_systemctl()
        self.run_script("configure")
        self.assertIn("kill -s HUP netclaw-proxmox-mcp.service", self.systemctl_log())

    def test_switching_back_to_read_only_narrows_scopes_and_drops_lab_mode(self):
        self.lab_env()
        self.run_script("configure")
        self.write_env()
        self.run_script("configure")
        scopes = self.scopes()
        self.assertEqual((scopes["--tools"], scopes["--guests"], scopes["--actions"]), ("*", "*", "read"))
        self.assertNotIn("--lab-mode", self.unit_text())

    def test_diagnose_flags_protectedtag_in_the_unit_and_lab_mode_outside_lab(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        unit = self.units()[0]
        unit.write_text(unit.read_text().replace("--lab-mode", "--lab-mode --protectedtag"))
        self.assertIn("--protectedtag", self.run_script("diagnose", code=5))
        self.write_env()
        unit.write_text(unit.read_text().replace(" --protectedtag", ""))
        self.assertIn("--lab-mode", self.run_script("diagnose", code=5))

    def test_diagnose_flags_protectedtag_on_the_live_command_line(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "--protectedtag"])
        self.addCleanup(process.kill)
        executable(self.bin / "systemctl", f'#!/bin/sh\n[ "$2" = show ] && echo MainPID={process.pid}\nexit 0\n')
        self.assertIn("--protectedtag", self.run_script("diagnose", code=5))
        executable(self.bin / "systemctl", '#!/bin/sh\n[ "$2" = show ] && echo MainPID=0\nexit 0\n')
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_live_diagnose_in_lab_needs_the_lifecycle_tools_and_no_approve_tool(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        server = start_mcp_server(token="pmcp_fake_agent_token_0123456789", tools=["get_cluster_status"])
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={server.server_address[1]}\n")
        self.assertIn("plan_proxmox_destroy", self.run_script("diagnose", "--live", code=5))
        server.tools = ["get_cluster_status"] + LIFECYCLE
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))
        server.tools += ["approve_proxmox_change_set"]
        self.assertIn("approve_", self.run_script("diagnose", "--live", code=5))


class RuntimeHomeTest(ScriptCase):
    """Without RUNTIME_HOME the script uses the home the installer's resolver picks (Hermes is ~/.hermes)."""

    def status_in(self, **env):
        base = {k: v for k, v in self.env().items() if k != "RUNTIME_HOME"}
        base.update(env)
        done = subprocess.run([shutil.which("bash"), str(SCRIPT), "status"], capture_output=True, text=True, env=base, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_hermes_and_openclaw_homes_are_resolved_like_the_installer(self):
        for kind, mode in ((".hermes", "lab"), (".openclaw", "read-only")):
            (self.home / kind).mkdir(exist_ok=True)
            (self.home / kind / ".env").write_text(f"PROXMOX_WRITE_MODE={mode}\n")
        self.assertIn("mode: lab", self.status_in(NETCLAW_RUNTIME="hermes"))
        self.assertIn("mode: read-only", self.status_in())
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / ".env").write_text("PROXMOX_WRITE_MODE=lab\n")
        self.assertIn("mode: lab", self.status_in(NETCLAW_RUNTIME="hermes", HERMES_HOME=str(elsewhere)))


if __name__ == "__main__":
    unittest.main()

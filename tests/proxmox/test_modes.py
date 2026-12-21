"""Read-only mode of scripts/proxmox-enable.sh (spec 286, FR-001/FR-004/FR-012, contracts/registration.md).

Active once the script exists. Interface assumed from the contract: `RUNTIME_HOME` locates `.env` and the
`proxmox/` tree; the server binary and `systemctl` are fakes that log their argv. The fake binary prints a bare
token line for `token` subcommands; adjust `FAKE_SERVER` if the real output format differs.
"""
import json
import shutil
import subprocess
import unittest

from common import ROOT, Case, executable, start_mcp_server

SCRIPT = ROOT / "scripts" / "proxmox-enable.sh"
FAKE_SERVER = """#!/bin/sh
echo "$@" >> "$FAKE_LOG_DIR/server.log"
case "$1" in
  --version) echo "rust-proxmoxmcp 1.1.0";;
  token) echo "pmcp_fake_agent_token_0123456789";;
esac
exit 0
"""
FAKE_SYSTEMCTL = '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\nexit 0\n'
BASE_ENV = {"PROXMOX_CLUSTER_NAME": "lab", "PROXMOX_ENDPOINT": "https://pve.example.org:8006",
            "PROXMOX_TOKEN_ID": "netclaw@pve!agent", "PROXMOX_TOKEN_SECRET": "s3cr3t-value"}


@unittest.skipUnless(SCRIPT.exists(), "until commit 5 (scripts/proxmox-enable.sh)")
class ReadOnlyModeTest(Case):
    def setUp(self):
        super().setUp()
        self.publish(tarball_kwargs={"binary_text": FAKE_SERVER})
        self.assertEqual(self.call("extbin_install proxmox").returncode, 0)
        executable(self.bin / "systemctl", FAKE_SYSTEMCTL)
        self.runtime.mkdir(exist_ok=True)

    def write_env(self, **values):
        merged = {**BASE_ENV, **values}
        (self.runtime / ".env").write_text("".join(f"{k}={v}\n" for k, v in merged.items() if v is not None))

    def run_script(self, *args, code=0, **env):
        done = subprocess.run([shutil.which("bash"), str(SCRIPT), *args], capture_output=True, text=True, env=self.env(**env), timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def units(self):
        return list((self.home / ".config" / "systemd" / "user").glob("*proxmox*.service"))

    def fake_tokens_file(self):
        """The fake server binary mints nothing; stand in for the file the real one writes (0600)."""
        (self.proxmox_root() / "tokens.json").write_text('{"version":1,"tokens":[]}')
        (self.proxmox_root() / "tokens.json").chmod(0o600)

    def server_log(self):
        log = self.logs / "server.log"
        return log.read_text() if log.exists() else ""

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

    def test_lab_and_two_person_are_refused_in_this_build(self):
        self.write_env(PROXMOX_WRITE_MODE="lab")
        self.assertIn("not yet supported", self.run_script("configure", code=2))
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

    def active_systemctl(self):
        """A fake manager that reports the unit active, so reload paths run."""
        executable(self.bin / "systemctl", '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\n'
                   '[ "$2" = is-active ] && echo active\nexit 0\n')

    def systemctl_log(self):
        return (self.logs / "systemctl.log").read_text()

    def test_configure_signals_a_running_server_after_minting_the_token(self):
        self.write_env()
        self.active_systemctl()
        self.run_script("configure")
        self.assertIn("kill -s HUP netclaw-proxmox-mcp.service", self.systemctl_log())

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


if __name__ == "__main__":
    unittest.main()

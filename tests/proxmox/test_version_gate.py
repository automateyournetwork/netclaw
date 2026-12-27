"""Write modes need rustproxmoxmcp >= 1.1.0 (spec 286, FR-011): refused at configure, start and diagnose; reads unaffected."""
import unittest

from common import ScriptCase, executable
from test_modes import LIFECYCLE

OLD = {"FAKE_SERVER_VERSION": "1.0.0"}


class VersionGateTest(ScriptCase):
    def lab_env(self):
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable")

    def test_configure_refuses_lab_on_an_old_binary_and_writes_nothing(self):
        self.lab_env()
        out = self.run_script("configure", code=3, **OLD)
        self.assertIn("1.1.0", out)
        self.assertEqual(self.units(), [])
        self.assertFalse((self.proxmox_root() / "clusters.json").exists())
        self.assertNotIn("set-scopes", self.server_log())

    def test_reads_still_work_on_an_old_binary(self):
        self.write_env()
        self.run_script("configure", **OLD)
        self.assertEqual(len(self.units()), 1)
        self.fake_tokens_file()
        self.assertIn("diagnose ok", self.run_script("diagnose", **OLD))

    def test_start_refuses_when_the_binary_is_downgraded_after_configure(self):
        self.lab_env()
        self.run_script("configure")
        for verb in ("start", "restart", "enable"):
            self.assertIn("1.1.0", self.run_script(verb, code=3, **OLD))
        self.assertNotIn("start netclaw", self.systemctl_log())
        self.run_script("start")
        self.assertIn("start netclaw-proxmox-mcp.service", self.systemctl_log())

    def test_diagnose_refuses_on_an_old_binary(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("1.1.0", self.run_script("diagnose", code=3, **OLD))

    def test_version_compare_is_numeric_and_unparseable_output_fails_closed(self):
        self.lab_env()
        self.run_script("configure", code=3, FAKE_SERVER_VERSION="1.0.10")
        self.run_script("configure", FAKE_SERVER_VERSION="1.10.0")
        self.run_script("configure", FAKE_SERVER_VERSION="2.0.0")
        self.run_script("configure", code=3, FAKE_SERVER_VERSION="garbage")

    def test_operator_binary_override_is_gated_too(self):
        override = executable(self.tmp / "own-server", '#!/bin/sh\n[ "$1" = --version ] && echo "rust-proxmoxmcp ${OWN_VERSION}"\n[ "$1" = token ] && echo pmcp_fake_agent_token_0123456789\nexit 0\n')
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", PROXMOX_MCP_BIN=str(override))
        self.assertIn("1.1.0", self.run_script("configure", code=3, OWN_VERSION="1.0.0"))
        self.run_script("configure", OWN_VERSION="1.1.0")
        self.write_env(PROXMOX_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="1.0.0")


    def own_server(self):
        return executable(self.tmp / "own-server", '#!/bin/sh\n[ "$1" = --version ] && echo "rust-proxmoxmcp ${OWN_VERSION}"\n'
                          '[ "$1" = token ] && echo pmcp_fake_agent_token_0123456789\nexit 0\n')

    def test_gate_checks_the_binary_the_unit_will_run_not_the_current_env(self):
        override = self.own_server()
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", PROXMOX_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="1.1.0")
        self.assertIn(str(override), self.units()[0].read_text())
        # The operator drops the override from .env without re-running configure: systemd still runs the override.
        self.lab_env()
        self.assertIn("1.1.0", self.run_script("start", code=3, OWN_VERSION="1.0.0"))
        self.assertIn("1.1.0", self.run_script("diagnose", code=3, OWN_VERSION="1.0.0"))
        # And the reverse: an old override named only in .env does not block a unit that runs the pinned binary.
        self.run_script("configure")
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", PROXMOX_MCP_BIN=str(override))
        self.run_script("start", OWN_VERSION="1.0.0")

    def test_missing_unit_executable_is_a_clean_refusal(self):
        override = self.own_server()
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", PROXMOX_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="1.1.0")
        override.unlink()
        for verb in ("start", "diagnose"):
            self.assertIn("cannot run", self.run_script(verb, code=3))

    def live_server(self, version, lab=True):
        from common import start_mcp_server
        self.lab_env() if lab else self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        server = start_mcp_server(token="pmcp_fake_agent_token_0123456789", server_version=version, tools=["get_cluster_status"] + LIFECYCLE)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={server.server_address[1]}\n")

    def test_live_diagnose_halts_with_exit_3_on_an_old_or_unparseable_running_server(self):
        for version in ("1.0.0", "garbage"):
            self.live_server(version)
            self.assertIn("HALT", self.run_script("diagnose", "--live", code=3))
        self.live_server("1.1.0")
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))

    def test_live_diagnose_does_not_gate_the_version_in_read_only_mode(self):
        self.live_server("1.0.0", lab=False)
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))


if __name__ == "__main__":
    unittest.main()

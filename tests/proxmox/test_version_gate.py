"""Write modes need rustproxmoxmcp >= 1.1.0 (spec 286, FR-011): refused at configure, start and diagnose; reads unaffected."""
import unittest

from common import ScriptCase, executable
from test_modes import LAB

OLD = {"FAKE_SERVER_VERSION": "1.0.0"}


@unittest.skipUnless(LAB, "until commit 9 (lab write mode)")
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
        override = executable(self.tmp / "own-server", '#!/bin/sh\n[ "$1" = --version ] && echo "rust-proxmoxmcp ${OWN_VERSION}"\nexit 0\n')
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_AGENT_GUESTS="tag:disposable", PROXMOX_MCP_BIN=str(override))
        self.assertIn("1.1.0", self.run_script("configure", code=3, OWN_VERSION="1.0.0"))
        self.run_script("configure", OWN_VERSION="1.1.0")
        self.write_env(PROXMOX_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="1.0.0")


if __name__ == "__main__":
    unittest.main()

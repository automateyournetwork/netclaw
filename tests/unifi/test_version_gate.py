"""Write modes need rustunifimcp >= 0.9.1 and a controller >= 10.5.67 (spec 305, FR-012, FR-019): refused at configure, start and diagnose; reads unaffected."""
import unittest

import common
from common import AGENT_TOKEN, ScriptCase

OLD = {"FAKE_SERVER_VERSION": "0.9.0"}


class VersionGateTest(ScriptCase):
    def lab_env(self, **values):
        self.write_env(UNIFI_WRITE_MODE="lab", **values)

    def own_server(self):
        return common.px.executable(self.tmp / "own-server", '#!/bin/sh\n[ "$1" = --version ] && echo "rustunifimcp ${OWN_VERSION}"\n'
                                    '[ "$1" = token ] && echo unifi_fake_agent_token_0123456789\nexit 0\n')

    def test_configure_refuses_lab_on_an_old_binary_and_writes_nothing(self):
        self.lab_env()
        out = self.run_script("configure", code=3, **OLD)
        self.assertIn("0.9.1", out)
        self.assertEqual(self.units(), [])
        self.assertFalse((self.unifi_root() / "controllers.json").exists())
        self.assertNotIn("set-scope", self.server_log())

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
            self.assertIn("0.9.1", self.run_script(verb, code=3, **OLD))
        self.assertNotIn("start netclaw", self.systemctl_log())
        self.run_script("start")
        self.assertIn("start netclaw-unifi-mcp.service", self.systemctl_log())
        self.run_script("stop", **OLD)  # stopping an old server is always allowed

    def test_diagnose_refuses_on_an_old_binary(self):
        self.lab_env()
        self.run_script("configure")
        self.fake_tokens_file()
        self.assertIn("0.9.1", self.run_script("diagnose", code=3, **OLD))

    def test_version_compare_is_numeric_and_unparseable_output_fails_closed(self):
        self.lab_env()
        self.run_script("configure", code=3, FAKE_SERVER_VERSION="0.9.0")
        self.run_script("configure", FAKE_SERVER_VERSION="0.10.0")
        self.run_script("configure", FAKE_SERVER_VERSION="1.0.0")
        self.run_script("configure", code=3, FAKE_SERVER_VERSION="garbage")

    def test_operator_binary_override_is_gated_too(self):
        override = self.own_server()
        self.lab_env(UNIFI_MCP_BIN=str(override))
        self.assertIn("0.9.1", self.run_script("configure", code=3, OWN_VERSION="0.9.0"))
        self.run_script("configure", OWN_VERSION="0.9.1")
        self.write_env(UNIFI_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="0.9.0")

    def test_gate_checks_the_binary_the_unit_will_run_not_the_current_env(self):
        override = self.own_server()
        self.lab_env(UNIFI_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="0.9.1")
        self.lab_env()  # override dropped from .env without a configure: systemd still runs it
        self.assertIn("0.9.1", self.run_script("start", code=3, OWN_VERSION="0.9.0"))
        self.assertIn("0.9.1", self.run_script("diagnose", code=3, OWN_VERSION="0.9.0"))

    def test_missing_unit_executable_is_a_clean_refusal(self):
        override = self.own_server()
        self.lab_env(UNIFI_MCP_BIN=str(override))
        self.run_script("configure", OWN_VERSION="0.9.1")
        override.unlink()
        for verb in ("start", "diagnose"):
            self.assertIn("cannot run", self.run_script(verb, code=3))

    def live(self, mode="lab", server_version="0.9.1", controller_version="10.5.67", lab_mode=None):
        self.write_env(**({"UNIFI_WRITE_MODE": "lab"} if mode == "lab" else {}))
        self.run_script("configure")
        self.fake_tokens_file()
        server = common.start_unifi_server(token=AGENT_TOKEN, mode=mode, server_version=server_version)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        report = server.change_sets[None]
        report["controllers"][0]["controller_version"] = controller_version
        report["lab_mode"] = (mode == "lab") if lab_mode is None else lab_mode
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"UNIFI_MCP_PORT={server.server_address[1]}\n")

    def test_live_diagnose_halts_with_exit_3_on_an_old_or_unparseable_running_server(self):
        for version in ("0.9.0", "garbage"):
            self.live(server_version=version)
            self.assertIn("HALT", self.run_script("diagnose", "--live", code=3))
        self.live(server_version="0.9.1")
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))

    def test_live_diagnose_does_not_gate_the_server_version_in_read_only_mode(self):
        self.live(mode="read-only", server_version="0.9.0")
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))

    def test_live_diagnose_halts_when_a_controller_is_below_10_5_67_in_lab(self):
        self.live(controller_version="10.5.66")
        self.assertRegex(self.run_script("diagnose", "--live", code=5), r"HALT: controller unifi reports 10\.5\.66.*10\.5\.67")
        self.live(controller_version="10.5.67")
        self.assertIn("diagnose ok", self.run_script("diagnose", "--live"))

    def test_live_diagnose_fails_when_lab_mode_disagrees_with_the_configured_mode(self):
        self.live(mode="lab", lab_mode=False)
        self.assertIn("lab_mode=false", self.run_script("diagnose", "--live", code=5))
        self.live(mode="read-only", lab_mode=True)
        self.assertIn("lab_mode=true", self.run_script("diagnose", "--live", code=5))


if __name__ == "__main__":
    unittest.main()

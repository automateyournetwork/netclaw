import json
import os
import subprocess
import unittest

from common import CANARY, KIBANA, ROOT, elastic_mcp, enabled, fixture_home, mode, run


def reg(home):
    return json.loads((home / "openclaw.json").read_text())["mcpServers"]["elastic-mcp"]


class EnableTests(unittest.TestCase):
    def test_registration_shape_default_space(self):
        home = enabled()
        r = reg(home)
        self.assertEqual(r["url"], KIBANA + "/api/agent_builder/mcp?namespace=platform.core,observability")
        self.assertEqual(r["transport"], "streamable-http")
        self.assertEqual(r["headers"], {"Authorization": "ApiKey ${ELASTIC_API_KEY}"})
        self.assertEqual(r["env"], {"ELASTIC_API_KEY": "${ELASTIC_API_KEY}"})
        self.assertIn("other", json.loads((home / "openclaw.json").read_text())["mcpServers"])

    def test_space_path_and_namespaces_all(self):
        home = enabled("--space", "net-ops_1", "--namespaces", "all")
        self.assertEqual(reg(home)["url"], KIBANA + "/s/net-ops_1/api/agent_builder/mcp")
        env = (home / ".env").read_text()
        self.assertIn("ELASTIC_SPACE=net-ops_1", env)
        self.assertIn("ELASTIC_MCP_NAMESPACES=all", env)
        self.assertIn("ELASTIC_KIBANA_URL=" + KIBANA, env)

    def test_default_space_is_not_a_path(self):
        home = enabled("--space", "default")
        self.assertNotIn("/s/", reg(home)["url"])
        self.assertNotIn("ELASTIC_SPACE", (home / ".env").read_text())

    def test_kibana_base_path_kept_and_trailing_slash_trimmed(self):
        home = enabled(kibana="https://ops.example.test/kibana/")
        self.assertTrue(reg(home)["url"].startswith("https://ops.example.test/kibana/api/agent_builder/mcp"))

    def test_invalid_inputs_change_nothing(self):
        bad = [["enable", "--key-stdin"],
               ["enable", "--kibana-url", "ftp://k", "--key-stdin"],
               ["enable", "--kibana-url", "https://u:p@k.example", "--key-stdin"],
               ["enable", "--kibana-url", KIBANA + "/api/agent_builder/mcp", "--key-stdin"],
               ["enable", "--kibana-url", KIBANA + "/s/ops", "--key-stdin"],
               ["enable", "--kibana-url", KIBANA + "?x=1", "--key-stdin"],
               ["enable", "--kibana-url", "http://kibana.lan:5601", "--key-stdin"],
               ["enable", "--kibana-url", KIBANA, "--space", "Net Ops", "--key-stdin"],
               ["enable", "--kibana-url", KIBANA, "--namespaces", "platform core", "--key-stdin"]]
        for argv in bad:
            home = fixture_home()
            before = (home / "openclaw.json").read_text()
            r = run(argv, CANARY, home)
            self.assertEqual(r.rc, 2, (argv, r.text))
            self.assertEqual((home / "openclaw.json").read_text(), before)
            self.assertFalse((home / ".env").exists())
            self.assertNotIn(CANARY, r.text)

    def test_http_needs_loopback_or_explicit_flag(self):
        home = enabled(kibana="http://127.0.0.1:15601")
        self.assertTrue(reg(home)["url"].startswith("http://127.0.0.1:15601/"))
        home = fixture_home()
        r = run(["enable", "--kibana-url", "http://kibana.lan:5601", "--allow-http", "--key-stdin"], CANARY, home)
        self.assertEqual(r.rc, 0, r.text)
        self.assertIn("plain HTTP", r.out)

    def test_key_only_in_env_file_mode_0600(self):
        home = enabled()
        self.assertEqual(mode(home / ".env"), 0o600)
        self.assertEqual(mode(home / "openclaw.json"), 0o600)
        self.assertIn(CANARY, (home / ".env").read_text())
        self.assertNotIn(CANARY, (home / "openclaw.json").read_text())

    def test_output_never_shows_key(self):
        home = fixture_home()
        r = run(["enable", "--kibana-url", KIBANA, "--key-stdin"], CANARY, home)
        self.assertEqual(r.rc, 0)
        self.assertNotIn(CANARY, r.text)
        self.assertIn("ApiKey ${ELASTIC_API_KEY}", r.out)

    def test_prefixed_key_rejected(self):
        r = run(["enable", "--kibana-url", KIBANA, "--key-stdin"], "ApiKey " + CANARY, fixture_home())
        self.assertEqual(r.rc, 2)
        self.assertNotIn(CANARY, r.text)

    def test_idempotent(self):
        home = enabled()
        first, env1 = (home / "openclaw.json").read_text(), (home / ".env").read_text()
        r = run(["enable", "--kibana-url", KIBANA], None, home)
        self.assertEqual(r.rc, 0, r.text)
        self.assertEqual((home / "openclaw.json").read_text(), first)
        self.assertEqual((home / ".env").read_text(), env1)

    def test_dry_run_writes_nothing(self):
        home = fixture_home()
        before = (home / "openclaw.json").read_text()
        r = run(["enable", "--kibana-url", KIBANA, "--key-stdin", "--dry-run"], CANARY, home)
        self.assertEqual(r.rc, 0)
        self.assertNotIn(CANARY, r.text)
        self.assertEqual((home / "openclaw.json").read_text(), before)
        self.assertFalse((home / ".env").exists())

    def test_secret_on_argv_rejected_without_echo(self):
        for flag in (["--key", CANARY], ["--api-key=" + CANARY], ["--token", CANARY], ["--password", CANARY]):
            r = run(["enable", "--kibana-url", KIBANA] + flag, None, fixture_home())
            self.assertEqual(r.rc, 2)
            self.assertNotIn(CANARY, r.text)

    def test_newline_key_rejected(self):
        self.assertEqual(run(["enable", "--kibana-url", KIBANA, "--key-stdin"], "abcd\nefgh", fixture_home()).rc, 2)

    def test_symlinked_env_refused(self):
        home = fixture_home()
        target = home / "elsewhere"; target.write_text("")
        os.symlink(target, home / ".env")
        r = run(["enable", "--kibana-url", KIBANA, "--key-stdin"], CANARY, home)
        self.assertEqual(r.rc, 1)
        self.assertEqual(target.read_text(), "")

    def test_config_location_detection_and_unknown_layout(self):
        home = fixture_home(with_config=False)
        (home / "config").mkdir()
        (home / "config" / "openclaw.json").write_text(json.dumps({"mcpServers": {}}))
        self.assertEqual(run(["enable", "--kibana-url", KIBANA, "--key-stdin"], CANARY, home).rc, 0)
        self.assertIn("elastic-mcp", json.loads((home / "config" / "openclaw.json").read_text())["mcpServers"])
        home = fixture_home(with_config=False)
        (home / "openclaw.json").write_text(json.dumps({"servers": {}}))
        self.assertEqual(run(["enable", "--kibana-url", KIBANA, "--key-stdin"], CANARY, home).rc, 1)

    def test_uses_shared_private_env_writer(self):
        src = (ROOT / "scripts" / "elastic_mcp.py").read_text()
        self.assertIn("scripts\" / \"write-env.py", src)
        self.assertIs(elastic_mcp.ENV_WRITER.update.__module__, "netclaw_env_writer")

    def test_wrapper_script_runs(self):
        r = subprocess.run([str(ROOT / "scripts/integrations/elastic-enable.sh"), "enable", "--home", str(fixture_home()),
                            "--dry-run"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Kibana URL is required", r.stderr)

    def test_redact_function(self):
        elastic_mcp.register_secret(CANARY)
        for s in ("Authorization: ApiKey " + CANARY, "x " + CANARY + " y", "ApiKey abcdef123456",
                  "Bearer zzzz9zzzz", "unauthorized for API key id [TEP2aaIBjgzd2PIIc815] of user"):
            out = elastic_mcp.redact(s)
            for leak in (CANARY, "abcdef123456", "zzzz9zzzz", "TEP2aaIBjgzd2PIIc815"):
                self.assertNotIn(leak, out)
        self.assertIn("${ELASTIC_API_KEY}", elastic_mcp.redact("Authorization: ApiKey ${ELASTIC_API_KEY}"))
        self.assertIn("On a basic license use", elastic_mcp.redact("On a basic license use"))


if __name__ == "__main__":
    unittest.main()

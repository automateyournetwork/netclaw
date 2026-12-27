"""Registration of proxmox-mcp (spec 286, contracts/registration.md). Active once the entry is added (commit 5)."""
import json
import re
import subprocess
import sys
import unittest

from common import ROOT, Case

CONFIG = json.loads((ROOT / "config" / "openclaw.json").read_text())["mcpServers"]
DEFAULTS = json.loads((ROOT / "config" / "mcp-env-defaults.json").read_text())["servers"]
ENTRY = CONFIG.get("proxmox-mcp")
# The Hermes port expands ${PROXMOX_MCP_PORT} in `url` from .env only (mcp-env-defaults.json feeds `env` blocks),
# so `configure` must write the port next to the token; this is what .env holds after it.
PORT = "PROXMOX_MCP_PORT=30031\n"
until_registered = unittest.skipUnless(ENTRY, "until commit 5 (registration)")


@until_registered
class RegistrationTest(Case):
    def test_entry_is_loopback_url_with_bearer_header_and_no_env_block(self):
        self.assertEqual(ENTRY, {"url": "http://127.0.0.1:${PROXMOX_MCP_PORT}/mcp",
                                 "headers": {"Authorization": "Bearer ${PROXMOX_MCP_TOKEN}"}})

    def test_default_port(self):
        self.assertEqual(DEFAULTS["proxmox-mcp"], {"PROXMOX_MCP_PORT": "30031"})

    def hermes(self, env_text):
        """Run the real OpenClaw-to-Hermes port over the real entry; return the emitted YAML block."""
        source, env_file, config = self.tmp / "openclaw.json", self.tmp / "env", self.tmp / "hermes" / "config.yaml"
        source.write_text(json.dumps({"mcpServers": {"proxmox-mcp": ENTRY}}))
        env_file.write_text(env_text)
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "openclaw-to-hermes-mcp.py"), "--source", str(source),
                               "--repo", str(ROOT), "--env", str(env_file), "--config", str(config)],
                              capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
        self.assertEqual(done.returncode, 0, done.stderr)
        return config.read_text()

    def test_hermes_disabled_without_the_agent_token(self):
        block = self.hermes(PORT)
        self.assertRegex(block, r"enabled: false")
        self.assertNotIn("Bearer secret-token", block)

    def test_hermes_enabled_with_url_and_headers_when_token_present(self):
        block = self.hermes(PORT + "PROXMOX_MCP_TOKEN=secret-token\n")
        self.assertRegex(block, r"enabled: true")
        self.assertIn("http://127.0.0.1:30031/mcp", block)
        self.assertRegex(block, r"Authorization:.*Bearer secret-token")
        self.assertIsNone(re.search(r"command:", block))

    def test_hermes_port_override_from_env(self):
        self.assertIn("http://127.0.0.1:31999/mcp", self.hermes("PROXMOX_MCP_TOKEN=t\nPROXMOX_MCP_PORT=31999\n"))


if __name__ == "__main__":
    unittest.main()

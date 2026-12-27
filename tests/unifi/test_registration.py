"""Registration of unifi-mcp and its catalog entry (spec 305, T008, contracts/registration.md). Registration is commit 5."""
import json
import re
import subprocess
import sys
import unittest

from common import ROOT, Case

CONFIG = json.loads((ROOT / "config" / "openclaw.json").read_text())["mcpServers"]
DEFAULTS = json.loads((ROOT / "config" / "mcp-env-defaults.json").read_text())["servers"]
CATALOG = json.loads((ROOT / "config" / "components" / "catalog.json").read_text())["components"]
ENTRY = CONFIG.get("unifi-mcp")
# The Hermes port expands ${UNIFI_MCP_PORT} in `url` from .env only (mcp-env-defaults.json feeds `env` blocks),
# so `configure` writes the port next to the token; this is what .env holds after it.
PORT = "UNIFI_MCP_PORT=30033\n"


class RegistrationTest(Case):
    def test_entry_is_loopback_url_with_bearer_header_and_no_env_block(self):
        self.assertEqual(ENTRY, {"url": "http://127.0.0.1:${UNIFI_MCP_PORT}/mcp",
                                 "headers": {"Authorization": "Bearer ${UNIFI_MCP_TOKEN}"}})

    def test_default_port(self):
        self.assertEqual(DEFAULTS.get("unifi-mcp"), {"UNIFI_MCP_PORT": "30033"})

    def hermes(self, env_text):
        """Run the real OpenClaw-to-Hermes port over the real entry; return the emitted YAML block."""
        source, env_file, config = self.tmp / "openclaw.json", self.tmp / "env", self.tmp / "hermes" / "config.yaml"
        source.write_text(json.dumps({"mcpServers": {"unifi-mcp": ENTRY}}))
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
        block = self.hermes(PORT + "UNIFI_MCP_TOKEN=secret-token\n")
        self.assertRegex(block, r"enabled: true")
        self.assertIn("http://127.0.0.1:30033/mcp", block)
        self.assertRegex(block, r"Authorization:.*Bearer secret-token")
        self.assertIsNone(re.search(r"command:", block))

    def test_hermes_port_override_from_env(self):
        self.assertIn("http://127.0.0.1:31999/mcp", self.hermes("UNIFI_MCP_TOKEN=t\nUNIFI_MCP_PORT=31999\n"))


class CatalogPlacementTest(unittest.TestCase):
    def test_category_and_unique_order(self):
        entry = next((c for c in CATALOG if c["id"] == "unifi"), None)
        self.assertIsNotNone(entry, "the `unifi` catalog component is missing")
        self.assertEqual((entry["category"], entry["order"]), ("Fabric & Orchestration", 130))
        self.assertEqual([c["id"] for c in CATALOG if c["order"] == 130], ["unifi"])

    def test_catalog_owns_the_registered_server(self):
        entry = next((c for c in CATALOG if c["id"] == "unifi"), {})
        self.assertEqual(entry.get("servers"), ["unifi-mcp"])


if __name__ == "__main__":
    unittest.main()

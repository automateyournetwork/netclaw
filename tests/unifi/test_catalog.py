"""Catalog entry and installer function for the `unifi` component (spec 305, FR-001/FR-002, FR-018)."""
import hashlib
import json
import os
import re
import subprocess
import unittest

from common import ROOT, VERSION, Case

CATALOG = json.loads((ROOT / "config" / "components" / "catalog.json").read_text())
ENTRY = next(c for c in CATALOG["components"] if c["id"] == "unifi")
INSTALL_STEPS = ROOT / "scripts" / "lib" / "install-steps.sh"


class CatalogEntryTest(unittest.TestCase):
    def test_mirrors_the_proxmox_shape_and_states_linux_x86_64_only(self):
        self.assertEqual(ENTRY["platforms"], ["wsl2"])
        self.assertIn("Linux x86_64 only", ENTRY["platformReason"])
        self.assertEqual(ENTRY["installer"]["function"], "component_install_unifi")
        self.assertEqual(ENTRY["installer"]["mode"], "scoped")
        self.assertEqual(ENTRY["installer"]["effects"], ["runtime-home", "download"])

    def test_only_the_full_profile_lists_it(self):
        members = [p["id"] for p in CATALOG["profiles"] if "unifi" in p["components"]]
        self.assertEqual(members, ["full"])

    def test_settings_name_no_value_that_looks_real(self):
        by_key = {s["key"]: s for s in ENTRY["settings"]}
        self.assertEqual(sorted(by_key), ["UNIFI_API_KEY", "UNIFI_ENDPOINT", "UNIFI_MCP_PORT", "UNIFI_MCP_TOKEN"])
        self.assertEqual((by_key["UNIFI_API_KEY"]["classification"], by_key["UNIFI_API_KEY"]["example"]), ("secret", ""))
        self.assertEqual((by_key["UNIFI_MCP_TOKEN"]["classification"], by_key["UNIFI_MCP_TOKEN"]["example"]), ("secret", ""))
        self.assertEqual(by_key["UNIFI_ENDPOINT"]["example"], "https://unifi.example.org")

    def test_effects_adapter_plan_route_and_verify_case(self):
        effects = json.loads((ROOT / "config" / "components" / "effects.json").read_text())["components"]
        self.assertEqual(next(c for c in effects if c["id"] == "unifi")["adapter"], "isolated-shell")
        self.assertIn("unifi) function_name=component_install_unifi", (ROOT / "scripts/lib/plan-steps.sh").read_text())
        self.assertIn('unifi)           verify_file "$name" "$RUNTIME_HOME/unifi/bin/current"', (ROOT / "scripts/install.sh").read_text())

    def test_effects_hash_matches_the_install_function(self):
        # the same match setup_deploy.EffectAudit uses; a stale hash refuses Genie deployment (component_effects_changed)
        entry = next(c for c in json.loads((ROOT / "config" / "components" / "effects.json").read_text())["components"] if c["id"] == "unifi")
        body = re.search(r"^" + re.escape(entry["function"]) + r"\(\) \{.*?^}", INSTALL_STEPS.read_text(), re.M | re.S)[0]
        self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), entry["sha256"])


class InstallFunctionTest(Case):
    def run_install(self, **env):
        script = ('log_step(){ echo "STEP $*"; }; log_info(){ echo "INFO $*"; }; log_warn(){ echo "WARN $*" >&2; }; '
                  f'source "{INSTALL_STEPS}"; component_install_unifi')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=self.env(**env),
                              cwd=ROOT, timeout=60)

    def test_installs_the_binary_and_prints_next_steps_only(self):
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(os.access(self.runtime / "unifi" / "bin" / VERSION / "rustunifimcp", os.X_OK))
        self.assertIn("./scripts/integrations/unifi-enable.sh enable", done.stdout)
        self.assertEqual(sorted(p.name for p in (self.runtime / "unifi").iterdir()), ["bin"])  # no units, tokens or config
        self.assertFalse((self.home / ".config").exists())

    def test_unsupported_platform_fails_before_any_download(self):
        done = self.run_install(FAKE_UNAME_S="Darwin")
        self.assertEqual(done.returncode, 2)
        self.assertIn("supports linux x86_64 only", done.stderr)
        self.assertEqual(self.curl_urls(), [])
        self.assertFalse((self.runtime / "unifi").exists())


if __name__ == "__main__":
    unittest.main()

"""Catalog entry and installer function for the `proxmox` component (spec 286, FR-001/FR-002)."""
import json
import os
import unittest

from common import ROOT, VERSION, Case

CATALOG = json.loads((ROOT / "config" / "components" / "catalog.json").read_text())
ENTRY = next(c for c in CATALOG["components"] if c["id"] == "proxmox")
INSTALL_STEPS = ROOT / "scripts" / "lib" / "install-steps.sh"


class CatalogEntryTest(unittest.TestCase):
    def test_mirrors_the_junos_shape_but_states_linux_x86_64_only(self):
        self.assertEqual(ENTRY["platforms"], ["wsl2"])
        self.assertIn("Linux x86_64 only", ENTRY["platformReason"])
        self.assertEqual(ENTRY["installer"]["function"], "component_install_proxmox")
        self.assertEqual(ENTRY["installer"]["mode"], "scoped")
        self.assertEqual(ENTRY["installer"]["effects"], ["runtime-home", "download"])

    def test_only_the_labs_and_full_profiles_list_it(self):
        # FR-001: the maintainer agreed to add Proxmox to Labs (#596).
        members = [p["id"] for p in CATALOG["profiles"] if "proxmox" in p["components"]]
        self.assertEqual(members, ["labs", "full"])

    def test_effects_adapter_and_plan_route(self):
        effects = json.loads((ROOT / "config" / "components" / "effects.json").read_text())["components"]
        self.assertEqual(next(c for c in effects if c["id"] == "proxmox")["adapter"], "isolated-shell")
        self.assertIn("proxmox) function_name=component_install_proxmox", (ROOT / "scripts/lib/plan-steps.sh").read_text())


class InstallFunctionTest(Case):
    def run_install(self, **env):
        script = ('log_step(){ echo "STEP $*"; }; log_info(){ echo "INFO $*"; }; '
                  f'source "{INSTALL_STEPS}"; component_install_proxmox')
        import subprocess
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=self.env(**env),
                              cwd=ROOT, timeout=60)

    def test_installs_the_binary_and_prints_next_steps_only(self):
        done = self.run_install()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(os.access(self.proxmox_root() / "bin" / VERSION / "rust-proxmoxmcp", os.X_OK))
        self.assertIn("./scripts/integrations/proxmox-enable.sh enable", done.stdout)
        self.assertEqual(sorted(p.name for p in self.proxmox_root().iterdir()), ["bin"])  # no units, tokens or config
        self.assertFalse((self.home / ".config").exists())

    def test_unsupported_platform_fails_before_any_download(self):
        done = self.run_install(FAKE_UNAME_S="Darwin")
        self.assertEqual(done.returncode, 2)
        self.assertIn("supports linux x86_64 only", done.stderr)
        self.assertEqual(self.curl_urls(), [])
        self.assert_nothing_installed()


if __name__ == "__main__":
    unittest.main()

"""The engine's component bridge (plan-steps.sh) provides every installer global the bridged functions use."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PlanStepsGlobals(unittest.TestCase):
    def test_script_dir_is_defined_and_every_referenced_helper_exists(self):
        steps = (ROOT / 'scripts/lib/plan-steps.sh').read_text()
        self.assertIn('SCRIPT_DIR="$NETCLAW_DIR/scripts"', steps)
        source = (ROOT / 'scripts/lib/install-steps.sh').read_text()
        functions = re.findall(r'function_name=(component_install_[a-z0-9_]+)', steps)
        self.assertTrue(functions)
        used = set()
        for name in functions:
            body = re.search(r'^' + name + r'\(\) \{.*?^}', source, re.M | re.S)
            self.assertIsNotNone(body, name)
            for helper in re.findall(r'\$\{?SCRIPT_DIR\}?/([A-Za-z0-9_.\-/]+)', body[0]):
                used.add(helper)
                self.assertTrue((ROOT / 'scripts' / helper).is_file(), '%s: scripts/%s' % (name, helper))
        self.assertIn('netbox-compat.py', used)


if __name__ == '__main__':
    unittest.main()

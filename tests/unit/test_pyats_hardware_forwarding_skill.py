"""The forwarding skill must stay read-only and never judge one counter reading (spec 301)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-hardware-forwarding/SKILL.md').read_text()


class HardwareForwardingSkillTests(unittest.TestCase):
    def test_only_the_read_bundle_is_called(self):
        self.assertEqual(re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+) \'(.*)\'$', SKILL, re.M),
                         [('pyats_diagnostic_bundle', '{"device_name":"SW1","bundle":"forwarding"}')])

    def test_two_readings_are_required(self):
        self.assertIn('## 1. Collect twice', SKILL)
        self.assertIn('**One drop counter says nothing', SKILL)

    def test_scope_and_reload_limits(self):
        self.assertIn('**active switch only**', SKILL)
        self.assertIn('Do not suggest a reload as the first fix', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-troubleshoot'):
            self.assertIn('`pyats-hardware-forwarding`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

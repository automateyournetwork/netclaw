"""The license skill must not treat IN USE as compliant, and must stay read-only (spec 295)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-license-status/SKILL.md').read_text()


class LicenseStatusSkillTests(unittest.TestCase):
    def test_only_the_read_bundle_is_called(self):
        self.assertEqual(set(re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+)', SKILL)), {'pyats_diagnostic_bundle'})
        self.assertIn('"bundle":"licensing"', SKILL)

    def test_changes_are_forbidden(self):
        self.assertIn('Never change a license level', SKILL.split('## 1.')[0])

    def test_clock_is_checked_before_deadlines(self):
        self.assertLess(SKILL.index('show ntp status'), SKILL.index('next_ack_deadline'))

    def test_in_use_is_not_compliance(self):
        self.assertIn('does not mean the license was bought', SKILL)
        self.assertIn('**Overdue**', SKILL)

    def test_related_skill_links_here(self):
        self.assertIn('`pyats-license-status`', (SKILLS / 'pyats-network/SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

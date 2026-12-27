"""The upgrade skill must only read, and never call a switch ready without a target (spec 303)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-upgrade-readiness/SKILL.md').read_text()


class UpgradeReadinessSkillTests(unittest.TestCase):
    def test_only_the_read_bundle_is_called(self):
        self.assertEqual(re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+) \'(.*)\'$', SKILL, re.M),
                         [('pyats_diagnostic_bundle', '{"device_name":"SW1","bundle":"upgrade"}')])

    def test_upgrade_actions_are_forbidden(self):
        warning = SKILL.split('## 1.')[0]
        for word in ('Never', 'install', 'commit', 'reload', 'boot settings'):
            self.assertIn(word, warning)

    def test_target_comes_from_release_notes(self):
        section = SKILL.split('## 1.')[1].split('## 2.')[0]
        self.assertIn('do not call it ready', section)
        self.assertIn('Never answer these from memory', section)

    def test_outage_and_manual_checks_are_stated(self):
        self.assertIn('Expect an outage', SKILL)
        self.assertIn('no reload is scheduled', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-platform-health'):
            self.assertIn('`pyats-upgrade-readiness`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

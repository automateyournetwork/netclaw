"""The stack skill must keep down ports visible and stay read-only (spec 294)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-stack-health/SKILL.md').read_text()


class StackHealthSkillTests(unittest.TestCase):
    def test_only_the_read_bundle_is_called(self):
        self.assertEqual(set(re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+)', SKILL)), {'pyats_diagnostic_bundle'})
        self.assertIn('"bundle":"stack"', SKILL)

    def test_disruptive_commands_are_named_as_forbidden(self):
        warning = SKILL.split('## 1.')[0]
        for word in ('Never', 'switchover', 'renumber', 'priority', 'reload'):
            self.assertIn(word, warning)

    def test_empty_port_summary_is_not_health(self):
        collect = SKILL.split('## 1.')[1].split('## 2.')[0]
        self.assertIn('`no_data`', collect)
        self.assertIn('`show switch detail`', collect)

    def test_standalone_is_a_separate_answer(self):
        self.assertIn('standalone, no stack redundancy', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-platform-health'):
            self.assertIn('`pyats-stack-health`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

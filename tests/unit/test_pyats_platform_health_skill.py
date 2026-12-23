"""The platform health skill must not let one power source hide a problem (spec 293)."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-platform-health/SKILL.md').read_text()


class PlatformHealthSkillTests(unittest.TestCase):
    def test_only_read_tools_are_called(self):
        tools = set(re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+)', SKILL))
        self.assertEqual(tools, {'pyats_diagnostic_bundle', 'pyats_run_show_command'})
        self.assertIn('"bundle":"platform_health"', SKILL)

    def test_power_uses_three_sources(self):
        power = SKILL.split('## 2.')[1].split('## 3.')[0]
        for command in ('show environment all', 'show environment power all', 'show environment fan'):
            self.assertIn(f'`{command}`', power)
        self.assertIn('no input power', power)

    def test_gaps_are_never_healthy(self):
        for state in ('failed', 'not_run', 'raw'):
            self.assertIn(f'`{state}`', SKILL.split('## 2.')[0])

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-health-check'):
            self.assertIn('`pyats-platform-health`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

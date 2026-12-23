"""The Guest Shell skill must check first, need approval and never enable anything (spec 304)."""
import ast
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-guest-shell/SKILL.md').read_text()
CALLS = [(name, json.loads(arguments)) for name, arguments in
         re.findall(r'''\$PYATS_MCP_SCRIPT" (pyats_\w+) '(.*)'$''', SKILL, re.M)]


class GuestShellSkillTests(unittest.TestCase):
    def test_state_is_read_before_the_script(self):
        self.assertEqual([name for name, _ in CALLS],
                         ['pyats_run_show_command', 'pyats_run_show_command', 'pyats_guestshell_run'])

    def test_example_script_is_valid_and_reads_only(self):
        script = CALLS[2][1]['script']
        ast.parse(script)
        self.assertEqual(re.findall(r'cli\("([^"]*)"\)', script), ['show clock'])

    def test_exact_text_needs_approval(self):
        self.assertIn('needs explicit approval of its exact text', SKILL.split('## 1.')[0])

    def test_enabling_and_other_apps_are_out_of_reach(self):
        self.assertIn('**separate approved change**', SKILL)
        self.assertIn('Never stop, remove or\n  reconfigure them', SKILL)

    def test_unknown_outcome_is_checked_before_a_repeat(self):
        self.assertIn('Check the device before you repeat it', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-eem'):
            self.assertIn('`pyats-guest-shell`', (SKILLS / name / 'SKILL.md').read_text(), name)


if __name__ == '__main__':
    unittest.main()

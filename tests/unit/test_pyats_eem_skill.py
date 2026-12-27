"""The EEM skill must stay evidence-only, approved and removable (spec 296)."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-eem/SKILL.md').read_text()
CALLS = re.findall(r'''\$PYATS_MCP_SCRIPT" (pyats_\w+) '(.*)'$''', SKILL, re.M)


class EemSkillTests(unittest.TestCase):
    def test_calls_are_valid_and_known(self):
        self.assertEqual([name for name, _ in CALLS],
                         ['pyats_diagnostic_bundle', 'pyats_configure_with_diff', 'pyats_configure_with_diff'])
        for _, arguments in CALLS:
            json.loads(arguments)

    def test_example_applet_is_bounded_and_only_reads(self):
        lines = json.loads(CALLS[1][1])['config_commands']
        text = '\n'.join(lines)
        self.assertTrue(lines[0].startswith('event manager applet NETCLAW-'))
        self.assertIn('maxrun', text)
        self.assertIn('ratelimit', text)
        self.assertNotIn(';', text)
        for command in re.findall(r'cli command "([^"]+)"', text):
            self.assertRegex(command, r'^(enable|show )')

    def test_applet_does_not_trigger_itself(self):
        text = '\n'.join(json.loads(CALLS[1][1])['config_commands'])
        pattern = re.search(r'pattern "([^"]+)"', text)[1]
        self.assertIsNone(re.search(pattern, re.search(r'syslog msg "([^"]+)"', text)[1]))

    def test_removal_names_the_added_applet(self):
        added = json.loads(CALLS[1][1])['config_commands'][0]
        self.assertEqual(json.loads(CALLS[2][1])['config_commands'], [f'no {added}'])

    def test_approval_comes_before_the_change(self):
        self.assertIn('needs explicit\napproval', SKILL.split('## 1.')[0].replace('**', ''))
        self.assertIn('registered, not proven', SKILL)

    def test_related_skill_links_here(self):
        self.assertIn('`pyats-eem`', (SKILLS / 'pyats-network/SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

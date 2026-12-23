"""The NETCONF skill must preview, apply the same change, and check before keeping (spec 298)."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-netconf/SKILL.md').read_text()
CALLS = [(name, json.loads(arguments)) for name, arguments in
         re.findall(r'''\$PYATS_MCP_SCRIPT" (pyats_\w+) '(.*)'$''', SKILL, re.M)]


class NetconfSkillTests(unittest.TestCase):
    def test_order_is_preview_apply_finish(self):
        self.assertEqual([name for name, _ in CALLS], [
            'pyats_netconf_change', 'pyats_netconf_change', 'pyats_netconf_finish', 'pyats_netconf_get'])
        self.assertNotIn('preview', CALLS[0][1])
        self.assertIs(CALLS[1][1]['preview'], False)

    def test_applied_change_is_the_previewed_one(self):
        self.assertEqual(CALLS[0][1]['config_xml'], CALLS[1][1]['config_xml'])

    def test_time_limit_leaves_room_for_checks(self):
        self.assertGreaterEqual(CALLS[1][1]['undo_after_seconds'], 120)

    def test_approval_and_check_come_first(self):
        self.assertIn('needs explicit approval', SKILL.split('## 1.')[0])
        self.assertLess(SKILL.index('Check what the change could have broken'), SKILL.index('"action":"keep"'))

    def test_effect_on_other_people_is_explained(self):
        self.assertIn('Edits that other\npeople or tools make in the meantime are lost', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-restconf'):
            self.assertIn('`pyats-netconf`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

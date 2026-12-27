"""The RESTCONF skill must keep reads small and changes narrow (spec 297)."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-restconf/SKILL.md').read_text()
CALLS = [(name, json.loads(arguments)) for name, arguments in
         re.findall(r'''\$PYATS_MCP_SCRIPT" (pyats_\w+) '(.*)'$''', SKILL, re.M)]


class RestconfSkillTests(unittest.TestCase):
    def test_reads_select_fields(self):
        self.assertEqual({name for name, _ in CALLS}, {'pyats_rest_request'})
        reads = [call for _, call in CALLS if call['method'] == 'GET']
        self.assertEqual(len(reads), 2)
        for call in reads:
            self.assertIn('?fields=', call['api_url'])

    def test_only_change_is_a_narrow_patch(self):
        changes = [call for _, call in CALLS if call['method'] != 'GET']
        self.assertEqual([call['method'] for call in changes], ['PATCH'])
        self.assertRegex(changes[0]['api_url'], r'/GigabitEthernet=[^/]+$')
        body = json.loads(changes[0]['payload'])['Cisco-IOS-XE-native:GigabitEthernet']
        self.assertEqual(set(body[0]), {'name', 'description'})

    def test_approval_and_forbidden_requests(self):
        self.assertIn('need explicit approval', SKILL.split('## 1.')[0])
        self.assertIn('**Never `PUT` or `DELETE` a container', SKILL)

    def test_certificate_checks_are_not_dropped_silently(self):
        section = SKILL.split('## 1.')[1].split('## 2.')[0]
        self.assertIn('Never turn checking off', section)
        self.assertLess(section.index('ca.pem'), section.index('verify: false'))

    def test_related_skill_links_here(self):
        self.assertIn('`pyats-restconf`', (SKILLS / 'pyats-network/SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

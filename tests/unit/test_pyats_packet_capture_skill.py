"""The capture skill must ask first, stay small and not over-read an empty result (spec 300)."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-packet-capture/SKILL.md').read_text()
CALLS = [(name, json.loads(arguments)) for name, arguments in
         re.findall(r'''\$PYATS_MCP_SCRIPT" (pyats_\w+) '(.*)'$''', SKILL, re.M)]


class PacketCaptureSkillTests(unittest.TestCase):
    def test_approval_comes_before_the_first_command(self):
        self.assertLess(SKILL.index('Get explicit approval first'), SKILL.index('```bash'))

    def test_examples_are_small_and_keep_headers_only(self):
        self.assertEqual([name for name, _ in CALLS], ['pyats_packet_capture'] * 2)
        for _, arguments in CALLS:
            self.assertLessEqual(arguments['seconds'], 60)
            self.assertLessEqual(arguments.get('packet_bytes', 128), 128)

    def test_empty_result_is_not_proof(self):
        self.assertIn('No packets is not proof that none were sent', SKILL)

    def test_other_captures_are_left_alone(self):
        self.assertIn('Do not remove a capture with another name', SKILL)

    def test_audit_leaves_packets_out(self):
        self.assertIn('Record it in GAIT without packet contents', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'packet-analysis', 'cml-packet-capture', 'gns3-packet-capture'):
            self.assertIn('pyats-packet-capture', (SKILLS / name / 'SKILL.md').read_text(), name)


if __name__ == '__main__':
    unittest.main()

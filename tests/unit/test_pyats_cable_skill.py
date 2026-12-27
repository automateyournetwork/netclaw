"""The cable skill must keep its approval, single-test and recovery rules (spec 292, US4)."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-cable-diagnostics/SKILL.md').read_text()


class CableSkillTests(unittest.TestCase):
    def calls(self):
        return [(tool, json.loads(args)) for tool, args in
                re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+) \'(\{.*?\})\'$', SKILL, re.M)]

    def test_steps_are_in_order(self):
        titles = ['Find the port', 'Read before testing', 'Ask before testing', 'Run one test', 'Confirm recovery']
        self.assertEqual(re.findall(r'^## \d\. (.+)$', SKILL, re.M), titles)

    def test_only_the_approved_step_can_start_a_test(self):
        tests = [args for _, args in self.calls() if args.get('run_test') or args.get('allow_link_disruption')]
        self.assertEqual(len(tests), 1)
        before, after = SKILL.split('## 4. Run one test')
        self.assertNotIn('"run_test":true', before)
        self.assertNotIn('"run_test":true', after.split('## 5.')[1])

    def test_stored_result_is_read_before_the_test(self):
        cable = [args for tool, args in self.calls() if tool == 'pyats_cable_diagnostics']
        self.assertNotIn('run_test', cable[0])

    def test_every_verdict_is_explained(self):
        for verdict in ('normal', 'open_at_port', 'fault', 'incomplete'):
            self.assertIn(f'| `{verdict}` |', SKILL)

    def test_recovery_and_audit_are_required(self):
        end = SKILL.split('## 5. Confirm recovery')[1]
        self.assertIn('spanning-tree', end)
        self.assertIn('gait_record_turn', end)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-troubleshoot'):
            self.assertIn('`pyats-cable-diagnostics`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

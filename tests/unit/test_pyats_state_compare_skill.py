"""The before/after skill must never present a gap as unchanged (spec 299)."""
from pathlib import Path
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / 'workspace/skills'
SKILL = (SKILLS / 'pyats-state-compare/SKILL.md').read_text()


class StateCompareSkillTests(unittest.TestCase):
    def test_calls_are_a_matching_pair(self):
        calls = re.findall(r'\$PYATS_MCP_SCRIPT" (pyats_\w+) \'(.*)\'$', SKILL, re.M)
        self.assertEqual([c[0] for c in calls], ['pyats_state_snapshot', 'pyats_state_compare'])
        before, after = (json.loads(c[1]) for c in calls)
        self.assertEqual((before['device_name'], before['name']), (after['device_name'], after['name']))
        self.assertTrue(1 <= len(before['features']) <= 8)

    def test_gaps_are_not_unchanged(self):
        self.assertIn('`unknown` is **not** `unchanged`', SKILL)
        self.assertIn('covers the chosen features only', SKILL)

    def test_errors_are_never_noise(self):
        self.assertIn('`error_counters_up` is never normal noise', SKILL)

    def test_related_skills_link_here(self):
        for name in ('pyats-network', 'pyats-config-mgmt', 'pyats-upgrade-readiness'):
            self.assertIn('`pyats-state-compare`', (SKILLS / name / 'SKILL.md').read_text())


if __name__ == '__main__':
    unittest.main()

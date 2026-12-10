"""Spec 210 T042: README #310 traceability table covers every roadmap row and every link resolves."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / 'README.md').read_text()
ROADMAP = (ROOT / 'docs/roadmap/issue-310/README.md').read_text()


def _rows(text, heading):
    section = text.split(heading, 1)[1]
    rows = []
    for line in section.splitlines():
        if line.startswith('| ') and not line.startswith('| Requirement') and not line.startswith('|---'):
            rows.append(line.split('|')[1].strip())
        elif rows and not line.startswith('|'):
            break
    return rows


def _table():
    return README.split('Issue #310 traceability</b>', 1)[1].split('</details>', 1)[0]


def test_every_roadmap_row_is_in_the_readme_table():
    expected = _rows(ROADMAP, '## Issue #310 traceability')
    got = _rows(_table(), '| Requirement')
    assert len(expected) == 21
    assert [r for r in expected if r not in got] == []


def test_every_row_links_evidence_and_every_link_resolves():
    table = _table()
    for line in table.splitlines():
        if line.startswith('| ') and not line.startswith(('| Requirement', '|---')):
            assert '](' in line.split('|')[3], line
    missing = []
    for target in re.findall(r'\]\(([^)]+)\)', table):
        if target.startswith('http'):
            continue
        path = target.split('#', 1)[0]
        if not (ROOT / path).exists():
            missing.append(target)
    assert missing == []


def test_readme_has_no_stale_r15_r17_future_claims():
    assert 'much later roadmap phase (R15-R17)' not in README
    assert 'arrive in R15-R17' not in README
    assert README.count('\n## Enterprise Security\n') == 0

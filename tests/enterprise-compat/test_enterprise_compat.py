"""Spec 236: qualification registry, coverage matrix, budget policy, read-only preview."""
import copy
import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ec', ROOT/'scripts/enterprise/enterprise-compat.py')
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)
REGISTRY = ec.load(ROOT, 'config/enterprise-qualifications.json')
BUDGETS = ec.load(ROOT, 'config/enterprise-budgets.json')


def test_shipped_files_are_valid():
    assert ec.validate_registry(REGISTRY, ROOT) == []
    assert ec.validate_budgets(BUDGETS) == []


def test_registry_rejects_unknown_state_missing_evidence_and_bad_paths():
    bad = copy.deepcopy(REGISTRY)
    bad['entries'][0]['state'] = 'WORKS_FINE'
    assert any('unknown state' in e for e in ec.validate_registry(bad, ROOT))
    bad = copy.deepcopy(REGISTRY)
    bad['entries'][0]['evidence'] = []
    assert any('needs evidence' in e for e in ec.validate_registry(bad, ROOT))
    bad = copy.deepcopy(REGISTRY)
    bad['entries'][0]['evidence'] = ['../outside.md']
    assert any('evidence not found' in e for e in ec.validate_registry(bad, ROOT))
    bad = copy.deepcopy(REGISTRY)
    bad['entries'].append(copy.deepcopy(bad['entries'][0]))
    assert any('duplicate id' in e for e in ec.validate_registry(bad, ROOT))


def test_unlisted_components_are_never_silently_omitted_or_overclaimed():
    rows = ec.build_matrix(['netbox-mcp', 'mystery-mcp'], ['skill-a', 'skill-b'], REGISTRY)
    ids = {r['id']: r for r in rows}
    assert ids['mcp:mystery-mcp']['state'] == 'NOT_QUALIFIED'
    assert ids['skill:skill-a']['state'] == 'NOT_QUALIFIED' and ids['skill:skill-b']['configured']
    assert ids['mcp:netbox-mcp']['state'] == 'PARTIALLY_SUPPORTED'
    assert ids['mcp:ise-mcp']['configured'] is False  # known but absent still listed
    assert ids['provider:microsoft-foundry-responses']['state'] == 'PARTIALLY_SUPPORTED'  # spec 246, live on x86_64
    assert sum(ec.summarize(rows).values()) == len(rows)


def test_budget_policy_checks():
    ok = dict(BUDGETS['default'])
    assert ec.check_budget(ok, BUDGETS) == []
    over = dict(ok, max_tool_calls=BUDGETS['ceilings']['max_tool_calls'] + 1)
    assert ec.check_budget(over, BUDGETS) == ['max_tool_calls']
    assert ec.check_budget({}, BUDGETS) == list(ec.BUDGET_KEYS)
    assert ec.check_budget(dict(ok, max_model_calls=True), BUDGETS) == ['max_model_calls']
    wired = dict(BUDGETS, enforced=True)
    assert ec.validate_budgets(wired)


def snapshot(root):
    return sorted((str(p.relative_to(root)), p.stat().st_mtime_ns, p.stat().st_size) for p in root.rglob('*'))


def test_preview_is_read_only(tmp_path):
    home = tmp_path/'oc'
    (home/'workspace/skills/s1').mkdir(parents=True)
    (home/'openclaw.json').write_text(json.dumps({'mcpServers': {'netbox-mcp': {}, 'other-mcp': {}}}))
    before = snapshot(home)
    report = ec.preview(home/'openclaw.json', REGISTRY, home/'workspace/skills')
    assert snapshot(home) == before
    assert report['files_written'] == 0
    assert 'mcp:other-mcp' in report['not_covered'] and 'skill:s1' in report['not_covered']
    assert 'mcp:netbox-mcp' not in report['not_covered']


def test_cli_exit_codes(tmp_path, capsys):
    assert ec.main(['validate']) == 0
    assert ec.main(['preview', '--config', str(tmp_path/'missing.json')]) == 1

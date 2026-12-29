"""Installation metadata, independent configuration and qualification, read-only preview."""
import importlib.util
import json
from pathlib import Path
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('compat282', ROOT / 'scripts/enterprise/enterprise-compat.py')
ec = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ec)
REGISTRY = ec.load(ROOT, 'config/enterprise-qualifications.json')


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


def skill(root, name):
    path = root / name / 'SKILL.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('unrelated-private-content')
    return path


def indexed(report):
    return {row['id']: row for row in report['rows']}


def test_empty_config_does_not_activate_the_product_catalog(tmp_path):
    report = ec.preview(write(tmp_path / 'empty.json', {}), REGISTRY)
    assert report['inventory_complete'] and report['not_covered'] == report['partial'] == []
    assert all(not r['configured'] and r['used'] is None and r['authorized'] is None for r in report['rows'])
    rows = indexed(report)
    for name in ('shared-agent-execution', 'multi-step-budgets', 'sub-agent-delegation',
                 'skills', 'memory', 'discovery', 'background-tasks', 'staged-adoption'):
        assert rows['capability:' + name]['state'] == 'PARTIALLY_SUPPORTED'
    assert rows['capability:code-mode']['state'] == 'NOT_IMPLEMENTED'
    assert all(row['regression_tests'] and row['qualification_records'] for row in rows.values())
    assert all(row['permissions'] and row['runtime_compat'] for row in rows.values())


def test_maps_are_unioned_without_importing_code_or_disclosing_input(tmp_path):
    hidden = 'unrelated-private-content'
    config = write(tmp_path / 'oc.json', {
        'mcpServers': {'team': {'command': hidden, 'args': [hidden], 'env': {'KEY': hidden}}},
        'mcp': {'servers': {'team': {'url': 'https://' + hidden, 'headers': {'token': hidden}},
                            'pyats-mcp': {'transport': 'stdio'}}},
        'mcp_servers': {'team': {'transport': 'sse', 'disabled': True}},
        'agents': {'list': [{'id': 'finance', 'mcpServers': {'team': {'command': hidden}},
                             'subagents': {'allowAgents': [hidden]}, 'model': 'anthropic/' + hidden}]},
        'plugins': {'entries': {'extension': {'enabled': False, 'config': {
            'mcp': {'servers': {'remote-iq': {'type': 'http', 'serverUrl': hidden}}}}}}},
        'integrations': {'existing': {'config': {'mcpServers': {'site-two': {'env': {'API': hidden}}}}}},
        'models': {'providers': {'local-model': {'apiKey': hidden}}},
        'auth': {'profiles': {hidden: {'provider': 'custom-api'}}},
        'sso': {'providers': [{'id': 'enterprise', 'kind': 'entra', 'secret': hidden}]},
        'capabilities': {'code-mode': True},
    })
    report = ec.preview(config, REGISTRY)
    rows = indexed(report)
    assert report['inventory_complete']
    assert ec.configured_servers(config) == ['pyats-mcp', 'remote-iq', 'site-two', 'team']
    assert report['mcp_instances'] == 7 and report['mcp_servers'] == 4
    instances = rows['mcp:team']['sources']
    assert len({instance['source'] for instance in instances}) == 4
    assert sorted(instance['transport'] for instance in instances) == ['local', 'local', 'remote', 'remote']
    assert sum(instance['disabled'] for instance in instances) == 1
    assert rows['mcp:remote-iq']['sources'][0]['disabled']
    assert 'capability:code-mode' in report['not_covered']
    for key in ('mcp:site-two', 'plugin:extension', 'agent:finance', 'integration:existing', 'provider:local-model',
                'provider:custom-api'):
        assert key in report['not_covered']
    for key in ('capability:sub-agent-delegation', 'provider:anthropic', 'auth:entra-sso', 'mcp:pyats-mcp'):
        assert key in report['partial']
    for output in (json.dumps(report), ec.to_markdown(report['rows'])):
        assert hidden not in output and str(tmp_path) not in output
        assert 'remote-iq' in output and 'pyats-mcp' in output


def test_explicit_trust_for_external_workspaces_and_duplicate_skill_names(tmp_path):
    home = tmp_path / 'oc'
    outside = tmp_path / 'private-workspace'
    skill(home / 'workspace/skills', 'default')
    skill(home / 'blue/skills', 'multi')
    skill(home / 'green/skills', 'multi')
    skill(home / 'extra', 'extraneous')
    skill(outside / 'skills', 'external')
    skill(tmp_path / 'library', 'standalone')
    cfg = write(home / 'openclaw.json', {
        'agents': {'defaults': {'workspace': '~/.openclaw/workspace'}, 'list': [
            {'id': 'one', 'workspace': 'blue'}, {'id': 'two', 'workspace': str(outside)}]},
        'workspaces': {'other': {'path': 'green'}},
        'skills': {'load': {'extraDirs': ['extra']}, 'entries': {'declared': {'enabled': False}}}})
    before = [(p, p.stat().st_mtime_ns) for p in tmp_path.rglob('*')]
    first = ec.preview(cfg, REGISTRY)
    assert not first['inventory_complete'] and 'skill:external' not in indexed(first)
    assert first['warnings'][0]['code'] == 'workspace_requires_explicit_root'
    report = ec.preview(cfg, REGISTRY, [tmp_path / 'library'], workspaces=[outside])
    rows = indexed(report)
    assert report['inventory_complete'] and report['skills'] == 6
    assert len(rows['skill:multi']['sources']) == 2
    assert rows['skill:declared']['sources'][0]['disabled']
    assert rows['skill:external']['configured'] and rows['skill:extraneous']['configured']
    assert rows['capability:skills']['configured']
    assert all(p.stat().st_mtime_ns == stamp for p, stamp in before)
    assert len(list(tmp_path.rglob('*'))) == len(before)
    assert 'unrelated-private-content' not in json.dumps(report)
    assert 'private-workspace' not in json.dumps(report)


def test_profile_and_assertions_cannot_create_configuration_or_authority(tmp_path):
    config = write(tmp_path / 'config.json', {})
    profile = write(tmp_path / 'runtime.json', {
        'model_profile': {'provider': 'microsoft-foundry', 'runtime_kind': 'openclaw', 'runtime_version': '2026.12.16'},
        'mcp': {'kind': 'subnet_summary', 'python': 'unrelated-private-content'},
        'pyats': {'credential_file': 'unrelated-private-content'}})
    inventory = write(tmp_path / 'input.json', {'components': [
        {'id': 'mcp:site-only', 'used': True, 'authorized': False, 'operations': ['read_summary']},
        {'id': 'capability:code-mode', 'authorized': True},
        {'id': 'mcp:pyats-mcp', 'used': False, 'operations': ['show_version']}]})
    report = ec.preview(config, REGISTRY, profiles=[profile], inventory=inventory)
    rows = indexed(report)
    assert not rows['mcp:site-only']['configured'] and rows['mcp:site-only']['authorized'] is False
    assert rows['capability:code-mode']['authorized'] and not rows['capability:code-mode']['configured']
    assert rows['mcp:pyats-mcp']['used'] is False and rows['mcp:pyats-mcp']['authorized'] is None
    assert rows['mcp:pyats-mcp']['operations'] == ['show_version']
    assert rows['mcp:pyats-mcp']['operation_coverage'] == 'NOT_VERIFIED'
    assert report['unverified_operations']['mcp:site-only'] == ['read_summary']
    assert report['not_covered'] == ['capability:code-mode', 'mcp:site-only']
    assert set(report['partial']) == {'runtime:openclaw-2026.12.16', 'provider:microsoft-foundry-responses',
                                      'mcp:subnet-calc-mcp', 'mcp:pyats-mcp'}
    assert 'unrelated-private-content' not in json.dumps(report)
    assert 'sources' not in REGISTRY['entries'][0]


@pytest.mark.parametrize('record', [
    {'id': 'mcp:server', 'authorized': 1}, {'id': 'skill:../secret'}, {'id': 'mcp:host', 'key': 'secret'},
    {'id': 'mcp:host', 'operations': ['https://secret']}, {'id': 'mcp:host', 'operations': 'secret'},
    {'id': 'mcp:host', 'used': 'false'}, {'id': 'mcp:host', 'configured': True},
])
def test_inventory_rejects_malformed_assertions(tmp_path, capsys, record):
    config = write(tmp_path / 'config.json', {})
    inventory = write(tmp_path / 'secret.json', {'components': [record]})
    assert ec.main(['matrix', '--config', str(config), '--inventory', str(inventory)]) == 1
    out = capsys.readouterr()
    assert not out.out and 'secret' not in out.err and str(tmp_path) not in out.err


def test_unsafe_sources_are_visible_as_incomplete_and_never_followed(tmp_path):
    skill(tmp_path / 'private', 'sensitive')
    home = tmp_path / 'home'
    cfg = write(home / 'config.json', {'agents': {'list': [{'id': 'a', 'workspace': '../private'}]},
                                      'mcpServers': {'a|secret': {}, 'https://secret': {}},
                                      'mcp': {'servers': []}, '$include': 'secret.json'})
    root = home / 'workspace/skills'
    root.mkdir(parents=True)
    (root / 'link').symlink_to(tmp_path / 'private/sensitive')
    (root / 'broken').mkdir()
    (root / 'broken/SKILL.md').symlink_to(tmp_path / 'private/sensitive/SKILL.md')
    (home / 'linked').symlink_to(tmp_path / 'private')
    report = ec.preview(cfg, REGISTRY, [home / 'linked', home / 'missing'])
    assert not report['inventory_complete']
    assert {w['code'] for w in report['warnings']} >= {'missing_skills_root', 'unreadable_skills_root',
        'identifier_omitted', 'skill_manifest_unverified', 'invalid_server_map', 'external_configuration_not_loaded',
        'skill_symlink_omitted', 'workspace_requires_explicit_root'}
    assert 'secret' not in json.dumps(report) and 'sensitive' not in json.dumps(report)


@pytest.mark.parametrize('mode', ['symlink', 'duplicate', 'oversize', 'nonfinite', 'fifo', 'invalid'])
def test_refuse_invalid_files_without_logging_values(tmp_path, capsys, mode):
    path = tmp_path / 'private-content'
    if mode == 'symlink':
        path.symlink_to(write(tmp_path / 'config', {}))
    elif mode == 'fifo':
        import os
        os.mkfifo(path)
    else:
        path.write_text({'duplicate': '{"mcpServers":{},"mcpServers":{}}', 'nonfinite': '{"key":NaN}',
                         'oversize': ' ' * (4 * 1024 * 1024) + '{}', 'invalid': 'private-content'}[mode])
    assert ec.main(['preview', '--config', str(path)]) == 1
    captured = capsys.readouterr()
    assert 'private-content' not in captured.err and str(tmp_path) not in captured.err and not captured.out


def test_explicit_template_matches_default_matrix(capsys):
    assert ec.main(['preview', '--config', str(ROOT / 'config/openclaw.json')]) == 0
    explicit = json.loads(capsys.readouterr().out)
    assert ec.main(['matrix', '--format', 'json']) == 0
    assert json.loads(capsys.readouterr().out) == explicit
    assert explicit['skills'] and explicit['mcp_instances']


def test_matrix_and_preview_share_signed_inputs_and_output(tmp_path, capsys):
    for name in ('enterprise-qualifications', 'enterprise-budgets'):
        # Tiny temporary registry with no file references for independent key checks.
        path = tmp_path / 'config' / (name + '.json')
        if 'qualifications' in name:
            write(path, {'schema_version': 1, 'entries': []})
        else:
            shutil.copyfile(ROOT / 'config' / path.name, path)
    key, pub = ec.keygen(tmp_path / 'keys')
    cfg = write(tmp_path / 'installation.json', {'mcpServers': {'custom': {'transport': 'sse'}}})
    argv = ['--root', str(tmp_path), '--config', str(cfg), '--format', 'json', '--require-signed', '--pubkey', str(pub)]
    assert ec.main(['preview', *argv]) == 1
    assert ec.main(['sign', '--root', str(tmp_path), '--key', str(key)]) == 0
    capsys.readouterr()
    assert ec.main(['matrix', *argv]) == 0
    report = json.loads(capsys.readouterr().out)
    assert ec.main(['preview', *argv]) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert report['not_covered'] == ['mcp:custom']
    write(tmp_path / 'config/enterprise-qualifications.json', {'schema_version': 1, 'entries': [], 'note': 'changed'})
    for command in ('validate', 'matrix', 'preview'):
        assert ec.main([command, *argv]) == 1
        assert not capsys.readouterr().out


def test_offline_baseline_is_visible_and_does_not_qualify_protected_agent_access(tmp_path):
    path = write(tmp_path/'inventory.json',{'mcpServers':{'baseline-mcp':{'command':'python3','transport':'stdio',
                               'env':{'NETCLAW_BASELINE_SNAPSHOT':'withheld-private-source.json'}}}})
    result = ec.preview(path,REGISTRY)
    rows = indexed(result)
    assert rows['mcp:baseline-mcp']['state']=='NOT_QUALIFIED'
    assert rows['capability:configuration-baseline']['configured']
    assert not rows['capability:configuration-baseline']['authorized']
    assert 'withheld-private-source' not in json.dumps(result)

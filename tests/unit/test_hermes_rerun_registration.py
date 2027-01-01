"""Spec 331 (issue #559): installer re-runs on an existing Hermes home."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('readiness_331', ROOT/'scripts/installer-readiness.py')
readiness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readiness)

OLD = {'command':'python3', 'args':['-u', 'old.py'], 'env':{'OLD_URL':'https://old.invalid/#x'}}
NEW = {'command':'npx', 'args':['new'], 'env':{'NEW_MODE':'true'}}


class Home:
    def __init__(self, path):
        self.config, self.sidecar, self.source = path/'config.yaml', path/'sidecar.yaml', path/'source.json'

    def run(self, **servers):
        self.source.write_text(json.dumps({'mcpServers':{k.replace('_', '-'):v for k, v in servers.items()}}))
        return subprocess.run([sys.executable, str(ROOT/'scripts/openclaw-to-hermes-mcp.py'), '--source', str(self.source),
            '--repo', str(ROOT), '--config', str(self.config), '--sidecar', str(self.sidecar)], capture_output=True, text=True)

    def servers(self):
        return yaml.safe_load(self.config.read_text())['mcp_servers']


@pytest.fixture
def home(tmp_path):
    return Home(tmp_path)


def test_rerun_registers_only_the_new_server(home):
    assert home.run(old=OLD).returncode == 0
    home.config.write_text('model: x\n'+home.config.read_text()+'\n# operator notes\ntools:\n  web: true\n# tail comment\n')
    before = home.config.read_text()
    result = home.run(old=OLD, new=NEW)
    assert result.returncode == 0, result.stderr
    after = home.config.read_text()
    assert list(home.servers()) == ['old', 'new']
    assert home.servers()['new'] == {**NEW, 'enabled':True}
    assert yaml.safe_load(after)['tools'] == {'web':True}
    # Taking the new entry back out gives the original file, so nothing else moved.
    start, end = after.index('  new:\n'), after.index('\n# operator notes')
    assert after[:start]+after[end:] == before
    assert not home.sidecar.exists()
    assert home.config.stat().st_mode & 0o777 == 0o600


def test_rerun_with_nothing_new_is_byte_identical(home):
    home.run(old=OLD, new=NEW)
    before = home.config.read_bytes()
    assert home.run(old=OLD, new=NEW).returncode == 0
    assert home.config.read_bytes() == before
    assert not home.sidecar.exists()


def test_changed_entry_is_kept_and_sent_to_the_sidecar(home):
    home.run(old=OLD)
    edited = home.config.read_text().replace('old.py', 'operator.py')
    home.config.write_text(edited)
    result = home.run(old={**OLD, 'env':{'OLD_URL':'fixture-secret'}}, new=NEW)
    assert result.returncode == 0
    assert home.servers()['old']['args'] == ['-u', 'operator.py']
    assert 'new' in home.servers()
    assert list(yaml.safe_load(home.sidecar.read_text())['mcp_servers']) == ['old']
    assert home.sidecar.stat().st_mode & 0o777 == 0o600
    assert '[WARN]' in result.stdout and 'old' in result.stdout
    assert 'fixture-secret' not in result.stdout+result.stderr


@pytest.mark.parametrize('indent', [2, 4])
def test_reformatted_but_equal_entries_are_not_reported(home, indent):
    """Hermes rewrites its config with its own quoting and indentation."""
    pad = ' '*indent
    home.config.write_text(f"mcp_servers:\n{pad}old:  # mine\n{pad}  command: python3\n{pad}  args:\n{pad}  - -u\n{pad}  - old.py\n"
                           f"{pad}  env:\n{pad}    OLD_URL: 'https://old.invalid/#x'\n{pad}  enabled: true\n")
    result = home.run(old=OLD, new=NEW)
    assert result.returncode == 0 and '[WARN]' not in result.stdout
    assert list(home.servers()) == ['old', 'new']
    assert f'\n{pad}new:\n' in home.config.read_text()
    assert not home.sidecar.exists()


@pytest.mark.parametrize('text', [
    'mcp_servers: {}\nkeep: 1\n', 'mcp_servers: {}  # none yet\nkeep: 1\n', 'mcp_servers:\nkeep: 1\n',
    'mcp_servers:  # mine\n\nkeep: 1\n', 'keep: 1\nmcp_servers: null', 'keep: 1\nmcp_servers:',
    'mcp_servers:\n  # theirs: later\nkeep: 1\n',
])
def test_empty_block_is_filled_without_a_duplicate_key(home, text):
    home.config.write_text(text)
    assert home.run(new=NEW).returncode == 0
    after = home.config.read_text()
    assert after.count('mcp_servers') == 1
    assert list(home.servers()) == ['new']
    assert yaml.safe_load(after)['keep'] == 1
    assert all(line.split('#')[1] in after for line in text.splitlines() if '#' in line)


def test_last_entry_block_scalar_quoted_name_and_crlf(home):
    home.config.write_bytes(b'mcp_servers:\r\n  "old":\r\n    note: |\r\n      text\r\n      # not a comment\r\nkeep: 1\r\n')
    before = home.config.read_bytes()
    assert home.run(new=NEW).returncode == 0
    assert home.servers()['old']['note'] == 'text\n# not a comment\n'
    assert list(home.servers()) == ['old', 'new']
    after = home.config.read_bytes()
    assert after.startswith(before[:-len(b'keep: 1\r\n')]) and after.endswith(b'keep: 1\r\n')


@pytest.mark.parametrize('text', [
    'mcp_servers: {old: {command: x}}\n', 'mcp_servers:\n- old\n', 'mcp_servers:\n  - old\n',
    'mcp_servers:\n  a: {}\nother: 1\nmcp_servers:\n  b: {}\n', 'mcp_servers:\n  a: {}\n  a: {}\n',
    'mcp_servers:\n\ta: {}\n', 'mcp_servers:\n    a: {}\n  b: {}\n', 'mcp_servers: &anchor\n  a: {}\n',
    'mcp_servers:\n  <<: *base\n', '{"mcp_servers": {"old": {}}}\n',
])
def test_unrecognized_shape_leaves_config_alone(home, text):
    home.config.write_text(text)
    result = home.run(new=NEW)
    assert result.returncode == 0
    assert home.config.read_text() == text
    assert list(yaml.safe_load(home.sidecar.read_text())['mcp_servers']) == ['new']
    assert '[WARN]' in result.stdout


def block_module(tmp_path, *names):
    """An import path on which the named modules cannot be imported."""
    for name in names:
        (tmp_path/(name+'.py')).write_text('raise ImportError("blocked by test")\n')
    return str(tmp_path)


def readiness_cli(tmp_path, config, components='nvd-cve', **env):
    home = tmp_path/'home'; home.mkdir()
    (home/'config.yaml').write_text(config)
    output = home/'readiness.json'
    clean = {k:v for k, v in os.environ.items() if k != 'NVD_API_KEY'}
    result = subprocess.run([sys.executable, str(ROOT/'scripts/installer-readiness.py'), '--runtime', 'hermes',
        '--runtime-root', str(home/'python-runtimes'), '--config', str(home/'config.yaml'), '--components', components,
        '--output', str(output)], capture_output=True, text=True, env={**clean, **env})
    return result, json.loads(output.read_text()) if output.is_file() else None


def test_readiness_reads_hermes_config_with_ruamel_only(tmp_path):
    pytest.importorskip('ruamel.yaml')
    blocked = tmp_path/'blocked'; blocked.mkdir()
    result, report = readiness_cli(tmp_path, 'mcp_servers: {}\n', PYTHONPATH=block_module(blocked, 'yaml'))
    assert report, result.stderr
    assert report['components'][0]['servers'][0]['discovery']['reason'] == 'not_registered'


@pytest.mark.parametrize('text', ['mcp_servers: [fixture-secret\n', '- a\n- b\n'])
def test_malformed_hermes_config_makes_no_claim(tmp_path, text):
    result, report = readiness_cli(tmp_path, text)
    assert result.returncode == 1 and report is None
    assert 'no readiness claim made' in result.stderr
    assert 'Traceback' not in result.stderr and 'fixture-secret' not in result.stderr


@pytest.mark.parametrize('runtime,system_has_yaml,hermes_has_yaml,expected', [
    ('hermes', True, True, 'python3'), ('hermes', False, True, 'hermes'),
    ('hermes', False, False, 'python3'), ('openclaw', False, True, 'python3'),
])
def test_installer_selects_an_interpreter_with_a_yaml_library(tmp_path, runtime, system_has_yaml, hermes_has_yaml, expected):
    bin_dir = tmp_path/'bin'; bin_dir.mkdir()
    def tool(path, text):
        path.write_text(text); path.chmod(0o755)
    tool(bin_dir/'python3', f'#!/bin/sh\nexit {0 if system_has_yaml else 1}\n')
    interpreter = tmp_path/'hermes-python'
    tool(interpreter, f'#!/bin/sh\nexit {0 if hermes_has_yaml else 1}\n')
    tool(bin_dir/'hermes', f'#!{interpreter}\n')
    text = (ROOT/'scripts/lib/install-steps.sh').read_text()
    functions = ''.join(text[text.index('\n'+name+'() {'):text.index('\n}\n', text.index('\n'+name+'() {'))+3]
                        for name in ('_hermes_interpreter', '_has_yaml', '_readiness_python'))
    result = subprocess.run(['bash', '-euc', functions+'\n_readiness_python'], capture_output=True, text=True,
                            env={'PATH':f'{bin_dir}:/usr/bin:/bin', 'RUNTIME':runtime})
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ('python3' if expected == 'python3' else str(interpreter))


def test_installer_runs_readiness_with_the_selected_interpreter():
    assert '"$(_readiness_python)" "$SCRIPT_DIR/installer-readiness.py"' in (ROOT/'scripts/install.sh').read_text()


def test_missing_nvd_key_is_configuration_required(monkeypatch, tmp_path):
    monkeypatch.setattr(readiness.launcher, 'resolve', lambda *a, **k: None)
    monkeypatch.setattr(readiness.probe, 'discover', lambda *a, **k: pytest.fail('launched without its key'))
    entry = {'command':sys.executable, 'args':[], 'env':{}}
    report = readiness.report(['nvd-cve'], set(), {}, {'nvd-cve-mcp':entry}, {'PATH':os.environ['PATH']},
                              tmp_path/'config.yaml', 'hermes', do_probe=True)
    row = report['components'][0]
    assert row['status'] == 'configuration_required'
    assert row['servers'][0]['discovery'] == {'status':'configuration_required', 'reason':'missing_credentials',
                                              'variables':['NVD_API_KEY']}


def test_nvd_key_is_described_as_required():
    catalog = json.loads((ROOT/'config/components/catalog.json').read_text())
    component = next(c for c in catalog['components'] if c['id'] == 'nvd-cve')
    field = next(f for f in component['settings'] if f['key'] == 'NVD_API_KEY')
    assert field['required'] == 'always'
    for path in ('config/components/catalog.json', 'ui/netclaw-visual/env-map.js', 'scripts/setup.sh'):
        text = (ROOT/path).read_text()
        assert 'optional but increases rate limits' not in text and 'just rate-limited' not in text

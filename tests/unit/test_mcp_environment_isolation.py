"""Offline fixtures for the component wrapper and one-shot MCP client."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load('component-launch')


@pytest.mark.parametrize('name', launcher.CONTRACT)
def test_every_component_has_explicit_scope(name, tmp_path, monkeypatch):
    policy = launcher.CONTRACT[name]
    allowed = set(policy['environment_keys'])
    assert set(policy.get('required_env', [])) <= allowed
    # Replace executables only, keeping provider policy and bridge behavior.
    monkeypatch.setitem(launcher.CONTRACT, name, {'servers': policy['servers'],
                         'command': sys.executable, 'environment_keys': list(allowed)})
    path = tmp_path / '.env'
    path.write_text('UNRELATED_TOKEN=sensitive\nPYTHONPATH=sensitive\nPATH=sensitive\n'
                    + ''.join(k + '=fixture\n' for k in allowed))
    env = dict(NETCLAW_RUNTIME_ENV=str(path), NETCLAW_RUNTIME_ROOT=str(tmp_path / 'runtimes'),
               PATH=os.defpath, AWS_SECRET_ACCESS_KEY='sensitive', NETCLAW_PASSWORD_OTHER='sensitive',
               NODE_OPTIONS='sensitive', HTTPS_PROXY='sensitive', PYTHONPATH='sensitive')
    _, child, _ = launcher.resolve(name, env=env)
    assert 'sensitive' not in child.values()
    assert all(child[k] == 'fixture' for k in allowed)
    assert child['PATH'] == os.defpath and child['PYTHON_DOTENV_DISABLED'] == '1'
    assert 'NETCLAW_RUNTIME_ENV' not in child


def test_undeclared_policy_fails_closed(monkeypatch):
    monkeypatch.setitem(launcher.CONTRACT, 'empty', {'servers': ['empty'], 'command': sys.executable})
    with pytest.raises(ValueError, match='policy'):
        launcher.resolve('empty', env={})


def test_pyats_derived_root_and_dynamic_credentials(tmp_path):
    root = tmp_path / 'runtimes'
    (tmp_path / '.env').write_text('PYATS_DEVICE_EDGE_ENABLE_PASSWORD=fixture\n'
                                   'PYATS_DEVICE_EDGE_SECRET=unrelated\nNETCLAW_CHANGE_ROOT=wrong\n')
    _, env, _ = launcher.resolve('pyats', env={'NETCLAW_RUNTIME_ROOT': str(root),
                                               'PYATS_DEVICE_EDGE_USERNAME': 'fixture'})
    assert env['PYATS_DEVICE_EDGE_ENABLE_PASSWORD'] == env['PYATS_DEVICE_EDGE_USERNAME'] == 'fixture'
    assert 'PYATS_DEVICE_EDGE_SECRET' not in env
    assert env['NETCLAW_CHANGE_ROOT'] == str(tmp_path / 'netclaw-changes')


def call(tmp_path, code, *options):
    server = tmp_path / 'test server.py'
    server.write_text(code)
    return subprocess.run([sys.executable, ROOT / 'scripts/mcp-call.py', *options,
                           shlex.join([sys.executable, str(server)]), '--list-tools'],
                          text=True, capture_output=True, timeout=10, env=dict(PATH=os.defpath,
                          HOME=str(tmp_path), PRIVATE_TOKEN='private-marker', ONLY_THIS='fixture'))


def test_custom_command_receives_only_named_value(tmp_path):
    result = call(tmp_path, """import json, os, sys
for line in sys.stdin:
    msg = json.loads(line)
    if 'id' in msg:
        print(json.dumps({'id': msg['id'], 'result': dict(os.environ)}), flush=True)
""", '--pass-env', 'ONLY_THIS')
    assert result.returncode == 0
    assert json.loads(result.stdout)['ONLY_THIS'] == 'fixture'
    assert 'private-marker' not in result.stdout + result.stderr


@pytest.mark.parametrize('payload', [{'error': {'message': 'private-marker'}},
                                     {'result': {'isError': True, 'content': ['private-marker']}}])
def test_private_failure_output_withheld(tmp_path, payload):
    result = call(tmp_path, f"""import json, sys
print('private-marker', file=sys.stderr, flush=True)
for line in sys.stdin:
    msg = json.loads(line)
    if 'id' in msg:
        reply = {{'result': {{}}}} if msg['id'] == 0 else {payload!r}
        print(json.dumps(dict(reply, id=msg['id'])), flush=True)
""")
    assert result.returncode != 0
    assert 'private-marker' not in result.stdout + result.stderr


def test_hermes_runtime_pointer_does_not_grant_companion_secrets():
    helper = load('openclaw-to-hermes-mcp')
    assert helper.companion_env({'NETCLAW_RUNTIME_ROOT': '/fixture', 'CML_URL': 'fixture'},
                                {'NETCLAW_HERMES_HUD_API_KEY': 'private', 'CML_VERIFY_SSL': 'true'}) == {'CML_VERIFY_SSL': 'true'}


def test_legacy_script_scoping_and_aliases():
    cli = load('mcp-call')
    source = {'ISE_MCP_SCRIPT': '/opt/ise.py', 'ISE_BASE': 'base', 'ISE_PASSWORD': 'fixture',
              'GITHUB_TOKEN': 'unrelated', 'PYTHONPATH': 'untrusted'}
    args = ['python3', '-u', '/opt/ise.py']
    clean = cli.direct_environment(launcher, args, source, {'PASSWORD': 'fixture'}, set())
    assert clean['ISE_BASE'] == 'base' and clean['PASSWORD'] == 'fixture'
    assert 'GITHUB_TOKEN' not in clean and 'PYTHONPATH' not in clean
    with pytest.raises(ValueError):
        cli.direct_environment(launcher, args, source, {'PYTHONPATH': 'untrusted'}, set())
    with pytest.raises(ValueError):
        cli.direct_environment(launcher, args, source, {}, {'GITHUB_TOKEN'})
    assert 'ISE_PASSWORD' not in cli.direct_environment(launcher, args + ['extra'], source, {}, set())


def test_managed_command_rejects_inline_executable_override():
    cmd = shlex.join(['PYATS_UPSTREAM_SCRIPT=private-marker', 'python3', str(ROOT / 'scripts/pyats-stdio.py')])
    result = subprocess.run([sys.executable, ROOT / 'scripts/mcp-call.py', cmd, '--list-tools'],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and 'private-marker' not in result.stdout + result.stderr


@pytest.mark.parametrize('runtime', ['openclaw', 'hermes'])
def test_readiness_probe_gets_selected_settings_only(tmp_path, monkeypatch, runtime):
    readiness = load('installer-readiness')
    captured = {}
    def check(*args):
        captured.update(args[2] if runtime == 'openclaw' else args[1])
        return {'status': 'verified'}
    monkeypatch.setattr(readiness, 'native_probe', check)
    monkeypatch.setattr(readiness.probe, 'discover', check)
    row = readiness.check_server('fixture', {'command': sys.executable, 'env': {'TOKEN': '${SERVICE_KEY}'}},
                                 'fixture', {}, {'SERVICE_KEY': 'selected', 'OTHER_KEY': 'private-marker'},
                                 tmp_path / 'config', runtime, True, 1)
    assert row['discovery']['status'] == 'verified'
    assert captured['TOKEN'] == 'selected'
    assert 'private-marker' not in captured.values()


def test_component_launch_commands_are_managed():
    cli = load('mcp-call')
    absolute = ['python3', str(ROOT / 'scripts/component-launch.py'), 'convergence-read']
    relative = ['python3', '-u', 'scripts/component-launch.py', 'netscaler', '--server', 'netscaler-mcp']
    assert cli.launcher_component(absolute, launcher) == ('convergence-read', None)
    assert cli.launcher_component(relative, launcher) == ('netscaler', 'netscaler-mcp')
    assert cli.launcher_component(['python3', '/tmp/component-launch.py', 'pyats'], launcher) is None


def test_hud_entry_points_keep_selected_runtime_settings():
    cli = load('mcp-call')
    rag = str(ROOT / 'mcp-servers/rag-mcp/rag_mcp_server.py')
    rag_env = cli.direct_environment(
        launcher, ['python3', '-u', rag],
        {'PATH': os.defpath, 'HOME': '/tmp', 'RAG_DATA_DIR': '/runtime/rag',
         'AWS_SECRET_ACCESS_KEY': 'private-marker'}, {}, set())
    assert rag_env['RAG_DATA_DIR'] == '/runtime/rag'
    assert 'AWS_SECRET_ACCESS_KEY' not in rag_env

    jev = str(ROOT / 'mcp-servers/jev-mcp/server.py')
    jev_env = cli.direct_environment(
        launcher, ['/opt/jev-venv/bin/python', jev, '--read-task-id', 'task-1'],
        {'PATH': os.defpath, 'HOME': '/tmp', 'JEV_DATA_DIR': '/runtime/jev',
         'PRIVATE_TOKEN': 'private-marker'}, {}, set())
    assert jev_env['JEV_DATA_DIR'] == '/runtime/jev'
    assert 'PRIVATE_TOKEN' not in jev_env

    pal = str(ROOT / 'mcp-servers/tavus-pal-mcp/server.py')
    pal_env = cli.direct_environment(
        launcher, ['/opt/pal/.venv/bin/python', '-u', pal],
        {'PATH': os.defpath, 'HOME': '/tmp', 'OPENCLAW_HOME': '/runtime/home',
         'PRIVATE_TOKEN': 'private-marker'}, {}, set())
    assert pal_env['OPENCLAW_HOME'] == '/runtime/home'
    assert 'PRIVATE_TOKEN' not in pal_env

    custom = cli.direct_environment(
        launcher, ['python3', '/opt/example/server.py'],
        {'PATH': os.defpath, 'HOME': '/tmp', 'JEV_DATA_DIR': '/runtime/jev',
         'RAG_DATA_DIR': '/runtime/rag'}, {}, set())
    assert 'JEV_DATA_DIR' not in custom and 'RAG_DATA_DIR' not in custom

"""Spec 210 T015: guided enterprise setup (contracts/setup-enterprise.md).

Runs the answers-file path end to end in a scratch HOME and checks: a valid protected Border and
provider configuration, no secret in any output, malformed secrets refused, idempotent re-runs,
the open-lab conflict, and the `setup.sh --enterprise --answers` entry point.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'scripts/enterprise-setup.py'
SECRET = 'S3cret-Value-For-Test-Only-0123456789'
PASSWORD = 'correct-horse-battery-staple-210'

pytest.importorskip('cryptography')


def private(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as out:
        out.write(text)
    return path


@pytest.fixture
def scratch(tmp_path):
    home = tmp_path / 'home'
    home.mkdir(mode=0o700)
    runtime = home / '.openclaw'
    runtime.mkdir(mode=0o700)
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TMPDIR')}
    env.update(HOME=str(home), OPENCLAW_STATE_DIR=str(runtime), NETCLAW_PYTHON=sys.executable,
               NETCLAW_UPGRADE_SNAPSHOTS=str(tmp_path / 'snapshots'))
    return tmp_path, home, runtime, env


def answers(tmp_path, home, runtime, **extra):
    secrets_dir = tmp_path / 'secrets'
    value = {
        'role': 'border', 'runtimeHome': str(runtime), 'borderHome': str(home / 'border'),
        'origin': 'https://netclaw.example.test:9443',
        'providers': [{'kind': 'oidc', 'id': 'keycloak', 'label': 'Keycloak', 'clientId': 'netclaw',
                       'issuer': 'https://idp.example.test/realms/r20a', 'allow': {'groups': ['staff']},
                       'secretFile': str(private(secrets_dir / 'kc.secret', '  ' + SECRET + '\n'))}],
        'admin': {'name': 'admin', 'displayName': 'Admin',
                  'passwordFile': str(private(secrets_dir / 'admin.pw', PASSWORD + '\n'))},
        'retention': {'days': 90}, 'hud': False,
    }
    value.update(extra)
    return private(tmp_path / 'answers.json', json.dumps(value))


def run(args, env, stdin=None):
    return subprocess.run([sys.executable, '-B', str(HELPER), *args], env=env, input=stdin,
                          capture_output=True, text=True, timeout=180)


def no_secret(*texts):
    for text in texts:
        assert SECRET not in text and PASSWORD not in text


def test_answers_run_builds_a_border_with_provider_admin_and_retention(scratch):
    tmp_path, home, runtime, env = scratch
    out = run(['run', '--answers', str(answers(tmp_path, home, runtime))], env)
    assert out.returncode == 0, out.stdout + out.stderr
    no_secret(out.stdout, out.stderr)
    border = home / 'border'
    assert stat.S_IMODE(border.stat().st_mode) == 0o700
    for rel in ('netclaw-hud/installation.json', 'netclaw-federation/protected-profile.json',
                'netclaw-hud/sso.json', 'netclaw-hud/sso/keycloak.secret', 'netclaw-hud/sso/grants.key',
                'netclaw-federation/retention.json', 'netclaw-federation/protected-owner.sqlite'):
        assert stat.S_IMODE((border / rel).stat().st_mode) == 0o600, rel
    sso = json.loads((border / 'netclaw-hud/sso.json').read_text())
    assert sso['loginOrigin'] == 'https://netclaw.example.test:9443'
    provider = sso['providers'][0]
    assert provider['clientSecretFile'] == str(border / 'netclaw-hud/sso/keycloak.secret')
    assert 'clientSecret' not in provider and SECRET not in json.dumps(sso)
    assert (border / 'netclaw-hud/sso/keycloak.secret').read_text() == SECRET   # trimmed
    result = json.loads(out.stdout)
    assert result['summary']['callbacks'] == {
        'keycloak': 'https://netclaw.example.test:9443/auth/sso/callback/keycloak'}
    # Spec 210 T053 (owner decision 2026-12-09: default on): the summary names named execution and its off-switch.
    assert any('named execution' in step and 'ADMIN-GUIDE.md' in step for step in result['summary']['next'])
    retention = json.loads((border / 'netclaw-federation/retention.json').read_text())
    assert set(retention['days'].values()) == {90}
    record = json.loads((runtime / 'netclaw-install.json').read_text())
    assert record['role'] == 'border' and record['multi_user'] is True
    assert record['border_home'] == str(border.resolve())


def test_rerun_is_idempotent(scratch):
    tmp_path, home, runtime, env = scratch
    file = answers(tmp_path, home, runtime)
    assert run(['run', '--answers', str(file)], env).returncode == 0
    border = home / 'border'
    before = {p: p.read_bytes() for p in border.rglob('*.json') if 'n2n' not in p.parts}
    second = run(['run', '--answers', str(file)], env)
    assert second.returncode == 0, second.stdout
    assert {'admin': 'exists'} in json.loads(second.stdout)['steps']
    after = {p: p.read_bytes() for p in border.rglob('*.json') if 'n2n' not in p.parts}
    changed = [str(p.relative_to(border)) for p in before if before[p] != after.get(p)]
    # retention.json is rewritten with identical content; nothing else may change.
    assert [c for c in changed if not c.endswith('retention.json')] == []


@pytest.mark.parametrize('value, code', [('', 'secret_empty'), ('   \n', 'secret_empty'),
                                         ('two words', 'secret_malformed'),
                                         ('line1\nline2', 'secret_malformed')])
def test_bad_secret_is_refused_without_echo(scratch, value, code):
    tmp_path, home, runtime, env = scratch
    border = home / 'border'
    assert run(['provision-border', '--home', str(border), '--origin', 'https://h.example.test'], env).returncode == 0
    out = run(['add-provider', '--home', str(border), '--kind', 'oidc', '--id', 'kc', '--label', 'KC',
               '--client-id', 'netclaw', '--issuer', 'https://idp.example.test/r', '--allow',
               '{"groups":["staff"]}', '--secret-stdin'], env, stdin=value)
    assert out.returncode == 2 and json.loads(out.stdout) == {'error': code}
    assert value.strip() == '' or value not in out.stdout + out.stderr
    assert not (border / 'netclaw-hud/sso/kc.secret').exists()
    assert not (border / 'netclaw-hud/sso.json').exists()


def test_secret_file_must_be_private(scratch):
    tmp_path, home, runtime, env = scratch
    file = answers(tmp_path, home, runtime)
    os.chmod(tmp_path / 'secrets/kc.secret', 0o644)
    out = run(['run', '--answers', str(file)], env)
    assert out.returncode == 2 and json.loads(out.stdout) == {'error': 'secret_file_not_private'}


def test_open_lab_conflict_is_refused(scratch):
    tmp_path, home, runtime, env = scratch
    border = home / 'border'
    private(border / 'netclaw-hud/protected-hud.json', json.dumps({'access': {'mode': 'open-lab'}}))
    os.chmod(border, 0o700)
    out = run(['provision-border', '--home', str(border), '--origin', 'https://h.example.test'], env)
    assert out.returncode == 2 and json.loads(out.stdout) == {'error': 'open_lab_conflict'}
    assert not (border / 'netclaw-hud/installation.json').exists()


def test_runtime_home_is_never_used_as_a_border_home(scratch):
    tmp_path, home, runtime, env = scratch
    private(runtime / 'openclaw.json', json.dumps({'gateway': {}}))
    out = run(['provision-border', '--home', str(runtime), '--origin', 'https://h.example.test'], env)
    assert out.returncode == 2 and json.loads(out.stdout) == {'error': 'border_home_in_use'}


def test_provider_steps_show_the_exact_callback(scratch):
    _, _, _, env = scratch
    for kind in ('entra', 'google', 'github', 'apple', 'oidc'):
        out = run(['steps', '--kind', kind, '--origin', 'https://netclaw.example.test', '--id', kind], env)
        result = json.loads(out.stdout)
        assert result['callback'] == f'https://netclaw.example.test/auth/sso/callback/{kind}'
        assert any(result['callback'] in step for step in result['steps']), kind


def test_entra_issuer_comes_from_tenant_and_github_ids_are_numeric(scratch):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import importlib.util
    spec = importlib.util.spec_from_file_location('enterprise_setup', HELPER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    reg = mod.provider_registration('entra', 'entra', 'Entra', 'client', tenant='0f0f0f0f-0000-4000-8000-000000000001')
    assert reg['issuer'] == 'https://login.microsoftonline.com/0f0f0f0f-0000-4000-8000-000000000001/v2.0'
    assert reg['allow'] == {'tenants': ['0f0f0f0f-0000-4000-8000-000000000001']}
    with pytest.raises(mod.SetupError):
        mod.provider_registration('entra', 'entra', 'Entra', 'client', tenant='not-a-guid')
    apple = mod.provider_registration('apple', 'apple', 'Apple', 'svc', key_id='ABCDEFGHIJ', team_id='0123456789')
    assert apple['allow'] == {'prelinked': True} and apple['jit'] is False


def test_setup_sh_enterprise_answers_entry_point(scratch):
    tmp_path, home, runtime, env = scratch
    file = answers(tmp_path, home, runtime)
    out = subprocess.run(['bash', str(ROOT / 'scripts/setup.sh'), '--enterprise', '--answers', str(file)],
                         env=env, capture_output=True, text=True, timeout=240)
    assert out.returncode == 0, out.stdout[-500:] + out.stderr[-500:]
    no_secret(out.stdout, out.stderr)
    assert (home / 'border/netclaw-hud/sso.json').exists()


def test_single_user_choice_changes_nothing(scratch):
    tmp_path, home, runtime, env = scratch
    file = private(tmp_path / 'single.json', json.dumps({'role': 'single-user', 'runtimeHome': str(runtime)}))
    out = run(['run', '--answers', str(file)], env)
    assert out.returncode == 0
    assert sorted(p.name for p in runtime.iterdir()) == []


@pytest.mark.skipif(not shutil.which('node') or not (ROOT / 'ui/netclaw-visual/node_modules').is_dir(),
                    reason='HUD dependencies not installed')
def test_written_sso_config_is_accepted_by_the_hud(scratch):
    tmp_path, home, runtime, env = scratch
    assert run(['run', '--answers', str(answers(tmp_path, home, runtime))], env).returncode == 0
    script = ("import { createSsoProvider } from " + json.dumps((ROOT / 'ui/netclaw-visual/src/hud-server/'
                                                                  'sso-providers.js').as_uri()) + ";"
              "import fs from 'node:fs'; const c=JSON.parse(fs.readFileSync(process.argv[1],'utf8'));"
              "for (const p of c.providers) createSsoProvider(p,{redirectUri:c.loginOrigin+'/auth/sso/callback/'+p.id});"
              "console.log('ok')")
    out = subprocess.run(['node', '--input-type=module', '-e', script, str(home / 'border/netclaw-hud/sso.json')],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and out.stdout.strip() == 'ok', out.stderr[-300:]

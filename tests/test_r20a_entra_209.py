"""Spec 209 T064: entra.py redirect URIs carry the local topologies' loopback ports; `redirects` is tenant-guarded."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = 'lobsternet.automateyournetwork.com'


@pytest.fixture
def entra(tmp_path, monkeypatch):
    monkeypatch.setenv('NETCLAW_ENTRA_STATE', str(tmp_path / 'state'))
    spec = importlib.util.spec_from_file_location('entra_209', ROOT / 'labs/cloud/r20a/entra.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_redirect_uris_include_the_exact_local_ports(entra):
    uris = entra.redirect_uris()
    for path in ('callback/entra', 'signed-out'):
        assert f'https://r20a-local.{BASE}:48461/auth/sso/{path}' in uris
        assert f'https://r20a-ha.{BASE}:48462/auth/sso/{path}' in uris
        for host in ('r20a-az', 'r20a-az-mr', 'r20a-mc'):
            assert f'https://{host}.{BASE}/auth/sso/{path}' in uris
    assert len(uris) == len(set(uris)) == 2 * (len(entra.HOSTS) + len(entra.PORTS))
    assert uris == sorted(uris)


def test_redirects_refuses_outside_the_recorded_tenant(entra, monkeypatch):
    calls = []
    monkeypatch.setattr(entra.subprocess, 'run', lambda cmd, **kw: calls.append(cmd) or
                        type('R', (), {'stdout': 'another-tenant\n', 'returncode': 0, 'stderr': ''})())
    entra.private(entra.STATE / 'tenant', 'x' * 36 + '\n')
    assert entra.main(['redirects']) == 1
    assert all(c[:3] == ['az', 'account', 'show'] for c in calls)      # no Graph call was made


def test_redirects_patches_the_app_keeping_its_other_web_settings(entra, monkeypatch, capsys):
    monkeypatch.setattr(entra, 'guard', lambda: 't')
    entra.private(entra.STATE / 'ids.json', {'app_object': 'app-fixture'})
    state = {'web': {'redirectUris': ['https://old.example/cb'], 'logoutUrl': 'https://keep.example/out'}}
    seen = []

    def graph(method, path, body=None, retries=1):
        seen.append((method, path, body))
        if method == 'PATCH':
            state['web'] = body['web']
            return None
        return {'web': state['web']}
    monkeypatch.setattr(entra, 'graph', graph)
    assert entra.main(['redirects']) == 0
    patch = next(b for m, _, b in seen if m == 'PATCH')
    assert patch['web']['logoutUrl'] == 'https://keep.example/out'
    assert patch['web']['redirectUris'] == entra.redirect_uris()
    out = json.loads(capsys.readouterr().out)
    assert out['missing'] == 0 and out['ports'] == ['48461', '48462']
    assert 'app-fixture' not in json.dumps(out)


def test_redirects_fails_when_the_tenant_did_not_take_them(entra, monkeypatch):
    monkeypatch.setattr(entra, 'guard', lambda: 't')
    entra.private(entra.STATE / 'ids.json', {'app_object': 'app-fixture'})
    monkeypatch.setattr(entra, 'graph', lambda method, path, body=None, retries=1: {'web': {'redirectUris': []}})
    assert entra.main(['redirects']) == 1


def test_membership_is_tenant_guarded(entra, monkeypatch):
    monkeypatch.setattr(entra.subprocess, 'run', lambda cmd, **kw:
                        type('R', (), {'stdout': 'another-tenant\n', 'returncode': 0, 'stderr': ''})())
    entra.private(entra.STATE / 'tenant', 'x' * 36 + '\n')
    assert entra.main(['membership', 'remove', 'member', 'r20a-operators']) == 1


def test_membership_remove_and_add_use_the_stored_ids(entra, monkeypatch, capsys):
    monkeypatch.setattr(entra, 'guard', lambda: 't')
    entra.private(entra.STATE / 'ids.json', {'users': {'member': 'u1'}, 'groups': {'r20a-operators': 'g1'}})
    seen = []
    monkeypatch.setattr(entra, 'graph', lambda method, path, body=None, retries=1: seen.append((method, path, body)))
    assert entra.main(['membership', 'remove', 'member', 'r20a-operators']) == 0
    assert entra.main(['membership', 'add', 'member', 'r20a-operators']) == 0
    assert seen[0][:2] == ('DELETE', '/groups/g1/members/u1/$ref')
    assert seen[1] == ('POST', '/directoryObjects/u1/checkMemberObjects', {'ids': ['g1']})
    assert seen[2][0] == 'POST' and seen[2][2]['@odata.id'].endswith('/directoryObjects/u1')
    assert 'u1' not in capsys.readouterr().out and 'g1' not in capsys.readouterr().out


def test_membership_add_is_idempotent_for_an_existing_member(entra, monkeypatch):
    # Graph answers an existing membership with Request_BadRequest, which graph() reports only by code.
    monkeypatch.setattr(entra, 'guard', lambda: 't')
    entra.private(entra.STATE / 'ids.json', {'users': {'member': 'u1'}, 'groups': {'r20a-operators': 'g1'}})
    seen = []

    def graph(method, path, body=None, retries=1):
        seen.append(path)
        if path.endswith('checkMemberObjects'):
            return {'value': ['g1']}
        raise entra.EntraError('rest --method failed (Request_BadRequest)')
    monkeypatch.setattr(entra, 'graph', graph)
    assert entra.main(['membership', 'add', 'member', 'r20a-operators']) == 0
    assert seen == ['/directoryObjects/u1/checkMemberObjects']


def test_membership_refuses_objects_outside_r20a(entra, monkeypatch):
    monkeypatch.setattr(entra, 'guard', lambda: 't')
    entra.private(entra.STATE / 'ids.json', {'users': {'member': 'u1'}, 'groups': {'r20a-operators': 'g1'}})
    monkeypatch.setattr(entra, 'graph', lambda *a, **k: pytest.fail('no Graph call for an unknown group'))
    assert entra.main(['membership', 'remove', 'member', 'some-real-group']) == 1


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-q']))

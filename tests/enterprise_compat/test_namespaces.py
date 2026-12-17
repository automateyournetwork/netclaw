"""Spec 241: per-user memory and discovery namespaces isolate users and fail closed."""
import importlib
import os
from pathlib import Path
import sys
import types
import uuid
import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'mcp-servers/protocol-mcp/bgp/federation'
if 'entpkg' not in sys.modules:
    pkg = types.ModuleType('entpkg')
    pkg.__path__ = [str(PKG)]
    sys.modules['entpkg'] = pkg
sh = importlib.import_module('entpkg.enterprise_shared')
ns = importlib.import_module('entpkg.enterprise_namespace')

TOOLS = {'pyats_run_show_command', 'netbox_get_object_by_id', 'subnet_calculator'}
DEVICES = {'r1', 'r2', 'r3'}
LIMITS = dict(max_model_calls=4, max_input_tokens=1000, max_output_tokens=1000, max_tool_calls=4,
              max_wall_seconds=60, max_output_bytes=10000, max_devices=2)


def who():
    return {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'x', 'roles': ['operator']}


@pytest.fixture
def env(tmp_path):
    owner = who()
    auth = sh.SharedAgentAuthority(owner, tool_universe=TOOLS, device_universe=DEVICES)
    mem = ns.NamespacedMemory(tmp_path / 'mem')
    return auth, owner, mem


def session(auth, owner, user, tools=('subnet_calculator',), devices=('r1',)):
    gid = auth.grant(owner, agent_id='a', grantee=user, tools=list(tools), devices=list(devices), limits=LIMITS, ttl_ms=60000)
    return auth.open_session(user, gid)


def code(fn, *a, **k):
    with pytest.raises(ns.NamespaceError) as e:
        fn(*a, **k)
    return e.value.code


def test_users_cannot_see_each_other(env):
    auth, owner, mem = env
    a, b = who(), who()
    ma, mb = ns.SessionMemory(mem, session(auth, owner, a)), ns.SessionMemory(mem, session(auth, owner, b))
    ma.put('note', {'secret': 'alpha'})
    assert code(mb.get, 'note') == 'not_found'
    assert mb.keys() == [] and ma.keys() == ['note']
    mb.put('note', {'secret': 'beta'})
    assert ma.get('note') == {'secret': 'alpha'} and mb.get('note') == {'secret': 'beta'}


def test_keys_cannot_escape_the_namespace(env):
    auth, owner, mem = env
    m = ns.SessionMemory(mem, session(auth, owner, who()))
    for bad in ('../x', '..', 'a/b', '/etc/passwd', '.hidden', '', 'x' * 101, None, 5):
        assert code(m.put, bad, 1) == 'invalid_key'
        assert code(m.get, bad) == 'invalid_key'


def test_principal_must_be_a_hash(env):
    _, _, mem = env
    for bad in ('../x', 'ZZ', '', None, 'a' * 31):
        assert code(mem.get, bad, 'k') == 'invalid_principal'


def test_symlink_is_refused(env, tmp_path):
    auth, owner, mem = env
    user = who()
    s = session(auth, owner, user)
    m = ns.SessionMemory(mem, s)
    m.put('k', 1)
    target = tmp_path / 'outside.json'
    target.write_text('{"x":1}')
    link = tmp_path / 'mem' / s.grant.grantee / 'evil.json'
    os.symlink(target, link)
    assert code(m.get, 'evil') == 'not_found'
    assert 'evil' not in m.keys()


def test_value_limits(env):
    auth, owner, mem = env
    m = ns.SessionMemory(mem, session(auth, owner, who()))
    assert code(m.put, 'big', 'x' * (64 * 1024 + 1)) == 'value_too_large'
    assert code(m.put, 'bad', {1, 2}) == 'invalid_value'
    assert code(m.put, 'nan', float('nan')) == 'invalid_value'
    small = ns.NamespacedMemory(mem._root.parent / 'small', max_keys=2)
    p = 'a' * 32
    small.put(p, 'one', 1); small.put(p, 'two', 2); small.put(p, 'one', 3)   # overwrite is fine
    assert code(small.put, p, 'three', 3) == 'namespace_full'


def test_permissions_are_private(env):
    auth, owner, mem = env
    s = session(auth, owner, who())
    ns.SessionMemory(mem, s).put('k', 1)
    d = mem._root / s.grant.grantee
    assert oct(d.stat().st_mode & 0o777) == '0o700'
    assert oct((d / 'k.json').stat().st_mode & 0o777) == '0o600'


def test_revoked_session_cannot_touch_memory(env):
    auth, owner, mem = env
    user = who()
    s = session(auth, owner, user)
    m = ns.SessionMemory(mem, s)
    m.put('k', 1)
    auth.revoke(owner, s.grant.grant_id)
    assert code(m.get, 'k') == 'session_not_live'
    assert code(m.put, 'k', 2) == 'session_not_live'


def test_purge_removes_only_that_user(env):
    auth, owner, mem = env
    a, b = who(), who()
    sa, sb = session(auth, owner, a), session(auth, owner, b)
    ma, mb = ns.SessionMemory(mem, sa), ns.SessionMemory(mem, sb)
    ma.put('one', 1); ma.put('two', 2); mb.put('one', 9)
    assert mem.purge(sa.grant.grantee) == 2
    assert mem.keys(sa.grant.grantee) == [] and mb.get('one') == 9
    assert mem.purge(sa.grant.grantee) == 0


def test_discovery_is_scoped_and_leaves_no_hint(env):
    auth, owner, _ = env
    catalog = [{'tool': t, 'description': 'd'} for t in sorted(TOOLS)] + [{'device': d} for d in sorted(DEVICES)] + ['junk', {'x': 1}]
    s = session(auth, owner, who(), tools=['subnet_calculator', 'pyats_run_show_command'], devices=['r1'])
    seen = ns.discover(s, catalog)
    assert {e.get('tool') or e.get('device') for e in seen} == {'subnet_calculator', 'pyats_run_show_command', 'r1'}
    assert 'netbox_get_object_by_id' not in repr(seen) and 'r3' not in repr(seen)
    seen[0]['description'] = 'mutated'
    assert catalog[0]['description'] == 'd'                    # copies, not the catalog itself


def test_discovery_empty_after_revoke_or_close(env):
    auth, owner, _ = env
    catalog = [{'tool': 'subnet_calculator'}]
    s = session(auth, owner, who())
    assert ns.discover(s, catalog)
    auth.revoke(owner, s.grant.grant_id)
    assert ns.discover(s, catalog) == []
    s2 = session(auth, owner, who())
    s2.close()
    assert ns.discover(s2, catalog) == []

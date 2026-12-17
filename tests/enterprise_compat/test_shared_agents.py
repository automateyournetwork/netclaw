"""Spec 240: shared-agent grants fail closed, isolate users, cascade revocation and keep a verifiable audit."""
import importlib
from pathlib import Path
import sys
import threading
import types
import uuid
import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'mcp-servers/protocol-mcp/bgp/federation'
if 'entpkg' not in sys.modules:   # load the two stdlib modules without the heavy bgp package inits
    pkg = types.ModuleType('entpkg')
    pkg.__path__ = [str(PKG)]
    sys.modules['entpkg'] = pkg
sh = importlib.import_module('entpkg.enterprise_shared')
eb = importlib.import_module('entpkg.enterprise_budget')

TOOLS = {'pyats_run_show_command', 'netbox_get_object_by_id', 'subnet_calculator'}
DEVICES = {'r1', 'r2', 'r3'}
LIMITS = dict(max_model_calls=4, max_input_tokens=1000, max_output_tokens=1000, max_tool_calls=4,
              max_wall_seconds=60, max_output_bytes=10000, max_devices=2)


def who(issuer='local'):
    return {'issuer': issuer, 'subject': str(uuid.uuid4()), 'display_name': 'x', 'roles': ['operator']}


class Clock:
    t = 1_000_000

    def __call__(self):
        return self.t


@pytest.fixture
def env():
    clock, owner = Clock(), who()
    auth = sh.SharedAgentAuthority(owner, tool_universe=TOOLS, device_universe=DEVICES, clock_ms=clock)
    return auth, owner, clock


def grant(auth, owner, user, **over):
    args = dict(agent_id='agent-a', grantee=user, tools=['subnet_calculator', 'pyats_run_show_command'],
                devices=['r1', 'r2'], limits=LIMITS, ttl_ms=60_000)
    args.update(over)
    return auth.grant(owner, **args)


def code(fn, *a, **k):
    with pytest.raises(sh.SharedError) as e:
        fn(*a, **k)
    return e.value.code


def test_non_owner_cannot_grant_or_revoke(env):
    auth, owner, _ = env
    user, other = who(), who()
    assert code(auth.grant, other, agent_id='a', grantee=user, tools=['subnet_calculator'], devices=['r1'],
                limits=LIMITS, ttl_ms=1000) == 'owner_only'
    gid = grant(auth, owner, user)
    assert code(auth.revoke, user, gid) == 'owner_only'


def test_grant_scope_is_bounded(env):
    auth, owner, _ = env
    user = who()
    assert code(grant, auth, owner, user, tools=['rm_rf']) == 'scope_outside_universe'
    assert code(grant, auth, owner, user, devices=['core-secret']) == 'scope_outside_universe'
    assert code(grant, auth, owner, user, tools=[]) == 'invalid_scope'
    assert code(grant, auth, owner, user, ttl_ms=10**12) == 'ttl_invalid'
    assert code(grant, auth, owner, user, limits={'max_tool_calls': 1}) == 'budget_invalid'
    assert code(grant, auth, owner, owner) == 'grantee_is_owner'


def test_grantee_only_and_no_probing(env):
    auth, owner, _ = env
    a, b = who(), who()
    gid = grant(auth, owner, a)
    assert code(auth.open_session, b, gid) == 'unknown_grant'
    assert code(auth.open_session, b, str(uuid.uuid4())) == 'unknown_grant'   # identical to a real id
    assert code(auth.open_session, {'issuer': 'x', 'subject': 'y'}, gid) == 'invalid_principal'


def test_tool_device_and_budget_enforced(env):
    auth, owner, _ = env
    user = who()
    s = auth.open_session(user, grant(auth, owner, user))
    s.authorize_tool('subnet_calculator', 'r1')
    assert code(s.authorize_tool, 'netbox_get_object_by_id', 'r1') == 'tool_not_granted'
    assert code(s.authorize_tool, 'subnet_calculator', 'r3') == 'device_not_granted'
    s.authorize_tool('subnet_calculator', 'r2')
    s.authorize_tool('subnet_calculator', 'r1')
    s.authorize_tool('subnet_calculator', 'r2')
    assert code(s.authorize_tool, 'subnet_calculator', 'r1') == 'tool_calls_exceeded'
    assert code(s.authorize_tool, 'subnet_calculator', 'r1') == 'tool_calls_exceeded'   # latched


def test_expiry(env):
    auth, owner, clock = env
    user = who()
    s = auth.open_session(user, grant(auth, owner, user, ttl_ms=1000))
    s.authorize_tool('subnet_calculator', 'r1')
    clock.t += 1000
    assert code(s.authorize_tool, 'subnet_calculator', 'r1') == 'grant_expired'
    assert code(auth.open_session, user, s.grant.grant_id) == 'grant_expired'


def test_revocation_stops_session_and_all_descendants(env):
    auth, owner, _ = env
    user = who()
    gid = grant(auth, owner, user)
    root = auth.open_session(user, gid)
    child = root.spawn(['subnet_calculator'], ['r1'])
    grandchild = child.spawn(['subnet_calculator'], ['r1'])
    grandchild.authorize_tool('subnet_calculator', 'r1')
    auth.revoke(owner, gid)
    for s in (root, child, grandchild):
        assert code(s.authorize_tool, 'subnet_calculator', 'r1') == 'grant_revoked'
        assert code(s.charge_model, 1, 1) == 'grant_revoked'
    assert code(root.spawn, ['subnet_calculator'], ['r1']) == 'grant_revoked'
    assert code(auth.open_session, user, gid) == 'grant_revoked'


def test_revoking_one_user_does_not_touch_another(env):
    auth, owner, _ = env
    a, b = who(), who()
    ga, gb = grant(auth, owner, a), grant(auth, owner, b)
    sa, sb = auth.open_session(a, ga), auth.open_session(b, gb)
    auth.revoke(owner, ga)
    assert code(sa.authorize_tool, 'subnet_calculator', 'r1') == 'grant_revoked'
    sb.authorize_tool('subnet_calculator', 'r1')


def test_child_cannot_exceed_parent(env):
    auth, owner, _ = env
    user = who()
    root = auth.open_session(user, grant(auth, owner, user))
    assert code(root.spawn, ['netbox_get_object_by_id'], ['r1']) == 'child_scope_exceeds_parent'
    assert code(root.spawn, ['subnet_calculator'], ['r3']) == 'child_scope_exceeds_parent'
    child = root.spawn(['subnet_calculator'], ['r1'], {'max_tool_calls': 99})   # capped to the parent's remainder
    for _ in range(4):
        child.authorize_tool('subnet_calculator', 'r1')
    assert code(child.authorize_tool, 'subnet_calculator', 'r1') == 'tool_calls_exceeded'
    assert code(root.authorize_tool, 'subnet_calculator', 'r1') == 'tool_calls_exceeded'   # child spend came out of the parent


def test_depth_limit_and_close(env):
    auth, owner, _ = env
    user = who()
    node = auth.open_session(user, grant(auth, owner, user))
    root = node
    for _ in range(sh.MAX_DEPTH):
        node = node.spawn(['subnet_calculator'], ['r1'])
    assert code(node.spawn, ['subnet_calculator'], ['r1']) == 'depth_exceeded'
    root.close()
    assert code(node.authorize_tool, 'subnet_calculator', 'r1') == 'session_closed'


def test_audit_links_everything_and_detects_tampering(env):
    auth, owner, _ = env
    user = who()
    gid = grant(auth, owner, user)
    root = auth.open_session(user, gid)
    child = root.spawn(['subnet_calculator'], ['r1'])
    child.authorize_tool('subnet_calculator', 'r1')
    code(child.authorize_tool, 'subnet_calculator', 'r3')
    recs = auth.audit.records()
    assert sh.AuditLog.verify(recs)
    allowed = [r for r in recs if r.get('tool') == 'subnet_calculator' and r['decision'] == 'allow'][0]
    assert allowed['grant'] == gid and allowed['session'] == child.session_id and allowed['parent'] == root.session_id
    assert allowed['principal'] == sh.principal_key(user)
    assert any(r['decision'] == 'deny' and r['code'] == 'device_not_granted' for r in recs)
    forged = [dict(r) for r in recs]
    assert forged[-1]['decision'] == 'deny'
    forged[-1]['decision'] = 'allow'
    assert not sh.AuditLog.verify(forged)
    assert not sh.AuditLog.verify(recs[:1] + recs[2:])           # dropped record
    assert not sh.AuditLog.verify(list(reversed(recs)))


def test_audit_never_contains_values(env):
    auth, owner, _ = env
    user = who()
    s = auth.open_session(user, grant(auth, owner, user))
    code(s.authorize_tool, 'SECRET-ARGUMENT-VALUE', 'r1')
    assert 'SECRET-ARGUMENT-VALUE' not in repr(auth.audit.records())


def test_concurrent_users_are_isolated(env):
    auth, owner, _ = env
    users = [who() for _ in range(8)]
    sessions = [auth.open_session(u, grant(auth, owner, u)) for u in users]
    results = {}

    def work(i, s):
        ok = denied = 0
        for _ in range(10):
            try:
                s.authorize_tool('subnet_calculator', 'r1')
                ok += 1
            except sh.SharedError:
                denied += 1
        results[i] = (ok, denied)

    threads = [threading.Thread(target=work, args=(i, s)) for i, s in enumerate(sessions)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert all(r == (4, 6) for r in results.values())   # each user has exactly its own 4 calls
    assert sh.AuditLog.verify(auth.audit.records())
    assert len({r['principal'] for r in auth.audit.records() if r.get('tool')}) == 8


def test_principal_key_is_stable_and_issuer_scoped():
    a = who()
    assert sh.principal_key(a) == sh.principal_key(dict(a, display_name='renamed'))
    assert sh.principal_key(a) != sh.principal_key(dict(a, issuer='entra'))

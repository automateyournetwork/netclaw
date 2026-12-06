"""Quorum identity state machine. Actual three-voter qualification is separate."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from bgp.federation.ha.authority import Authority
from bgp.federation.ha.config import HAError, Manifest, sign_manifest, verify_manifest
from bgp.federation.ha.identity import GroupIdentity, IDLE_MS, RECOVERY_MS
from bgp.federation.protected_contract import key_id
from test_ha_authority_179 import MemoryStore
from test_ha_contract_179 import manifest_fixture

OWNER = 'fixture-owner-password-202'
ENGINEER = 'fixture-engineer-password-202'
REPLACEMENT = 'fixture-replacement-password-202'


def cluster():
    value, cert, key = manifest_fixture()
    value['identity_policy'] = 'named-local-v1'
    manifest = verify_manifest(sign_manifest(value, key), cert, expected_key_id=key_id(cert))
    store = MemoryStore()
    nodes = [Authority(store, manifest, node['node_id']) for node in manifest.nodes]
    clock = [1_000_000]
    group = [GroupIdentity(node, member['installation_id'], current=lambda: None, clock_ms=lambda: clock[0])
             for node, member in zip(nodes, manifest.nodes)]
    nodes[0].bootstrap(create=True)
    nodes[0].campaign()
    return store, nodes, group, clock


def configured():
    store, nodes, group, clock = cluster()
    owner = group[0].bootstrap('owner', 'Engineer', OWNER)
    session = group[0].authenticate('owner', OWNER)
    assert session['principal'] == owner
    account = group[0].administer(session['cookie'], 'add', name='reader', display='Engineer', password=ENGINEER)
    return store, nodes, group, clock, session, account


def test_signed_group_policy_and_node_installation_are_required():
    value, cert, key = manifest_fixture()
    value['identity_policy'] = 'named-local-v1'
    unsigned = Manifest(value)
    def construct(manifest, installation):
        authority = Authority(MemoryStore(), manifest, value['nodes'][0]['node_id'])
        return GroupIdentity(authority, installation, current=lambda: None)
    with pytest.raises(HAError, match='signed_identity_policy_required'):
        construct(unsigned, value['nodes'][0]['installation_id'])
    signed = verify_manifest(sign_manifest(value, key), cert, expected_key_id=key_id(cert))
    with pytest.raises(HAError, match='identity_mismatch'):
        construct(signed, value['nodes'][1]['installation_id'])
    del value['identity_policy']
    lab = verify_manifest(sign_manifest(value, key), cert, expected_key_id=key_id(cert))
    with pytest.raises(HAError, match='signed_identity_policy_required'):
        construct(lab, value['nodes'][0]['installation_id'])


def test_group_accounts_are_stable_and_sessions_are_node_scoped_across_failover():
    store, nodes, group, _, owner, account = configured()
    login = group[1].authenticate('reader', ENGINEER)
    assert login['principal'] == account and account['roles'] == ['operator']
    assert account['subject'] == login['reference_subject'] != owner['reference_subject']
    with pytest.raises(HAError, match='invalid_session'):
        group[0].session(login['cookie'])
    with pytest.raises(HAError, match='administrator_required'):
        group[1].administer(login['cookie'], 'revoke', name='owner')
    store.revoke_lease('123')
    with pytest.raises(HAError, match='authority_unavailable'):
        group[1].session(login['cookie'])
    nodes[2].campaign()
    assert group[1].session(login['cookie'])['csrf_token'] == login['csrf_token']
    assert group[2].authenticate('reader', ENGINEER)['principal'] == account
    context = {k: login[k] for k in ('auth_generation', 'session_hash', 'principal')}
    with pytest.raises(HAError, match='invalid_session'):
        with group[1].authorize(context) as principal:
            assert principal == account
            group[0].administer(owner['cookie'], 'disable', name='reader')
    assert group[0].session(owner['cookie'])['principal']['roles'] == ['owner']
    with pytest.raises(HAError, match='login_refused'):
        group[2].authenticate('reader', ENGINEER)
    assert store.read('control')[0]['decision_count'] == 0


def test_throttling_timing_and_quorum_are_enforced_group_wide():
    store, _, group, clock, owner, _ = configured()
    before = store.mutations
    store.available = False
    for operation in (lambda: group[1].authenticate('reader', ENGINEER),
                      lambda: group[0].session(owner['cookie']),
                      lambda: group[2].open_recovery('casey', 'x' * 43, 'Incident-202')):
        with pytest.raises(HAError, match='no_quorum'):
            operation()
    assert store.mutations == before
    store.available = True
    for index in range(5):
        with pytest.raises(HAError, match='login_refused'):
            group[index % 3].authenticate('reader', 'incorrect')
    with pytest.raises(HAError, match='login_refused'):
        group[1].authenticate('reader', ENGINEER)
    clock[0] += 60_000
    login = group[1].authenticate('reader', ENGINEER)
    clock[0] += IDLE_MS - 1
    group[1].session(login['cookie'])
    clock[0] += IDLE_MS
    with pytest.raises(HAError, match='invalid_session'):
        group[1].session(login['cookie'])


def test_restricted_policy_one_use_recovery_replay_and_rotation():
    store, _, group, clock, owner, _ = configured()
    factor = group[0].administer(owner['cookie'], 'enroll-custodian', name='casey')['factor']
    grant = group[2].open_recovery('casey', factor, 'Incident-202')['grant']
    with pytest.raises(HAError, match='recovery_refused'):
        group[1].open_recovery('casey', factor, 'Incident-202')
    with pytest.raises(HAError, match='invalid_session'):
        group[2].session(grant)
    with pytest.raises(HAError, match='recovery_refused'):
        group[2].restore(grant, 'reader', REPLACEMENT)
    second = group[0].administer(owner['cookie'], 'rotate-custodian', name='casey')['factor']
    with pytest.raises(HAError, match='recovery_refused'):
        group[0].restore(grant, 'owner', REPLACEMENT)
    group[0].administer(owner['cookie'], 'restrict')
    with pytest.raises(HAError, match='invalid_session'):
        group[0].session(owner['cookie'])
    with pytest.raises(HAError, match='login_refused'):
        group[2].authenticate('owner', OWNER)
    final = group[1].open_recovery('casey', second, 'IdP outage')['grant']
    assert group[2].restore(final, 'owner', REPLACEMENT) == {'restored': 'owner'}
    with pytest.raises(HAError, match='recovery_refused'):
        group[0].restore(final, 'owner', OWNER)
    recovered = group[0].authenticate('owner', REPLACEMENT)
    assert recovered['principal'] == owner['principal']
    clock[0] += RECOVERY_MS
    with pytest.raises(HAError, match='login_refused'):
        group[2].authenticate('owner', REPLACEMENT)
    third = group[0].administer(recovered['cookie'], 'rotate-custodian', name='casey')['factor']
    expired = group[1].open_recovery('casey', third, 'Expired grant')['grant']
    clock[0] += RECOVERY_MS
    with pytest.raises(HAError, match='recovery_refused'):
        group[2].restore(expired, 'owner', OWNER)
    persisted = json.dumps(store.rows)
    for raw in (OWNER, ENGINEER, REPLACEMENT, factor, grant, second, final, third, expired,
                owner['cookie'], owner['csrf_token']):
        assert raw not in persisted


def test_audit_delivery_is_ordered_idempotent_and_available_after_response_loss():
    store, _, group, _, owner, _ = configured()
    store.lose_reply = True
    login = group[2].authenticate('reader', ENGINEER)
    with pytest.raises(HAError, match='csrf_refused'):
        group[2].logout(login['cookie'], 'mistake')
    group[2].logout(login['cookie'], login['csrf_token'])
    with pytest.raises(HAError, match='invalid_session'):
        group[2].session(login['cookie'])
    events = group[1].pending_events('sink-a')
    assert [e['event'] for e in events] == ['owner_created', 'login', 'add', 'login', 'logout']
    assert group[0].events(owner['cookie']) == events
    with pytest.raises(HAError, match='audit_cursor_changed'):
        group[2].ack_event('sink-a', 2)
    group[2].ack_event('sink-a', 1)
    group[0].ack_event('sink-a', 1)
    assert group[1].pending_events('sink-a') == events[1:]
    assert group[0].pending_events('sink-b', 1) == events[:1]


def test_concurrent_custodian_consumption_grants_once_and_generation_restore_is_fenced():
    store, _, group, _, owner, _ = configured()
    factor = group[0].administer(owner['cookie'], 'enroll-custodian', name='casey')['factor']
    def attempt(instance):
        try:
            return instance.open_recovery('casey', factor, 'Credential outage')['grant']
        except HAError as exc:
            assert exc.code == 'recovery_refused'
            return None
    with ThreadPoolExecutor(3) as workers:
        grants = [g for g in workers.map(attempt, group) if g]
    assert len(grants) == 1
    control, revision = store.read('control')
    control['recovery'] = {'identity_frozen': True}
    store.txn([('control', 'revision', revision)], [('control', control, None)])
    for operation in (lambda: group[1].authenticate('reader', ENGINEER),
                      lambda: group[0].session(owner['cookie']),
                      lambda: group[2].restore(grants[0], 'owner', REPLACEMENT),
                      lambda: group[1].bootstrap('another', 'Another', OWNER)):
        with pytest.raises(HAError, match='recovery_fenced'):
            operation()


def test_audit_backpressure_never_blocks_sessions_and_revocations_overflow(monkeypatch):
    # Spec 209 T032 / A-10 (replaces the R16 freeze): a stalled required sink refuses ordinary
    # logins at the hard limit, but sessions keep working, revocations go to the reserved
    # overflow pages, and a lagging optional sink is evicted with its gap recorded.
    from bgp.federation.ha import identity
    monkeypatch.setattr(identity, 'PAGES', 1)
    monkeypatch.setattr(identity, 'PAGE_SIZE', 4)
    _, _, group, clock, owner, _ = configured()
    group[0].pending_events('group-gait')
    group[0].pending_events('private-audit')
    refused = None
    for _ in range(20):
        clock[0] += 61_000
        try:
            group[2].authenticate('reader', ENGINEER)
        except HAError as exc:
            refused = exc.code
            break
    assert refused == 'identity_audit_capacity'
    assert group[0].session(owner['cookie'])['principal']['roles'] == ['owner']
    group[0].administer(owner['cookie'], 'disable', name='reader')
    status = group[0].audit_status()
    assert status['overflow_pending'] == 1
    assert {'identity_audit_overflow', 'identity_audit_fill', 'audit_sink_lagged'} <= set(status['alarms'])
    assert [e['event'] for e in group[1].pending_overflow()] == ['disable']
    group[1].ack_overflow(group[1].pending_overflow()[0]['seq'])
    for event in group[1].pending_events('group-gait'):
        group[2].ack_event('group-gait', event['seq'])
    assert group[0].audit_status()['overflow_pending'] == 0
    clock[0] += 61_000
    group[0].authenticate('owner', OWNER)   # ordinary logins resume once GAIT caught up


def test_malformed_recovery_requests_record_secret_free_denials():
    store, _, group, _, owner, _ = configured()
    factor = group[0].administer(owner['cookie'], 'enroll-custodian', name='casey')['factor']
    with pytest.raises(HAError, match='recovery_reason_required'):
        group[1].open_recovery('casey', factor, factor)
    with pytest.raises(HAError, match='invalid_credential'):
        group[2].restore('bad-grant', 'owner', 'short')
    assert [e['event'] for e in group[0].events(owner['cookie'])][-2:] == ['recovery_refused', 'restore_refused']
    assert factor not in json.dumps(store.rows)

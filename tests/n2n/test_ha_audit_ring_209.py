"""Spec 209 T032/T033 / A-10, FR-019, BDR-10: the HA audit ring raises alarms instead of freezing.

Only the required GAIT sink holds the ring. Optional sinks are evicted with a recorded
gap when they would lose events, lag past 75% of the ring, or stall for a day. Session
checks never consult audit capacity. Revocations use reserved overflow pages. Refused
logins are coalesced to one event per subject per minute.
"""
import pytest

from bgp.federation.ha import identity
from bgp.federation.ha.config import HAError
from bgp.federation.ha.identity_delivery import drain_gait
from test_ha_group_identity_202 import ENGINEER, OWNER, configured


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(identity, 'PAGES', 2)
    monkeypatch.setattr(identity, 'PAGE_SIZE', 4)
    store, _nodes, group, clock, owner, _account = configured()
    return store, group, clock, owner


def head(store):
    return store.rows[identity.HEAD][0]


def churn(group, clock, n):
    for _ in range(n):
        clock[0] += 61_000
        group[0].authenticate('owner', OWNER)


def deliver_all(group):
    for event in group[0].pending_events('group-gait', limit=100):
        group[0].ack_event('group-gait', event['seq'])


def test_a_lagging_optional_sink_is_evicted_with_its_gap_and_the_required_sink_never_is(small):
    store, group, clock, _owner = small
    group[0].pending_events('group-gait')
    group[0].pending_events('https-siem')
    for _ in range(6):
        churn(group, clock, 2)
        deliver_all(group)
    h = head(store)
    assert identity.REQUIRED_KEY in h['sinks']
    assert identity._hash('https-siem') not in h['sinks']
    gap = h['lagged'][identity._hash('https-siem')]
    assert gap['gap_from'] <= gap['gap_to']
    assert 'audit_sink_lagged' in group[0].audit_status()['alarms']


def test_a_stalled_optional_sink_is_evicted_after_a_day(small):
    store, group, clock, _owner = small
    group[0].pending_events('group-gait')
    group[0].pending_events('https-siem')
    churn(group, clock, 1)
    deliver_all(group)
    clock[0] += identity.STALE_MS
    churn(group, clock, 1)
    assert identity._hash('https-siem') not in head(store)['sinks']


def test_a_new_optional_sink_starts_within_the_lag_limit(small):
    store, group, clock, _owner = small
    group[0].pending_events('group-gait')
    churn(group, clock, 5)
    deliver_all(group)
    h = head(store)
    events = group[0].pending_events('https-late', limit=100)
    assert len(events) <= identity._lag_limit() - identity.PAGE_SIZE + 1
    h = head(store)
    assert identity._hash('https-late') in h['sinks'] or h['lagged'].get(identity._hash('https-late'))


def test_sessions_keep_working_and_revocations_overflow_while_gait_is_stalled(small):
    store, group, clock, owner = small
    group[0].pending_events('group-gait')
    with pytest.raises(HAError, match='identity_audit_capacity'):
        churn(group, clock, 20)
    assert group[0].session(owner['cookie'])
    with pytest.raises(HAError, match='identity_audit_capacity'):
        group[1].authenticate('reader', ENGINEER)   # an ordinary login at the hard limit
    group[0].administer(owner['cookie'], 'disable', name='reader')
    assert group[0].audit_status()['overflow_pending'] == 1
    assert head(store)['overflow']['last'] == 1


def test_overflow_has_a_hard_limit(small, monkeypatch):
    _store, group, clock, owner = small
    monkeypatch.setattr(identity, 'OVERFLOW_PAGES', 1)
    group[0].pending_events('group-gait')
    with pytest.raises(HAError, match='identity_audit_capacity'):
        churn(group, clock, 20)
    revocations = 0
    with pytest.raises(HAError, match='identity_audit_capacity'):
        for _ in range(10):
            group[0].administer(owner['cookie'], 'revoke', name='reader')
            revocations += 1
    assert revocations == identity.PAGE_SIZE


def test_refused_logins_are_coalesced_per_subject_per_minute(small):
    store, group, clock, _owner = small
    group[0].pending_events('group-gait')
    before = head(store)['last']
    for _ in range(30):
        clock[0] += 1_000
        with pytest.raises(HAError, match='login_refused'):
            group[0].authenticate('reader', 'wrong-password-for-the-fixture')
    assert head(store)['last'] - before == 1
    clock[0] += identity.REFUSAL_WINDOW_MS
    with pytest.raises(HAError, match='login_refused'):
        group[0].authenticate('reader', 'wrong-password-for-the-fixture')
    assert head(store)['last'] - before == 2


def test_unconfigured_optional_sinks_are_deregistered(small):
    store, group, _clock, _owner = small
    group[0].pending_events('group-gait')
    group[0].pending_events('https-old')
    group[0].pending_events('https-new')
    assert group[0].retain_sinks(['https-new']) == 1
    sinks = head(store)['sinks']
    assert identity.REQUIRED_KEY in sinks and identity._hash('https-new') in sinks
    assert identity._hash('https-old') not in sinks


def test_gait_drains_overflow_first(small, tmp_path):
    _store, group, clock, owner = small
    group[0].pending_events('group-gait')
    with pytest.raises(HAError):
        churn(group, clock, 20)
    group[0].administer(owner['cookie'], 'revoke', name='reader')
    order = []

    def deliver(event, *, record, gait_dir):
        order.append((record['identity_event']['seq'] > identity.OVERFLOW_BASE, record['identity_event']['event']))
        assert record['operation_id'] == record['identity_event']['event_id']
        return 'a' * 40
    drain_gait(group[0], tmp_path, deliver=deliver)
    assert order[0] == (True, 'revoke')
    assert group[0].audit_status()['overflow_pending'] == 0


def test_the_retention_report_carries_the_ring_alarms(small, tmp_path):
    from bgp.federation import retention
    _store, group, clock, _owner = small
    group[0].pending_events('group-gait')
    churn(group, clock, 5)
    state = tmp_path / 'netclaw-federation'
    state.mkdir(mode=0o700)
    sweeper = retention.group_sweep(state, lambda: True)
    sweeper.extra = group[0].audit_status
    report = sweeper.report()
    assert 'identity_audit_fill' in report['alarms'] and report['audit']['fill'] >= 0.5

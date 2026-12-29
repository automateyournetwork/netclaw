"""Spec 209 T030/T031 / A-09: HA etcd growth, snapshot paging and per-request writes.

Part A: a session check writes at most once a minute; the snapshot export pages at
one pinned revision with an adaptive page size, retries a compaction once and then
fails closed; schema 1 snapshots still validate; the store reports quota alarms.
"""
import base64

import pytest

from bgp.federation import protected_contract as c
from bgp.federation.ha import recovery
from bgp.federation.ha.config import HAError
from bgp.federation.ha.store import EtcdStore, quota_alarm, QUOTA_BYTES
from test_ha_authority_179 import cluster
from test_ha_group_identity_202 import OWNER, configured


# ---- coarse session touch ---------------------------------------------------------------------

def test_one_hundred_session_checks_within_a_minute_cause_no_quorum_writes():
    store, _nodes, group, clock, _session, _account = configured()
    login = group[0].authenticate('owner', OWNER)
    before = store.mutations
    for _ in range(100):
        clock[0] += 500
        group[0].session(login['cookie'])
    assert store.mutations == before
    clock[0] += 60_000
    group[0].session(login['cookie'])
    assert store.mutations == before + 1


# ---- paged export -----------------------------------------------------------------------------

class PagedEtcd:
    """A fake etcd v3 JSON gateway for `/v3/kv/range` that honours limit, start key and revision."""
    _key = EtcdStore._key
    range_values = EtcdStore.range_values

    def __init__(self, manifest, rows, revision):
        self.prefix = f'/netclaw/ha/{manifest.cluster_id}/{manifest.generation}/'
        self.rows, self.revision = dict(rows), revision
        self.calls, self.pinned, self.compact_on, self.capacity = [], set(), set(), None

    def _request(self, path, body, *, read_only=False):
        assert path == '/v3/kv/range' and read_only and body['serializable'] is False
        start = base64.b64decode(body['key']).decode()
        limit = int(body['limit'])
        revision = int(body['revision']) if 'revision' in body else None
        self.calls.append((start, limit, revision))
        if revision is not None:
            self.pinned.add(revision)
            if revision in self.compact_on:
                raise HAError('etcd_revision_compacted', 503)
        if self.capacity and limit > self.capacity:
            raise HAError('etcd_response_capacity', 503)
        keys = sorted(k for k in self.rows if (self.prefix + k) >= start)
        page, more = keys[:limit], len(keys) > limit
        return {'header': {'revision': str(self.revision)}, 'more': more, 'kvs': [
            {'key': base64.b64encode((self.prefix + k).encode()).decode(),
             'value': base64.b64encode(c.encode(self.rows[k][0])).decode(),
             'mod_revision': str(self.rows[k][1])} for k in page]}


def base_rows():
    store, nodes = cluster()
    return store, nodes[0].manifest


def test_export_pages_at_one_revision_and_handles_forty_thousand_keys_and_twenty_mib():
    store, manifest = base_rows()
    rows = dict(store.rows)
    for i in range(40_000):
        rows[f'identity/reviews/items/{i:08d}'] = ({'n': i}, store.revision)
    blob = 'x' * 60_000
    for i in range(340):
        rows[f'identity/knowledge/blob/{i:04d}'] = ({'b': blob}, store.revision)
    fake = PagedEtcd(manifest, rows, store.revision)
    snapshot = recovery.export_snapshot(fake, manifest)
    assert snapshot['schema_version'] == 2 and len(snapshot['records']) == len(rows) - ('leader' in rows)
    assert len(recovery.snapshot_bytes(snapshot)) > 20 * 1024 * 1024
    assert recovery.decode_snapshot(recovery.snapshot_bytes(snapshot)) == snapshot
    assert fake.calls[0][2] is None and fake.pinned == {store.revision}
    assert all(limit == recovery.PAGE_LIMIT for _, limit, _ in fake.calls)
    assert len(fake.calls) > 100
    assert recovery.validate_snapshot(snapshot, manifest) == snapshot


def test_the_page_size_halves_when_a_reply_would_be_too_large():
    store, manifest = base_rows()
    fake = PagedEtcd(manifest, store.rows, store.revision)
    fake.capacity = 40
    snapshot = recovery.export_snapshot(fake, manifest)
    assert {limit for _, limit, _ in fake.calls} >= {256, 128, 64, 32}
    assert len(snapshot['records']) == len([k for k in store.rows if k != 'leader'])


def test_a_compaction_during_export_retries_once_then_fails_closed():
    store, manifest = base_rows()
    rows = dict(store.rows)
    for i in range(600):
        rows[f'identity/reviews/items/{i:08d}'] = ({'n': i}, store.revision)
    fake = PagedEtcd(manifest, rows, store.revision)
    fake.compact_on = {store.revision}
    original = fake._request
    moved = []

    def request(path, body, *, read_only=False):
        # The first unpinned read after a compaction sees a newer revision.
        if 'revision' not in body and fake.calls:
            fake.revision += 1
            moved.append(fake.revision)
        return original(path, body, read_only=read_only)
    fake._request = request
    snapshot = recovery.export_snapshot(fake, manifest)
    assert moved and snapshot['revision'] == moved[-1]
    fake.compact_on = {fake.revision, fake.revision + 1, fake.revision + 2}
    with pytest.raises(HAError, match='snapshot_compacted'):
        recovery.export_snapshot(fake, manifest)


def test_capacity_and_scope_still_fail_closed():
    store, manifest = base_rows()
    rows = dict(store.rows, **{f'identity/reviews/items/{i}': ({'n': i}, store.revision) for i in range(5)})
    fake = PagedEtcd(manifest, rows, store.revision)
    limit = recovery.MAX_SNAPSHOT_KEYS
    recovery.MAX_SNAPSHOT_KEYS = 3
    try:
        with pytest.raises(HAError, match='snapshot_capacity'):
            recovery.export_snapshot(fake, manifest)
    finally:
        recovery.MAX_SNAPSHOT_KEYS = limit
    assert recovery.MAX_SNAPSHOT_KEYS == 262144 and recovery.MAX_SNAPSHOT_BYTES == 256 * 1024 * 1024


def test_schema_one_snapshots_still_validate_and_hash_as_before():
    store, manifest = base_rows()
    old = recovery.snapshot_document(manifest, store.rows, store.revision, now_ms=1000, schema_version=1)
    assert recovery.validate_snapshot(old, manifest) == old
    # The snapshot codec is byte-identical to the contract encoder for documents it accepts.
    assert recovery.snapshot_bytes(old) == c.encode(old) and recovery.snapshot_sha256(old) == c.sha256(old)
    with pytest.raises(HAError, match='invalid_snapshot'):
        recovery.decode_snapshot(b'{"a":1,"a":2}')
    with pytest.raises(HAError):
        recovery.snapshot_document(manifest, store.rows, store.revision, now_ms=1000, schema_version=3)


# ---- quota ------------------------------------------------------------------------------------

def test_quota_alarms_at_half_and_four_fifths():
    assert quota_alarm(0) is None
    assert quota_alarm(QUOTA_BYTES // 2 - 1) is None
    assert quota_alarm(QUOTA_BYTES // 2) == 'etcd_quota_warning'
    assert quota_alarm(QUOTA_BYTES * 4 // 5 - 1) == 'etcd_quota_warning'
    assert quota_alarm(-(-QUOTA_BYTES * 4 // 5)) == 'etcd_quota_critical'


def test_store_status_reads_the_backend_size():
    class Status:
        status = EtcdStore.status

        def _request(self, path, body, *, read_only=False):
            assert path == '/v3/maintenance/status' and read_only
            return {'dbSize': str(QUOTA_BYTES * 9 // 10), 'dbSizeInUse': '1000'}
    result = Status().status()
    assert result['alarm'] == 'etcd_quota_critical' and result['db_size_in_use'] == 1000


def test_the_etcd_scripts_keep_ten_minutes_of_history():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / 'scripts/ha-cloud'
    for name in ('ha-r09-vm-net-etcd.sh', 'ha-r09a-vm-bootstrap.sh'):
        text = (root / name).read_text()
        assert '--auto-compaction-retention 10m' in text and '--auto-compaction-retention 1m ' not in text


# ---- Part B: leader-only group compaction ------------------------------------------------------

from bgp.federation.ha import retention as ha_retention

CUTOFF = 10_000_000


def put(store, key, value):
    store.revision += 1
    store.rows[key] = (value, store.revision)


def review(state, expires):
    return {'state': state, 'plan': {'expires_ms': expires}, 'revision': 1}


def leader_cluster():
    store, nodes = cluster()
    assert nodes[0].campaign()
    return store, nodes


def test_only_terminal_or_expired_reviews_older_than_the_cutoff_are_removed():
    store, nodes = leader_cluster()
    rows = {
        'gone-rejected': review('rejected', CUTOFF - 1), 'gone-success': review('verified_success', CUTOFF - 1),
        'gone-expired': review('pending', CUTOFF - 1), 'gone-unknown': review('unknown', CUTOFF - 5),
        'kept-claimed': review('claimed', CUTOFF - 1), 'kept-sent': review('possibly_sent', CUTOFF - 1),
        'kept-recent': review('rejected', CUTOFF + 1),
    }
    for name, value in rows.items():
        put(store, ha_retention.REVIEW_ITEMS + name, value)
    assert ha_retention.compact_reviews(nodes[0], CUTOFF, 100) == 4
    left = {k.rsplit('/', 1)[1] for k in store.rows if k.startswith(ha_retention.REVIEW_ITEMS)}
    assert left == {'kept-claimed', 'kept-sent', 'kept-recent'}
    assert ha_retention.compact_reviews(nodes[0], CUTOFF, 100) == 0


def test_compaction_is_bounded_and_refused_off_the_leader():
    store, nodes = leader_cluster()
    for i in range(40):
        put(store, f'{ha_retention.REVIEW_ITEMS}{i:04d}', review('rejected', 1))
    assert ha_retention.compact_reviews(nodes[0], CUTOFF, 20) in range(20, 20 + ha_retention.REVIEW_BATCH)
    with pytest.raises(HAError, match='not_leader'):
        ha_retention.compact_reviews(nodes[1], CUTOFF, 20)


def test_a_concurrent_write_cancels_the_delete():
    store, nodes = leader_cluster()
    key = ha_retention.REVIEW_ITEMS + 'raced'
    put(store, key, review('rejected', 1))
    original = nodes[0].snapshot

    def racing(keys=()):
        rows = original(keys)
        if key in keys:
            put(store, key, review('rejected', 1))   # rewritten after our read
        return rows
    nodes[0].snapshot = racing
    assert ha_retention.compact_reviews(nodes[0], CUTOFF, 10) == 0
    assert key in store.rows


def test_inactive_links_of_missing_or_disabled_accounts_are_pruned_and_free_capacity():
    store, nodes = leader_cluster()
    put(store, ha_retention.POLICY, {'sso_bindings': 4})
    put(store, 'identity/accounts/disabled', {'disabled': True})
    put(store, 'identity/accounts/enabled', {'disabled': False})
    links = {'a': ('identity/accounts/disabled', False), 'b': ('identity/accounts/missing', False),
             'c': ('identity/accounts/enabled', False), 'd': ('identity/accounts/disabled', True)}
    for name, (account, active) in links.items():
        put(store, ha_retention.SSO_LINKS + name, {'account': account, 'active': active, 'issuer': 'x'})
    assert ha_retention.prune_sso_links(nodes[0], 100) == 2
    left = {k.rsplit('/', 1)[1] for k in store.rows if k.startswith(ha_retention.SSO_LINKS)}
    assert left == {'c', 'd'}
    assert store.rows[ha_retention.POLICY][0]['sso_bindings'] == 2


def test_the_group_sweeper_registers_review_compaction_and_link_pruning(tmp_path):
    from bgp.federation import retention
    store, nodes = leader_cluster()
    put(store, ha_retention.REVIEW_ITEMS + 'old', review('rejected', 1))
    state = tmp_path / 'netclaw-federation'
    state.mkdir(mode=0o700)
    sweeps, housekeeping = ha_retention.group_sweeps(nodes[0])
    sweeper = retention.group_sweep(state, lambda: True, sweeps, clock_ms=lambda: 400 * retention.DAY_MS)
    sweeper.housekeeping.update(housekeeping)
    result = sweeper.run_once()
    assert result['removed']['audit'] == 1 and 'sso_links' in sweeper.report()['stores']


# ---- edge case: quorum lost mid-revocation ------------------------------------------------------

def test_quorum_lost_mid_revocation_admits_nothing_and_the_revocation_lands_first():
    from test_ha_group_identity_202 import ENGINEER
    store, _nodes, group, _clock, _session, _account = configured()
    admin = group[0].authenticate('owner', OWNER)
    reader = group[0].authenticate('reader', ENGINEER)
    context = {k: reader[k] for k in ('auth_generation', 'session_hash', 'principal')}
    store.available = False
    with pytest.raises(HAError):
        group[0].administer(admin['cookie'], 'disable', name='reader')
    # Without quorum no session check, authorization or login succeeds, so no execution can start.
    with pytest.raises(HAError):
        group[0].session(reader['cookie'])
    with pytest.raises(HAError):
        with group[0].authorize(context):
            pytest.fail('authorized without quorum')
    with pytest.raises(HAError):
        group[0].authenticate('reader', ENGINEER)
    # On recovery the administrator's retried revocation commits, and its reply is lost once
    # (reconciled by the witness). Nothing is admitted for the account afterwards.
    store.available = True
    store.lose_reply = True
    group[0].administer(admin['cookie'], 'disable', name='reader')
    with pytest.raises(HAError, match='invalid_session'):
        group[0].session(reader['cookie'])
    with pytest.raises(HAError):
        group[0].authenticate('reader', ENGINEER)

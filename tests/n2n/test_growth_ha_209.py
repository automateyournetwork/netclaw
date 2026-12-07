"""Spec 209 T046 / SC-005, HA group: three years of group identity activity stay bounded.

A MemoryStore group over 1,095 days with weekly sign-ins and refused logins, weekly named
reviews (each group transaction also writes its witness receipt), and 12,000 team-knowledge
submissions (30% rejected) written through the real sharded-directory code. The leader's group
sweeper (review compaction, the named audit floor, knowledge expiry, SSO link pruning) runs
weekly with the 90-day defaults and the required GAIT sink drains the audit ring. Afterwards:

* the paged snapshot export at one pinned revision succeeds;
* every growing key family stays within 90 days (plus one sweep interval) of volume;
* the audit ring never froze: every sign-in and expiry was admitted, and no ring alarm is raised;
* session checks make zero etcd writes, and sign-in time stays within 1.2 x day 0 plus 10 ms.
"""
import secrets

import pytest

from bgp.federation import retention, team_knowledge as knowledge
from bgp.federation.ha import recovery, retention as ha_retention
from bgp.federation.ha.config import HAError
from bgp.federation.ha.identity_delivery import drain_gait
from growth_209 import DAY_MS, DAYS, START_MS, median_ms, profile, rng
from test_ha_group_identity_202 import ENGINEER, configured
from test_ha_retention_209 import PagedEtcd

WEEK_MS = 7 * DAY_MS
WEEKS = DAYS // 7 + 1
BATCH = 10            # submissions per guarded transaction (within the 30-key named-review snapshot)
AUTHORS = 100
SAMPLES = 5


def submit(group, entries):
    """Write a batch of reviewed entries through the real sharded directory."""
    def plan():
        catalog = group.authority.snapshot([knowledge.INDEX])[knowledge.INDEX][0]
        return catalog, knowledge.membership_keys(catalog)
    _, shards = plan()
    keys = [knowledge.INDEX, *shards, *(knowledge.item(e['id']) for e in entries)]

    def work(values):
        writes = {}
        view = knowledge._SystemView(group.now(), lambda k: writes.get(k, values.get(k)),
                                     writes.__setitem__, writes.pop)
        current = values[knowledge.INDEX]
        for entry in entries:
            current, shard = knowledge.add_member(view, current, entry['id'])
            if entry['state'] == 'approved':
                current = knowledge.adjust(current, entry['author'], active=1)
            view.put(knowledge.item(entry['id']), dict(entry, shard=shard, counted=True))
        view.put(knowledge.INDEX, dict(current, revision=current['revision'] + 1))
        return writes, len(entries), None
    # The open shard can fill mid-batch: the plan always declares the next shard too.
    return group._run(keys, work)


def family(store, prefix):
    return sum(1 for key in store.rows if key.startswith(prefix))


@pytest.mark.growth
def test_three_years_of_group_activity_stay_bounded(tmp_path):
    name, sizes = profile()
    rand = rng()
    store, nodes, group, clock, _session, _account = configured()
    leader = group[0]
    clock[0] = START_MS
    state = tmp_path / 'netclaw-federation'
    state.mkdir(mode=0o700)
    home = tmp_path / 'home'
    delivered = []

    def deliver(_event, *, record, gait_dir):
        delivered.append(record['identity_event']['seq'])
        return secrets.token_hex(20)

    def drain():
        while drain_gait(leader, home, deliver=deliver):
            pass

    def put(key, value):
        store.revision += 1
        store.rows[key] = (value, store.revision)

    sweeps, housekeeping = ha_retention.group_sweeps(nodes[0], clock_ms=lambda: clock[0], group=leader)
    sweeper = retention.group_sweep(state, lambda: True, sweeps, clock_ms=lambda: clock[0])
    sweeper.housekeeping.update(housekeeping)
    put(knowledge.INDEX, {'placement': 'group', 'audience': nodes[0].manifest.audience, 'revision': 0,
                          'shards': [], 'open': 0, 'counts': {'active': 0, 'authors': {}}})

    def sign_in():
        clock[0] += 61_000
        return leader.authenticate('reader', ENGINEER)

    leader.pending_events('group-gait')   # register the required GAIT sink
    day0_ms = median_ms(sign_in, SAMPLES)
    drain()

    per_week = sizes['knowledge'] / WEEKS
    submitted, rejected, owed = 0, 0, 0.0
    live_at = {}
    for week in range(WEEKS):
        clock[0] = START_MS + week * WEEK_MS
        # Weekly sign-ins and a refused login: each lands in the ring and must be admitted.
        sign_in()
        with pytest.raises(HAError):
            leader.authenticate('reader', 'not the password')
        # A weekly named review that reached a terminal state.
        put(f'{ha_retention.REVIEW_ITEMS}{week:06d}',
            {'state': rand.choice(['verified_success', 'rejected', 'refused']),
             'plan': {'expires_ms': clock[0] + DAY_MS}, 'revision': 1})
        owed += per_week
        while owed >= 1 and submitted < sizes['knowledge']:
            batch = []
            for _ in range(min(BATCH, int(owed), sizes['knowledge'] - submitted)):
                state_name = 'rejected' if rand.random() < 0.3 else 'approved'
                rejected += state_name == 'rejected'
                batch.append({'id': secrets.token_hex(16), 'digest': secrets.token_hex(32), 'state': state_name,
                              'created': clock[0], 'reviewed': clock[0] + 3600_000,
                              'author': f'author-{rand.randrange(AUTHORS):03d}'})
            submit(leader, batch)
            submitted += len(batch)
            owed -= len(batch)
        live_at[week] = submitted
        clock[0] += WEEK_MS - DAY_MS
        result = sweeper.run_once()
        assert not result.get('alarms'), (week, result)
        drain()
        assert leader.audit_status()['alarms'] == [], week

    assert submitted == sizes['knowledge'] and 0.25 < rejected / submitted < 0.35

    # Paged export at one pinned revision.
    snapshot = recovery.export_snapshot(PagedEtcd(nodes[0].manifest, store.rows, store.revision), nodes[0].manifest)
    assert snapshot

    # Bounded key families: 90 days (13 weeks) plus a sweep interval and the current week.
    window = 90 // 7 + 2
    assert family(store, ha_retention.REVIEW_ITEMS) <= window, family(store, ha_retention.REVIEW_ITEMS)
    items = family(store, knowledge.ROOT + 'items/')
    assert items <= (live_at[WEEKS - 1] - live_at[WEEKS - 1 - window]), items
    shards = family(store, knowledge.SHARD)
    assert shards <= items // knowledge.SHARD_SIZE + 3, (shards, items)
    assert len(store.rows[knowledge.PURGED][0]) <= knowledge.PURGE_FEED_MAX
    receipts = family(store, 'identity/receipts/')
    assert receipts <= 256
    assert len(store.rows) <= 2_000 + items, len(store.rows)
    index = store.rows[knowledge.INDEX][0]
    assert index['counts']['active'] <= items

    # Session checks write nothing; sign-in time does not grow with history.
    login = sign_in()
    before = store.mutations
    for _ in range(100):
        clock[0] += 500
        leader.session(login['cookie'])
    assert store.mutations == before
    end_ms = median_ms(sign_in, SAMPLES)
    assert end_ms <= 1.2 * day0_ms + 10, (day0_ms, end_ms)
    print(f'growth[{name}] HA: {len(store.rows)} keys, {items} knowledge items, {shards} shards, '
          f'{len(delivered)} ring events delivered, sign-in {day0_ms:.1f} -> {end_ms:.1f} ms')


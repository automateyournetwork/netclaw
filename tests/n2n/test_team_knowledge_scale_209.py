"""Spec 209 T040 (Border part) / A-12, A-14, BDR-14, BDR-25, BDR-26: team knowledge at scale.

Sharded directory, legacy migration, active-only capacity with per-author quotas, one policy
evaluation per distinct scope, `inspect_many`, administrator delete, D-4 expiry and the purged feed.
"""
import pytest

from bgp.federation import team_knowledge as knowledge
from bgp.federation.protected_contract import ProtectedError, decode, encode
from test_team_knowledge_208 import BODY, team  # noqa: F401 - pytest fixture


def stored(t, key):
    if t.store is not None:
        return t.store.read(key)[0]
    with t.services[0].owner.locked() as db:
        row = db.execute('SELECT value FROM named_review_data WHERE key=?', (key,)).fetchone()
    return decode(row[0]) if row else None


def put(t, key, value):
    if t.store is not None:
        _, revision = t.store.read(key)
        from bgp.federation.ha.config import DELETE
        t.store.txn([(key, 'revision', revision)], [(key, DELETE if value is None else value, None)])
        return
    with t.services[0].owner.locked() as db:
        if value is None:
            db.execute('DELETE FROM named_review_data WHERE key=?', (key,))
        else:
            db.execute('INSERT OR REPLACE INTO named_review_data VALUES(?,?)', (key, encode(value)))


def approve(t, ref):
    t.call('reviewer', 'inspect', **ref)
    return t.call('reviewer', 'decide', **ref, decision='approve')


def grant_administer(t):
    rules = [dict(r, actions=[*r['actions'], 'administer']) if 'approve' in r['actions'] and r['role'] == 'Administrator'
             else r for r in t.rules]
    t.local.resource_policy(t.root, {'action': 'replace', 'revision': 4, 'bindings': rules})


def test_directory_is_sharded_and_lists_every_entry(team, monkeypatch):  # noqa: F811
    t = team
    monkeypatch.setattr(knowledge, 'SHARD_SIZE', 2)
    refs = [t.confirm() for _ in range(5)]
    index = stored(t, knowledge.INDEX)
    assert 'entries' not in index and index['shards'] == [0, 1, 2]
    assert [stored(t, knowledge.shard_key(n))['ids'] for n in (0, 1, 2)] == [
        [refs[0]['id'], refs[1]['id']], [refs[2]['id'], refs[3]['id']], [refs[4]['id']]]
    assert index['counts']['active'] == 5
    assert {e['id'] for e in t.call('reviewer', 'inbox')['entries']} == {r['id'] for r in refs}
    for ref in refs:
        approve(t, ref)
    assert {e['id'] for e in t.call('viewer', 'list')['entries']} == {r['id'] for r in refs}
    counts = stored(t, knowledge.INDEX)['counts']
    author = t.accounts['author']['principal']['subject']
    assert counts == {'active': 5, 'authors': {author: {'pending': 0, 'active': 5}}}


def test_capacity_counts_only_active_entries_with_author_quotas(team, monkeypatch):  # noqa: F811
    t = team
    monkeypatch.setattr(knowledge, 'AUTHOR_PENDING', 2)
    first, second = t.confirm(), t.confirm()
    with pytest.raises(ProtectedError, match='team_knowledge_author_quota'):
        t.confirm()
    t.call('reviewer', 'inspect', **first)
    t.call('reviewer', 'decide', **first, decision='reject')   # rejected entries stop counting
    third = t.confirm()
    monkeypatch.setattr(knowledge, 'ACTIVE_LIMIT', 2)
    with pytest.raises(ProtectedError, match='team_knowledge_capacity'):
        t.confirm()
    approve(t, second)
    with pytest.raises(ProtectedError, match='team_knowledge_capacity'):
        t.confirm()                                               # approved entries still count
    t.call('reviewer', 'inspect', **third)
    t.call('reviewer', 'decide', **third, decision='reject')
    t.confirm()


def test_a_legacy_directory_migrates_on_the_next_change(team):  # noqa: F811
    t = team
    old = t.confirm()
    index = stored(t, knowledge.INDEX)
    legacy = {k: v for k, v in index.items() if k not in ('shards', 'open', 'counts')}
    put(t, knowledge.INDEX, dict(legacy, entries=[old['id']]))
    put(t, knowledge.shard_key(0), None)
    row = stored(t, knowledge.item(old['id']))
    put(t, knowledge.item(old['id']), {k: v for k, v in row.items() if k not in ('shard', 'counted')})
    assert {e['id'] for e in t.call('reviewer', 'inbox')['entries']} == {old['id']}   # legacy read
    new = t.confirm()
    index = stored(t, knowledge.INDEX)
    assert 'entries' not in index and stored(t, knowledge.shard_key(0))['ids'] == [old['id'], new['id']]
    assert index['counts']['active'] == 1                      # pre-209 rows are not counted
    assert {e['id'] for e in t.call('reviewer', 'inbox')['entries']} == {old['id'], new['id']}


def test_one_policy_evaluation_per_distinct_scope(team, monkeypatch):  # noqa: F811
    t = team
    for _ in range(6):
        approve(t, t.confirm())
    calls = []
    from bgp.federation import named_review_store as store
    for view in (store.LocalView, store.GroupView):
        if hasattr(view, 'decision'):
            original = view.decision
            monkeypatch.setattr(view, 'decision', lambda self, hashed, action, resources, original=original:
                                calls.append(action) or original(self, hashed, action, resources))
    assert len(t.call('viewer', 'list')['entries']) == 6
    assert calls.count('read') == 1 and calls.count('administer') == 1


def test_inspect_many_returns_visible_entries_and_counts_the_rest(team):  # noqa: F811
    t = team
    approved = [t.confirm() for _ in range(3)]
    for ref in approved:
        approve(t, ref)
    pending = t.confirm()
    wrong = dict(approved[2], digest='f' * 64)
    result = t.call('viewer', 'inspect_many', items=[approved[0], approved[1], pending, wrong])
    assert [e['id'] for e in result['entries']] == [approved[0]['id'], approved[1]['id']]
    assert result['unavailable'] == 2
    assert t.call('outsider', 'inspect_many', items=approved) == {'entries': [], 'unavailable': 3}
    for bad in ([], [approved[0]] * 2, [approved[0]] * 33, [dict(approved[0], extra=1)]):
        with pytest.raises(ProtectedError):
            t.call('viewer', 'inspect_many', items=bad)


def test_inspect_many_shows_a_pending_row_to_its_reviewer(team):  # noqa: F811
    """Spec 210 T026: the HUD re-checks its reviewer inbox with inspect_many; pending rows must survive it."""
    t = team
    published = t.confirm()
    approve(t, published)
    pending = t.confirm()
    result = t.call('reviewer', 'inspect_many', items=[pending])
    assert [e['id'] for e in result['entries']] == [pending['id']] and result['unavailable'] == 0
    assert t.call('viewer', 'inspect_many', items=[pending]) == {'entries': [], 'unavailable': 1}
    assert [e['id'] for e in t.call('viewer', 'inspect_many', items=[published])['entries']] == [published['id']]
    # The HUD inbox's inspect_many records the receipt; the reviewer decides without a separate inspect.
    assert t.call('reviewer', 'decide', **pending, decision='approve')['state'] == 'approved'


def test_administrator_delete_purges_and_feeds_digests(team):  # noqa: F811
    t = team
    keep, doomed = t.confirm(), t.confirm()
    approve(t, keep)
    with pytest.raises(ProtectedError, match='knowledge_not_found'):
        t.call('viewer', 'delete', **doomed)
    grant_administer(t)
    with pytest.raises(ProtectedError, match='knowledge_not_found'):
        t.call('manager', 'delete', id=doomed['id'], digest='f' * 64)
    assert t.call('manager', 'delete', **doomed) == {'id': doomed['id'], 'deleted': True}
    assert stored(t, knowledge.item(doomed['id'])) is None
    assert doomed['id'] not in [i for n in stored(t, knowledge.INDEX)['shards']
                                for i in stored(t, knowledge.shard_key(n))['ids']]
    assert stored(t, knowledge.INDEX)['counts']['active'] == 1
    feed = t.call('viewer', 'purged', after=0)
    assert [e['digest'] for e in feed['purged']] == [BODY] and feed['now'] >= feed['purged'][0]['at']
    assert t.call('viewer', 'purged', after=feed['now'])['purged'] == []
    with pytest.raises(ProtectedError, match='knowledge_not_found'):
        t.call('manager', 'delete', **doomed)
    assert [e['id'] for e in t.call('viewer', 'list')['entries']] == [keep['id']]


def test_entries_expire_by_state_and_verify_keeps_approved_entries(team):  # noqa: F811
    t = team
    owner = t.services[0].owner
    pending, approved, rejected = t.confirm(), t.confirm(), t.confirm()
    approve(t, approved)
    t.call('reviewer', 'inspect', **rejected)
    t.call('reviewer', 'decide', **rejected, decision='reject')
    now = owner.now()

    def expire(cutoff):
        if t.store is not None:
            return knowledge.expire_group(owner, cutoff, 100)
        return knowledge.expire_local(owner, cutoff, 100)
    assert expire(now - 1) == 0                       # nothing is older than the cutoff
    row = stored(t, knowledge.item(approved['id']))
    put(t, knowledge.item(approved['id']), dict(row, verified_at=now + 10))
    assert expire(now + 1) == 2                       # pending and rejected; the verified one stays
    assert stored(t, knowledge.item(pending['id'])) is None and stored(t, knowledge.item(rejected['id'])) is None
    assert stored(t, knowledge.INDEX)['counts']['active'] == 1
    assert len(t.call('viewer', 'purged', after=0)['purged']) == 2
    assert expire(now + 20) == 1
    assert stored(t, knowledge.INDEX)['counts']['active'] == 0
    assert t.call('viewer', 'list') == {'entries': []}

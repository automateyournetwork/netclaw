"""Spec 210 T043 (R20A T038 carry-over): team-knowledge scope storage is content-addressed.

Entries share `scopes/<sha256>` documents with exact reference counts, on a standalone Border
and an HA group (the `team` fixture runs both). Legacy entries with inline scopes stay readable
and the retention sweep migrates them.
"""
import pytest

from bgp.federation import team_knowledge as knowledge
from bgp.federation.protected_contract import sha256
from test_team_knowledge_208 import team  # noqa: F401 - pytest fixture
from test_team_knowledge_scale_209 import approve, grant_administer, put, stored


def scope_doc(t, ref):
    return stored(t, knowledge.SCOPES + ref)


def expire(t, cutoff):
    owner = t.services[0].owner
    if t.store is not None:
        return knowledge.expire_group(owner, cutoff, 100)
    return knowledge.expire_local(owner, cutoff, 100)


def test_entries_with_one_scope_share_one_document(team):  # noqa: F811
    t = team
    a, b = t.confirm('ise-auth-case'), t.confirm('ise-auth-case')
    ra, rb = stored(t, knowledge.item(a['id'])), stored(t, knowledge.item(b['id']))
    assert 'inventory' not in ra and ra['inventory_ref'] == rb['inventory_ref']
    doc = scope_doc(t, ra['inventory_ref'])
    assert doc['refs'] == 2 and doc['rows'] and sha256(doc['rows']) == ra['inventory_ref']
    # Readers see the same entry as before: inspection and approval work unchanged.
    approve(t, a)
    assert [e['id'] for e in t.call('viewer', 'list')['entries']] == [a['id']]


def test_delete_and_expiry_release_references_and_drop_unused_documents(team):  # noqa: F811
    t = team
    a, b = t.confirm('ise-auth-case'), t.confirm('ise-auth-case')
    ref = stored(t, knowledge.item(a['id']))['inventory_ref']
    grant_administer(t)
    t.call('manager', 'delete', **a)
    assert scope_doc(t, ref)['refs'] == 1
    assert expire(t, t.services[0].owner.now() + 1) == 1
    assert stored(t, knowledge.item(b['id'])) is None and scope_doc(t, ref) is None


def test_successor_shares_its_predecessor_documents_as_lineage(team):  # noqa: F811
    t = team
    old = t.confirm('ise-auth-case')
    approve(t, old)
    t.data['site'] = 'site-b'
    new = t.confirm('ise-auth-case', old['id'])
    prior = stored(t, knowledge.item(old['id']))
    row = stored(t, knowledge.item(new['id']))
    assert row['lineage_refs'] == [prior['inventory_ref']] and 'lineage_inventory' not in row
    assert row['inventory_ref'] != prior['inventory_ref']
    assert scope_doc(t, prior['inventory_ref'])['refs'] == 2
    # The successor's disclosure boundary still includes the predecessor's devices.
    sid = t.accounts['viewer']['principal']['subject']
    limited = [r for r in t.rules if r['subject'] != {'account': sid}]
    limited.append(t.binding(sid, 'Viewer', ['read'], {'site': ['site-b'], 'other': '*'}))
    approve(t, new)
    t.local.resource_policy(t.root, {'action': 'replace', 'revision': 4, 'bindings': limited})
    assert t.call('viewer', 'list') == {'entries': []}


def test_legacy_inline_entry_reads_and_migrates_in_the_sweep(team):  # noqa: F811
    t = team
    a = t.confirm('ise-auth-case')
    key = knowledge.item(a['id'])
    row = stored(t, key)
    inventory = scope_doc(t, row['inventory_ref'])['rows']
    legacy = {k: v for k, v in row.items() if k not in ('inventory_ref', 'lineage_refs')}
    legacy.update(inventory=inventory, lineage_inventory=[])
    put(t, key, legacy)
    put(t, knowledge.SCOPES + row['inventory_ref'], None)
    approve(t, a)                                   # a legacy entry is still fully usable
    assert 'inventory' in stored(t, key)            # rewritten in place, still inline
    assert expire(t, t.services[0].owner.now() - 1) == 0
    migrated = stored(t, key)
    assert 'inventory' not in migrated and migrated['inventory_ref'] == sha256(inventory)
    assert scope_doc(t, migrated['inventory_ref']) == {'rows': inventory, 'refs': 1}
    assert [e['id'] for e in t.call('viewer', 'list')['entries']] == [a['id']]


def test_a_missing_scope_document_fails_closed(team):  # noqa: F811
    t = team
    a = t.confirm('ise-auth-case')
    put(t, knowledge.SCOPES + stored(t, knowledge.item(a['id']))['inventory_ref'], None)
    with pytest.raises(knowledge.ProtectedError, match='knowledge_scope_missing'):
        t.call('reviewer', 'inspect', **a)

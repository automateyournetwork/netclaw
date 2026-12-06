"""Spec 209 T012 (prerequisite for A-09): HA store delete and paged key listing.

`EtcdStore` is driven with its HTTP layer stubbed, so the exact etcd v3 JSON
bodies are asserted; the `MemoryStore` double and `GroupIdentity._run` /
`GroupView` are exercised end to end.
"""
import base64
import copy
import pickle

import pytest

from bgp.federation.ha.config import DELETE, HAError
from bgp.federation.ha.store import EtcdStore, prefix_end
from bgp.federation.named_review_store import GroupView
from test_ha_authority_179 import MemoryStore
from test_ha_group_identity_202 import OWNER, cluster

PREFIX = '/netclaw/ha/00000000-0000-4000-8000-000000000001/00000000-0000-4000-8000-000000000002/'


def b64(text):
    return base64.b64encode(text.encode()).decode()


class Recorder(EtcdStore):
    def __init__(self, reply):
        self.prefix, self.sent, self.reply = PREFIX, [], reply

    def _request(self, path, body, *, read_only=False, login=False):
        self.sent.append((path, body, read_only))
        return self.reply


def test_delete_sentinel_survives_copies_and_pickling():
    assert copy.deepcopy({'k': DELETE})['k'] is DELETE
    assert copy.copy(DELETE) is DELETE
    assert pickle.loads(pickle.dumps(DELETE)) is DELETE


def test_etcd_txn_maps_delete_to_request_delete_range():
    store = Recorder({'header': {'revision': '9'}, 'succeeded': True})
    assert store.txn([('identity/a', 'revision', 4)], [('identity/a', DELETE, None), ('identity/b', {'v': 1}, None)]) == (True, 9)
    path, body, read_only = store.sent[0]
    assert path == '/v3/kv/txn' and not read_only
    assert body['success'][0] == {'request_delete_range': {'key': b64(PREFIX + 'identity/a')}}
    assert 'request_put' in body['success'][1]
    with pytest.raises(HAError, match='invalid_lease'):
        store.txn([], [('leader', DELETE, '123')])


def test_prefix_end():
    assert prefix_end(b'a/b/') == b'a/b0'
    assert prefix_end(b'a\xff') == b'b'
    assert prefix_end(b'\xff\xff') == b'\x00'


def test_range_keys_pages_with_a_pinned_revision():
    reply = {'header': {'revision': '42'}, 'more': True,
             'kvs': [{'key': b64(PREFIX + 'identity/reviews/items/a'), 'mod_revision': '7'},
                     {'key': b64(PREFIX + 'identity/reviews/items/b'), 'mod_revision': '8'}]}
    store = Recorder(reply)
    page = store.range_keys('identity/reviews/items/', limit=2)
    assert page == {'keys': [('identity/reviews/items/a', 7), ('identity/reviews/items/b', 8)], 'revision': 42, 'more': True}
    _, body, read_only = store.sent[-1]
    assert read_only and body['keys_only'] is True and body['limit'] == '2' and 'revision' not in body
    assert body['key'] == b64(PREFIX + 'identity/reviews/items/')
    assert body['range_end'] == b64(PREFIX + 'identity/reviews/items0')
    store.range_keys('identity/reviews/items/', after='identity/reviews/items/b', limit=2, revision=42)
    _, body, _ = store.sent[-1]
    assert base64.b64decode(body['key']) == (PREFIX + 'identity/reviews/items/b').encode() + b'\x00'
    assert body['revision'] == '42'


def test_range_keys_refuses_bad_input_and_foreign_keys():
    store = Recorder({'header': {'revision': '1'}, 'kvs': [{'key': b64(PREFIX + 'other/x'), 'mod_revision': '1'}]})
    for prefix in ('identity/reviews', '', '/identity/', 'identity/../x/'):
        with pytest.raises(HAError):
            store.range_keys(prefix)
    with pytest.raises(HAError, match='invalid_range_limit'):
        store.range_keys('identity/', limit=0)
    with pytest.raises(HAError, match='invalid_range_limit'):
        store.range_keys('identity/', limit=5000)
    with pytest.raises(HAError, match='invalid_etcd_key'):
        store.range_keys('identity/', after='other/x')
    with pytest.raises(HAError, match='invalid_etcd_response'):
        store.range_keys('identity/')
    store.reply = {'header': {'revision': '1'}, 'kvs': [{}] * 3}
    with pytest.raises(HAError, match='invalid_etcd_response'):
        store.range_keys('identity/', limit=2)


def test_memory_store_mirrors_delete_and_paging():
    store = MemoryStore()
    store.txn([], [(f'identity/audit/{n:03d}', {'n': n}, None) for n in range(5)])
    first = store.range_keys('identity/audit/', limit=2)
    assert [k for k, _ in first['keys']] == ['identity/audit/000', 'identity/audit/001'] and first['more']
    rest = store.range_keys('identity/audit/', after='identity/audit/001', limit=10, revision=first['revision'])
    assert [k for k, _ in rest['keys']] == ['identity/audit/002', 'identity/audit/003', 'identity/audit/004'] and not rest['more']
    revision = store.read('identity/audit/000')[1]
    assert store.txn([('identity/audit/000', 'revision', revision)], [('identity/audit/000', DELETE, None)])[0]
    assert store.read('identity/audit/000') == (None, 0)
    assert [k for k, _ in store.range_keys('identity/audit/')['keys']][0] == 'identity/audit/001'


def test_group_identity_run_and_group_view_delete():
    store, _nodes, group, _clock = cluster()
    group[0].bootstrap('owner', 'Engineer', OWNER)
    session = group[0].authenticate('owner', OWNER)
    key = 'identity/reviews/items/fixture'
    group[0]._run([key], lambda rows: ({key: {'v': 1}}, None, None))
    assert store.read(key)[0] == {'v': 1}

    def remove(rows):
        view = GroupView(group[0], rows, session['session_hash'])
        assert view.get(key) == {'v': 1}
        view.delete(key)
        assert view.get(key) is None
        return view.writes, {'deleted': True}, None
    assert group[0]._run([key], remove) == {'deleted': True}
    assert store.read(key) == (None, 0)

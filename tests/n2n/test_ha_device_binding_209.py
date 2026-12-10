"""Spec 209 T019 / A-05, FR-003 (HA): device-binding records and the HA phone gates.

Drives `GroupIdentity` over the in-memory quorum store, so every read and write
goes through the CAS `_run`; checks that any node sees a binding another node
wrote, and that `ClusterBorderOperations` refuses R14 work for phones in named
mode and acts as the bound account.
"""
from types import SimpleNamespace

import pytest

from bgp.federation.ha.border import ClusterBorderOperations
from bgp.federation.ha.device_binding import BINDINGS, TICKETS
from bgp.federation.ha.edge import VerifiedClusterDevice
from bgp.federation.device_binding import member_key, ticket_hash
from bgp.federation.protected_contract import ProtectedError
from test_ha_group_identity_202 import ENGINEER, configured

MEMBER, FINGERPRINT, GENERATION = 'test/phone1', 'f' * 64, '00000000-0000-4000-8000-000000000209'



@pytest.fixture
def ha():
    store, _nodes, group, clock, owner, _account = configured()
    engineer = group[0].authenticate('reader', ENGINEER)
    return SimpleNamespace(store=store, group=group, clock=clock, owner=owner, engineer=engineer)


def bind(ha, who, member=MEMBER, node=0):
    ticket = ha.group[node].device_bind_ticket(who['cookie'])['ticket']
    return ha.group[node].bind_device(ticket, member, FINGERPRINT, GENERATION)


def test_a_binding_written_on_one_node_is_seen_on_every_node(ha):
    bound = bind(ha, ha.engineer)
    assert bound['subject'] == ha.engineer['principal']['subject']
    for node in ha.group:
        assert node.device_principal(MEMBER, FINGERPRINT, GENERATION) == ha.engineer['principal']
    record, _ = ha.store.read(BINDINGS + member_key(MEMBER))
    assert set(record) == {'account', 'subject', 'member_id', 'key_fingerprint', 'enrollment_generation',
                           'account_epoch', 'bound_ms'}


def test_tickets_are_single_use_expire_and_are_bounded(ha):
    node = ha.group[0]
    ticket = node.device_bind_ticket(ha.engineer['cookie'])['ticket']
    node.bind_device(ticket, MEMBER, FINGERPRINT, GENERATION)
    assert ha.store.read(TICKETS + ticket_hash(ticket)) == (None, 0)
    with pytest.raises(ProtectedError, match='invalid_device_ticket'):
        ha.group[1].bind_device(ticket, 'test/phone2', FINGERPRINT, GENERATION)
    stale = node.device_bind_ticket(ha.engineer['cookie'])['ticket']
    ha.clock[0] += 60_000
    with pytest.raises(ProtectedError, match='invalid_device_ticket'):
        node.bind_device(stale, 'test/phone2', FINGERPRINT, GENERATION)
    assert ha.store.read(TICKETS + ticket_hash(stale)) == (None, 0)
    for _ in range(4):
        node.device_bind_ticket(ha.engineer['cookie'])
    with pytest.raises(ProtectedError, match='device_ticket_capacity'):
        node.device_bind_ticket(ha.engineer['cookie'])
    # Expired tickets are purged when the next one is issued.
    ha.clock[0] += 60_000
    node.device_bind_ticket(ha.engineer['cookie'])
    with pytest.raises(ProtectedError):
        node.device_bind_ticket('F' * 43)


def test_wrong_key_generation_or_unknown_member_is_unbound(ha):
    bind(ha, ha.engineer)
    node = ha.group[1]
    for member, fingerprint, generation in ((MEMBER, '0' * 64, GENERATION),
                                            (MEMBER, FINGERPRINT, '00000000-0000-4000-8000-000000000000'),
                                            ('test/unknown', FINGERPRINT, GENERATION)):
        with pytest.raises(ProtectedError, match='device_unbound'):
            node.device_principal(member, fingerprint, generation)


def test_account_changes_end_the_binding(ha):
    bind(ha, ha.engineer)
    node = ha.group[0]
    node.administer(ha.owner['cookie'], 'disable', name='reader')
    with pytest.raises(ProtectedError, match='device_unbound'):
        node.device_principal(MEMBER, FINGERPRINT, GENERATION)
    node.administer(ha.owner['cookie'], 'enable', name='reader')
    with pytest.raises(ProtectedError, match='device_unbound'):
        node.device_principal(MEMBER, FINGERPRINT, GENERATION)
    engineer = node.authenticate('reader', ENGINEER)
    assert node.device_list(engineer['cookie']) == {'devices': []}
    bind(ha, engineer)
    assert node.device_principal(MEMBER, FINGERPRINT, GENERATION) == engineer['principal']
    node.administer(ha.owner['cookie'], 'revoke', name='reader')
    with pytest.raises(ProtectedError, match='device_unbound'):
        node.device_principal(MEMBER, FINGERPRINT, GENERATION)


def test_one_phone_one_account_and_list_and_revoke(ha):
    bind(ha, ha.engineer)
    with pytest.raises(ProtectedError, match='device_already_bound'):
        bind(ha, ha.owner)
    bind(ha, ha.engineer)   # the same account may renew its binding (sessions are per node)
    bind(ha, ha.owner, member='test/phone2')
    node = ha.group[0]
    assert [d['member_id'] for d in node.device_list(ha.engineer['cookie'])['devices']] == [MEMBER]
    assert [d['member_id'] for d in node.device_list(ha.owner['cookie'])['devices']] == ['test/phone2']
    with pytest.raises(ProtectedError, match='administrator_required'):
        node.device_revoke(ha.engineer['cookie'], 'test/phone2')
    assert node.device_revoke(ha.engineer['cookie'], MEMBER) == {'revoked': True}
    with pytest.raises(ProtectedError, match='device_unbound'):
        node.device_principal(MEMBER, FINGERPRINT, GENERATION)
    assert node.device_list(ha.engineer['cookie']) == {'devices': []}
    assert node.device_revoke(ha.owner['cookie'], 'test/phone2') == {'revoked': True}
    with pytest.raises(ProtectedError, match='unknown_device'):
        node.device_revoke(ha.owner['cookie'], 'test/phone2')


def test_named_ha_refuses_r14_for_phones_but_keeps_reads():
    ops = SimpleNamespace(open_lab=False)
    check = lambda action, params: ClusterBorderOperations._check_work_context(ops, params, action)
    device = {'auth_context': {'access_mode': 'cluster-device-proof'}}
    for action, extra in (('catalog', {}), ('prepare', {}), ('combined_prepare', {}),
                          ('decision', {'decision': 'approve'})):
        with pytest.raises(ProtectedError, match='named_review_required'):
            check(action, {**device, **extra})
    for action, extra in (('status', {}), ('reconcile', {}), ('decision', {'decision': 'deny'}),
                          ('combined_cancel', {}), ('combined_status', {})):
        check(action, {**device, **extra})
    ops.open_lab = True
    check('prepare', device)


def test_named_ha_phone_acts_as_its_bound_account(ha):
    binding = {'member_id': MEMBER, 'key_fingerprint': FINGERPRINT, 'enrollment_generation': GENERATION,
               'principal': {'issuer': 'device-key', 'subject': 's', 'display_name': 'Phone', 'roles': ['device-operator']}}
    device = VerifiedClusterDevice(binding, None, 1)
    ops = SimpleNamespace(open_lab=False, owner=ha.group[0], current=None)
    with pytest.raises(ProtectedError, match='device_unbound'), ClusterBorderOperations._owner(ops, device):
        pass
    bind(ha, ha.engineer)
    with ClusterBorderOperations._owner(ops, device) as principal:
        assert principal == ha.engineer['principal']
    ops.open_lab = True
    with ClusterBorderOperations._owner(ops, device) as principal:
        assert principal['issuer'] == 'device-key'


def test_the_phone_can_end_its_own_binding_on_any_node(ha):
    """Spec 209 CLI-04 (HA): an unbind on one node is seen on every node; a wrong key does nothing."""
    bind(ha, ha.engineer)
    assert ha.group[1].unbind_device(MEMBER, 'e' * 64, GENERATION) == {'revoked': False}
    assert ha.group[1].unbind_device(MEMBER, FINGERPRINT, GENERATION) == {'revoked': True}
    for node in ha.group:
        with pytest.raises(ProtectedError, match='device_unbound'):
            node.device_principal(MEMBER, FINGERPRINT, GENERATION)
    assert ha.group[2].unbind_device(MEMBER, FINGERPRINT, GENERATION) == {'revoked': False}
    assert ha.group[0].device_list(ha.engineer['cookie']) == {'devices': []}

"""Spec 209 T024a / FR-034, CLI-03: the client-asserted confirmation method.

Every decide contract accepts an optional `confirmation_method` in {biometric,
passcode, none}. It is recorded in the decision's audit event and never changes
who may decide. Unknown values are refused.
"""
import asyncio

import pytest

from bgp.federation import named_reviews
from bgp.federation.protected_contract import CONFIRMATION_METHODS, ProtectedError, confirmation_method
from protected_support_171 import OperationPair, module
from test_named_reviews_206 import setup  # noqa: F401
from test_team_knowledge_208 import team  # noqa: F401

LegacyError = module('protected_contract').ProtectedError


def test_the_contract_helper_accepts_only_known_methods():
    assert CONFIRMATION_METHODS == ('biometric', 'passcode', 'none')
    assert confirmation_method({'a': 1}, 'a') is None
    for method in CONFIRMATION_METHODS:
        assert confirmation_method({'a': 1, 'confirmation_method': method}, 'a') == method
    for bad in ('face', '', None, 1, ['biometric']):
        with pytest.raises(ProtectedError, match='invalid_confirmation_method'):
            confirmation_method({'a': 1, 'confirmation_method': bad}, 'a')
    with pytest.raises(ProtectedError):
        confirmation_method({'a': 1, 'other': 'x'}, 'a')


# ---- legacy single-owner decision (Mobile `owner_client.dart` decide) ------------------------

def legacy_decide(pair, prepared, decision, **extra):
    return pair.border.decision({'auth_context': pair.auth, 'operation_id': prepared['operation_id'],
                                 'revision': prepared['revision'], 'review_digest': prepared['review_digest'],
                                 'decision': decision, **extra})


def test_the_legacy_decision_records_the_method_and_refuses_unknown_values(tmp_path):
    async def run():
        pair = OperationPair(tmp_path)
        try:
            prepared = await pair.prepare()
            with pytest.raises(LegacyError, match='invalid_confirmation_method'):
                await legacy_decide(pair, prepared, 'approve', confirmation_method='face')
            assert not [e for e, _ in pair.audit_events if e == 'protected_approval']
            await legacy_decide(pair, prepared, 'approve', confirmation_method='biometric')
            approval = [r for e, r in pair.audit_events if e == 'protected_approval']
            assert approval[-1]['confirmation_method'] == 'biometric'
            await pair.drain()
            denied = await pair.prepare(nonce='fixture-request-2')
            await legacy_decide(pair, denied, 'deny')
            denial = [r for e, r in pair.audit_events if e == 'protected_denial']
            assert 'confirmation_method' not in denial[-1]
        finally:
            await pair.border.close()
    asyncio.run(run())


# ---- named reviews (R17) ----------------------------------------------------------------------

@pytest.fixture
def payloads(monkeypatch):
    seen = []
    original = named_reviews.append_payload

    def spy(tx, payload):
        seen.append(dict(payload))
        return original(tx, payload)
    monkeypatch.setattr(named_reviews, 'append_payload', spy)
    return seen


def named_decide(b, cookie, row, **extra):
    data = {k: row[k] for k in ('review_id', 'revision', 'digest', 'confirmation')}
    return b.named_review(cookie, dict(data, action='decide', decision='approve', **extra))


def test_a_named_decision_audits_the_method_and_it_never_grants_authority(setup, payloads):  # noqa: F811
    a, b, _admin, users, plan, _grants, _home, _now = setup
    a.named_prepare(users['engineer'], plan)
    opened = b.named_review(users['reviewer'], {'action': 'review', 'review_id': plan['operation_id']})
    # An attested method does not let someone who is not the reviewer decide.
    with pytest.raises(ProtectedError, match='review_not_found'):
        named_decide(a, users['alias'], opened, confirmation_method='biometric')
    with pytest.raises(ProtectedError, match='invalid_confirmation_method'):
        named_decide(b, users['reviewer'], opened, confirmation_method='retina')
    assert named_decide(b, users['reviewer'], opened, confirmation_method='passcode')['state'] == 'approved'
    approved = [p for p in payloads if p['event'] == 'approved']
    assert approved[-1]['confirmation_method'] == 'passcode'
    assert 'confirmation_method' in named_reviews.AUDIT_FIELDS
    # The other review actions take no method.
    with pytest.raises(ProtectedError):
        b.named_review(users['reviewer'], {'action': 'status', 'review_id': plan['operation_id'],
                                           'confirmation_method': 'none'})


# ---- team knowledge (R19) ---------------------------------------------------------------------

def test_a_team_knowledge_decision_audits_the_method(team, payloads):  # noqa: F811
    t = team
    ref = t.confirm()
    t.call('reviewer', 'inspect', **ref)
    with pytest.raises(ProtectedError, match='invalid_confirmation_method'):
        t.call('reviewer', 'decide', **ref, decision='approve', confirmation_method='face')
    with pytest.raises(ProtectedError):
        t.call('reviewer', 'inspect', **ref, confirmation_method='none')
    assert t.call('reviewer', 'decide', **ref, decision='approve', confirmation_method='none')['state'] == 'approved'
    approved = [p for p in payloads if p['event'] == 'team_knowledge_approved']
    assert approved[-1]['confirmation_method'] == 'none'
    assert all('confirmation_method' not in p for p in payloads if p['event'] == 'team_knowledge_confirmed')


# ---- HA legacy decision -----------------------------------------------------------------------

@pytest.mark.asyncio
async def test_the_ha_decision_records_the_method_and_refuses_unknown_values(tmp_path):
    from bgp.federation.ha.border import ClusterBorderOperations
    from bgp.federation.ha.config import HAError
    from bgp.federation.ha.node import ClusterNode
    from ha_support_179 import cluster_with_keys
    from test_ha_execution_contract_179 import ha_approval

    _store, manifest, authorities, keys = cluster_with_keys()
    _, member, payload = ha_approval()
    catalog = {'member': payload['member'], 'model_profiles': [payload['model_profile']],
               'tools': [dict(payload['tool_call'], limits={k: v for k, v in payload['limits'].items() if k != 'expires_at_ms'})]}

    class Channel:
        strict = trusted = True
        _closed = False
        protected_peer_binding = payload['member']

        async def call(self, method, params, timeout):
            if method == 'execution/catalog':
                return catalog
            dispatch = params['dispatch']['payload']
            return {key: dispatch[key] for key in ('operation_id', 'attempt_id')}
    audits = []
    node = ClusterNode(authorities[0], private_key=keys[0], ca_file='unused', cert_file='unused', key_file='unused')
    node.ledger.enroll_member(payload['member'], member['cert_pem'])
    operations = ClusterBorderOperations(node, state_dir=tmp_path / 'private',
                                         member_channels={payload['member']['member_id']: Channel()},
                                         audit_writer=lambda event, record: audits.append((event, record)) or 'audit')
    operations.lab_read_only = True
    context = {'access_mode': 'open-lab', 'installation_id': operations.identity['installation_id'], **manifest.audience}
    cat = await operations.catalog({'auth_context': context})
    prepared = await operations.prepare({'auth_context': context, 'client_nonce': 'nonce-fixture',
        'catalog_revision': cat['revision'], 'member_id': payload['member']['member_id'],
        'model_profile_id': payload['model_profile']['profile_id'], 'tool': payload['tool_call']['tool'],
        'arguments': payload['tool_call']['arguments']})
    decision = {'auth_context': context, 'operation_id': prepared['operation_id'], 'revision': prepared['revision'],
                'review_digest': prepared['review_digest'], 'decision': 'approve'}
    with pytest.raises((HAError, ProtectedError), match='invalid_confirmation_method'):
        await operations.decision(dict(decision, confirmation_method='face'))
    await operations.decision(dict(decision, confirmation_method='biometric'))
    assert [r for e, r in audits if e == 'protected_approval'][-1]['confirmation_method'] == 'biometric'

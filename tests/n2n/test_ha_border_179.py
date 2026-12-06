import uuid
from types import SimpleNamespace

import pytest

from bgp.federation import protected_contract as c
from bgp.federation.ha.border import ClusterBorderOperations
from bgp.federation.ha.node import ClusterNode
from bgp.federation.ha.config import HAError
from ha_support_179 import cluster_with_keys
from test_ha_execution_contract_179 import ha_approval


@pytest.mark.asyncio
@pytest.mark.parametrize('lost_submit', [True, False])
async def test_reconcile_reports_original_unknown_without_second_dispatch(tmp_path, lost_submit):
    store, manifest, authorities, keys = cluster_with_keys()
    _, member, payload = ha_approval()
    catalog = {'member': payload['member'], 'model_profiles': [payload['model_profile']],
        'tools': [dict(payload['tool_call'], limits={k:v for k,v in payload['limits'].items() if k != 'expires_at_ms'})]}
    submissions = []
    class Channel:
        strict = trusted = True
        _closed = False
        protected_peer_binding = payload['member']
        async def call(self, method, params, timeout):
            if method == 'execution/catalog': return catalog
            if method == 'execution/submit':
                submissions.append(params)
                if lost_submit:
                    raise ConnectionError('controlled lost submit acknowledgement')
                dispatch = params['dispatch']['payload']
                return {key: dispatch[key] for key in ('operation_id', 'attempt_id')}
            return {'operation_id': params['operation_id'], 'receipt_ready': False, 'state': 'outcome_unknown',
                    'attempt_id': submissions[0]['dispatch']['payload']['attempt_id']}
    node = ClusterNode(authorities[0], private_key=keys[0], ca_file='unused', cert_file='unused', key_file='unused')
    node.ledger.enroll_member(payload['member'], member['cert_pem'])
    operations = ClusterBorderOperations(node, state_dir=tmp_path/'private',
        member_channels={payload['member']['member_id']: Channel()}, audit_writer=lambda *args: 'controlled-audit')
    operations.lab_read_only = True  # spec 209 FR-005 opt-in
    context = {'access_mode': 'open-lab', 'installation_id': operations.identity['installation_id'], **manifest.audience}
    cat = await operations.catalog({'auth_context': context})
    prepared = await operations.prepare({'auth_context': context, 'client_nonce': 'nonce-fixture',
        'catalog_revision': cat['revision'], 'member_id': payload['member']['member_id'],
        'model_profile_id': payload['model_profile']['profile_id'], 'tool': payload['tool_call']['tool'],
        'arguments': payload['tool_call']['arguments']})
    decision = {'auth_context': context, 'operation_id': prepared['operation_id'], 'revision': prepared['revision'],
                'review_digest': prepared['review_digest'], 'decision': 'approve'}
    unknown = await operations.decision(decision)
    assert unknown['state'] == ('outcome_unknown' if lost_submit else 'dispatch_claimed')
    assert unknown['may_have_executed']
    assert len(submissions) == 1
    assert submissions[0]['approval']['schema'] == c.HA_APPROVAL
    assert submissions[0]['dispatch']['payload']['attempt_id']
    again = await operations.decision(decision)
    assert again['operation_id'] == unknown['operation_id'] and len(submissions) == 1
    query = {'auth_context': context, 'operation_id': unknown['operation_id']}
    reconciled = await operations.reconcile(query)
    assert reconciled['state'] == 'outcome_unknown'
    if not lost_submit:
        assert reconciled['error_code'] == 'member_outcome_unknown'
    assert (await operations.reconcile(query))['revision'] == reconciled['revision']
    assert len(submissions) == 1
    foreign = dict(context, cluster_id=str(uuid.uuid4()))
    with pytest.raises(HAError, match='cluster_context_refused'):
        await operations.status({'auth_context': foreign, 'operation_id': unknown['operation_id']})
    store.available = False
    retained = await operations.status({'auth_context': context, 'operation_id': unknown['operation_id']})
    assert retained['operation_id'] == unknown['operation_id'] and retained['allowed_actions'] == []
    assert retained['observation']['kind'] == 'retained' and retained['observation']['reason'] == 'no_quorum'
    assert len(submissions) == 1
    with pytest.raises(HAError, match='no_quorum'):
        await operations.decision(decision)

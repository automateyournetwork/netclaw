import asyncio
from types import SimpleNamespace

import pytest

from test_ha_group_identity_202 import OWNER, ENGINEER
from bgp.federation import protected_contract as c, named_delegation as named
from bgp.federation.ha.named_records import key, lookup

from test_named_external_206 import external as external  # shared two-organization fixture


def identity(x):
    g = x.b.ops.owner
    g.bootstrap('admin', 'Local admin', OWNER)
    admin = g.authenticate('admin', OWNER)['cookie']
    g.resource_policy(admin, {'action': 'seed', 'revision': 0})
    account = g.administer(admin, 'add', name='local_reader', display='Recipient Reader', password=ENGINEER)
    session = g.authenticate('local_reader', ENGINEER)
    g.resource_policy(
        admin,
        {
            'action': 'replace',
            'revision': 1,
            'bindings': [
                {
                    'role': 'Viewer',
                    'actions': ['diagnose'],
                    'subject': {'account': account['subject']},
                    'scope': dict(
                        named.scope(g.manifest.cluster_id, x.binding['member_id'])[0], other='none'
                    ),
                    'effect': 'allow',
                    'from_ms': 0,
                    'until_ms': g.now() + 600000,
                }
            ],
        },
    )
    x.auth = {k: session[k] for k in ('principal', 'session_hash', 'auth_generation')}
    x.group_params = dict(x.params, auth_context=x.auth)
    del x.group_params['peer_cluster_id']
    x.group_status = {k: x.group_params[k] for k in ('auth_context', 'client_nonce')}
    x.withdraw_group = lambda: g.resource_policy(admin, {'action': 'replace', 'revision': 2, 'bindings': []})


@pytest.mark.parametrize('fault', ['none', 'lost', 'user', 'member', 'quorum'])
def test_group_uses_own_authority_and_original_member_ack(external, fault):
    x = external
    identity(x)
    x.b.ops.federation = None
    if fault == 'lost':
        x.loss = True
    if fault == 'user':
        x.at_spend = x.withdraw_group
    if fault == 'member':
        az = x.member.named_peer_authorizer
        x.at_spend = lambda: az.revoke(az.list_grants()[0]['id'])
    if fault == 'quorum':

        def unavailable():
            raise c.ProtectedError('quorum_unavailable', 503)

        x.at_spend = lambda: setattr(x.b.ops.owner, 'current', unavailable)
    try:
        initial = asyncio.run(x.b.ops.named_read(x.group_params))
    except c.ProtectedError:
        assert fault in ('user', 'quorum') and not x.effects
        return
    if fault == 'member':
        assert initial['state'] == 'refused' and not x.effects
        return
    assert initial['state'] == ('outcome_unknown' if x.loss else 'succeeded') and x.effects == [
        initial['operation_id']
    ]
    recovered = asyncio.run(x.b.ops.named_read_status(x.group_status))
    row = asyncio.run(lookup(x.b.ops.owner, key('group', recovered['operation_id'])))
    assert row['assertion']['schema'] == named.INTERNAL and row['confirmation']['schema'] == named.CONFIRM
    assert recovered['state'] == 'succeeded' and x.effects == [recovered['operation_id']] and not x.packets


def test_hermes_group_mode_requires_explicit_validated_diagnostic_profile():
    from bgp.federation.ha.member import named_hermes_profile
    from bgp.federation.protected_selection import ProfiledExecutor

    group = SimpleNamespace(value={'identity_policy': 'named-local-v1'})
    profiled = object.__new__(ProfiledExecutor)
    configured = {
        'catalog': {'model_profiles': [{'runtime_kind': 'hermes'}], 'tools': [{'tool': named.TOOL}]},
        'runtime': {'profiles': [{'runtime': {'mcp': {'kind': 'subnet_summary'}}}]},
    }
    assert named_hermes_profile(group, profiled, configured)
    assert not named_hermes_profile(group, profiled, None)
    assert not named_hermes_profile(SimpleNamespace(value={}), profiled, configured)
    assert not named_hermes_profile(group, object(), configured)
    configured['catalog']['tools'].append({'tool': 'unrelated_tool'})
    assert not named_hermes_profile(group, profiled, configured)


def test_diagnostic_only_member_refuses_other_group_effect_methods():
    from bgp.federation.ha.member import ClusterMemberOperations

    class DiagnosticMember:
        named_diagnostics_only = True

    member = DiagnosticMember()
    for method in (ClusterMemberOperations.submit, ClusterMemberOperations.named_group_change):
        with pytest.raises(c.ProtectedError, match='ha_runtime_unqualified'):
            asyncio.run(method(member, None, {}))

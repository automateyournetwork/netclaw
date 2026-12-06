import asyncio
from types import SimpleNamespace

import pytest

import ha_support_179
from test_ha_contract_179 import manifest_fixture
from test_ha_federation_198 import world
from test_ha_group_identity_202 import OWNER, ENGINEER
from bgp.federation import protected_contract as c
from bgp.federation.ha.identity import GroupIdentity
from bgp.federation.ha import named_peer
from bgp.federation.named_delegation import scope, TOOL


def test_independent_named_groups_check_exact_remote_member_and_withdrawals(tmp_path, monkeypatch):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')

    def named_manifest():
        manifest, ca, key = manifest_fixture()
        manifest['identity_policy'] = 'named-local-v1'
        return manifest, ca, key

    monkeypatch.setattr(ha_support_179, 'manifest_fixture', named_manifest)
    a, b, fa, fb = world(tmp_path)
    for group in (a, b):
        group.ops.named_launch_opt_in = True
        group.ops.owner = GroupIdentity(
            group.authorities[0], group.ops.identity['installation_id'], current=lambda: None
        )
    origin = a.ops.owner
    origin.bootstrap('admin', 'Admin', OWNER)
    admin = origin.authenticate('admin', OWNER)['cookie']
    origin.resource_policy(admin, {'action': 'seed', 'revision': 0})
    user = origin.administer(admin, 'add', name='reader', display='Private Name', password=ENGINEER)
    session = origin.authenticate('reader', ENGINEER)
    auth = {k: session[k] for k in ('principal', 'auth_generation', 'session_hash')}
    member = b.stub.protected_peer_binding['member_id']
    fb.registry.peer(a.manifest.cluster_id).grant = {
        'actions': ['named_diagnose'],
        'members': [member],
        'tools': [TOOL],
    }
    resources = scope(b.manifest.cluster_id, member)
    until = origin.now() + 60000
    origin.resource_policy(
        admin,
        {
            'action': 'replace',
            'revision': 1,
            'bindings': [
                {
                    'role': 'Viewer',
                    'subject': {'account': user['subject']},
                    'actions': ['diagnose'],
                    'scope': dict(resources[0], other='none'),
                    'effect': 'allow',
                    'from_ms': 0,
                    'until_ms': until,
                }
            ],
        },
    )
    args = {'cidr': '192.0.2.0/28'}
    exact_tool = dict(b.stub.payload['tool_call'], tool=TOOL, arguments=args, arguments_sha256=c.sha256(args))
    member_reads, packets = [], []

    async def catalog(method, params, timeout=0):
        assert method == 'execution/named-catalog' and params == {'arguments': args}
        member_reads.append(method)
        return {'member': b.stub.protected_peer_binding, 'tool_call': exact_tool}

    b.stub.call = catalog
    channel = SimpleNamespace(peer_cluster_id=a.manifest.cluster_id, peer_node_id=a.node.node_id)

    async def send(cluster, method, request):
        assert cluster == b.manifest.cluster_id and method == 'n2n/peer/named-check'
        packets.append(request)
        return await fb.handle_named_check(channel, request)

    fa.links = send
    params = {
        'auth_context': auth,
        'peer_cluster_id': b.manifest.cluster_id,
        'member_id': member,
        'tool': TOOL,
        'arguments': args,
    }

    def preflight():
        return asyncio.run(a.ops.named_peer_check(params))

    with pytest.raises(c.ProtectedError, match='named_export_denied'):
        preflight()
    assert not packets and not member_reads
    fa.registry.peer(b.manifest.cluster_id).named_export = {
        'actions': ['named_diagnose'],
        'members': [member],
        'tools': [TOOL],
    }
    result = preflight()
    assert (
        result['eligible']
        and result['phase'] == 'preflight'
        and result['tool_sha256'] == c.sha256(exact_tool)
    )
    assert len(member_reads) == 1 and b.stub.submissions == 0
    assert (
        user['subject'] not in str(packets[0])
        and session['cookie'] not in str(packets[0])
        and 'Private Name' not in str(packets[0])
    )
    first = packets[0]['assertion']['payload']['alias']
    preflight()
    assert packets[1]['assertion']['payload']['alias'] == first
    other = SimpleNamespace(
        audience={'cluster_id': a.manifest.cluster_id, 'generation': b.manifest.generation}
    )
    assert named_peer.origin_permission(origin, auth, other, resources)[1] != first
    with pytest.raises(c.ProtectedError, match='peer_replay'):
        asyncio.run(fb.handle_named_check(channel, packets[0]))
    fb.registry.peer(a.manifest.cluster_id).grant = dict(actions=['prepare'], members=['*'], tools=['*'])
    with pytest.raises(c.ProtectedError, match='peer_grant_denied'):
        preflight()
    assert len(member_reads) == 2
    origin.resource_policy(admin, {'action': 'replace', 'revision': 2, 'bindings': []})
    with pytest.raises(c.ProtectedError, match='named_resource_refused'):
        preflight()
    assert len(packets) == 3
    assert b.stub.submissions == 0


def test_named_export_is_independent_and_legacy_generator_cannot_enable_it():
    from bgp.federation.ha import federation as fed

    grant = {'actions': ['named_diagnose'], 'members': ['example-member'], 'tools': [TOOL]}
    assert 'named_diagnose' not in fed.ACTIONS
    assert not named_peer.allowed(None, 'example-member')
    assert named_peer.allowed(fed.validate_grant(grant), 'example-member')
    assert not named_peer.allowed(grant, 'another-member')
    assert not named_peer.allowed(dict(grant, tools=['other']), 'example-member')

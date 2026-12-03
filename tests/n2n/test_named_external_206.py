"""Two independent group authorities, distinct signing keys and a machine-only member."""

import asyncio
from types import SimpleNamespace

import pytest

import ha_support_179
from test_ha_contract_179 import manifest_fixture
from test_ha_federation_198 import world
from test_ha_group_identity_202 import OWNER, ENGINEER
from protected_support_171 import OperationPair
from bgp.federation import protected_contract as c, named_delegation as named
from bgp.federation.authorization import Authorizer
from bgp.federation.manager import FederationManager
from bgp.federation.ha import named_external as ext
from bgp.federation.ha.admission import MemberAdmission
from bgp.federation.ha.effect import scope as handoff_scope
from bgp.federation.ha.identity import GroupIdentity
from bgp.federation.ha.member import ClusterMemberOperations


@pytest.fixture
def external(tmp_path, monkeypatch):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')

    def manifest():
        info, ca, key = manifest_fixture()
        info['identity_policy'] = 'named-local-v1'
        return info, ca, key

    monkeypatch.setattr(ha_support_179, 'manifest_fixture', manifest)
    a, b, fa, fb = world(tmp_path)
    x = SimpleNamespace(
        a=a, b=b, fa=fa, fb=fb, effects=[], packets=[], audit=[], loss=False, at_spend=lambda: None
    )
    for g in (a, b):
        g.ops.named_launch_opt_in = True
        g.ops.owner = GroupIdentity(g.authorities[0], g.ops.identity['installation_id'], current=lambda: None)
    authority = a.ops.owner
    authority.bootstrap('admin', 'Admin', OWNER)
    admin = authority.authenticate('admin', OWNER)['cookie']
    authority.resource_policy(admin, {'action': 'seed', 'revision': 0})
    user = authority.administer(
        admin, 'add', name='origin-operator', display='Private Origin Person', password=ENGINEER
    )
    session = authority.authenticate('origin-operator', ENGINEER)
    auth = {k: session[k] for k in ('principal', 'auth_generation', 'session_hash')}
    x.binding = b.stub.protected_peer_binding
    member = x.binding['member_id']
    grant = {
        'role': 'Viewer',
        'subject': {'account': user['subject']},
        'actions': ['diagnose'],
        'scope': dict(named.scope(b.manifest.cluster_id, member)[0], other='none'),
        'effect': 'allow',
        'from_ms': 0,
        'until_ms': authority.now() + 600000,
    }
    authority.resource_policy(admin, {'action': 'replace', 'revision': 1, 'bindings': [grant]})
    x.withdraw = lambda: authority.resource_policy(
        admin, {'action': 'replace', 'revision': 2, 'bindings': []}
    )
    fb.registry.peer(a.manifest.cluster_id).grant = {
        'actions': ['named_diagnose'],
        'members': [member],
        'tools': [named.TOOL],
    }
    fa.registry.peer(b.manifest.cluster_id).named_export = {
        'actions': ['named_diagnose'],
        'members': [member],
        'tools': [named.TOOL],
    }
    args = {'cidr': '192.0.2.0/28'}
    x.params = {
        'auth_context': auth,
        'peer_cluster_id': b.manifest.cluster_id,
        'member_id': member,
        'tool': named.TOOL,
        'arguments': args,
        'client_nonce': 'original-nonce',
    }
    x.status = {k: x.params[k] for k in ('auth_context', 'peer_cluster_id', 'client_nonce')}
    tool = b.stub.catalog['tools'][0]
    tool.update(tool=named.TOOL, arguments=args, arguments_sha256=c.sha256(args))
    pair = OperationPair(tmp_path / 'machine')
    m = x.member = pair.member
    m.manifest, m.identity, m.named_launch_opt_in = b.manifest, x.binding, True
    m.now, m.catalog_provider = fa.now, lambda: b.stub.catalog
    m.config = {}
    m.signer = lambda k, p: c.sign(k, p, b.stub.key_pem)
    m._trust = lambda border: (
        b.manifest.node(b.node.node_id)['certificate'] if border == b.ops.identity else None
    )
    m.attachments = SimpleNamespace(contact_epoch=lambda: 1)
    m.journal = MemberAdmission(
        tmp_path / 'journal', b.manifest, x.binding, contact_epoch=m.attachments.contact_epoch
    )
    m.named_peer_authorizer = Authorizer(FederationManager(base_dir=tmp_path / 'local-policy'))
    m.named_peer_authorizer.classify('tool', named.PEER_TOOL, 'read')
    m.named_peer_authorizer.grant(member, 'tool', named.PEER_TOOL, access_class='read')
    to_member = SimpleNamespace(
        strict=True, trusted=True, _closed=False, protected_peer_binding=b.ops.identity
    )
    m._channel = lambda ch, bind: c.require(
        ch is to_member and bind == b.ops.identity, 'foreign_channel', 403
    )

    async def claim(method, params):
        if method == 'execution/named-group-claim':
            from bgp.federation.ha import named_internal

            x.at_spend()
            return await named_internal.member_claim(b.ops, b.stub, params)
        assert method == 'execution/named-external-claim'
        return await ext.member_claim(b.ops, b.stub, params)

    to_member.call = claim

    async def member_call(method, params, timeout):
        if method == 'execution/named-catalog':
            return await m.named_catalog(to_member, params)
        if method == 'execution/named-ack':
            return named.accept_ack(m, to_member, params)
        if method in ('execution/named-external-result', 'execution/named-group-result'):
            return await ClusterMemberOperations.named_external_result(m, to_member, params)
        if method == 'execution/named-group-submit':
            signed = await named.member_submit(m, to_member, params, group=True)
            if x.loss:
                raise ConnectionError('lost group result')
            return signed
        assert method == 'execution/named-external-submit'
        x.last_child = params['assertion']
        return await named.member_submit(m, to_member, params, external=True)

    b.stub.call = member_call

    async def send(f, src, method, params):
        ch = SimpleNamespace(peer_cluster_id=src.manifest.cluster_id, peer_node_id=src.node.node_id)
        if method == 'n2n/peer/named-check':
            return await f.handle_named_check(ch, params)
        assert method == 'n2n/peer/named-read'
        x.packets.append(params['packet'])
        verb = params['packet']['payload']['verb']
        if verb == 'spend':
            x.at_spend()
        response = await f.handle_named_read(ch, params)
        if verb == 'dispatch' and x.loss:
            raise ConnectionError('lost response')
        return response

    fa.links = lambda cluster, method, params: send(fb, a, method, params)
    fb.links = lambda cluster, method, params: send(fa, b, method, params)

    async def native(_, p, admit):
        async def invoke():
            handoff_scope('tool').handoff('tool')
            x.effects.append(p['operation_id'])
            return args

        return await admit(invoke)

    monkeypatch.setattr(named, 'native_read', native)
    return x


@pytest.mark.parametrize(
    'fault', ['none', 'response_loss', 'origin_revoked', 'recipient_revoked', 'member_revoked', 'quorum']
)
def test_cross_org_last_use_and_original_status(external, fault):
    x = external
    if fault == 'response_loss':
        x.loss = True
    if fault == 'origin_revoked':
        x.at_spend = x.withdraw
    if fault == 'recipient_revoked':
        x.at_spend = lambda: setattr(
            x.fb.registry.peer(x.a.manifest.cluster_id),
            'grant',
            dict(actions=['catalog'], members=['*'], tools=['*']),
        )
    if fault == 'member_revoked':
        az = x.member.named_peer_authorizer
        x.at_spend = lambda: az.revoke(az.list_grants()[0]['id'])
    if fault == 'quorum':

        def unavailable():
            raise c.ProtectedError('authority_unavailable', 503)

        x.at_spend = lambda: setattr(x.a.ops.owner, 'current', unavailable)
    try:
        result = asyncio.run(x.a.ops.named_peer_diagnose(x.params))
    except c.ProtectedError:
        assert fault in ['origin_revoked', 'quorum'] and not x.effects
        return
    if fault in ['origin_revoked', 'recipient_revoked', 'member_revoked', 'quorum']:
        assert result['state'] in ('refused', 'outcome_unknown') and not x.effects
    else:
        assert result['state'] == ('outcome_unknown' if x.loss else 'succeeded')
        assert x.effects == [result['operation_id']]
        assert asyncio.run(x.a.ops.named_peer_diagnose(x.params)) == result
        observed = asyncio.run(x.a.ops.named_peer_diagnose(x.status, status=True))
        assert observed['state'] == 'succeeded' and x.effects == [observed['operation_id']]
        assert x.params['auth_context']['principal']['subject'] not in str(x.packets)
        assert x.params['auth_context']['session_hash'] not in str(x.packets)
        assert x.params['client_nonce'] not in str(x.packets)
        assert sum(r['payload']['verb'] == 'dispatch' for r in x.packets) == 1
        row = asyncio.run(ext.lookup(x.a.ops.owner, ext.key('origin', result['operation_id'])))
        assert row['confirmation']['confirmation']['schema'] == named.CONFIRM
        assert row['confirmation']['ack']['payload']['upstream_sha256'] == c.sha256(row['upstream'])
        spend = next(r for r in x.packets if r['payload']['verb'] == 'spend')
        with pytest.raises(c.ProtectedError, match='named_claim_spent'):
            asyncio.run(
                ext.origin_spend(x.fa, x.fa.registry.peer(x.b.manifest.cluster_id), spend['payload']['body'])
            )


@pytest.mark.parametrize('changed', ['parent', 'target', 'revision', 'member', 'tool'])
def test_issuer_rejects_a_child_outside_its_original_envelope(external, changed):
    from copy import deepcopy

    x = external
    result = asyncio.run(x.a.ops.named_peer_diagnose(x.params))
    row = asyncio.run(ext.lookup(x.a.ops.owner, ext.key('origin', result['operation_id'])))
    peer = x.fa.registry.peer(x.b.manifest.cluster_id)
    original = x.last_child['payload']
    candidate = deepcopy(original)
    if changed == 'parent':
        candidate['parent_sha256'] = '0' * 64
    elif changed == 'target':
        candidate['recipient']['generation'] = x.a.manifest.generation
    elif changed == 'revision':
        candidate['revision'] += 1
    elif changed == 'member':
        candidate['member']['enrollment_generation'] += '-changed'
    else:
        arguments = {'cidr': '192.0.2.0/29'}
        candidate['tool_call'].update(arguments=arguments, arguments_sha256=c.sha256(arguments))
    signed = c.sign(named.EXTERNAL, candidate, x.b.keys[0])
    with pytest.raises(c.ProtectedError, match='named_result_mismatch'):
        ext.verify_child(x.a.ops, peer, row, signed)
    assert x.effects == [result['operation_id']]

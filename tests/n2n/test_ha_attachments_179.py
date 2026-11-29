"""Three outbound member attachments remain separate from cluster peer roles."""
import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest

from bgp.federation import certs, exporter_tls
from bgp.federation.ha.internal import MemberAttachments, accept_member
from bgp.federation.ha.config import HAError, sign_manifest, verify_manifest
from bgp.federation.ha.authority import Authority
from bgp.federation.ha.node import ClusterNode
from bgp.federation.protected_contract import key_id
from test_ha_authority_179 import MemoryStore
from test_ha_contract_179 import manifest_fixture


@asynccontextmanager
async def member_cluster(tmp_path):
    value, root, root_key = manifest_fixture()
    ca, ca_key = certs.create_risk_ca('attachment-tls')
    keys, paths = [], {}
    for i, node in enumerate(value['nodes']):
        node['certificate'], private = certs.issue_cert(ca, ca_key, node['identity'], san='member-border.test')
        node['key_id'] = key_id(node['certificate']); keys.append(private)
        for kind, content in [('cert', node['certificate']), ('key', private)]:
            path = tmp_path / (kind + str(i)); path.write_text(content); path.chmod(0o600)
            paths[kind + str(i)] = str(path)
    path = tmp_path / 'ca'; path.write_text(ca); paths['ca'] = str(path)
    # Reserve actual listeners before signing endpoints, preserving exact names.
    servers, accepted = [], {}
    runtime_nodes = []
    async def accept(index, reader, writer):
        channel = await accept_member(runtime_nodes[index], reader, writer,
            handlers={'execution/catalog': catalog}, on_authenticated=lambda ch: accepted.update({index: ch}))
        return channel
    async def catalog(channel, params): return {'controlled': True}
    async def listen(index, port):
        async def incoming(reader, writer):
            return await accept(index, reader, writer)
        return await exporter_tls.start_server(incoming, '127.0.0.1', port,
            cert_file=paths['cert'+str(index)], key_file=paths['key'+str(index)])

    try:
        for i in range(3):
            server = await listen(i, 0)
            servers.append(server)
            value['nodes'][i]['endpoints']['in2n'] = {'host': '127.0.0.1',
                'port': server.sockets[0].getsockname()[1], 'server_name': 'member-border.test'}
        manifest = verify_manifest(sign_manifest(value, root_key), root, expected_key_id=key_id(root))
        store = MemoryStore()
        for i, node in enumerate(manifest.nodes):
            authority = Authority(store, manifest, node['node_id'])
            if i == 0: authority.bootstrap(create=True); authority.campaign()
            runtime_nodes.append(ClusterNode(authority, private_key=keys[i], ca_file=paths['ca'],
                cert_file=paths['cert'+str(i)], key_file=paths['key'+str(i)]))
        member_cert, member_private = certs.create_self_signed('test-member')
        binding = {'installation_id': str(uuid.uuid4()), 'member_id': 'risk/member',
                   'key_id': key_id(member_cert), 'enrollment_generation': str(uuid.uuid4())}
        runtime_nodes[0].ledger.enroll_member(binding, member_cert)
        async def current(): return None
        attachments = MemberAttachments(manifest, binding, member_private, ca_file=paths['ca'],
                                         handlers={'execution/catalog': catalog}, current=current)
        try:
            yield attachments, servers, listen, accepted, store, binding
        finally:
            await attachments.close()
            for channel in accepted.values(): await channel.close()
    finally:
        for server in servers:
            server.close(); await server.wait_closed()

@pytest.mark.asyncio
async def test_one_member_attaches_to_three_distinct_borders_and_rejects_cluster_method(tmp_path):
    async with member_cluster(tmp_path) as (attachments, _, _, accepted, _, binding):
        manifest = attachments.manifest
        for node in manifest.nodes:
            await attachments.connect(node['node_id'])
        assert len(attachments.channels) == len(accepted) == 3
        assert len({ch.protected_peer_binding['installation_id'] for ch in attachments.channels.values()}) == 3
        for channel in accepted.values():
            assert channel.protected_peer_binding == binding
            assert await channel.call('execution/catalog', {}) == {'controlled': True}
            with pytest.raises(HAError, match='attachment_method_refused'):
                await channel.call('n2n/cluster/forward', {})
        old = attachments.channels[manifest.nodes[0]['node_id']]
        await old.close()
        assert len(attachments.channels) == 2
        replacement = await attachments.connect(manifest.nodes[0]['node_id'])
        assert replacement is not old and len(attachments.channels) == 3

async def wait_for_observation(attachments, predicate):
    async with asyncio.timeout(10):
        while not predicate(observation := attachments.observation()):
            await asyncio.sleep(0.02)
        return observation


@pytest.mark.asyncio
async def test_authenticated_but_silent_border_is_closed_and_redialed(tmp_path, monkeypatch):
    from bgp.federation.ha import internal

    # Shorten only the observation bound. The established TLS streams and the
    # normal heartbeat sender remain alive, so no socket-close event is needed.
    monkeypatch.setattr(internal, 'NCFED_HEARTBEAT_INTERVAL', 0.1)
    async with member_cluster(tmp_path) as (attachments, _, _, _, _, _):
        await attachments.start()
        await wait_for_observation(attachments, lambda s: s['connected'] == 3)
        original = list(attachments.channels.values())
        attempts = attachments.observation()['dial_attempts']
        await wait_for_observation(attachments, lambda s: s['connected'] == 0)
        assert attachments.contact_epoch() is None
        assert all(ch._closed for ch in original)
        await wait_for_observation(attachments, lambda s: s['connected'] == 3)
        assert attachments.observation()['dial_attempts'] >= attempts + 3


@pytest.mark.asyncio
async def test_member_goes_cold_and_keeps_redialing_only_enrolled_borders(tmp_path):
    async with member_cluster(tmp_path) as (attachments, servers, listen, accepted, store, binding):
        assert attachments.observation()['last_contact_age_s'] is None
        ports = [server.sockets[0].getsockname()[1] for server in servers]
        await attachments.start()
        await wait_for_observation(attachments, lambda s: s['connected'] == 3)
        initial_epoch = attachments.contact_epoch()
        assert initial_epoch is not None

        async def lose(index):
            servers[index].close()
            await accepted[index].close()
            await asyncio.wait_for(servers[index].wait_closed(), 5)

        await lose(0)
        partial = await wait_for_observation(attachments, lambda s: s['connected'] == 2)
        assert partial['state'] == 'partial' and partial['expected'] == 3
        assert attachments.contact_epoch() == initial_epoch
        await lose(1)
        await lose(2)
        cold = await wait_for_observation(attachments, lambda s: s['state'] == 'cold')
        assert cold['last_contact_age_s'] is not None
        assert attachments.contact_epoch() is None
        await wait_for_observation(attachments, lambda s: s['dial_attempts'] >= cold['dial_attempts'] + 3)
        with pytest.raises(HAError, match='border_transport_unavailable'):
            await attachments.send_admission({})

        # The surviving process must authenticate its enrollment anew. A live
        # socket whose Border cannot read quorum cannot restore that attachment.
        store.available = False
        servers[0] = await listen(0, ports[0])
        attempts = attachments.observation()['dial_attempts']
        await wait_for_observation(attachments, lambda s: s['dial_attempts'] >= attempts + 6)
        assert attachments.observation()['connected'] == 0
        store.available = True
        await wait_for_observation(attachments, lambda s: s['connected'] == 1)
        assert accepted[0].protected_peer_binding == binding
        assert attachments.contact_epoch() not in (None, initial_epoch)

        from bgp.federation.ha.operations import member_key
        key = member_key(binding)
        enrollment, revision = store.read(key)
        enrollment['state'] = 'revoked'
        assert store.txn([(key, 'revision', revision)], [(key, enrollment, None)])[0]
        await accepted[0].close()
        cold = await wait_for_observation(attachments, lambda s: s['state'] == 'cold')
        await wait_for_observation(attachments, lambda s: s['dial_attempts'] >= cold['dial_attempts'] + 6)
        assert attachments.observation()['connected'] == 0

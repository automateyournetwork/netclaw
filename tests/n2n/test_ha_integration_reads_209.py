"""Spec 209 FR-023 (A-07) on HA: a group Border relays integration reads to the member.

The group Border signs with its node key and learns the member certificate from the group
registration (ClusterLink). The HA member checks the assertion against its single group policy,
named-change-policy.json bound to the manifest domain, and reads with its own credentials.
"""

import asyncio
import time
from types import SimpleNamespace

import pytest

from bgp.federation import named_integration_read as nir, protected_contract as c, resource_catalog
from bgp.federation.ha import internal
from bgp.federation.ha.config import sign_manifest, verify_manifest
from bgp.federation.ha.named_change import domain
from test_ha_contract_179 import manifest_fixture
from test_integration_reads_member_209 import border_scan, rule, save, setup_pair, to_border_form
from test_resource_catalog_206 import inventory


def group_manifest():
    value, root_cert, root_key = manifest_fixture()
    return verify_manifest(sign_manifest(value, root_key), root_cert, expected_key_id=c.key_id(root_cert))


def test_group_border_relays_inventory_to_member_under_group_policy(tmp_path, monkeypatch):
    pair, b, m, uid, _, who, _ = setup_pair(tmp_path, monkeypatch)
    m.manifest = group_manifest()
    border_dir = tmp_path / 'group-border'
    border_dir.mkdir(mode=0o700)
    reads = []

    async def member_current(member):
        assert member == m.identity
        return {'certificate': pair.member_signer['cert_pem']}

    async def send(member, method, params):
        assert member == m.identity and method == nir.METHOD
        reads.append(params['assertion']['payload']['subject'])
        return await asyncio.to_thread(nir.member_resolve, m, pair.to_member, params)

    group_border = SimpleNamespace(
        identity=b.identity, member_channels={uid: SimpleNamespace(protected_peer_binding=m.identity)},
        node=SimpleNamespace(private_key=pair.border_signer['key_pem'], member_current=member_current),
        owner=SimpleNamespace(now=m.now), _send=send)

    async def run(origin, token):
        to_border_form(m.named_state_dir, border_dir, uid)
        policy = {'schema': 2, 'group': domain(m.manifest), 'bindings': [rule(who, ['read'])]}
        save(m.named_state_dir / 'named-change-policy.json', policy)
        nir.install(group_border, border_dir, nir.ClusterLink(group_border))
        try:
            # The plan path (GroupIdentity.catalog_plan_hash -> resource_catalog.resolve) names the subject.
            document = {'revision': 1, 'plans': {'show-1': {
                'inventory_origin': origin, 'inventory_instance': 'warehouse', 'devices': [1, 2],
                'member': uid, 'tool': 'pyats_run_show_command', 'command_template': 'show version',
                'baseline_sha256': None, 'rollback_sha256': None, 'change_ref': None,
                'expires_ms': 2**53 - 1, 'parameters_sha256': 'a' * 64}}}
            plan = await asyncio.to_thread(resource_catalog.resolve, document, 'show-1', 'n1', who, border_dir,
                                           int(time.time() * 1000))
            assert [r['device'] for r in plan['resources']] == [['warehouse/device-1'], ['warehouse/device-2']]
            assert plan['resources'][0]['device_group'] == ['warehouse/group-rack-9'] and reads == [who]

            # A policy for another group, or without a read grant, refuses the read at the member.
            save(m.named_state_dir / 'named-change-policy.json', dict(policy, group=dict(policy['group'],
                                                                                         manifest_revision=999)))
            with pytest.raises(c.ProtectedError, match='inventory_unavailable'):
                await asyncio.to_thread(resource_catalog.resolve, document, 'show-1', 'n2', who, border_dir,
                                        int(time.time() * 1000))
            save(m.named_state_dir / 'named-change-policy.json', dict(policy, bindings=[]))
            with pytest.raises(c.ProtectedError, match='inventory_unavailable'):
                await asyncio.to_thread(resource_catalog.resolve, document, 'show-1', 'n3', who, border_dir,
                                        int(time.time() * 1000))

            # A member whose group registration no longer matches is never trusted.
            save(m.named_state_dir / 'named-change-policy.json', policy)

            async def rotated(member):
                return {'certificate': pair.border_signer['cert_pem']}

            group_border.node.member_current = rotated
            with pytest.raises(c.ProtectedError, match='inventory_unavailable'):
                await asyncio.to_thread(resource_catalog.resolve, document, 'show-1', 'n4', who, border_dir,
                                        int(time.time() * 1000))
            border_scan(border_dir, [token])
        finally:
            resource_catalog.unregister_remote(border_dir)

    with inventory(m.named_state_dir) as (origin, _):
        token = (m.named_state_dir / 'netbox-token').read_text()
        asyncio.run(run(origin, token))


def test_group_member_accepts_the_integration_methods():
    assert {nir.METHOD, nir.FACT_METHOD} <= internal.EXECUTION

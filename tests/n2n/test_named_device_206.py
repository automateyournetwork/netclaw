"""A machine resolves its own inventory and scope before releasing a fixed observation."""

import asyncio
import time

import pytest
from bgp.federation import named_device as device, protected_contract as c
from bgp.federation.protected_owner import write_private
from protected_support_171 import OperationPair
from test_ha_group_identity_202 import OWNER, ENGINEER
from test_resource_catalog_206 import inventory


def test_two_scoped_authorities_live_inventory_revocation_and_original(tmp_path, monkeypatch):
    pair = OperationPair(tmp_path)
    pair.now = int(time.time() * 1000)
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')
    b, m = pair.border, pair.member
    b.named_state_dir = pair.owner.directory
    m.named_state_dir = tmp_path / 'member'
    for s, signer in ((b, pair.border_signer), (m, pair.member_signer)):
        s.named_launch_opt_in = True
        s.signer = lambda schema, packet, key=signer['key_pem']: c.sign(schema, packet, key)
    uid = m.identity['member_id']
    b.named_change_binding = lambda member: m.identity if member == uid else None
    local = pair.owner.local
    local.bootstrap('admin', 'Administrator', OWNER, legacy_ticket=pair.owner.ticket())
    admin = local.authenticate('admin', OWNER)['cookie']
    who = local.administer(admin, 'add', name='reader', display='Reader', password=ENGINEER)
    cookie = local.authenticate('reader', ENGINEER)['cookie']
    local.resource_policy(admin, {'action': 'seed', 'revision': 0})
    rule = {
        'subject': {'account': who['subject']},
        'role': 'Viewer',
        'effect': 'allow',
        'actions': ['diagnose'],
        'scope': {'site': ['warehouse/site-2'], 'other': '*'},
        'from_ms': 0,
        'until_ms': 2**53 - 1,
    }
    local.resource_policy(admin, {'action': 'replace', 'revision': 1, 'bindings': [rule]})
    counts = []
    withhold_result = False

    async def send(member, method, params):
        assert member == uid
        if method == 'execution/named-device-read':
            counts.append(method)
            result = await device.read(m, pair.to_member, params)
        else:
            result = device.original(m, pair.to_member, params)
        if withhold_result:
            raise ConnectionError('withheld original')
        return result

    async def claim(method, params):
        assert method == 'execution/named-device-claim'
        return device.claim(b, pair.to_border, params)

    b.transport = send
    pair.to_member.call = claim

    def save(path, data):
        write_private(path, c.encode(data))

    async def check(origin, rows):
        nonlocal withhold_result
        rows[2]['site'] = {'id': 9}
        target = lambda d: {
            'origin': origin,
            'member': uid,
            'tools': {device.SUMMARY: c.sha256([device.SUMMARY, origin, d])},
        }
        targets = {d: target(d) for d in ('warehouse/device-1', 'warehouse/device-2')}
        for s in (b, m):
            save(s.named_state_dir / 'named-device-reads.json', {'schema': 1, 'targets': targets})
        save(
            m.named_state_dir / 'resource-netbox.json',
            c.decode((b.named_state_dir / 'resource-netbox.json').read_bytes()),
        )
        pol = {'schema': 1, 'border': b.identity, 'bindings': [rule]}
        save(m.named_state_dir / 'named-device-policy.json', pol)

        async def start(nonce, name):
            return await device.start(
                b,
                cookie,
                {
                    'action': 'device_diagnose',
                    'client_nonce': nonce,
                    'device': name,
                    'member_id': uid,
                    'tool': device.SUMMARY,
                },
            )

        with pytest.raises(c.ProtectedError, match='device_unavailable'):
            await start('denied', 'warehouse/device-2')
        assert not counts
        first = await start('first', 'warehouse/device-1')
        assert first['state'] == 'succeeded' and first['output']['site'] == ['warehouse/site-2']
        assert first == await start('first', 'warehouse/device-1') and len(counts) == 1
        assert first == await device.status(b, cookie, 'first')
        real_event = device.event

        def fault_on_result(ops, packet, name, evidence=None):
            if name == 'succeeded':
                raise c.ProtectedError('audit_unavailable', 503)
            return real_event(ops, packet, name, evidence)

        monkeypatch.setattr(device, 'event', fault_on_result)
        staged = await start('audit-unavailable', 'warehouse/device-1')
        assert staged['state'] == 'outcome_unknown'
        monkeypatch.setattr(device, 'event', real_event)

        async def offline(*args):
            raise AssertionError('staged result must recover locally')

        b.transport = offline
        assert (await device.status(b, cookie, 'audit-unavailable'))['output'] == first['output']
        b.transport = send
        withhold_result = True
        lost = await start('withheld', 'warehouse/device-1')
        assert lost['state'] == 'outcome_unknown'
        withhold_result = False
        monkeypatch.delenv('NETCLAW_R17_NAMED_EXECUTION')
        assert await device.status(b, cookie, 'first') == first
        recovered = await device.status(b, cookie, 'withheld')
        assert recovered['operation_id'] == lost['operation_id'] and recovered['output'] == first['output']
        with pytest.raises(c.ProtectedError, match='method_refused'):
            await start('after-switch-off', 'warehouse/device-1')
        assert len(counts) == 3
        monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')
        save(m.named_state_dir / 'named-device-policy.json', dict(pol, bindings=[]))
        veto = await start('veto', 'warehouse/device-1')
        assert veto['state'] == 'refused' and veto['output'] is None
        rows[1]['site'] = {'id': 9}
        with pytest.raises(c.ProtectedError, match='operation_not_found'):
            await device.status(b, cookie, 'first')
        assert len(counts) == 4

    with inventory(b.named_state_dir) as (origin, rows):
        asyncio.run(check(origin, rows))


@pytest.mark.parametrize('permitted', [True, False])
def test_ssh_command_requires_fresh_single_use_local_permit(monkeypatch, permitted):
    import importlib.util
    from pathlib import Path
    from bgp.federation.named_command_gate import command_gate

    broker = Path(__file__).resolve().parents[2] / 'scripts' / 'named-device-tool-broker.py'
    spec = importlib.util.spec_from_file_location('named_device_broker', broker)
    child = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(child)
    checks = []

    async def authorize():
        checks.append('after_login')
        if not permitted:
            raise c.ProtectedError('named_policy_changed', 403)
        return 1.0

    async def check():
        async with command_gate(authorize) as env:
            for key, value in env.items():
                monkeypatch.setenv(key, value)
            if permitted:
                await asyncio.to_thread(child.confirm_command)
            else:
                with pytest.raises(ValueError, match='device_command_refused'):
                    await asyncio.to_thread(child.confirm_command)
            with pytest.raises(ValueError, match='device_command_refused'):
                await asyncio.to_thread(child.confirm_command)
        assert checks == ['after_login']

    asyncio.run(check())

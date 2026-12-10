"""Spec 209 FR-023/FR-024 (A-07): integration credentials stay at the member that uses them.

The Border's resource-netbox.json names only {origin, instance, member} and its knowledge profiles
name no credential file. Every NetBox and ISE read is a Border-signed assertion that the member
checks against its own machine policy before reading with its own token; the Border verifies the
member-signed result. SC-007: nothing under the Border state directory holds a credential.
"""

import asyncio
import os
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from bgp.federation import named_device as device, named_integration_read as nir, protected_contract as c
from bgp.federation import resource_catalog, team_knowledge as knowledge, team_knowledge_facts as facts
from bgp.federation.protected_owner import write_private
from protected_support_171 import OperationPair
from test_ha_group_identity_202 import OWNER, ENGINEER
from test_resource_catalog_206 import inventory
from test_team_knowledge_208 import team  # noqa: F401 - parametrized standalone/group fixture
from test_team_knowledge_facts_208 import ise_environment


def save(path, data):
    write_private(path, c.encode(data))


def rule(subject, actions, scope=None):
    return {'subject': {'account': subject}, 'role': 'Viewer', 'effect': 'allow', 'actions': actions,
            'scope': scope or {'other': '*'}, 'from_ms': 0, 'until_ms': 2**53 - 1}


def border_scan(directory, secrets):
    """SC-007: no file under the Border state directory names or contains a credential."""
    assert nir.border_secrets(directory) == []
    for root, _, files in os.walk(directory):
        for name in files:
            data = (Path(root) / name).read_bytes()
            for secret in secrets:
                assert secret.encode() not in data, f'{name} holds a credential'


def to_border_form(member_dir, border_dir, member_id):
    full = c.decode((member_dir / 'resource-netbox.json').read_bytes())
    save(border_dir / 'resource-netbox.json', {'origin': full['origin'], 'instance': full['instance'],
                                               'member': member_id})
    return full


def setup_pair(tmp_path, monkeypatch):
    pair = OperationPair(tmp_path)
    pair.now = int(time.time() * 1000)
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')
    b, m = pair.border, pair.member
    b.named_state_dir = pair.owner.directory
    m.named_state_dir = tmp_path / 'member-state'
    m.named_state_dir.mkdir(mode=0o700)
    for s, signer in ((b, pair.border_signer), (m, pair.member_signer)):
        s.named_launch_opt_in = True
        s.signer = lambda schema, packet, key=signer['key_pem']: c.sign(schema, packet, key)
    uid = m.identity['member_id']
    b.named_change_binding = lambda member: m.identity if member == uid else None
    local = pair.owner.local
    local.bootstrap('admin', 'Administrator', OWNER, legacy_ticket=pair.owner.ticket())
    admin = local.authenticate('admin', OWNER)['cookie']
    who = local.administer(admin, 'add', name='reader', display='Reader', password=ENGINEER)['subject']
    cookie = local.authenticate('reader', ENGINEER)['cookie']
    local.resource_policy(admin, {'action': 'seed', 'revision': 0})
    diagnose = rule(who, ['diagnose'], {'site': ['warehouse/site-2'], 'other': '*'})
    local.resource_policy(admin, {'action': 'replace', 'revision': 1, 'bindings': [diagnose]})
    return pair, b, m, uid, cookie, who, diagnose


def test_named_device_read_resolves_inventory_at_the_member(tmp_path, monkeypatch):
    pair, b, m, uid, cookie, who, diagnose = setup_pair(tmp_path, monkeypatch)
    member_reads, tamper = [], [False]

    async def send(member, method, params):
        assert member == uid
        if method == nir.METHOD:
            member_reads.append(params['assertion']['payload']['purpose'])
            reply = await asyncio.to_thread(nir.member_resolve, m, pair.to_member, params)
            if tamper[0]:
                reply = dict(reply, payload=dict(reply['payload'], groups={'forged': [1]}))
            return reply
        if method == 'execution/named-device-read':
            return await device.read(m, pair.to_member, params)
        return device.original(m, pair.to_member, params)

    async def claim(method, params):
        assert method == 'execution/named-device-claim'
        # Production runs the claim off the event loop, as the delegated read requires.
        return await asyncio.to_thread(device.claim, b, pair.to_border, params)

    b.transport = send
    pair.to_member.call = claim

    async def run(origin, token):
        targets = {d: {'origin': origin, 'member': uid,
                       'tools': {device.SUMMARY: c.sha256([device.SUMMARY, origin, d])}}
                   for d in ('warehouse/device-1', 'warehouse/device-2')}
        for s in (b, m):
            save(s.named_state_dir / 'named-device-reads.json', {'schema': 1, 'targets': targets})
        to_border_form(m.named_state_dir, b.named_state_dir, uid)
        policy = {'schema': 1, 'border': b.identity, 'bindings': [diagnose, rule(who, ['read'])]}
        save(m.named_state_dir / 'named-device-policy.json', policy)
        nir.install(b, b.named_state_dir)
        try:
            start = lambda nonce: device.start(b, cookie, {'action': 'device_diagnose', 'client_nonce': nonce,
                                                           'device': 'warehouse/device-1', 'member_id': uid,
                                                           'tool': device.SUMMARY})
            first = await start('first')
            assert first['state'] == 'succeeded' and first['output']['site'] == ['warehouse/site-2']
            assert member_reads and set(member_reads) == {'classify'}
            assert await device.status(b, cookie, 'first') == first

            # The member's own policy decides whether this principal may read its integration.
            save(m.named_state_dir / 'named-device-policy.json', dict(policy, bindings=[diagnose]))
            with pytest.raises(c.ProtectedError, match='device_unavailable'):
                await start('member-refuses')
            save(m.named_state_dir / 'named-device-policy.json', policy)

            # A result the member did not sign is never used.
            tamper[0] = True
            with pytest.raises(c.ProtectedError, match='device_unavailable'):
                await start('tampered')
            tamper[0] = False

            template = {'inventory_origin': origin, 'inventory_instance': 'warehouse', 'devices': [1],
                        'member': uid, 'tool': device.SUMMARY}
            # A delegated read always names the principal it is made for...
            with pytest.raises(c.ProtectedError, match='inventory_subject_required'):
                await asyncio.to_thread(resource_catalog.resolve_devices, b.named_state_dir, template)
            # ...and never blocks the event loop waiting for the member.
            with pytest.raises(c.ProtectedError, match='inventory_unavailable'), resource_catalog.acting(who):
                resource_catalog.resolve_devices(b.named_state_dir, template)

            # Assertions are short-lived and addressed to one member.
            now = int(time.time() * 1000)
            stale = {'operation_id': str(uuid.uuid4()), 'subject': who, 'revision': 0, 'border': b.identity,
                     'member': m.identity, 'purpose': 'verify', 'devices': [1],
                     'issued_ms': now - 120000, 'expires_ms': now - 60000}
            with pytest.raises(c.ProtectedError, match='integration_assertion_expired'):
                nir.member_resolve(m, pair.to_member, {'assertion': b.signer(nir.INVENTORY, stale)})
            foreign = dict(stale, issued_ms=now, expires_ms=now + 30000,
                           member=dict(m.identity, member_id=str(uuid.uuid4())))
            with pytest.raises(c.ProtectedError, match='foreign_integration_read'):
                nir.member_resolve(m, pair.to_member, {'assertion': b.signer(nir.INVENTORY, foreign)})

            border_scan(b.named_state_dir, [token])

            # Once the Border routes reads through a member, a credential on the Border is refused.
            full = c.decode((m.named_state_dir / 'resource-netbox.json').read_bytes())
            save(b.named_state_dir / 'resource-netbox.json', full)
            with pytest.raises(c.ProtectedError, match='integration_secret_on_border'):
                resource_catalog.inventory_config(b.named_state_dir)
            with pytest.raises(c.ProtectedError, match='integration_secret_on_border'):
                nir.install(b, b.named_state_dir)
            assert nir.border_secrets(b.named_state_dir) == ['resource-netbox.json:ca_file',
                                                             'resource-netbox.json:token_file']
        finally:
            resource_catalog.unregister_remote(b.named_state_dir)

    with inventory(m.named_state_dir) as (origin, _):
        token = (m.named_state_dir / 'netbox-token').read_text()
        asyncio.run(run(origin, token))


def test_knowledge_fact_reads_ise_at_the_member(tmp_path, monkeypatch):
    pair, b, m, uid, _, who, _ = setup_pair(tmp_path, monkeypatch)
    border_dir = tmp_path / 'knowledge-border'
    border_dir.mkdir(mode=0o700)
    service = SimpleNamespace(named_state_dir=border_dir, identity={'installation_id': str(uuid.uuid4())},
                              now=lambda: int(time.time() * 1000))
    calls = []

    async def send(member, method, params):
        assert member == uid
        calls.append(method)
        handler = nir.member_resolve if method == nir.METHOD else nir.member_fact
        return await asyncio.to_thread(handler, m, pair.to_member, params)

    b.transport = send

    async def run(state):
        legacy = c.decode((m.named_state_dir / facts.PROFILE_FILE).read_bytes())['profiles']['ise-auth-case']
        save(m.named_state_dir / 'named-ise.json', {k: legacy[k] for k in ('origin', 'ca_file', 'credential_file')})
        (m.named_state_dir / facts.PROFILE_FILE).unlink()
        to_border_form(m.named_state_dir, border_dir, uid)
        profile = {k: v for k, v in legacy.items() if k not in ('ca_file', 'credential_file')}
        profile['member'] = uid
        save(border_dir / facts.PROFILE_FILE, {'schema': 1, 'profiles': {'ise-auth-case': profile}})
        policy = {'schema': 1, 'border': b.identity, 'bindings': [rule(who, ['read'])]}
        save(m.named_state_dir / 'named-device-policy.json', policy)
        nir.install(b, border_dir)
        scope = lambda rows: rows[0]['device'] == ['campus/device-1'] and rows[0]['site'] == ['campus/site-2']

        def resolve():
            with resource_catalog.acting(who):
                return facts.resolve(service, 'ise-auth-case', scope)

        try:
            rows, fingerprint, matched = await asyncio.to_thread(resolve)
            assert matched and rows[0]['integration'] == ['ise']
            assert state['counts'] == {'inventory': 2, 'version': 1, 'policy': 1, 'event': 1}
            assert calls.count(nir.FACT_METHOD) == 1 and calls.count(nir.METHOD) == 2
            assert (await asyncio.to_thread(resolve))[1] == fingerprint

            # The member refuses a principal its own policy does not let read ISE.
            save(m.named_state_dir / 'named-device-policy.json', dict(policy, bindings=[]))
            before = state['counts']['version']
            with pytest.raises(c.ProtectedError):
                await asyncio.to_thread(resolve)
            assert state['counts']['version'] == before
            save(m.named_state_dir / 'named-device-policy.json', policy)

            # The member also bounds ISE reads per principal (FR-024).
            monkeypatch.setattr(nir, 'FACT_LIMIT', 0)
            with pytest.raises(c.ProtectedError, match='verify_rate_limited'):
                await asyncio.to_thread(resolve)
            monkeypatch.setattr(nir, 'FACT_LIMIT', 60)

            secrets = [(Path(state_file)).read_text() for state_file in
                       (Path(legacy['credential_file']), m.named_state_dir.parent / 'https' / 'netbox-read')]
            border_scan(border_dir, secrets)

            # A Border profile that still names a credential file is refused.
            save(border_dir / facts.PROFILE_FILE, {'schema': 1, 'profiles': {'ise-auth-case': legacy}})
            with pytest.raises(c.ProtectedError, match='integration_secret_on_border'):
                facts.profile_for(service, 'ise-auth-case')
            assert 'team-knowledge-profiles.json:profiles.ise-auth-case.ca_file' in nir.border_secrets(border_dir)
        finally:
            resource_catalog.unregister_remote(border_dir)
            nir._FACTS.pop(resource_catalog._directory_key(border_dir), None)

    with ise_environment(tmp_path / 'https', m.named_state_dir) as state:
        asyncio.run(run(state))


def test_verify_is_rate_limited_per_principal(team, monkeypatch):  # noqa: F811
    t = team
    ref = t.confirm('ise-auth-case')
    t.call('reviewer', 'inspect', **ref)
    t.call('reviewer', 'decide', **ref, decision='approve')
    assert t.call('viewer', 'verify', **ref)['verified']
    # One verify per principal per entry per 60 s (the fixture clock does not move).
    with pytest.raises(c.ProtectedError, match='verify_rate_limited') as refused:
        t.call('viewer', 'verify', **ref)
    assert refused.value.status == 429
    # Another principal has its own allowance.
    assert t.call('author', 'verify', **ref)['verified']
    # Twenty per principal per 10 minutes; refused attempts are not counted.
    monkeypatch.setattr(knowledge, 'VERIFY_ENTRY_MS', 0)
    monkeypatch.setattr(knowledge, 'VERIFY_LIMIT', 2)
    assert t.call('viewer', 'verify', **ref)['verified']
    with pytest.raises(c.ProtectedError, match='verify_rate_limited'):
        t.call('viewer', 'verify', **ref)

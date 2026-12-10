"""Spec 209 T019 / A-05, FR-003: a phone acts only as the named account it is bound to.

Uses the spec-175 native device fixture (real FederationService edge handlers,
real OwnerAuthority) with synthetic identities and no live effects.
"""
import asyncio
from dataclasses import replace
import secrets
import sqlite3
from types import SimpleNamespace

import pytest
from bgp.federation import certs
from bgp.federation.edge import RpcError
from bgp.federation.named_access import handle_access
from bgp.federation.protected_access import OpenLabAccess
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_device import DeviceAuthority
from protected_support_171 import OperationPair
from test_mobile_enrollment_175 import issue, service

PASSWORD = 'device binding fixture password'


@pytest.fixture
def border(tmp_path, monkeypatch):
    fed, payloads = service(tmp_path / 'phone', monkeypatch, protected=True)
    pair = OperationPair(tmp_path / 'execution')
    fed.runtime = replace(fed.runtime, installation=pair.border.identity['installation_id'])
    fed.protected_operations = pair.border

    def enroll(label):
        issue(fed)
        cert, _ = certs.create_self_signed(label)
        row = fed.risk.consume_token(payloads[-1]['enrollment_token'], label, cert, node_type='edge',
                                     transport_binding='edge-ws', installation_id=fed.runtime.installation, scope=[])
        channel = SimpleNamespace(member_id=label, trusted=True, _closed=False,
                                  owner_generation=row['enroll_fingerprint'],
                                  enrollment_generation=row['enrollment_generation'])
        fed.edge_channels[label] = channel
        return channel

    async def call(action, channel, **params):
        handler = fed._edge_border_handlers['n2n/edge/operations/' + action]
        return await handler(channel, dict(params, installation_id=fed.runtime.installation))

    yield SimpleNamespace(fed=fed, pair=pair, owner=pair.owner, enroll=enroll, call=call)
    asyncio.run(pair.border.close())
    fed.manager.close()


def named(b):
    """Claim the owner as a named administrator and add an engineer."""
    owner = b.owner
    owner.local.bootstrap('owner', 'Owner', PASSWORD, owner.ticket())
    admin = owner.local.authenticate('owner', PASSWORD)
    owner.local.administer(admin['cookie'], 'add', name='engineer', display='Engineer', password=PASSWORD)
    return admin, owner.local.authenticate('engineer', PASSWORD)


def refused(code):
    return pytest.raises(RpcError, match='refused') if code is None else _code(code)


class _code:
    def __init__(self, code):
        self.code = code

    def __enter__(self):
        return self

    def __exit__(self, kind, error, _tb):
        assert kind is RpcError, kind
        assert error.data['code'] == self.code, error.data
        return True


def events(owner, name):
    with sqlite3.connect(owner.db_path) as db:
        return db.execute('SELECT actor, target, detail FROM identity_event WHERE event=? ORDER BY seq', (name,)).fetchall()


def test_named_mode_suspends_every_phone_until_it_is_bound(border):
    phone = border.enroll('test/phone1')
    assert DeviceAuthority(border.fed, phone).principal()['issuer'] == 'device-key'
    named(border)
    assert events(border.owner, 'device_authority_suspended')
    with pytest.raises(ProtectedError, match='device_unbound'):
        DeviceAuthority(border.fed, phone).principal()

    async def run():
        with refused('device_unbound'):
            await border.call('status', phone, client_nonce='anything')
    asyncio.run(run())


def test_a_ticket_binds_the_phone_to_the_signed_in_account(border):
    phone, other = border.enroll('test/phone1'), border.enroll('test/phone2')
    _admin, engineer = named(border)
    ticket = border.owner.local.device_bind_ticket(engineer['cookie'])

    async def run():
        bound = await border.call('bind', phone, ticket=ticket['ticket'])
        assert bound['subject'] == engineer['principal']['subject']
        assert DeviceAuthority(border.fed, phone).principal() == engineer['principal']
        # Single use: neither this phone nor another can spend it again.
        with refused('invalid_device_ticket'):
            await border.call('bind', phone, ticket=ticket['ticket'])
        with refused('invalid_device_ticket'):
            await border.call('bind', other, ticket=ticket['ticket'])
        with pytest.raises(ProtectedError, match='device_unbound'):
            DeviceAuthority(border.fed, other).principal()
        # A bound phone has the account's authority, which in named mode has no R14 path.
        with refused('named_review_required'):
            await border.call('catalog', phone)
        assert border.pair.executor_calls == 0
    asyncio.run(run())
    assert [target for _actor, target, _ in events(border.owner, 'device_bound')]
    assert len(events(border.owner, 'device_bind_refused')) == 2


def test_tickets_expire_after_sixty_seconds_and_need_a_live_session(border):
    phone = border.enroll('test/phone1')
    _admin, engineer = named(border)
    stale = border.owner.local.device_bind_ticket(engineer['cookie'])
    border.pair.now += 60_000

    async def run():
        with refused('invalid_device_ticket'):
            await border.call('bind', phone, ticket=stale['ticket'])
        signed_out = border.owner.local.device_bind_ticket(engineer['cookie'])
        border.owner.logout(engineer['cookie'], border.owner.session(engineer['cookie'])['csrf_token'])
        with refused('invalid_device_ticket'):
            await border.call('bind', phone, ticket=signed_out['ticket'])
        with refused('invalid_device_ticket'):
            await border.call('bind', phone, ticket='x' * 43)
    asyncio.run(run())


def test_ticket_issuance_is_bounded_and_requires_a_session(border):
    _admin, engineer = named(border)
    for _ in range(4):
        border.owner.local.device_bind_ticket(engineer['cookie'])
    with pytest.raises(ProtectedError, match='device_ticket_capacity'):
        border.owner.local.device_bind_ticket(engineer['cookie'])
    with pytest.raises(ProtectedError):
        border.owner.local.device_bind_ticket('F' * 43)


def test_a_bound_phone_follows_the_account_and_offboarding_revokes_it(border):
    phone = border.enroll('test/phone1')
    admin, engineer = named(border)

    async def bind(who):
        ticket = border.owner.local.device_bind_ticket(who['cookie'])
        return await border.call('bind', phone, ticket=ticket['ticket'])
    asyncio.run(bind(engineer))
    local = border.owner.local
    local.administer(admin['cookie'], 'disable', name='engineer')
    with pytest.raises(ProtectedError, match='device_unbound'):
        DeviceAuthority(border.fed, phone).principal()
    local.administer(admin['cookie'], 'enable', name='engineer')
    # Re-enabling the account does not restore the revoked binding.
    with pytest.raises(ProtectedError, match='device_unbound'):
        DeviceAuthority(border.fed, phone).principal()
    assert events(border.owner, 'device_revoked')[-1][2] == 'count=1'
    engineer = local.authenticate('engineer', PASSWORD)
    asyncio.run(bind(engineer))
    assert DeviceAuthority(border.fed, phone).principal() == engineer['principal']
    local.administer(admin['cookie'], 'revoke', name='engineer')
    with pytest.raises(ProtectedError, match='device_unbound'):
        DeviceAuthority(border.fed, phone).principal()


def test_a_different_key_or_generation_is_not_bound(border):
    phone = border.enroll('test/phone1')
    _admin, engineer = named(border)
    ticket = border.owner.local.device_bind_ticket(engineer['cookie'])
    asyncio.run(border.call('bind', phone, ticket=ticket['ticket']))
    local = border.owner.local
    assert local.device_principal(phone.member_id, phone.owner_generation, phone.enrollment_generation)
    for fingerprint, generation in ((phone.owner_generation, '00000000-0000-4000-8000-000000000000'),
                                    ('0' * 64, phone.enrollment_generation)):
        with pytest.raises(ProtectedError, match='device_unbound'):
            local.device_principal(phone.member_id, fingerprint, generation)


def test_one_phone_cannot_be_bound_to_two_accounts(border):
    phone = border.enroll('test/phone1')
    admin, engineer = named(border)

    async def run():
        await border.call('bind', phone, ticket=border.owner.local.device_bind_ticket(engineer['cookie'])['ticket'])
        with refused('device_already_bound'):
            await border.call('bind', phone, ticket=border.owner.local.device_bind_ticket(admin['cookie'])['ticket'])
        # The same account can rebind (a renewed binding).
        await border.call('bind', phone, ticket=border.owner.local.device_bind_ticket(engineer['cookie'])['ticket'])
    asyncio.run(run())
    assert DeviceAuthority(border.fed, phone).principal() == engineer['principal']


def test_device_list_and_revoke_through_owner_access(border):
    phone, other = border.enroll('test/phone1'), border.enroll('test/phone2')
    admin, engineer = named(border)
    svc = SimpleNamespace(role='border', open_lab=False, owner=border.owner)

    def access(who, request):
        csrf = border.owner.session(who['cookie'])['csrf_token']
        return asyncio.run(handle_access(svc, {'cookie': who['cookie'], 'csrf_token': csrf, 'request': request}))
    ticket = access(engineer, {'action': 'device_bind_ticket'})
    asyncio.run(border.call('bind', phone, ticket=ticket['ticket']))
    asyncio.run(border.call('bind', other, ticket=access(admin, {'action': 'device_bind_ticket'})['ticket']))
    assert [d['member_id'] for d in access(engineer, {'action': 'device_list'})['devices']] == [phone.member_id]
    assert [d['member_id'] for d in access(admin, {'action': 'device_list'})['devices']] == [other.member_id]
    with pytest.raises(ProtectedError, match='administrator_required'):
        access(engineer, {'action': 'device_revoke', 'member_id': other.member_id})
    assert access(engineer, {'action': 'device_revoke', 'member_id': phone.member_id}) == {'revoked': True}
    with pytest.raises(ProtectedError, match='device_unbound'):
        DeviceAuthority(border.fed, phone).principal()
    # An administrator may remove anyone's phone.
    asyncio.run(border.call('bind', phone, ticket=access(engineer, {'action': 'device_bind_ticket'})['ticket']))
    assert access(admin, {'action': 'device_revoke', 'member_id': phone.member_id}) == {'revoked': True}
    with pytest.raises(ProtectedError, match='unknown_device'):
        access(admin, {'action': 'device_revoke', 'member_id': phone.member_id})
    with pytest.raises(ProtectedError, match='csrf_refused'):
        asyncio.run(handle_access(svc, {'cookie': admin['cookie'], 'csrf_token': secrets.token_urlsafe(32),
                                        'request': {'action': 'device_list'}}))
    with pytest.raises(ProtectedError):
        access(admin, {'action': 'device_list', 'extra': 1})


def test_open_lab_and_single_owner_borders_do_not_bind(border):
    phone = border.enroll('test/phone1')

    async def run():
        border.pair.border.owner = OpenLabAccess(border.fed.runtime.installation, read_only_execution=True)
        with refused('device_binding_unavailable'):
            await border.call('bind', phone, ticket='x' * 43)
        border.pair.border.owner = border.owner
        with refused('named_authority_required'):
            await border.call('bind', phone, ticket='x' * 43)
    asyncio.run(run())
    # Single-owner (not named): the phone keeps its own device principal.
    assert DeviceAuthority(border.fed, phone).principal()['issuer'] == 'device-key'


def test_the_phone_can_end_its_own_binding(border):
    """Spec 209 CLI-04: Settings > Remove this device revokes the binding at the Border."""
    phone, other = border.enroll('test/phone1'), border.enroll('test/phone2')
    _admin, engineer = named(border)

    async def run():
        assert await border.call('unbind', phone) == {'revoked': False}   # nothing bound yet
        ticket = border.owner.local.device_bind_ticket(engineer['cookie'])['ticket']
        await border.call('bind', phone, ticket=ticket)
        ticket = border.owner.local.device_bind_ticket(engineer['cookie'])['ticket']
        await border.call('bind', other, ticket=ticket)
        assert await border.call('unbind', phone) == {'revoked': True}
        with pytest.raises(ProtectedError, match='device_unbound'):
            DeviceAuthority(border.fed, phone).principal()
        # Only its own binding: the other phone is untouched.
        assert DeviceAuthority(border.fed, other).principal() == engineer['principal']
        assert await border.call('unbind', phone) == {'revoked': False}
        with refused('invalid_contract'):
            handler = border.fed._edge_border_handlers['n2n/edge/operations/unbind']
            await handler(phone, {'installation_id': border.fed.runtime.installation, 'member_id': 'test/phone2'})
    asyncio.run(run())
    assert [detail for _actor, _target, detail in events(border.owner, 'device_revoked')] == ['by_device']

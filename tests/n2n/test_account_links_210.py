"""Spec 210 T029/T030 / FR-012: the HUD administrator screens' Border side (`owner.admin`).

Linked accounts show the provider host and admission state, never the provider subject.
Every action needs an identity administrator, and a refusal is audited (`admin_refused`).
Retention writes are validated like the CLI, audited, and refused on an HA group (one file
per Border). Recovery status is read-only; break-glass actions stay on the host CLI.
"""
import asyncio
import json
import secrets
import uuid
from types import SimpleNamespace

import pytest

from bgp.federation import admin_actions, retention
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from bgp.federation.protected_service import account_request

NOW = 1_900_000_000_000
ISSUER = 'https://login.example.test/tenant/v2.0'
PROVIDER_SUBJECT = 'provider-subject-that-must-not-leak'


@pytest.fixture
def owner(tmp_path):
    state = tmp_path / 'netclaw-federation'
    state.mkdir(mode=0o700)
    clock = {'now': NOW}
    authority = OwnerAuthority(state, str(uuid.uuid4()), clock_ms=lambda: clock['now'])
    secret = secrets.token_urlsafe()
    authority.local.bootstrap('first', 'Owner', secret)
    admin = authority.local.authenticate('first', secret)
    password = secrets.token_urlsafe()
    account_request(authority, 'owner.manage', {'cookie': admin['cookie'], 'csrf_token': admin['csrf_token'],
                    'change': {'action': 'add', 'name': 'second', 'display': 'Engineer', 'admin': False,
                               'password': password}})
    operator = authority.local.authenticate('second', password)
    sweeper = retention.standalone_sweep(authority, {}, clock_ms=lambda: clock['now'])
    service = SimpleNamespace(owner=authority, open_lab=False, role='border', retention=sweeper)
    return SimpleNamespace(authority=authority, admin=admin, operator=operator, state=state, service=service, clock=clock)


def call(owner, session, request, **extra):
    params = {'cookie': session['cookie'], 'csrf_token': session['csrf_token'], 'request': request}
    return asyncio.run(admin_actions.handle(owner.service, params, to_thread=asyncio.to_thread,
                                            now_ms=lambda: owner.clock['now'], **extra))


def events(owner):
    return owner.authority.local.events(owner.admin['cookie'], 0, 100)


def test_every_admin_action_refuses_an_operator_and_audits_the_refusal(owner):
    for action in admin_actions.ACTIONS:
        request = {'action': action, **({'policy': {}} if action == 'retention_write' else {})}
        with pytest.raises(ProtectedError, match='administrator_required'):
            call(owner, owner.operator, request)
    refused = [e for e in events(owner) if e['event'] == 'admin_refused']
    assert [e['target'] for e in refused] == list(admin_actions.ACTIONS)
    assert {e['actor'] for e in refused} == {owner.operator['principal']['subject']}


def test_csrf_and_unknown_actions_are_refused(owner):
    with pytest.raises(ProtectedError, match='csrf_refused'):
        asyncio.run(admin_actions.handle(owner.service, {'cookie': owner.admin['cookie'], 'csrf_token': 'x' * 43,
                                                         'request': {'action': 'account_links'}}, to_thread=asyncio.to_thread))
    with pytest.raises(ProtectedError, match='invalid_admin_request'):
        call(owner, owner.admin, {'action': 'open_recovery'})
    with pytest.raises(ProtectedError, match='invalid_admin_request'):
        call(owner, owner.admin, {'action': 'restore_admin'})


def test_linked_accounts_show_the_provider_host_but_never_the_provider_subject(owner):
    local = owner.authority.local
    result = call(owner, owner.admin, {'action': 'account_links'})
    assert result == {'accounts': {'first': {'links': [], 'password_fallback': False},
                                   'second': {'links': [], 'password_fallback': False}}}
    local.sso_link(owner.admin['cookie'], 'second', ISSUER, PROVIDER_SUBJECT, 'link')
    admin = owner.admin
    account_request(owner.authority, 'owner.manage', {'cookie': admin['cookie'], 'csrf_token': admin['csrf_token'],
                    'change': {'action': 'allow-password-fallback', 'name': 'second'}})
    result = call(owner, owner.admin, {'action': 'account_links'})
    second = result['accounts']['second']
    assert second['password_fallback'] is True
    assert second['links'] == [{'issuer_host': 'login.example.test', 'issuer': ISSUER,
                                'last_admitted_ms': None, 'state': 'active'}]
    assert PROVIDER_SUBJECT not in json.dumps(result)
    local.sso_link(owner.admin['cookie'], 'second', ISSUER, PROVIDER_SUBJECT, 'unlink')
    assert call(owner, owner.admin, {'action': 'account_links'})['accounts']['second']['links'] == []


def test_identity_audit_filters_by_actor_event_outcome_and_time(owner):
    with pytest.raises(ProtectedError):
        call(owner, owner.operator, {'action': 'recovery_status'})
    owner.clock['now'] = NOW + 60_000
    everything = call(owner, owner.admin, {'action': 'identity_audit'})['events']
    assert any(e['event'] == 'admin_refused' and e['outcome'] == 'refused' for e in everything)
    operator = owner.operator['principal']['subject']
    mine = call(owner, owner.admin, {'action': 'identity_audit', 'actor': operator})['events']
    assert mine and all(e['actor'] == operator for e in mine)
    refused = call(owner, owner.admin, {'action': 'identity_audit', 'outcome': 'refused'})['events']
    assert refused and all(e['outcome'] == 'refused' for e in refused)
    later = call(owner, owner.admin, {'action': 'identity_audit', 'since': NOW + 1})['events']
    assert all(e['at_ms'] >= NOW + 1 for e in later)
    page = call(owner, owner.admin, {'action': 'identity_audit', 'limit': 1})
    assert len(page['events']) == 1 and page['next_after'] == page['events'][0]['seq']
    nxt = call(owner, owner.admin, {'action': 'identity_audit', 'after': page['next_after'], 'limit': 1})
    assert nxt['events'][0]['seq'] > page['events'][0]['seq']
    for bad in ({'limit': 0}, {'limit': 101}, {'outcome': 'maybe'}, {'since': -1}, {'extra': 1}):
        with pytest.raises(ProtectedError, match='invalid_admin_request'):
            call(owner, owner.admin, {'action': 'identity_audit', **bad})


def test_an_access_change_and_its_reversal_both_appear_in_the_identity_audit(owner):
    """The HUD journey: a change and its reversal are both visible to an administrator."""
    admin = owner.admin
    for action in ('disable', 'enable'):
        account_request(owner.authority, 'owner.manage', {'cookie': admin['cookie'], 'csrf_token': admin['csrf_token'],
                        'change': {'action': action, 'name': 'second'}})
    rows = call(owner, admin, {'action': 'identity_audit', 'event': 'able'})['events']
    assert [r['event'] for r in rows] == ['disable', 'enable']
    assert all(r['actor'] == admin['principal']['subject'] for r in rows)


def test_retention_write_is_validated_audited_and_read_back(owner):
    policy = {'schemaVersion': 1, 'days': {s: 30 for s in retention.STORES}, 'audit': {'export': 'directory'}}
    result = call(owner, owner.admin, {'action': 'retention_write', 'policy': policy})
    assert result['updated'] is True and len(result['policy_digest']) == 64
    assert (owner.state / retention.FILE_NAME).stat().st_mode & 0o777 == 0o600
    read = call(owner, owner.admin, {'action': 'retention_read'})
    assert read['policy']['days'] == {s: 30 for s in retention.STORES} and read['policy']['source'] == 'file'
    assert [e['detail'] for e in events(owner) if e['event'] == 'retention_write'] == [result['policy_digest']]
    with pytest.raises(ProtectedError, match='retention_config_invalid'):
        call(owner, owner.admin, {'action': 'retention_write', 'policy': dict(policy, days={'memory': 0})})
    assert call(owner, owner.admin, {'action': 'retention_read'})['policy']['days']['memory'] == 30


def test_an_ha_group_refuses_a_browser_retention_write(owner):
    owner.service.manifest = object()
    policy = {'schemaVersion': 1, 'days': {s: 30 for s in retention.STORES}, 'audit': {'export': 'directory'}}
    with pytest.raises(ProtectedError, match='retention_write_group_unsupported'):
        call(owner, owner.admin, {'action': 'retention_write', 'policy': policy})
    assert not (owner.state / retention.FILE_NAME).exists()


def test_recovery_status_reports_custodians_and_the_window_but_offers_no_action(owner):
    local, admin = owner.authority.local, owner.admin
    status = call(owner, admin, {'action': 'recovery_status'})
    assert status == {'custodians': 0, 'armed_custodians': 0, 'window_open': False, 'last_grant_at_ms': None,
                      'last_restore_at_ms': None, 'actions': 'host_cli_only'}
    factor = local.administer(admin['cookie'], 'enroll-custodian', name='custodian')['factor']
    assert call(owner, admin, {'action': 'recovery_status'})['armed_custodians'] == 1
    grant = local.open_recovery('custodian', factor, 'IdP offline')['grant']
    status = call(owner, admin, {'action': 'recovery_status'})
    assert status['window_open'] is True and status['armed_custodians'] == 0 and status['last_grant_at_ms'] == NOW
    owner.clock['now'] = NOW + 10_000
    password = secrets.token_urlsafe()
    local.restore(grant, 'first', password)
    restored = local.authenticate('first', password)
    status = call(owner, restored, {'action': 'recovery_status'})
    assert status['window_open'] is False and status['last_restore_at_ms'] == NOW + 10_000


def test_ha_group_links_gate_and_custodians():
    from test_ha_group_identity_202 import ENGINEER, OWNER, configured
    _store, _nodes, group, _clock, session, _account = configured()
    node = group[0]
    reader = node.authenticate('reader', ENGINEER)
    with pytest.raises(ProtectedError, match='administrator_required'):
        node.admin_gate(reader['cookie'], 'account_links')
    rows = node.events(session['cookie'], 0, 100)
    assert any(r['event'] == 'admin_refused' and r['target'] == 'account_links' for r in rows)
    assert node.admin_gate(session['cookie'], 'account_links')['roles'] == ['owner']
    with pytest.raises(ProtectedError, match='administrator_required'):
        node.account_links(reader['cookie'])
    node.sso_link(session['cookie'], 'reader', ISSUER, PROVIDER_SUBJECT, 'link')
    links = node.account_links(session['cookie'])
    assert links['accounts']['reader']['links'][0]['issuer_host'] == 'login.example.test'
    assert PROVIDER_SUBJECT not in json.dumps(links)
    assert node.custodian_counts(session['cookie']) == {'custodians': 0, 'armed': 0}
    node.admin_record(session['cookie'], 'retention_write', 'f' * 64)
    assert node.events(session['cookie'], 0, 100)[-1]['event'] == 'retention_write'

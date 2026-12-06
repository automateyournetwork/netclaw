"""R16 authority contracts across SQLite and the HA identity transaction."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import uuid

import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import FRESH_MS, HARD_MS
from test_ha_group_identity_202 import cluster

PASSWORD = 'generated-fixture-password'
ISSUER = 'https://idp.example.test/tenant'
EXTERNAL = 'provider-user-001'


@pytest.fixture(params=['standalone', 'ha'])
def authority(request, tmp_path):
    if request.param == 'standalone':
        clock = [1_000_000]
        owner = OwnerAuthority(tmp_path / 'state', str(uuid.uuid4()), clock_ms=lambda: clock[0])
        nodes = [owner, OwnerAuthority(owner.directory, owner.installation_id, clock_ms=owner.now)]
    else:
        _, _, nodes, clock = cluster()
    nodes[0].local.bootstrap('owner', 'Same Name', PASSWORD)
    return nodes, clock


def admission(node, clock, subject=EXTERNAL, issuer=ISSUER, jit=False, cookie=None):
    payload = dict(issuer=issuer, subject=subject, display_name='Same Name', jit=jit,
                   fresh_until_ms=clock[0] + FRESH_MS)
    if cookie is not None:
        return account_request(node, 'owner.sso_refresh', dict(payload, session_hash=old_hash(cookie)))
    return account_request(node, 'owner.sso_login', payload)


def old_hash(cookie):
    # Spec 209 FR-030: the HUD renews with the old session's hash, never its cookie.
    return hashlib.sha256(cookie.encode()).hexdigest()


def link(node, owner, name, action='link', subject=EXTERNAL, issuer=ISSUER):
    return account_request(node, 'owner.sso_link', dict(cookie=owner['cookie'], csrf_token=owner['csrf_token'],
                           action=action, name=name, issuer=issuer, subject=subject))


def test_subject_and_binding_lifecycle_preserve_original_named_workspace(authority):
    nodes, clock = authority
    first, second = nodes[:2]
    admin = first.local.authenticate('owner', PASSWORD)
    reader = first.local.administer(admin['cookie'], 'add', name='engineer', display='Same Name', password=PASSWORD)
    other = first.local.authenticate('engineer', PASSWORD)
    with pytest.raises(ProtectedError, match='administrator_required'):
        link(first, other, 'engineer')
    with pytest.raises(ProtectedError, match='csrf_refused'):
        link(first, dict(admin, csrf_token='incorrect'), 'engineer')
    with pytest.raises(ProtectedError, match='sso_refused'):
        admission(first, clock)
    link(first, admin, 'engineer')
    bound = admission(second, clock)
    assert bound['principal'] == reader and bound['reference_subject'] == reader['subject']
    assert first.local.workspace_placement(bound['cookie'], 'a' * 64) == {'placement': 'a' * 64}
    with pytest.raises(ProtectedError, match='sso_link_conflict'):
        link(first, admin, 'owner')
    with pytest.raises(ProtectedError, match='sso_refused'):
        admission(second, clock, issuer=ISSUER.upper())
    link(first, admin, 'engineer', 'unlink')
    for node in nodes:
        with pytest.raises(ProtectedError, match='invalid_session'):
            node.session(bound['cookie'])
        with pytest.raises(ProtectedError, match='sso_refused'):
            admission(node, clock, jit=True)
    link(first, admin, 'engineer')
    new = admission(second, clock)
    assert new['principal'] == reader
    first.local.administer(admin['cookie'], 'disable', name='engineer')
    with pytest.raises(ProtectedError, match='sso_refused'):
        admission(second, clock, jit=True)
    assert EXTERNAL not in str(first.local.events(admin['cookie']))


def test_jit_does_not_link_by_name_or_grant_password_and_admin(authority):
    nodes, clock = authority
    first, second = nodes[:2]
    admin = first.local.authenticate('owner', PASSWORD)
    with ThreadPoolExecutor(2) as pool:
        clients = list(pool.map(lambda obj: admission(obj, clock, jit=True), nodes[:2]))
    assert clients[0]['principal'] == clients[1]['principal']
    principal = clients[0]['principal']
    assert principal['subject'] != admin['principal']['subject'] and principal['roles'] == ['operator']
    another = admission(first, clock, issuer=ISSUER + '/other', jit=True)
    assert principal['subject'] != another['principal']['subject']
    name = next(row['name'] for row in first.local.list_accounts(admin['cookie'])['accounts']
                if row['subject'] == principal['subject'])
    for args in (dict(action='reset-password', password=PASSWORD), dict(action='update', display='Same Name', admin=True)):
        with pytest.raises(ProtectedError, match='external_only_account'):
            first.local.administer(admin['cookie'], name=name, **args)
    with pytest.raises(ProtectedError, match='login_refused'):
        second.local.authenticate(name, PASSWORD)
    peer = first.local.administer(admin['cookie'], 'add', name='peer', display='Peer', password=PASSWORD, admin=True)
    assert peer['roles'] == ['owner']
    with pytest.raises(ProtectedError, match='credential_self_service_required'):
        link(first, admin, 'peer', subject='untrusted-peer')


def test_refresh_rotation_revocation_and_cross_border_logout(authority):
    nodes, clock = authority
    first, second = nodes[:2]
    admin = first.local.authenticate('owner', PASSWORD)
    initial = admission(first, clock, jit=True)
    for node in nodes:
        view = node.session(initial['cookie'])
        assert view['principal'] == initial['principal'] and view['csrf_token'] == initial['csrf_token']
    with pytest.raises(ProtectedError, match='sso_session_mismatch'):
        admission(second, clock, subject='not-the-same-person', cookie=initial['cookie'])
    clock[0] += 500
    renewal = admission(second, clock, cookie=initial['cookie'])
    assert renewal['cookie'] != initial['cookie'] and renewal['expires_ms'] == clock[0] + FRESH_MS
    for node in nodes:
        with pytest.raises(ProtectedError, match='invalid_session'):
            admission(node, clock, cookie=initial['cookie'])
    first.logout(renewal['cookie'], renewal['csrf_token'])
    for node in nodes:
        with pytest.raises(ProtectedError, match='invalid_session'):
            node.session(renewal['cookie'])
    current = admission(first, clock)
    name = next(row['name'] for row in first.local.list_accounts(admin['cookie'])['accounts']
                if row['subject'] == current['principal']['subject'])
    first.local.administer(admin['cookie'], 'revoke', name=name)
    for node in nodes:
        with pytest.raises(ProtectedError, match='invalid_session'):
            admission(node, clock, cookie=current['cookie'])
    expiring = admission(first, clock)
    clock[0] += FRESH_MS
    with pytest.raises(ProtectedError, match='invalid_session'):
        second.session(expiring['cookie'])


def test_freshness_and_absolute_session_deadline(authority):
    nodes, clock = authority
    node = nodes[0]
    for delta in (-1, 0, FRESH_MS + 1):
        with pytest.raises(ProtectedError, match='stale_sso_membership'):
            node.local.sso_admit(ISSUER, EXTERNAL, 'Same Name', True, clock[0] + delta)
    initial = clock[0]
    current = admission(node, clock, jit=True)
    while clock[0] < initial + HARD_MS - 2:
        clock[0] = min(clock[0] + FRESH_MS - 1, initial + HARD_MS - 2)
        current = admission(node, clock, cookie=current['cookie'])
    assert current['expires_ms'] == initial + HARD_MS
    clock[0] += 2
    with pytest.raises(ProtectedError, match='invalid_session'):
        admission(node, clock, cookie=current['cookie'])


def test_private_bridge_only_accepts_verified_projection(authority):
    nodes, clock = authority
    node = nodes[0]
    data = dict(issuer=ISSUER, subject=EXTERNAL, display_name='User', jit=True, fresh_until_ms=clock[0]+FRESH_MS)
    for extra in (dict(roles=['owner']), dict(email='shared@example.test'), dict(access_token='synthetic')):
        with pytest.raises(ProtectedError):
            account_request(node, 'owner.sso_login', dict(data, **extra))
    with pytest.raises(ProtectedError, match='invalid_session'):
        account_request(node, 'owner.sso_refresh', dict(data, session_hash=None))


def test_quorum_and_lost_reply():
    store, voters, nodes, clock = cluster()
    nodes[0].bootstrap('owner', 'Owner', PASSWORD)
    store.lose_reply = True
    login = admission(nodes[1], clock, jit=True)
    store.revoke_lease('123')
    with pytest.raises(ProtectedError, match='authority_unavailable'):
        nodes[2].session(login['cookie'])
    assert voters[2].campaign()
    assert nodes[2].session(login['cookie'])['principal'] == login['principal']
    store.available = False
    for operation in (lambda: nodes[1].session(login['cookie']),
                      lambda: admission(nodes[0], clock, cookie=login['cookie']),
                      lambda: nodes[2].logout(login['cookie'], login['csrf_token'])):
        with pytest.raises(ProtectedError, match='no_quorum'):
            operation()


def test_risk_member_private_bridge_refuses_all_sso_methods(tmp_path):
    import asyncio
    import secrets
    from types import SimpleNamespace
    import httpx
    from bgp.federation.protected_owner import write_private
    from bgp.federation.protected_service import OperatorBridge

    async def verify():
        bearer = secrets.token_urlsafe(32)
        state = tmp_path / 'member'
        write_private(state / 'protected-operator.env', ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + bearer).encode())
        member = SimpleNamespace(open_lab=False, role='member', owner=None)
        bridge = OperatorBridge(member, state, str(uuid.uuid4()))
        port = await bridge.start()
        try:
            async with httpx.AsyncClient(trust_env=False) as client:
                for method in ('owner.sso_login', 'owner.sso_refresh', 'owner.sso_link', 'owner.sso_logout_event', 'owner.sso_denied'):
                    response = await client.post(f'http://127.0.0.1:{port}/operator',
                        headers={'Authorization': 'Bearer ' + bearer}, json={'method': method, 'params': {}})
                    assert response.status_code == 404 and response.json()['error']['code'] == 'method_refused'
        finally:
            await bridge.close()

    asyncio.run(verify())


def test_provider_logout_scope_replay_and_pending_exchange(authority):
    nodes, clock = authority
    first, second = nodes[:2]
    admin = first.local.authenticate('owner', PASSWORD)
    # Spec 209 D-9: a linked account's password session is an opted-in fallback after an admission.
    first.local.administer(admin['cookie'], 'allow-password-fallback', name='owner')
    link(first, admin, 'owner')
    registration = 'border-client'
    t = clock[0]

    def sign_in(sid='shared-sid', sub=EXTERNAL, client=registration, issued=None, cookie=None):
        data = dict(issuer=ISSUER, subject=sub, display_name='Same Name', jit=True,
                    fresh_until_ms=clock[0] + FRESH_MS, client_id=client, sid=sid,
                    proof_issued_at_ms=t if issued is None else issued)
        if cookie is not None:
            return account_request(second, 'owner.sso_refresh', dict(data, session_hash=old_hash(cookie)))
        return account_request(second, 'owner.sso_login', data)

    owner_sso = sign_in()
    local_session = first.local.authenticate('owner', PASSWORD)
    assert owner_sso['reference_subject'] == admin['principal']['subject']
    assert first.session(owner_sso['cookie'])['reference_subject'] == admin['principal']['subject']
    assert first.session(owner_sso['cookie'])['sso_issuer'] == ISSUER
    assert first.session(owner_sso['cookie'])['sso_client_id'] == registration
    assert 'sso_client_id' not in first.session(local_session['cookie'])
    other_sid = sign_in(sid='different-sid')
    other_subject = sign_in(sub='different-person')
    other_client = sign_in(client='other-client')

    def deliver(data):
        return account_request(first, 'owner.sso_logout_event', data)

    logout = dict(issuer=ISSUER, client_id=registration, subject=EXTERNAL, sid='shared-sid',
                  jti='unique-logout-1', issued_at_ms=t)
    assert deliver(logout) == {'revoked': True}
    with pytest.raises(ProtectedError, match='invalid_session'):
        first.session(owner_sso['cookie'])
    for session, node in [(other_sid, second), (other_subject, first), (other_client, first), (local_session, first)]:
        assert node.session(session['cookie'])['principal'] == session['principal']
    with pytest.raises(ProtectedError, match='sso_provider_logged_out'):
        sign_in()
    clock[0] += 1000
    fresh = sign_in(issued=clock[0])
    assert deliver(logout) == {'revoked': True}
    assert first.session(fresh['cookie'])['principal'] == admin['principal']
    # A late, previously unseen signed token carrying an older logout time also leaves fresh proof intact.
    assert deliver(dict(logout, jti='late-logout', sid='shared-sid')) == {'revoked': True}
    assert first.session(fresh['cookie'])['principal'] == admin['principal']

    sub_only = dict(logout, jti='sub-logout', issued_at_ms=clock[0])
    del sub_only['sid']
    deliver(sub_only)
    for affected in (fresh, other_sid):
        with pytest.raises(ProtectedError, match='invalid_session'):
            second.session(affected['cookie'])
    assert first.session(other_subject['cookie'])['principal'] == other_subject['principal']
    sid_only = dict(logout, jti='sid-logout', issued_at_ms=clock[0])
    del sid_only['subject']
    deliver(sid_only)
    with pytest.raises(ProtectedError, match='invalid_session'):
        first.session(other_subject['cookie'])
    assert first.session(other_client['cookie'])['principal'] == other_client['principal']
    assert first.session(local_session['cookie'])['principal'] == admin['principal']
    with pytest.raises(ProtectedError, match='stale_logout_event'):
        deliver(dict(sid_only, issued_at_ms=clock[0]-FRESH_MS-1))
    with pytest.raises(ProtectedError, match='stale_provider_proof'):
        sign_in(issued=clock[0]-FRESH_MS-60_001)


def test_refused_provider_callback_is_audited_without_a_subject(authority):
    import json
    nodes, clock = authority
    first, second = nodes[:2]
    admin = first.local.authenticate('owner', PASSWORD)
    assert account_request(second, 'owner.sso_denied', dict(issuer=ISSUER, client_id='border-client')) == {'recorded': True}
    refused = [e for e in first.local.events(admin['cookie']) if e['event'] == 'sso_admission_refused']
    assert len(refused) == 1
    assert refused[0]['actor'] == 'provider' and refused[0]['target'] == ''
    assert json.loads(refused[0]['detail']) == [ISSUER, 'border-client']
    for bad in (dict(issuer=ISSUER), dict(issuer=ISSUER, client_id='c', subject=''),
                dict(issuer='', client_id='c'), dict(issuer=ISSUER, client_id='x' * 256)):
        with pytest.raises(ProtectedError):
            account_request(second, 'owner.sso_denied', bad)
    assert len([e for e in first.local.events(admin['cookie']) if e['event'] == 'sso_admission_refused']) == 1
    # Spec 209 FR-007: a verified subject with no linked account is recorded, nothing suspended.
    assert account_request(second, 'owner.sso_denied', dict(issuer=ISSUER, client_id='c', subject=EXTERNAL)) == {'recorded': True}
    assert len([e for e in first.local.events(admin['cookie']) if e['event'] == 'sso_admission_refused']) == 2

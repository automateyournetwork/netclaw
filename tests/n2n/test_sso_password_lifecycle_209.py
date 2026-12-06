"""Spec 209 T022 / A-06, FR-006, FR-007 (D-9), BDR-20: the linked-account lifecycle.

Every test runs on the standalone SQLite authority and on the HA identity
transaction (the spec-205 `authority` fixture).
"""
import pytest

from bgp.federation import resource_policy
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import CLOCK_SKEW_MS, FRESH_MS, HARD_MS, LINKED_ISSUERS
from test_sso_identity_205 import EXTERNAL, ISSUER, PASSWORD, admission, authority, link  # noqa: F401

ENGINEER = 'engineer fixture password 209'
CLIENT = 'border-client'


def setup(nodes, *, fallback=False):
    node = nodes[0]
    admin = node.local.authenticate('owner', PASSWORD)
    node.local.administer(admin['cookie'], 'add', name='engineer', display='Engineer', password=ENGINEER)
    if fallback:
        node.local.administer(admin['cookie'], 'allow-password-fallback', name='engineer')
    link(node, admin, 'engineer')
    return node, admin


def events(node, admin, name):
    return [e for e in node.local.events(admin['cookie'], limit=100) if e['event'] == name]


def test_a_linked_account_cannot_sign_in_with_its_password(authority):  # noqa: F811
    nodes, _clock = authority
    node, _admin = setup(nodes)
    for _ in range(7):   # never a lockout strike, so the person is never locked out of SSO either
        with pytest.raises(ProtectedError, match='sso_password_disabled') as refused:
            node.local.authenticate('engineer', ENGINEER)
        assert refused.value.status == 403
    with pytest.raises(ProtectedError, match='login_refused'):
        node.local.authenticate('engineer', 'wrong password for engineer')
    admin = node.local.authenticate('owner', PASSWORD)
    assert len(events(node, admin, 'sso_password_disabled')) == 7


def test_fallback_needs_an_opt_in_and_an_admission_within_eight_hours(authority):  # noqa: F811
    nodes, clock = authority
    node, admin = setup(nodes, fallback=True)
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', ENGINEER)   # opted in, but never admitted
    admitted_at = clock[0]
    admission(node, clock)
    session = node.local.authenticate('engineer', ENGINEER)
    assert session['expires_ms'] <= admitted_at + HARD_MS
    clock[0] = admitted_at + HARD_MS
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', ENGINEER)
    with pytest.raises(ProtectedError):
        node.session(session['cookie'])
    clock[0] += 1
    admission(node, clock)
    session = node.local.authenticate('engineer', ENGINEER)
    admin = node.local.authenticate('owner', PASSWORD)
    node.local.administer(admin['cookie'], 'revoke-password-fallback', name='engineer')
    with pytest.raises(ProtectedError):
        node.session(session['cookie'])
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', ENGINEER)


def test_fallback_is_never_granted_to_a_provider_provisioned_account(authority):  # noqa: F811
    nodes, clock = authority
    node = nodes[0]
    jit = admission(node, clock, subject='jit-person', jit=True)
    admin = node.local.authenticate('owner', PASSWORD)
    name = next(a['name'] for a in account_request(node, 'owner.accounts', {'cookie': admin['cookie']})['accounts']
                if a['subject'] == jit['principal']['subject'])
    with pytest.raises(ProtectedError, match='external_only_account'):
        node.local.administer(admin['cookie'], 'allow-password-fallback', name=name)


def test_an_explicit_refusal_ends_sessions_phones_and_fallback_at_once(authority):  # noqa: F811
    nodes, clock = authority
    node, admin = setup(nodes, fallback=True)
    sso_session = admission(node, clock)
    password_session = node.local.authenticate('engineer', ENGINEER)
    ticket = node.local.device_bind_ticket(password_session['cookie'])['ticket']
    node.local.bind_device(ticket, 'test/phone1', 'f' * 64, 'generation-1')
    assert node.local.device_principal('test/phone1', 'f' * 64, 'generation-1')['subject'] == sso_session['principal']['subject']
    assert account_request(nodes[-1], 'owner.sso_denied',
                           dict(issuer=ISSUER, client_id=CLIENT, subject=EXTERNAL)) == {'recorded': True, 'suspended': True}
    for cookie in (sso_session['cookie'], password_session['cookie']):
        with pytest.raises(ProtectedError):
            node.session(cookie)
    with pytest.raises(ProtectedError, match='device_unbound|device_reauth_required'):
        node.local.device_principal('test/phone1', 'f' * 64, 'generation-1')
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', ENGINEER)
    # The fallback was cleared, so even a new admission does not restore the password.
    admission(node, clock)
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', ENGINEER)
    admin = node.local.authenticate('owner', PASSWORD)
    assert events(node, admin, 'sso_suspended')


def test_a_refused_jit_account_is_disabled_until_an_administrator_enables_it(authority):  # noqa: F811
    nodes, clock = authority
    node = nodes[0]
    jit = admission(node, clock, subject='jit-person', jit=True)
    account_request(node, 'owner.sso_denied', dict(issuer=ISSUER, client_id=CLIENT, subject='jit-person'))
    with pytest.raises(ProtectedError):
        node.session(jit['cookie'])
    with pytest.raises(ProtectedError, match='sso_refused'):
        admission(node, clock, subject='jit-person', jit=True)
    admin = node.local.authenticate('owner', PASSWORD)
    name = next(a['name'] for a in account_request(node, 'owner.accounts', {'cookie': admin['cookie']})['accounts']
                if a['subject'] == jit['principal']['subject'])
    node.local.administer(admin['cookie'], 'enable', name=name)
    assert admission(node, clock, subject='jit-person', jit=True)['principal']['subject'] == jit['principal']['subject']


def test_a_phone_on_a_linked_account_needs_an_admission_within_eight_hours(authority):  # noqa: F811
    nodes, clock = authority
    node, _admin = setup(nodes)
    sso_session = admission(node, clock)
    ticket = node.local.device_bind_ticket(sso_session['cookie'])['ticket']
    node.local.bind_device(ticket, 'test/phone1', 'f' * 64, 'generation-1')
    assert node.local.device_principal('test/phone1', 'f' * 64, 'generation-1')
    clock[0] += HARD_MS + 1
    with pytest.raises(ProtectedError, match='device_reauth_required'):
        node.local.device_principal('test/phone1', 'f' * 64, 'generation-1')
    admission(node, clock)
    assert node.local.device_principal('test/phone1', 'f' * 64, 'generation-1')


def test_without_a_renewal_the_sso_session_ends_and_is_not_extended(authority):  # noqa: F811
    """The IdP being unreachable means no renewal reaches the Border: the 5-minute bound holds."""
    nodes, clock = authority
    node, _admin = setup(nodes)
    session = admission(node, clock)
    assert node.session(session['cookie'])
    clock[0] += FRESH_MS
    with pytest.raises(ProtectedError):
        node.session(session['cookie'])
    with pytest.raises(ProtectedError):
        admission(node, clock, cookie=session['cookie'])


def test_proof_bounds_and_clock_skew_are_enforced_and_audited(authority):  # noqa: F811
    nodes, clock = authority
    node, _admin = setup(nodes)
    now = clock[0]

    def proof(issued, fresh):
        return account_request(node, 'owner.sso_login', dict(issuer=ISSUER, subject=EXTERNAL, display_name='Engineer',
                               jit=False, fresh_until_ms=fresh, client_id=CLIENT, sid='sid-1', proof_issued_at_ms=issued))
    with pytest.raises(ProtectedError, match='stale_provider_proof'):
        proof(now + CLOCK_SKEW_MS + 1, now + FRESH_MS)
    with pytest.raises(ProtectedError, match='stale_provider_proof'):
        proof(now - FRESH_MS - CLOCK_SKEW_MS - 1, now + 1000)
    # BDR-20: freshness that outlives the proof is refused.
    clock[0] = now + 2 * CLOCK_SKEW_MS
    with pytest.raises(ProtectedError, match='stale_sso_membership'):
        proof(now, clock[0] + FRESH_MS)
    assert proof(clock[0], clock[0] + FRESH_MS)['principal']['display_name'] == 'Engineer'
    admin = node.local.authenticate('owner', PASSWORD)
    details = [e['detail'] for e in events(node, admin, 'sso_admission_refused')]
    assert details.count('stale_provider_proof') == 2 and details.count('stale_sso_membership') == 1


def test_the_last_administrator_cannot_be_disabled(authority):  # noqa: F811
    nodes, _clock = authority
    node = nodes[0]
    admin = node.local.authenticate('owner', PASSWORD)
    with pytest.raises(ProtectedError, match='last_administrator'):
        node.local.administer(admin['cookie'], 'disable', name='owner')


# ---- group denies on sessions that did not come from the linked provider -------------

def test_linked_provider_denies_apply_and_allows_do_not():
    window = {'from_ms': 0, 'until_ms': 10**12}
    group = {'issuer': ISSUER, 'client': CLIENT, 'kind': 'group', 'id': 'g'}
    policy = {'bindings': [
        {'subject': {'account': 'acct'}, 'effect': 'allow', 'actions': ['diagnose'], 'resources': [], **window},
        {'subject': group, 'effect': 'allow', 'actions': ['diagnose'], 'resources': [], **window},
        {'subject': group, 'effect': 'deny', 'actions': ['diagnose'], 'resources': [], **window},
        {'subject': dict(group, issuer='https://other.example'), 'effect': 'deny', 'actions': ['diagnose'],
         'resources': [], **window},
    ]}
    unlinked = resource_policy.session_permissions(policy, 'acct', None, {}, 1)
    assert [b['effect'] for b in unlinked] == ['allow']
    linked = resource_policy.session_permissions(policy, 'acct', None, {LINKED_ISSUERS: [ISSUER]}, 1)
    assert [b['effect'] for b in linked] == ['allow', 'deny']   # the direct grant and the linked provider's deny

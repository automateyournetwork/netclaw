"""Spec 209 T056 / US3: the deterministic half of the identity × topology × authorization matrix.

Each identity/authorization pair from `contracts/matrix-cell.md` runs on the standalone
authority and on the loopback HA group (the spec-205 `authority` fixture). Entitlements
are shaped exactly as `sso-providers.js` projects them, so these are the protocol fakes
that the FIXTURE cells cite:

- OIDC/Keycloak and Entra groups: one signed `group` row per configured group.
- Entra app roles: one signed `role` row per configured role.
- Google: one `group` row per configured group from the directory lookup.
- GitHub: `group` rows `org:<id>` / `team:<id>`, recorded only when found. An omitted row
  is unknown, never negative evidence, so a deny on it still applies.
- Apple: no entitlements; R17 applies through the prelinked account's direct bindings.

The `keycloak`-marked tests at the end use the real containerized fixture
(`labs/cloud/r20a/keycloak/kc.sh up`) and are skipped without it.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import CLOCK_SKEW_MS, FRESH_MS
from test_sso_identity_205 import PASSWORD, authority, link  # noqa: F401

CLIENT = 'netclaw-border'
SUBJECT = 'matrix-person-001'
REVOCATION_BOUND_MS = 330_000   # contracts/matrix-cell.md step 5
REPO = Path(__file__).resolve().parents[2]

# identity/authorization -> (issuer, allow-row, deny-row). A row is the HUD's projection
# for a person who holds the membership; `None` means the provider supplies no row.
PROFILES = {
    'keycloak/oidc-groups': ('https://kc.example.test/realms/netclaw-r20a',
                             {'kind': 'group', 'id': 'staff'}, {'kind': 'group', 'id': 'contractors'}),
    'entra/entra-groups': ('https://login.microsoftonline.com/<dev-tenant-id>/v2.0',
                           {'kind': 'group', 'id': 'group-operators'}, {'kind': 'group', 'id': 'group-excluded'}),
    'entra/graph-overage': ('https://login.microsoftonline.com/<dev-tenant-id>/v2.0',
                            {'kind': 'group', 'id': 'group-overage-201'}, {'kind': 'group', 'id': 'group-excluded'}),
    'entra/app-roles': ('https://login.microsoftonline.com/<dev-tenant-id>/v2.0',
                        {'kind': 'role', 'id': 'NetClaw.Operator'}, {'kind': 'role', 'id': 'NetClaw.Restricted'}),
    'google/google-groups': ('https://accounts.google.com',
                             {'kind': 'group', 'id': 'netops@example.test'}, {'kind': 'group', 'id': 'blocked@example.test'}),
    'github/github-org': ('https://github.com', {'kind': 'group', 'id': 'org:1001'}, {'kind': 'group', 'id': 'team:2002'}),
    'github/github-team': ('https://github.com', {'kind': 'group', 'id': 'team:2001'}, {'kind': 'group', 'id': 'team:2002'}),
}
GITHUB = {k for k in PROFILES if k.startswith('github/')}


def rows(profile, *, member=True, denied=False):
    """The HUD's projection for this person. GitHub records only memberships it found."""
    _issuer, allow, deny = PROFILES[profile]
    if profile in GITHUB:
        return [dict(allow, present=True)] * member + [dict(deny, present=True)] * denied
    return [dict(allow, present=member), dict(deny, present=denied)]


def policy(node, owner, issuer, allow, deny, until):
    node.local.resource_policy(owner['cookie'], {'action': 'seed', 'revision': 0})

    def rule(subject, effect, actions, scope):
        return {'subject': subject, 'role': 'Viewer', 'actions': actions, 'scope': scope,
                'effect': effect, 'from_ms': 0, 'until_ms': until}
    bindings = [rule({'issuer': issuer, 'client': CLIENT, **allow}, 'allow', ['diagnose'], {'site': ['a', 'b'], 'other': '*'}),
                rule({'issuer': issuer, 'client': CLIENT, **deny}, 'deny', ['diagnose'], {'site': ['b'], 'other': '*'})]
    node.local.resource_policy(owner['cookie'], {'action': 'replace', 'revision': 1, 'bindings': bindings})


def sign_in(node, clock, issuer, entitlements, *, previous=None, sid='matrix-sid-1', subject=SUBJECT):
    payload = {'issuer': issuer, 'subject': subject, 'display_name': 'Matrix Person', 'jit': True,
               'client_id': CLIENT, 'sid': sid, 'proof_issued_at_ms': clock[0],
               'fresh_until_ms': clock[0] + FRESH_MS, 'entitlements': entitlements}
    if previous is None:
        return account_request(node, 'owner.sso_login', payload)
    return account_request(node, 'owner.sso_refresh',
                           dict(payload, session_hash=hashlib.sha256(previous.encode()).hexdigest()))


def allowed(node, session, action='diagnose', site='a'):
    return node.local.resource_decision(session['cookie'], action, [{'site': [site]}])['allowed']


def refused_everywhere(nodes, cookie):
    for node in nodes:
        with pytest.raises(ProtectedError):
            node.session(cookie)


def test_the_revocation_bound_fits_the_matrix_contract(authority):  # noqa: F811
    """The Border caps every SSO session at FRESH_MS from admission by its own clock; clock skew
    only widens which proofs are accepted. The live 330 s bound is that cap plus polling margin."""
    nodes, clock = authority
    assert FRESH_MS + 30_000 == REVOCATION_BOUND_MS
    issuer = PROFILES['keycloak/oidc-groups'][0]
    payload = {'issuer': issuer, 'subject': SUBJECT, 'display_name': 'Matrix Person', 'jit': True,
               'client_id': CLIENT, 'proof_issued_at_ms': clock[0] + CLOCK_SKEW_MS,
               'fresh_until_ms': clock[0] + FRESH_MS + 1, 'entitlements': []}
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_login', payload)
    session = account_request(nodes[0], 'owner.sso_login', dict(payload, fresh_until_ms=clock[0] + FRESH_MS))
    clock[0] += FRESH_MS
    refused_everywhere(nodes, session['cookie'])


@pytest.mark.parametrize('profile', sorted(PROFILES))
def test_cell_signin_current_user_allow_deny_and_removal(authority, profile):  # noqa: F811
    nodes, clock = authority
    ingress, decider = nodes[0], nodes[-1]
    issuer, allow, deny = PROFILES[profile]
    owner = ingress.local.authenticate('owner', PASSWORD)
    policy(ingress, owner, issuer, allow, deny, clock[0] + 4 * FRESH_MS)

    # signin + current_user: the provider projection admits the person on any Border.
    session = sign_in(ingress, clock, issuer, rows(profile))
    view = decider.session(session['cookie'])
    assert view['principal']['display_name'] == 'Matrix Person' and view['principal']['roles'] == ['operator']
    # allowed: the R17 action the mapped role permits. denied: outside the role, refused before execution.
    assert allowed(decider, session)
    assert not allowed(decider, session, action='execute')
    assert not allowed(decider, session, site='c')
    # The deny on site b: a person reported outside its group keeps the allow there. GitHub
    # never reports a team the person is not in, so its deny applies to everyone (conservative).
    assert allowed(decider, session, site='b') is (profile not in GITHUB)
    # A matching deny wins, on every provider shape.
    held = sign_in(ingress, clock, issuer, rows(profile, denied=True), subject=SUBJECT + '-held')
    assert allowed(decider, held) and not allowed(decider, held, site='b')
    # Another registration of the same issuer never inherits the grant.
    other = account_request(ingress, 'owner.sso_login', {
        'issuer': issuer, 'subject': SUBJECT + '-other', 'display_name': 'Other', 'jit': True,
        'client_id': 'another-registration', 'proof_issued_at_ms': clock[0],
        'fresh_until_ms': clock[0] + FRESH_MS, 'entitlements': rows(profile)})
    assert not allowed(decider, other)

    # Removal at the provider: the next renewal carries no membership and the grant is gone,
    # and the old session ends at once on every Border.
    clock[0] += 1000
    renewed = sign_in(nodes[1], clock, issuer, rows(profile, member=False), previous=session['cookie'])
    assert not allowed(decider, renewed)
    refused_everywhere(nodes, session['cookie'])
    # Without a renewal (provider unreachable or the person removed) the session ends within the bound.
    clock[0] += FRESH_MS
    refused_everywhere(nodes, renewed['cookie'])


def test_github_hidden_team_keeps_its_deny_and_org_only_grants_nothing_more(authority):  # noqa: F811
    nodes, clock = authority
    node = nodes[0]
    issuer = 'https://github.com'
    owner = node.local.authenticate('owner', PASSWORD)
    node.local.resource_policy(owner['cookie'], {'action': 'seed', 'revision': 0})
    org = {'issuer': issuer, 'client': CLIENT, 'kind': 'group', 'id': 'org:1001'}
    team = dict(org, id='team:2001')
    hidden = dict(org, id='team:2002')
    until = clock[0] + 4 * FRESH_MS
    bindings = [
        {'subject': org, 'role': 'Viewer', 'actions': ['diagnose'], 'scope': {'site': ['a', 'b'], 'other': '*'},
         'effect': 'allow', 'from_ms': 0, 'until_ms': until},
        {'subject': team, 'role': 'Engineer', 'actions': ['execute'], 'scope': {'site': ['a'], 'other': '*'},
         'effect': 'allow', 'from_ms': 0, 'until_ms': until},
        {'subject': hidden, 'role': 'Viewer', 'actions': ['diagnose'], 'scope': {'site': ['b'], 'other': '*'},
         'effect': 'deny', 'from_ms': 0, 'until_ms': until},
    ]
    node.local.resource_policy(owner['cookie'], {'action': 'replace', 'revision': 1, 'bindings': bindings})
    org_only = sign_in(node, clock, issuer, [{'kind': 'group', 'id': 'org:1001', 'present': True}])
    assert allowed(node, org_only) and not allowed(node, org_only, action='execute')
    # GitHub never reports a team the person is not in, so a team deny is unknown for everyone of
    # this registration and applies to them all: conservative by design (sso-providers.js).
    assert not allowed(node, org_only, site='b')
    with_team = sign_in(node, clock, issuer, [{'kind': 'group', 'id': 'org:1001', 'present': True},
                                              {'kind': 'group', 'id': 'team:2001', 'present': True}],
                        subject=SUBJECT + '-team')
    assert allowed(node, with_team, action='execute')
    # GitHub supplied no row for team:2002 (policy or token visibility can hide it): the deny still applies.
    assert not allowed(node, with_team, site='b')
    # A team row without the org row grants only the team's action.
    team_only = sign_in(node, clock, issuer, [{'kind': 'group', 'id': 'team:2001', 'present': True}],
                        subject=SUBJECT + '-team-only')
    assert allowed(node, team_only, action='execute') and not allowed(node, team_only)


def test_apple_is_prelinked_and_authorized_by_the_account_bindings(authority):  # noqa: F811
    nodes, clock = authority
    node = nodes[0]
    issuer = 'https://appleid.apple.com'
    owner = node.local.authenticate('owner', PASSWORD)
    engineer = node.local.administer(owner['cookie'], 'add', name='engineer', display='Engineer', password=PASSWORD)
    link(node, owner, 'engineer', subject=SUBJECT, issuer=issuer)
    node.local.resource_policy(owner['cookie'], {'action': 'seed', 'revision': 0})
    node.local.resource_policy(owner['cookie'], {'action': 'replace', 'revision': 1, 'bindings': [
        {'subject': {'account': engineer['subject']}, 'role': 'Viewer', 'actions': ['diagnose'],
         'scope': {'site': ['a'], 'other': '*'}, 'effect': 'allow', 'from_ms': 0, 'until_ms': clock[0] + 4 * FRESH_MS}]})
    payload = {'issuer': issuer, 'subject': SUBJECT, 'display_name': 'Engineer', 'jit': False,
               'client_id': CLIENT, 'proof_issued_at_ms': clock[0], 'fresh_until_ms': clock[0] + FRESH_MS}
    session = account_request(nodes[-1], 'owner.sso_login', payload)
    assert session['principal']['subject'] == engineer['subject']
    assert allowed(nodes[-1], session) and not allowed(nodes[-1], session, action='execute')
    # Apple never provisions: an unlinked subject is refused even with JIT requested.
    with pytest.raises(ProtectedError, match='sso_refused'):
        account_request(node, 'owner.sso_login', dict(payload, subject=SUBJECT + '-unlinked'))


def test_back_channel_logout_ends_the_session_on_every_border(authority):  # noqa: F811
    nodes, clock = authority
    issuer = PROFILES['keycloak/oidc-groups'][0]
    first = sign_in(nodes[0], clock, issuer, [], sid='matrix-sid-1')
    second = sign_in(nodes[0], clock, issuer, [], sid='matrix-sid-2')
    clock[0] += 1000
    assert account_request(nodes[-1], 'owner.sso_logout_event', {
        'issuer': issuer, 'client_id': CLIENT, 'subject': SUBJECT, 'sid': 'matrix-sid-1',
        'jti': 'matrix-logout-1', 'issued_at_ms': clock[0]}) == {'revoked': True}
    refused_everywhere(nodes, first['cookie'])
    # Only the logged-out provider session ends; another browser of the same person stays.
    assert nodes[1].session(second['cookie'])


def test_explicit_refusal_ends_sessions_a_bound_phone_and_the_fallback_password(authority):  # noqa: F811
    nodes, clock = authority
    node = nodes[0]
    issuer = PROFILES['keycloak/oidc-groups'][0]
    owner = node.local.authenticate('owner', PASSWORD)
    node.local.administer(owner['cookie'], 'add', name='engineer', display='Engineer', password=PASSWORD + '-e')
    node.local.administer(owner['cookie'], 'allow-password-fallback', name='engineer')
    link(node, owner, 'engineer', subject=SUBJECT, issuer=issuer)
    payload = {'issuer': issuer, 'subject': SUBJECT, 'display_name': 'Engineer', 'jit': False,
               'client_id': CLIENT, 'proof_issued_at_ms': clock[0], 'fresh_until_ms': clock[0] + FRESH_MS}
    sso_session = account_request(node, 'owner.sso_login', payload)
    fallback = node.local.authenticate('engineer', PASSWORD + '-e')
    ticket = node.local.device_bind_ticket(fallback['cookie'])['ticket']
    node.local.bind_device(ticket, 'matrix/phone1', 'e' * 64, 'generation-1')
    assert node.local.device_principal('matrix/phone1', 'e' * 64, 'generation-1')
    account_request(nodes[-1], 'owner.sso_denied', {'issuer': issuer, 'client_id': CLIENT, 'subject': SUBJECT})
    refused_everywhere(nodes, sso_session['cookie'])
    refused_everywhere(nodes, fallback['cookie'])
    with pytest.raises(ProtectedError, match='device_unbound|device_reauth_required'):
        node.local.device_principal('matrix/phone1', 'e' * 64, 'generation-1')
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        node.local.authenticate('engineer', PASSWORD + '-e')


# --- Real fixture (labs/cloud/r20a/keycloak). Skipped unless NETCLAW_KEYCLOAK_URL is set. ---

def kc_admin(*args):
    out = subprocess.run([sys.executable, '-I', str(REPO / 'labs/cloud/r20a/keycloak/admin.py'), *args],
                         check=True, capture_output=True, text=True, timeout=60)
    return json.loads(out.stdout) if out.stdout.strip() else None


@pytest.mark.keycloak
def test_real_realm_discovery_pins_https_issuer():
    discovery = kc_admin('discovery')
    assert discovery['issuer'] == os.environ['NETCLAW_KEYCLOAK_URL'].rstrip('/') + '/realms/netclaw-r20a'
    assert discovery['issuer'].startswith('https://')
    assert 'S256' in discovery['code_challenge_methods_supported']
    assert discovery['backchannel_logout_session_supported'] is True


@pytest.mark.keycloak
def test_real_group_removal_is_visible_in_the_next_signed_token():
    before = kc_admin('probe-token', 'engineer')
    assert 'staff' in before['groups']
    kc_admin('group', 'remove', 'engineer', 'staff')
    try:
        assert 'staff' not in kc_admin('probe-token', 'engineer')['groups']
    finally:
        kc_admin('group', 'add', 'engineer', 'staff')
    assert 'staff' in kc_admin('probe-token', 'engineer')['groups']


@pytest.mark.keycloak
def test_real_user_logout_invalidates_the_refresh_token():
    token = kc_admin('probe-token', 'engineer', '--keep-refresh')
    kc_admin('logout', 'engineer')
    assert kc_admin('probe-refresh', token['refresh_file'])['refused'] is True


def test_backchannel_points_the_border_client_at_one_login_origin(monkeypatch):
    # W1 2026-12-07: one realm serves several cloud cells; each revocation cell retargets it.
    import importlib.util
    spec = importlib.util.spec_from_file_location('r20a_kc_admin', REPO / 'labs/cloud/r20a/keycloak/admin.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    calls = []

    def fake(method, path, **kw):
        calls.append((method, path, kw.get('body')))
        return [{'id': 'c1', 'clientId': CLIENT, 'attributes': {'backchannel.logout.session.required': 'true'}}] \
            if method == 'GET' else None
    monkeypatch.setattr(mod, 'admin', fake)
    url = 'https://r20a-gcp-mr.lobsternet.automateyournetwork.com/auth/sso/backchannel/keycloak'
    mod.main(['backchannel', url])
    assert calls[-1][0:2] == ('PUT', '/clients/c1')
    assert calls[-1][2]['attributes'] == {'backchannel.logout.session.required': 'true', 'backchannel.logout.url': url}
    for bad in ('http://x/auth/sso/backchannel/keycloak', 'https://x/auth/sso/callback/keycloak'):
        with pytest.raises(SystemExit):
            mod.main(['backchannel', bad])

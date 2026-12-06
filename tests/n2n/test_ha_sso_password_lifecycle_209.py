"""Spec 209 T022 (HA) / FR-007, FR-008: refusals and logouts across Border nodes.

A provider refusal or back-channel logout delivered to any node ends the
group's sessions everywhere at once. A logout marker outlives every proof that
could predate it, so the FR-008 bound is "immediate, with no re-admission".
"""
import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import CLOCK_SKEW_MS, FRESH_MS
from test_ha_group_identity_202 import cluster
from test_sso_identity_205 import EXTERNAL, ISSUER, PASSWORD, link

CLIENT = 'border-client'
ENGINEER = 'engineer fixture password 209'


@pytest.fixture
def group():
    _store, _nodes, nodes, clock = cluster()
    nodes[0].local.bootstrap('owner', 'Owner', PASSWORD)
    admin = nodes[0].local.authenticate('owner', PASSWORD)
    nodes[0].local.administer(admin['cookie'], 'add', name='engineer', display='Engineer', password=ENGINEER)
    nodes[0].local.administer(admin['cookie'], 'allow-password-fallback', name='engineer')
    link(nodes[0], admin, 'engineer')
    return nodes, clock


def sign_in(node, clock, *, issued=None, sid='sid-1'):
    issued = clock[0] if issued is None else issued
    return account_request(node, 'owner.sso_login', dict(issuer=ISSUER, subject=EXTERNAL, display_name='Engineer',
                           jit=False, fresh_until_ms=min(clock[0], issued) + FRESH_MS, client_id=CLIENT, sid=sid,
                           proof_issued_at_ms=issued))


def test_a_refusal_on_one_node_ends_the_account_everywhere(group):
    nodes, clock = group
    session = sign_in(nodes[0], clock)
    fallback = nodes[0].local.authenticate('engineer', ENGINEER)
    assert nodes[1].session(session['cookie'])['principal'] == session['principal']
    account_request(nodes[2], 'owner.sso_denied', dict(issuer=ISSUER, client_id=CLIENT, subject=EXTERNAL))
    for node in nodes:
        with pytest.raises(ProtectedError):
            node.session(session['cookie'])
    with pytest.raises(ProtectedError):
        nodes[0].session(fallback['cookie'])
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        nodes[1].local.authenticate('engineer', ENGINEER)


def test_back_channel_logout_is_immediate_and_blocks_re_admission_with_older_proof(group):
    nodes, clock = group
    issued = clock[0]
    session = sign_in(nodes[0], clock, issued=issued)
    clock[0] += 1000
    assert account_request(nodes[1], 'owner.sso_logout_event',
                           dict(issuer=ISSUER, client_id=CLIENT, subject=EXTERNAL, sid='sid-1',
                                jti='logout-209', issued_at_ms=clock[0])) == {'revoked': True}
    for node in nodes:
        with pytest.raises(ProtectedError):
            node.session(session['cookie'])
    with pytest.raises(ProtectedError, match='sso_provider_logged_out'):
        sign_in(nodes[2], clock, issued=issued)
    # Past the marker's lifetime the old proof is outside the admission window anyway.
    clock[0] += FRESH_MS + CLOCK_SKEW_MS + 2000
    with pytest.raises(ProtectedError, match='stale_(provider_proof|sso_membership)'):
        sign_in(nodes[2], clock, issued=issued)
    clock[0] += 1000
    assert sign_in(nodes[2], clock)['principal'] == session['principal']


def test_fallback_sessions_end_with_the_admission_window_on_every_node(group):
    nodes, clock = group
    admitted = clock[0]
    sign_in(nodes[0], clock)
    fallback = nodes[1].local.authenticate('engineer', ENGINEER)
    assert fallback['expires_ms'] <= admitted + 8 * 60 * 60_000

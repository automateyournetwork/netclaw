"""Resource decisions exercise the same registration admission used by the private SSO bridge."""

import hashlib
import pytest
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import FRESH_MS
from test_sso_identity_205 import admission, link, PASSWORD, ISSUER, EXTERNAL
from test_sso_identity_205 import authority as authority


def test_linked_and_jit_membership_refresh_and_registration_isolation(authority):
    nodes, clock = authority
    first, ingress = nodes[:2]
    owner = first.local.authenticate('owner', PASSWORD)
    cookie = owner['cookie']
    target = first.local.administer(cookie, 'add', name='engineer', display='Identical', password=PASSWORD)
    link(first, owner, 'engineer')
    first.local.resource_policy(cookie, {'action': 'seed', 'revision': 0})
    group = {'issuer': ISSUER, 'client': 'client-a', 'kind': 'group', 'id': 'operators'}
    rule = {
        'subject': group,
        'role': 'Viewer',
        'actions': ['diagnose'],
        'scope': {'site': ['a'], 'other': '*'},
        'effect': 'allow',
        'from_ms': 0,
        'until_ms': clock[0] + 2 * FRESH_MS,
    }
    blocked = dict(rule, subject=dict(group, id='excluded'), effect='deny')
    first.local.resource_policy(cookie, {'action': 'replace', 'revision': 1, 'bindings': [rule, blocked]})

    def signin(groups, client='client-a', subject=EXTERNAL, previous=None):
        payload = dict(
            issuer=ISSUER,
            subject=subject,
            display_name='Identical',
            jit=True,
            client_id=client,
            proof_issued_at_ms=clock[0],
            fresh_until_ms=clock[0] + FRESH_MS,
            entitlements=groups,
        )
        return account_request(
            ingress,
            'owner.sso_refresh' if previous else 'owner.sso_login',
            dict(payload, session_hash=hashlib.sha256(previous.encode()).hexdigest()) if previous else payload,
        )

    memberships = [
        {'kind': 'group', 'id': 'operators', 'present': True},
        {'kind': 'group', 'id': 'excluded', 'present': False},
    ]

    def allowed(session):
        return ingress.local.resource_decision(session['cookie'], 'diagnose', [{'site': ['a']}])['allowed']

    linked = signin(memberships)
    assert linked['principal']['subject'] == target['subject'] and allowed(linked)
    assert allowed(signin(memberships, subject='new-jit'))
    assert not allowed(signin(memberships, client='another-registration'))
    assert not allowed(signin(memberships[:1]))
    # Spec 209 D-9: a linked account does not sign in with its password at all.
    with pytest.raises(ProtectedError, match='sso_password_disabled'):
        ingress.local.authenticate('engineer', PASSWORD)
    refreshed = signin([dict(memberships[0], present=False), memberships[1]], previous=linked['cookie'])
    assert not allowed(refreshed)
    with pytest.raises(ProtectedError):
        allowed(linked)
    with pytest.raises(ProtectedError):
        allowed(admission(ingress, clock))
    with pytest.raises(ProtectedError):
        signin([dict(memberships[0], present=1)])
    active = signin(memberships)
    clock[0] += FRESH_MS
    with pytest.raises(ProtectedError):
        allowed(active)

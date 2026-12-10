"""Spec 209 T054 (FR-030, HUD-11, BDR-24): `owner.sso_refresh` names the old session by its hash.

The HUD no longer keeps a live session cookie in its SSO grant store. The private bridge takes
`session_hash` (sha256 hex of the old cookie), refuses the raw cookie and malformed hashes, and the
standalone and HA authorities renew through the same contract.
"""
import hashlib

import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from bgp.federation.sso_identity import FRESH_MS
from test_sso_identity_205 import admission, link, PASSWORD, ISSUER, EXTERNAL
from test_sso_identity_205 import authority as authority  # noqa: PLC0414 (re-exported pytest fixture)


def payload(clock, **extra):
    return dict(issuer=ISSUER, subject=EXTERNAL, display_name='Same Name', jit=False,
                fresh_until_ms=clock[0] + FRESH_MS, **extra)


def linked_session(authority):
    nodes, clock = authority
    admin = nodes[0].local.authenticate('owner', PASSWORD)
    link(nodes[0], admin, 'owner')
    return nodes, clock, admission(nodes[0], clock)


def test_refresh_by_hash_renews_and_revokes_the_old_session(authority):
    nodes, clock, first = linked_session(authority)
    renewed = account_request(nodes[1], 'owner.sso_refresh',
                              payload(clock, session_hash=hashlib.sha256(first['cookie'].encode()).hexdigest()))
    assert renewed['cookie'] != first['cookie']
    assert nodes[0].session(renewed['cookie'])['reference_subject'] == first['reference_subject']
    with pytest.raises(ProtectedError):
        nodes[0].session(first['cookie'])
    # The same old hash cannot renew twice.
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_refresh',
                        payload(clock, session_hash=hashlib.sha256(first['cookie'].encode()).hexdigest()))


def test_raw_cookie_and_malformed_hashes_are_refused(authority):
    nodes, clock, first = linked_session(authority)
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_refresh', payload(clock, cookie=first['cookie']))
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_refresh',
                        payload(clock, cookie=first['cookie'],
                                session_hash=hashlib.sha256(first['cookie'].encode()).hexdigest()))
    for bad in (first['cookie'], 'A' * 64, '0' * 63, hashlib.sha256(b'x').hexdigest().upper(), 7, None):
        with pytest.raises(ProtectedError, match='invalid_session'):
            account_request(nodes[0], 'owner.sso_refresh', payload(clock, session_hash=bad))
    # The first session is untouched by the refusals.
    assert nodes[0].session(first['cookie'])['reference_subject'] == first['reference_subject']


def test_unknown_hash_is_refused_without_issuing(authority):
    nodes, clock, first = linked_session(authority)
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_refresh', payload(clock, session_hash='0' * 64))
    assert nodes[0].session(first['cookie'])['reference_subject'] == first['reference_subject']


def test_login_does_not_accept_a_session_hash(authority):
    nodes, clock, first = linked_session(authority)
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_login',
                        payload(clock, session_hash=hashlib.sha256(first['cookie'].encode()).hexdigest()))

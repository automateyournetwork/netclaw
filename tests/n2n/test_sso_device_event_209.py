"""Spec 209 FR-028 / T052: the Border audits each CLI or editor device sign-in decision.

Runs on the standalone SQLite authority and on the HA identity transaction
(the spec-205 `authority` fixture). The HUD refuses an approval the Border
cannot record (sso-routes.test.js); here the Border side validates and records.
"""
import pytest

from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_service import account_request
from test_sso_identity_205 import ISSUER, PASSWORD, authority  # noqa: F401

CLIENT = 'border-client'


def event(**over):
    params = {'issuer': ISSUER, 'client_id': CLIENT, 'outcome': 'completed', 'kind': 'cli',
              'started_at_ms': 1_800_000_000_000, 'source_address': '127.0.0.1'}
    params.update(over)
    return params


def test_an_approval_and_a_denial_are_recorded_with_kind_start_and_address(authority):  # noqa: F811
    nodes, _clock = authority
    node = nodes[0]
    assert account_request(node, 'owner.sso_device_event', event()) == {'recorded': True}
    assert account_request(node, 'owner.sso_device_event',
                           event(outcome='denied', kind='editor', source_address='2001:db8::7')) == {'recorded': True}
    admin = node.local.authenticate('owner', PASSWORD)
    rows = node.local.events(admin['cookie'], limit=100)
    done = [e for e in rows if e['event'] == 'sso_device_completed']
    denied = [e for e in rows if e['event'] == 'sso_device_denied']
    assert len(done) == 1 and len(denied) == 1
    text = repr(done[0])
    assert 'cli|1800000000000|127.0.0.1|' in text and CLIENT in text
    assert 'editor|1800000000000|2001:db8::7|' in repr(denied[0])


@pytest.mark.parametrize('bad', [
    {'outcome': 'approved'}, {'kind': 'browser'}, {'started_at_ms': 0}, {'started_at_ms': '1'},
    {'started_at_ms': True}, {'source_address': ''}, {'source_address': 'a b'}, {'source_address': 'x' * 65},
    {'issuer': ''},
])
def test_a_malformed_event_is_refused_and_records_nothing(authority, bad):  # noqa: F811
    nodes, _clock = authority
    node = nodes[0]
    with pytest.raises(ProtectedError):
        account_request(node, 'owner.sso_device_event', event(**bad))
    admin = node.local.authenticate('owner', PASSWORD)
    assert not [e for e in node.local.events(admin['cookie'], limit=100) if e['event'].startswith('sso_device_')]


def test_extra_or_missing_parameters_are_refused(authority):  # noqa: F811
    nodes, _clock = authority
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_device_event', {**event(), 'subject': 'someone'})
    params = event()
    del params['source_address']
    with pytest.raises(ProtectedError):
        account_request(nodes[0], 'owner.sso_device_event', params)

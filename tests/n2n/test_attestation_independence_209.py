"""Spec 209 FR-031 (BDR-07): one manager cannot satisfy approval independence alone."""
import uuid

import pytest

from bgp.federation.protected_contract import ProtectedError
from test_ha_group_identity_202 import ENGINEER
from test_named_reviews_206 import decide, setup  # noqa: F401 - parametrized standalone/group fixture


def test_requester_and_approver_vouched_for_by_one_manager_are_not_independent(setup):  # noqa: F811
    a, b, admin, users, plan, grants, _, _ = setup
    # The root manager (who vouched for the engineer) adds and vouches for a second approver.
    puppet = a.administer(admin, 'add', name='puppet', display='Puppet', password=ENGINEER, admin=False)['subject']
    revision = a.resource_policy(admin, {'action': 'read'})['revision']
    approve = {'subject': {'account': puppet}, 'role': 'Approver', 'actions': ['approve'], 'effect': 'allow',
               'from_ms': 0, 'until_ms': 2**53 - 1, 'scope': {'device': ['dev-A'], 'other': '*'}}
    a.resource_policy(admin, {'action': 'replace', 'revision': revision, 'bindings': [*grants, approve]})
    a.attest_person(admin, 'puppet', str(uuid.uuid4()))
    cookie = a.authenticate('puppet', ENGINEER)['cookie']
    row = a.named_prepare(users['engineer'], plan)
    assert a.named_review(cookie, {'action': 'inbox'}) == {'reviews': []}
    with pytest.raises(ProtectedError, match='review_not_found'):
        a.named_review(cookie, {'action': 'review', 'review_id': row['review_id']})
    # The approver vouched for by the second manager is independent.
    opened = b.named_review(users['reviewer'], {'action': 'review', 'review_id': row['review_id']})
    assert decide(b, users['reviewer'], opened)['state'] == 'approved'


def test_a_burst_of_attestations_by_one_manager_raises_an_alert(setup):  # noqa: F811
    a, _, admin, _, _, _, _, _ = setup
    # The fixture's root manager has vouched for two accounts; the third is still quiet.
    for name in ('puppet-1', 'puppet-2'):
        a.administer(admin, 'add', name=name, display=name, password=ENGINEER, admin=False)
    a.attest_person(admin, 'puppet-1', str(uuid.uuid4()))
    assert not [e for e in a.events(admin) if e['event'] == 'person_attestation_alert']
    a.attest_person(admin, 'puppet-2', str(uuid.uuid4()))
    alerts = [e for e in a.events(admin) if e['event'] == 'person_attestation_alert']
    managers = a.resource_policy(admin, {'action': 'read'})['managers']
    assert len(alerts) == 1 and alerts[0]['actor'] in managers and alerts[0]['detail'] == '4'
    # A different manager's attestations are counted separately.
    other = [e['actor'] for e in a.events(admin) if e['event'] == 'person_attestation_alert']
    assert other == [alerts[0]['actor']]

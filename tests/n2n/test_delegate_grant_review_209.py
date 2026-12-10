"""Spec 209 FR-031 (BDR-08): a delegate's grants stop when the delegate's authority stops."""
import uuid

import pytest

from bgp.federation import policy_management as pm, resource_policy as rp
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from bgp.federation.sso_identity import scope_key
from test_ha_group_identity_202 import ENGINEER, OWNER

FOREVER = 2**53 - 1


def grant(subject, role, actions, scope=None, until=FOREVER):
    return {'subject': subject, 'role': role, 'actions': actions, 'scope': scope or {'other': '*'},
            'effect': 'allow', 'from_ms': 0, 'until_ms': until}


def test_delegated_grant_is_inactive_after_the_delegate_loses_administer(tmp_path):
    now = [1_000_000]
    owner = OwnerAuthority(tmp_path / 'state', str(uuid.uuid4()), clock_ms=lambda: now[0])
    a = owner.local
    a.bootstrap('root', 'Manager', OWNER)
    root = a.authenticate('root', OWNER)['cookie']
    a.resource_policy(root, {'action': 'seed', 'revision': 0})
    delegate = a.administer(root, 'add', name='delegate', display='Delegate', password=ENGINEER)['subject']
    target = a.administer(root, 'add', name='target', display='Target', password=ENGINEER)['subject']
    administer = grant({'account': delegate}, 'Administrator', ['administer', 'diagnose'])
    a.resource_policy(root, {'action': 'replace', 'revision': 1, 'bindings': [administer]})
    d = a.authenticate('delegate', ENGINEER)['cookie']
    t = a.authenticate('target', ENGINEER)['cookie']
    delegated = grant({'account': target}, 'Viewer', ['diagnose'], {'site': ['s'], 'other': '*'},
                      until=now[0] + 30 * 86400000)
    a.resource_policy(d, {'action': 'replace', 'revision': 2, 'bindings': [delegated]})
    effect = [{'site': ['s'], 'member': ['risk/member'], 'tool': ['netbox-device-summary']}]
    assert a.resource_decision(t, 'diagnose', effect)['allowed']
    policy = a.resource_policy(root, {'action': 'read'})
    assert policy['provenance'][rp.binding_id(delegated)]['granted_by'] == delegate
    assert policy['needs_review'] == []

    # The root manager removes the delegate's administer grant but leaves the delegated grant.
    a.resource_policy(root, {'action': 'replace', 'revision': 3, 'bindings': [delegated]})
    assert not a.resource_decision(t, 'diagnose', effect)['allowed']
    queue = a.resource_policy(root, {'action': 'read'})['needs_review']
    assert queue == [{'binding': 0, 'id': rp.binding_id(delegated), 'granted_by': delegate,
                      'at_ms': now[0], 'reason': 'delegate_basis_removed'}]
    with pytest.raises(ProtectedError, match='unknown_delegated_grant'):
        a.resource_policy(root, {'action': 'confirm', 'revision': 4, 'binding': 'f' * 64})
    a.resource_policy(root, {'action': 'confirm', 'revision': 4, 'binding': rp.binding_id(delegated)})
    assert a.resource_decision(t, 'diagnose', effect)['allowed']
    policy = a.resource_policy(root, {'action': 'read'})
    assert 'provenance' not in policy and policy['needs_review'] == []


def test_group_based_delegates_grant_at_most_seven_days():
    root = str(uuid.uuid4())
    actor = str(uuid.uuid4())
    target = str(uuid.uuid4())
    group = {'issuer': 'https://idp.example', 'client': 'netclaw', 'kind': 'group', 'id': 'netops-admins'}
    current = dict(pm.EMPTY, revision=1, managers=[root],
                   bindings=[grant(group, 'Administrator', ['administer', 'diagnose'])])
    registration = (group['issuer'], group['client'])
    evidence = {scope_key(group['issuer'], group['client'], 'group', group['id']): True}
    principal = {'subject': actor, 'roles': ['operator']}
    now = 1_000_000
    week = grant({'account': target}, 'Viewer', ['diagnose'], until=now + 7 * 86400000)
    updated, _ = pm.edit(current, principal, registration, evidence, now,
                         {'action': 'replace', 'revision': 1, 'bindings': [week]})
    entry = updated['provenance'][rp.binding_id(week)]
    assert entry['granted_by'] == actor and entry['basis'] == [rp.binding_id(current['bindings'][0])]
    month = dict(week, until_ms=now + 30 * 86400000)
    with pytest.raises(ProtectedError, match='delegated_grant_horizon'):
        pm.edit(updated, principal, registration, evidence, now,
                {'action': 'replace', 'revision': 2, 'bindings': [week, month]})
    # Removing the group's administer grant deactivates what its members delegated.
    removed = dict(updated, bindings=[week])
    assert rp.session_permissions(removed, target, None, {}, now) == []
    assert rp.session_permissions(updated, target, None, {}, now)[0]['actions'] == ['diagnose']

"""The policy oracle is independent of the implementation's role catalog."""
from copy import deepcopy
import uuid

import pytest

from bgp.federation import resource_policy as policy
from bgp.federation.protected_contract import ProtectedError

PERSON = str(uuid.uuid4())
ACTIONS = ['read', 'diagnose', 'prepare', 'execute', 'approve', 'administer', 'audit']
ROLES = {'Viewer': {'read', 'diagnose'}, 'Engineer': {'read', 'diagnose', 'prepare', 'execute'},
         'Administrator': set(ACTIONS), 'Approver': {'approve'}, 'Auditor': {'audit'}}
RESOURCE = {'site': ['inventory-a/site-1'], 'device': ['inventory-a/device-1'],
            'member': ['member-1'], 'tool': ['device-status']}


def binding(role='Viewer', action='diagnose', site='inventory-a/site-1'):
    return {'subject': {'account': PERSON}, 'role': role, 'actions': [action], 'effect': 'allow',
            'scope': {'site': [site], 'other': '*'}, 'from_ms': 10, 'until_ms': 100}


def test_all_role_action_pairs_and_foreign_resources():
    for role, allowed in ROLES.items():
        for action in ACTIONS:
            rule = binding(role, action)
            if action not in allowed:
                with pytest.raises(ProtectedError):
                    policy.validate_bindings([rule])
                continue
            policy.validate_bindings([rule])
            assert policy.permits([rule], PERSON, [], action, [RESOURCE], 10)
            assert not policy.permits([rule], PERSON, [], action, [dict(RESOURCE, site=['elsewhere'])], 10)


def test_deny_precedence_complete_tuples_and_half_open_time_window():
    rule = binding()
    deny = dict(rule, effect='deny')
    for rules in ([rule, deny], [deny, rule], [], [binding(action='read'), binding(site='other')]):
        assert not policy.permits(rules, PERSON, [], 'diagnose', [RESOURCE], 99)
    assert not policy.permits([rule], PERSON, [], 'diagnose', [RESOURCE], 100)
    assert not policy.permits([rule], PERSON, [], 'diagnose', [RESOURCE, dict(RESOURCE, site=['other'])], 50)
    narrow = dict(rule, scope={**rule['scope'], 'tool':['other-tool']})
    assert not policy.permits([narrow], PERSON, [], 'diagnose', [RESOURCE], 50)
    assert rule == binding()


def test_verified_group_is_scoped_to_issuer_registration_kind_and_expiry():
    group = {'issuer':'issuer-A','client':'client-A','kind':'group','id':'team-1'}
    rule = dict(binding(), subject=group)
    assert policy.permits([rule], PERSON, [group], 'diagnose', [RESOURCE], 10)
    for key in group:
        assert not policy.permits([rule], PERSON, [dict(group, **{key:'other'})], 'diagnose', [RESOURCE], 10)


@pytest.mark.parametrize('patch', [{'actions':[]}, {'from_ms':False}, {'until_ms':10}, {'role':'admin'},
    {'scope':{}}, {'scope':{'site':[],'other':'*'}}, {'scope':{'other':'*','unknown':['*']}},
    {'subject':{'account':'same display name'}}, {'unexpected':True}])
def test_invalid_policy_cannot_partially_authorize(patch):
    rule = dict(deepcopy(binding()), **patch)
    with pytest.raises(ProtectedError):
        policy.validate_bindings([binding(), rule])
    assert not policy.permits([binding(), rule], PERSON, [], 'diagnose', [RESOURCE], 10)


def test_distinct_subjects_and_missing_effect_inventory_deny():
    for resources in ([], [{}], [{'unknown':['v']}], [dict(RESOURCE, site=[])], [None]):
        assert not policy.permits([binding()], PERSON, [], 'diagnose', resources, 10)
    assert not policy.permits([binding()], str(uuid.uuid4()), [], 'diagnose', [RESOURCE], 10)


@pytest.mark.parametrize('dimension', sorted(policy.DIMENSIONS))
def test_all_selector_dimensions_at_both_decisions_and_attenuation(dimension):
    now=50
    resource={key:[key+'-1'] for key in policy.DIMENSIONS}
    rule=dict(binding(),scope={'other':'*',dimension:[dimension+'-1',dimension+'-2']})
    ceiling=dict(rule,scope={'other':'none',**resource})
    other=dict(resource,**{dimension:[dimension+'-2']})
    def at_both(origin,member,resources):
        return all(policy.permits(grants,PERSON,[],'diagnose',resources,now) for grants in (origin,member))
    assert at_both([rule],[ceiling],[resource])
    assert not at_both([rule],[ceiling],[resource,other])
    for constrained in ([],[dict(rule,effect='deny')],[dict(rule,scope={'other':'*',dimension:[dimension+'-2']})]):
        assert not at_both(constrained,[ceiling],[resource])
        assert not at_both([rule],constrained,[resource])


def test_incomplete_device_metadata_cannot_hide_scoped_deny():
    allow=dict(binding(),scope={'other':'*'})
    deny=dict(allow,scope={'other':'*','tag':['sensitive']},effect='deny')
    item={'device':['dev-1']}
    assert not policy.permits([allow,deny],PERSON,[],'diagnose',[item],50)
    for known,expected in [([],True),(['public'],True),(['public','sensitive'],False)]:
        assert policy.permits([allow,deny],PERSON,[],'diagnose',[dict(item,tag=known)],50) is expected


def test_machine_ceiling_requires_direct_subject_for_every_assignment():
    rule = binding()
    assert policy.machine_permits([rule], PERSON, 'diagnose', [RESOURCE], 50)
    assert not policy.machine_permits([rule], str(uuid.uuid4()), 'diagnose', [RESOURCE], 50)
    assert not policy.machine_permits([rule, dict(rule, effect='deny')], PERSON, 'diagnose', [RESOURCE], 50)
    for kind in ('role','group'):
        who = {'issuer':'issuer','client':'client','kind':kind,'id':'only-at-origin'}
        for effect in ('allow','deny'):
            assert not policy.machine_permits([rule, dict(rule, subject=who, effect=effect)], PERSON,
                                              'diagnose', [RESOURCE], 50)


def test_directory_uncertainty_never_supplies_an_allow_or_drops_a_deny():
    from bgp.federation.sso_identity import scope_key
    who = {'issuer':'issuer','client':'client','kind':'role','id':'external'}
    key = scope_key('issuer','client','role','external')
    allow = dict(binding(), subject=who)
    deny = dict(allow, effect='deny')
    def check(rules, evidence, deadline=80):
        value = {'bindings':rules,'revision':2}
        return policy.decision(value, PERSON, ('issuer','client'), evidence, 'diagnose', [RESOURCE], 50, deadline)
    for unknown in ({}, {key:1}, {key:0}, {key:'true'}, [], None):
        assert not check([allow],unknown)['allowed']
        assert not check([binding(),deny],unknown)['allowed']
    assert check([allow],{key:True})['allowed']
    assert check([binding(),deny],{key:False})['allowed']
    assert not check([binding(),deny],{key:True})['allowed']
    for expired in (49, 50, None):
        assert not check([allow],{key:True},expired)['allowed']
    principal = {'subject':PERSON,'roles':['owner']}
    rules = {'managers':[],'suspended':[],'bindings':[binding(),deny]}
    assert policy.capabilities(rules,principal,('issuer','client'),{},50)['actions']==[]

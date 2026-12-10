"""Spec 209 FR-031 (BDR-06): a deny on a dimension the request does not fill in refuses."""
import uuid

from bgp.federation import policy_management, resource_policy as rp

SUBJECT = str(uuid.uuid4())
NOW = 1_000_000


def rule(effect, actions, scope, role='Engineer'):
    return {'subject': {'account': SUBJECT}, 'role': role, 'actions': actions, 'scope': scope,
            'effect': effect, 'from_ms': 0, 'until_ms': 2**53 - 1}


def test_a_deny_on_an_unfilled_dimension_fails_closed():
    allow = rule('allow', ['execute'], {'other': '*', 'tool': ['restconf-interface-description']})
    deny = rule('deny', ['execute'], {'other': '*', 'border': ['inst-A']})
    change = {'device': ['campus/device-1'], 'site': ['campus/site-2'], 'device_role': ['campus/role-3'],
              'tag': [], 'device_group': [], 'member': ['risk/member'], 'tool': ['restconf-interface-description']}
    assert rp.permits([allow], SUBJECT, [], 'execute', [change], NOW)
    # Change resources never carry `border`: before FR-031 this deny silently did nothing.
    assert not rp.permits([allow, deny], SUBJECT, [], 'execute', [change], NOW)
    # A request that fills the dimension is judged on its value.
    assert rp.permits([allow, deny], SUBJECT, [], 'execute', [dict(change, border=['inst-B'])], NOW)
    assert not rp.permits([allow, deny], SUBJECT, [], 'execute', [dict(change, border=['inst-A'])], NOW)


def test_subnet_diagnostics_and_known_empty_dimensions():
    allow = rule('allow', ['diagnose'], {'other': '*'}, role='Viewer')
    site_deny = rule('deny', ['diagnose'], {'other': '*', 'site': ['x']}, role='Viewer')
    subnet = {'member': ['risk/member'], 'tool': ['subnet_calculator'], 'mcp': ['subnet-summary']}
    assert not rp.permits([allow, site_deny], SUBJECT, [], 'diagnose', [subnet], NOW)
    # A deny for another action, or a dimension supplied as known-empty, does not fail closed.
    other_action = rule('deny', ['execute'], {'other': '*', 'site': ['x']})
    assert rp.permits([allow, other_action], SUBJECT, [], 'diagnose', [subnet], NOW)
    tag_deny = rule('deny', ['diagnose'], {'other': '*', 'tag': ['campus/tag-9']}, role='Viewer')
    device = {'device': ['campus/device-1'], 'site': ['campus/site-2'], 'tag': [], 'device_group': [],
              'member': ['risk/member'], 'tool': ['netbox-device-summary']}
    assert rp.permits([allow, tag_deny], SUBJECT, [], 'diagnose', [device], NOW)


def test_editing_such_a_deny_returns_warnings():
    bindings = [rule('allow', ['execute'], {'other': '*'}),
                rule('deny', ['execute'], {'other': '*', 'border': ['inst-A'], 'site': ['s']}),
                rule('deny', ['execute'], {'other': '*', 'member': ['risk/member']})]
    assert rp.deny_warnings(bindings) == [{'code': 'deny_fails_closed', 'binding': 1, 'dimensions': ['border', 'site']}]
    principal = {'subject': SUBJECT, 'roles': ['owner']}
    current = dict(policy_management.EMPTY, revision=1, managers=[SUBJECT])
    updated, response = policy_management.edit(current, principal, None, {}, NOW,
                                               {'action': 'replace', 'revision': 1, 'bindings': bindings})
    assert 'warnings' not in updated and response['warnings'] == rp.deny_warnings(bindings)
    assert response['bindings'] == bindings and response['needs_review'] == []

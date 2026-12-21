import json
from copy import deepcopy

import pytest

from baselines.schema import Error, decode, fingerprint, safe, fields, typed
from baselines.policy import candidate, definition, revision, resolve
from samples import BASE, RULE, EDGE, baseline


@pytest.mark.parametrize('text', ['{"x":1,"x":2}', '{"secret":"abc"}', '[NaN]', '[1.5]', '{"x":"a\\nb"}',
                                  '"\u0000"', '[]' * 50000, '['*1000 + ']'*1000])
def test_strict_input(text):
    with pytest.raises(Error):
        safe(decode(text.encode()))


@pytest.mark.parametrize('v', ['SNMP-server community marker', 'key-string marker', 'password marker',
                               'ssh-rsa marker', 'Bearer marker', '-----BEGIN PRIVATE KEY-----', 'x\0y',
                               'https://user:password@invalid', '{{ eval }}', '`shell`', '$(shell)', 'a; reload'])
def test_secret_or_executable_material_cannot_be_reused(v):
    with pytest.raises(Error) as e:
        safe({'value': v})
    assert 'marker' not in str(e.value)


def test_no_implicit_coercion_and_deterministic_hashes():
    assert fingerprint({'a': 1, 'b': 2}) == fingerprint({'b': 2, 'a': 1})
    assert fingerprint(1) != fingerprint(True)
    for value in (True, '65535', 0, 2**32):
        with pytest.raises(Error):
            typed(value, {'type': 'asn'})
    with pytest.raises(Error):
        fields({'safe': 1, 'other': 1}, 'safe')
    with pytest.raises(Error):
        typed(['192.0.2.3/24'], {'type': 'prefixes'})


@pytest.mark.parametrize('kind,line', [('request', 'Require SSH version 2.'),
                                        ('markdown', '# Standards\n- SSH must use version 2.'),
                                        ('reference', 'ip ssh version 2')])
def test_candidate_is_traceable_and_never_activated(kind, line):
    result = candidate('security', kind, 'review-123', line)
    rule, = result['definition']['rules']
    assert rule['value'] == 2 and rule['fact'] == 'ssh.version'
    assert not result['questions'] and result['state'] == 'draft'
    assert result['sources'][rule['id']] == {'reference': 'review-123', 'line': line.count('\n')+1, 'kind': kind}


def test_document_ambiguities_are_explicit_without_echo():
    doc = 'Require SSH version 2\nRequire SSH version 1\nChoose the best setting\nusername x secret MARKER'
    result = candidate('edge', 'markdown', 'doc', doc)
    assert len(result['questions']) >= 3 and 'MARKER' not in json.dumps(result)
    assert candidate('edge', 'markdown', 'doc', '')['questions']
    with pytest.raises(Error):
        candidate('edge', 'executable', 'doc', 'chmod 777')


@pytest.mark.parametrize('edit', [{'mode': 'soft'}, {'severity': 'extreme'}, {'evidence': 'raw'},
                                   {'op': 'contains', 'value': {}}, {'grant': 'approve'},
                                   {'fact': 'private_key'}, {'value': None}, {'id': 'a b'}])
def test_invalid_definitions_are_rejected(edit):
    with pytest.raises(Error):
        definition(baseline(dict(RULE, **edit)))


def test_scope_and_pinned_versions_are_deterministic():
    org = revision(BASE, 'organization')
    branch = revision(baseline(dict(RULE, id='role-rule'), id='edge', scope={'role':'branch'}), 'blue')
    irrelevant = revision(baseline(id='other', scope={'platform':'nxos'}), 'blue')
    red = revision(baseline(id='other'), 'red')
    items = [branch, org, irrelevant, red]
    before = deepcopy(items)
    p = resolve(items, EDGE)
    assert p == resolve(list(reversed(items)), EDGE) and before == items
    assert [r['id'] for r in p['rules']] == ['ssh', 'role-rule']
    assert p['rules'][0]['version'] == org['version'] and p['rules'][1]['baseline'] == 'edge'
    assert not p['conflicts']
    with pytest.raises(Error):
        resolve([dict(org, version='0'*64)], EDGE)


@pytest.mark.parametrize('change', [dict(value=1), dict(mode='advisory', value=1), dict(mode='advisory')])
def test_specific_rule_cannot_weaken_a_mandatory_ancestor(change):
    org = revision(BASE, 'organization')
    local = revision(baseline(dict(RULE, **change), scope={'platform': 'iosxe'}), 'blue')
    result = resolve([org, local], EDGE)
    assert result['conflicts'] and any(r['mode']=='mandatory' and r['value']==2 for r in result['rules'])


def test_mandatory_incompatibility_is_detected_even_across_ids():
    other = baseline(dict(RULE, id='insecure', value=1), id='legacy')
    assert resolve([revision(BASE, 'blue'), revision(other, 'blue')], EDGE)['conflicts']
    with pytest.raises(Error):
        definition(dict(BASE, rules=[RULE, RULE]))


@pytest.mark.parametrize('rules', [
    [('one_of',[1,2]),('one_of',[2,3]),('one_of',[1,3])],
    [('min',4),('max',6),('one_of',[1,7])],
    [('min',1),('one_of',[True])],
    [('one_of',[1,2]),('contains',1)],
    [('set_equals',['a','b']),('equals',['a','c'])],
    [('prefix_set',['192.0.2.0/24']),('contains','198.51.100.0/24')],
    [('prefix_set',['192.0.2.0/24']),('equals','192.0.2.0/24')],
    [('contains','a'),('min',1)],
])
def test_joint_mandatory_constraints_are_considered_as_a_whole(rules):
    requirements = [dict(RULE, id=f'r{index}', op=op, value=value)
                    for index,(op,value) in enumerate(rules)]
    item = revision(dict(BASE,rules=requirements),'blue')
    conflicts = resolve([item], EDGE)['conflicts']
    assert conflicts and all(c['reason']=='incompatible_rules' for c in conflicts)
    assert all(item['version'] in r for c in conflicts for r in c['rules'])


def test_compatible_prefix_spelling_is_not_a_policy_conflict():
    a = dict(RULE, id='a', op='prefix_set', value=['2001:db8::/32'])
    b = dict(a, id='b', value=['2001:0db8:0000::/32'])
    item = revision(dict(BASE,rules=[a,b]),'blue')
    assert not resolve([item],EDGE)['conflicts']
    c = dict(RULE, id='c', op='equals', value=['a','b'])
    d = dict(c, id='d', op='set_equals', value=['b','a'])
    assert not resolve([revision(dict(BASE,rules=[c,d]),'blue')],EDGE)['conflicts']

from copy import deepcopy

import pytest

from baselines.assessment import assess, assess_group, remediation, review_reachability
from baselines.policy import revision
from baselines.schema import Error
from samples import BASE, EDGE, RULE, NOW, baseline, observation


def report(facts=None, rule=None, **kw):
    return assess([revision(baseline(rule), 'blue')], EDGE, [observation(facts)], NOW, **kw)


@pytest.mark.parametrize('op,value,observed,state', [
    ('equals',2,2,'compliant'),('equals',1,True,'non_compliant'),
    ('equals',2,'2','non_compliant'),('min',2,1,'non_compliant'),('max',2,1,'compliant'),
    ('min',2,'three','unknown'),('one_of',['a','b'],'b','compliant'),
    ('set_equals',['one','two'],['two','one'],'compliant'),
    ('set_equals',['one','two'],'one','unknown'),
    ('prefix_set',['2001:db8::/64'],['2001:0db8:0:0::/64'],'compliant'),
    ('prefix_set',['192.0.2.0/24'],['192.0.2.1/24'],'unknown'),
    ('contains','x',['X'],'non_compliant'),('manual','good','good','not_assessed')])
def test_semantic_evaluation(op,value,observed,state):
    r=report({'ssh.version':observed},dict(RULE,op=op,value=value))
    finding,=r['findings']
    assert finding['state']==state and finding['observed']==observed and finding['expected']==value
    assert finding['resource']=='edge' and finding['evidence'][0]['id']=='sample-1'
    assert r['satisfied'] == (state=='compliant')


def test_absence_requires_explicit_coverage():
    rule=dict(RULE,op='absent')
    rule.pop('value')
    items=[revision(baseline(rule),'blue')]
    assert report({},rule)['state']=='unknown'
    assert assess(items,EDGE,[observation({},covered=['ssh.version'])],NOW)['state']=='compliant'
    assert report(rule=rule)['state']=='non_compliant'
    assert assess([],EDGE,[],NOW)['state']=='not_assessed'
    assert not assess([],EDGE,[],NOW)['satisfied']


def test_exact_time_limited_exception_and_scope():
    facts={'ssh.version':1}
    exc={'id':'ex1','tenant':'blue','resource':'edge','rule':'ssh','version':revision(BASE,'blue')['version'],
         'approver':'jill','reason':'waiting on replacement','expires_ms':NOW+1,'approved_ms':NOW-500}
    data=report(facts,exceptions=[exc])
    assert data['state']=='approved_exception' and data['satisfied']
    assert data['findings'][0]['exception']['approver']=='jill'
    for change in [dict(tenant='red'),dict(resource='other'),dict(version='0'*64),dict(rule='other'),
                   dict(expires_ms=NOW),dict(approved_ms=NOW+1),dict(approver='')]:
        assert report(facts,exceptions=[dict(exc,**change)])['state']=='non_compliant'
    assert report({},exceptions=[exc])['state']=='unknown'


def test_conflict_blocks_assessment_and_group_reports_unknown():
    a=revision(BASE,'blue')
    b=revision(baseline(dict(RULE, value=1),id='other'),'blue')
    assert not assess([a,b],EDGE,[observation()],NOW)['satisfied']
    targets=[EDGE,dict(EDGE,id='second'),dict(EDGE,id='third')]
    data=assess_group([a],targets,[observation(),observation({'ssh.version':1},resource='second')],NOW)
    assert data['coverage']=={'total':3,'assessed':2,'unassessed':1,'compliant':1,'non_compliant':1,
                              'unknown':1,'approved_exception':0,'not_assessed':0}
    assert data['metrics']['rules']==3 and data['metrics']['model_calls']==0
    for bad in ([EDGE,EDGE], [EDGE,dict(EDGE,tenant='red',id='two')], []):
        with pytest.raises(Error):
            assess_group([a],bad,[],NOW)


def test_remediation_cites_exact_violation_and_withholds_unknown():
    assert remediation(report({}))==[]
    assert remediation(report())==[]
    fix,=remediation(report({'ssh.version':1}))
    assert fix['fact']=='ssh.version' and fix['before']==1 and fix['after']==2
    assert fix['impact'] and fix['dependencies'] and fix['verify'] and fix['rollback'] and fix['advisory']
    assert fix['evidence'] and fix['version']


def test_reference_and_operational_findings_remain_separate():
    from reachability import analyze, normalize
    request=normalize({'source':'192.0.2.1','destination':'198.51.100.22','source_device':'edge',
                       'tenant':'blue','protocol':'icmp'})
    result=analyze(request, {}, now_ms=NOW)
    state=deepcopy(result.verdict)
    note=review_reachability(result,[revision(BASE,'blue')],EDGE,[observation({'ssh.version':1})],
                             NOW, reference=[observation({'ssh.version':1})])
    assert note['operational_verdict']==state.value==result.verdict.value
    assert note['compliance']['state']=='non_compliant'
    assert note['reference_eligible'] is False and note['advisory']
    assert not note['proven_path_fix']
    with pytest.raises(Error):
        review_reachability(result,[revision(BASE,'blue')],dict(EDGE,tenant='red'),[],NOW)


def test_known_working_comparison_still_needs_standards_and_target_checks(monkeypatch):
    """The real ACL engine finds the divergence. Neither copying nor changing policy follows."""
    from pathlib import Path
    from reachability import normalize
    from reachability.reference import compare
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'reachability'))
    from test_reachability_acl_256 import gi, ext, snap
    cfg=gi('Gi2','10.12.0.1','ip access-group EDGE out')+ext(
        'EDGE','10 permit tcp host 10.1.1.30 host 10.2.2.20 eq 22','50 deny ip any any')
    snapshot=snap(cfg)
    for device in snapshot['devices'].values():
        device.update(tenant='blue',collected_ms=NOW-1)
    request=dict(source='10.1.1.10',destination='10.2.2.20',port=22,protocol='tcp',source_device='R1',tenant='blue')
    result=compare(normalize(request),snapshot,reference=dict(request,source='10.1.1.30'),now_ms=NOW)
    assert result.verdict.value=='BLOCKED' and result.references[0]['verdict']=='ALLOWED'
    assert result.divergences[0]['category']=='security' and result.remediation
    previous=deepcopy(result.remediation)
    good=observation(resource='R1')
    bad=observation({'ssh.version':1},resource='R1')
    def review(reference,reference_id=None,proposed=None):
        return review_reachability(result,[revision(BASE,'blue')],dict(EDGE,id='R1'),[good],NOW,
                                   reference=reference,reference_id=reference_id,proposed=proposed)
    assert not review([good])['reference_eligible']
    identity=result.references[0]['analysis_id']
    assert review([good],identity)['reference_eligible']
    assert not review([good],'other')['reference_eligible']
    scoped=review([bad],identity,{'ssh.version':1})
    assert scoped['reference_state']=='non_compliant' and not scoped['reference_eligible']
    assert scoped['compliance']['state']=='compliant' and scoped['proposal']['state']=='non_compliant'
    assert scoped['operational_verdict']=='BLOCKED' and not scoped['proven_path_fix']
    assert scoped['remediation_review'][0]['state']=='standards_blocked'
    assert result.remediation==previous and result.verdict.value=='BLOCKED'
    result.references[0]['request']['vrf']='other'
    assert not review([good],identity)['reference_eligible']

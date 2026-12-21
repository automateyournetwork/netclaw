from copy import deepcopy
import pytest

from baselines.assessment import assess
from baselines.policy import definition
from baselines.service import prepare, render_name
from baselines.schema import Error
from service_samples import (ANSWERS, CONVENTION, EDGE, FACTS, NOW, QUESTION, SERVICE,
                             data, policy, version)


def ask(answers=None, versions=None, targets=None, rows=None, question=QUESTION, **kw):
    return prepare(versions if versions is not None else [version()], targets or [EDGE],
                   [data()] if rows is None else rows, NOW, question, answers or {}, **kw)


def test_multipart_naming_conditions_and_literal_validation():
    values={'customer':'ACME','site':'YOW','routing':'static'}
    assert render_name(CONVENTION,values)=='ACME-VPN-YOW'
    assert render_name(CONVENTION,dict(values,role='SEC',routing='bgp'))=='ACME-VPN-YOW-SEC-BGP'
    for edit in [dict(site='TOR1'),dict(role='X'),dict(customer='Acme'),dict(customer='AB'),dict(site='A-B')]:
        with pytest.raises(Error):
            render_name(CONVENTION,dict(values,**edit))


def test_questionnaire_only_missing_and_recomputed():
    draft=ask()
    assert draft['state']=='questions' and not draft['validated']
    assert [q['field'] for q in draft['questions']]==['peer','networks','routing']
    bgp=ask(dict(ANSWERS,routing='bgp'))
    assert [q['field'] for q in bgp['questions']]==['asn']
    ready=ask(dict(ANSWERS,routing='bgp',asn=64512))
    assert ready['validated'] and ready['proposed']['vpn.asn']==64512
    static=ask(dict(ANSWERS,asn=64512))
    assert static['validated'] and 'asn' not in static['parameters'] and 'vpn.asn' not in static['proposed']
    assert static['digest']!=ready['digest']


def test_approved_service_preparation_is_not_a_deployment():
    proposal=ask(ANSWERS)
    assert proposal['validated'] and not proposal['authorized']
    assert proposal['state']=='validated_proposal'
    assert proposal['proposed']['vpn.description']=='ACME-VPN-YOW-PRI'
    assert proposal['sources']['site']=='inventory' and proposal['sources']['role']=='baseline'
    assert proposal['sources']['routing']=='user' and proposal['sources']['vrf']=='inventory'
    assert proposal['resource']=='edge' and proposal['tenant']=='blue'
    assert proposal['version']==version()['version'] and proposal['validation']['satisfied']
    assert proposal['dependencies'] and proposal['verify'] and proposal['rollback']
    assert all(diff['before'] is None and diff['presence']=='absent' for diff in proposal['diff'])
    assert proposal['digest']==ask(ANSWERS)['digest']


def test_ambiguous_inventory_and_unknown_requests_never_choose_for_caller():
    ambiguous=dict(EDGE,attributes=dict(EDGE['attributes'],vrf=['BLUE','BACKUP']))
    draft=ask(ANSWERS,targets=[ambiguous])
    assert draft['questions'][0]=={'field':'vrf','reason':'select_authorized_value','choices':['BLUE','BACKUP']}
    assert ask(dict(ANSWERS,vrf='BLUE'),targets=[ambiguous])['validated']
    assert not ask(dict(ANSWERS,vrf='RED'))['validated']
    assert not ask(ANSWERS,question='Configure a printer for ACME')['validated']
    assert not ask(ANSWERS,question='Create VPN for customer OTHER')['validated']
    assert not ask(ANSWERS,versions=[])['validated']
    other=dict(EDGE,id='second')
    assert ask(ANSWERS,targets=[EDGE,other])['questions'][0]['field']=='resource'
    assert ask(ANSWERS,targets=[EDGE,other],target_id='edge')['validated']


@pytest.mark.parametrize('change',[dict(peer='invalid'),dict(peer='10.0.0.999'),dict(networks=['192.0.2.1/24']),
                                   dict(routing='ospf'),dict(routing='bgp',asn=True),dict(role='UNSAFE')])
def test_invalid_answer_blocks_validation(change):
    r=ask(dict(ANSWERS,**change))
    assert r['questions'] and not r['validated']


def test_unknown_or_hostile_fields():
    for edit in (dict(grant='approve'),dict(script='go'),dict(peer='x; reload')):
        with pytest.raises(Error):
            ask(dict(ANSWERS,**edit))


def test_conflicts_gaps_missing_dependencies_and_mandatory_failures():
    for evidence in ([],[data(complete=False)], [data(facts=dict(FACTS,**{'allocated.peers':[ANSWERS['peer']]}))],
                     [data(facts=dict(FACTS,**{'management.reachable':False}))],
                     [data(facts=dict(FACTS,**{'ssh.version':1}))], [data(covered=[])]):
        result=ask(ANSWERS,rows=evidence)
        assert not result['validated'] and not result['authorized']


def test_parameter_from_evidence_is_qualified():
    spec=deepcopy(SERVICE)
    spec['parameters'][4]['fact']='peer.address'
    values={'networks':ANSWERS['networks'],'routing':'static'}
    ready=ask(values,[version(spec)],rows=[data(facts=dict(FACTS,**{'peer.address':ANSWERS['peer']}))])
    assert ready['validated'] and ready['sources']['peer']=='configuration'
    assert not ask(values,[version(spec)])['validated']


def test_existing_name_evaluated_against_authorized_parts():
    attrs=dict(EDGE['attributes'],role='PRI',routing='static')
    for val,status in [('wrong','non_compliant'),('ACME-VPN-YOW-PRI','compliant')]:
        result=assess([version()],dict(EDGE,attributes=attrs),[data(facts=dict(FACTS,**{'vpn.description':val}))],NOW)
        assert result['findings'][-1]['state']==status
    assert assess([version()],EDGE,[data(facts=dict(FACTS,**{'vpn.description':'x'}))],NOW)['findings'][-1]['state']=='unknown'


def test_invalid_templates_are_rejected_during_review():
    for edit in (dict(outputs={'arbitrary':'missing'}), dict(aliases=[]), dict(parameters=[{'id':'x','type':'eval'}]),
                 dict(names_for={'description':'unknown'}),dict(outputs={'x':'`command`'})):
        with pytest.raises(Error):
            definition(policy(dict(SERVICE,**edit)))


def test_editable_fields_do_not_turn_trusted_evidence_into_user_input():
    first = ask()
    assert {'peer','routing','networks','role'} == set(first['editable'])
    assert first['editable']['role']['choices'] == ['PRI','SEC']
    assert 'asn' in ask(dict(ANSWERS,routing='bgp'))['editable']
    assert 'asn' not in ask(dict(ANSWERS,asn=64512))['editable']
    spec=deepcopy(SERVICE)
    spec['parameters'][4]['fact']='peer.address'
    assert 'peer' not in ask(versions=[version(spec)])['editable']
    ambiguous=dict(EDGE,attributes=dict(EDGE['attributes'],vrf=['BLUE','BACKUP']))
    result=ask(dict(ANSWERS,vrf='BLUE'),targets=[ambiguous])
    assert result['editable']['vrf']['choices']==['BLUE','BACKUP']


def test_request_cannot_silently_select_a_different_workflow():
    from baselines.policy import revision
    doc = policy()
    doc['services'].append(dict(SERVICE, id='circuit',aliases=['circuit']))
    items = [revision(doc,'blue')]
    conflict=ask(ANSWERS,versions=items,service_id='circuit')
    assert not conflict['validated']
    assert conflict['questions'][0]['reason']=='conflicting_selection'
    ambiguous=ask(ANSWERS,versions=items,question='Create a circuit or VPN for customer ACME')
    assert ambiguous['questions'][0]['choices']==['circuit','vpn']
    assert ask(ANSWERS,versions=items,question='Create a circuit or VPN for customer ACME',service_id='vpn')['validated']


def test_generic_customer_prompt_uses_authorized_population_and_asks_only_when_needed():
    question='Create a new site-to-site VPN for a customer.'
    assert ask(ANSWERS,question=question)['validated']
    other=dict(EDGE,id='second',attributes=dict(EDGE['attributes'],customer='WEST'))
    selection=ask(targets=[EDGE,other],question=question)
    assert selection['questions']==[{'field':'customer','choices':['ACME','WEST'],'reason':'select_authorized_value'}]
    chosen=ask(dict(ANSWERS,customer='ACME'),targets=[EDGE,other],question=question)
    assert chosen['validated'] and chosen['resource']=='edge'
    assert chosen['sources']['customer']=='confirmed_inventory'
    assert not ask(dict(ANSWERS,customer='UNSEEN'),targets=[EDGE,other],question=question)['validated']
    assert not ask(ANSWERS,question='Create VPN for customer ACME West')['validated']
    # An exact inventory name still works when the caller uses different case.
    assert ask(ANSWERS,question='Create VPN for customer acme.')['validated']


def test_invalid_description_returns_the_expected_value_and_precise_remediation():
    from baselines.assessment import remediation
    attrs=dict(EDGE['attributes'],role='SEC',routing='static')
    row=assess([version()],dict(EDGE,attributes=attrs),
               [data(facts=dict(FACTS,**{'vpn.description':'wrong'}))],NOW)
    finding=row['findings'][-1]
    assert finding['expected']=='ACME-VPN-YOW-SEC' and finding['convention']=='tunnel'
    correction,=remediation(row)
    assert correction['after']==finding['expected'] and correction['rollback']['restore']=='wrong'


def test_management_request_resolves_current_policy_without_a_template():
    from baselines.policy import revision
    from samples import baseline, observation
    rev=revision(baseline(),'blue')
    before=observation({'ssh.version':1})
    params=dict(versions=[rev],rows=[before],question='Set SSH to version 2 on edge.')
    ready=ask(**params)
    assert ready['validated'] and not ready['authorized'] and not ready['workflow']
    assert ready['diff']==[dict(fact='ssh.version',before=1,after=2,presence='known')]
    assert ready['version']==rev['version'] and ready['validation']['findings'][0]['simulated']
    assert ready['validation']['findings'][0]['rule']=='ssh' and ready['rollback'] and ready['verify']
    assert ready['observations']['ssh.version']['evidence'][0]['id']==before['id']
    assert ready['digest']==ask(**params)['digest']
    blocked=ask(**dict(params,question='Configure ip ssh version 1'))
    assert not blocked['validated'] and blocked['state']=='blocked' and not blocked['authorized']
    for edit in (dict(rows=[]),dict(rows=[dict(before,complete=False)]),dict(versions=[]),
                 dict(rows=[dict(before,observed_ms=1)]),dict(service_id='vpn'),dict(target_id='wrong'),
                 dict(question='Set SSH version 2 on other'),dict(question='Set SSH version 1 then reboot')):
        assert not ask(**dict(params,**edit))['validated']
    more=dict(EDGE,id='second')
    assert ask(**dict(params,targets=[EDGE,more]))['validated']
    choice=ask(**dict(params,targets=[EDGE,more],question='Set SSH version 2'))
    assert choice['questions'][0]['choices']==['edge','second']
    assert not ask({'value':1},**params)['validated']


@pytest.mark.parametrize('request_text,fact,new',[
    ('Disable HTTP server','http.enabled',False),
    ('Enable HTTP','http.enabled',True),
    ('Add NTP server 192.0.2.11','ntp.servers','192.0.2.11'),
    ('Configure logging host 192.0.2.12','logging.hosts','192.0.2.12')])
def test_ordinary_requests_preserve_members_and_require_applicable_rules(request_text,fact,new):
    from samples import baseline, RULE, observation
    from baselines.policy import revision
    scalar=type(new) is bool
    old=not new if scalar else ['192.0.2.45']
    rule=dict(RULE,fact=fact,value=new,op='equals' if scalar else 'contains')
    inputs=dict(question=request_text,versions=[revision(baseline(rule),'blue')],rows=[observation({fact:old})])
    result=ask(**inputs)
    assert result['validated'] and result['proposed'][fact]==(new if scalar else [*old,new])
    assert not ask(**dict(inputs,versions=[revision(baseline(),'blue')]))['validated']
    if not scalar:
        assert not ask(**dict(inputs,rows=[observation({fact:'unknown'})]))['validated']
        assert not ask(**dict(inputs,question='Add NTP server 999.0.0.9'))['validated']
        assert ask(**dict(inputs,rows=[observation({},covered=[fact])]))['proposed']=={fact:[new]}
        assert ask(**dict(inputs,rows=[observation({fact:[new]})]))['diff']==[]

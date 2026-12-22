"""Independent scenarios. A route, ACL excerpt or tunnel alone is never a positive verdict."""
from copy import deepcopy
import pytest

from reachability.adaptive import investigate, project
from reachability.evidence_broker import Denied,Receipt
from reachability.evidence_contract import digest
from reachability.model import estimate_tokens
from test_broker_290 import (FLOW,REF,NOW,FORWARD,RETURN,settings,entry,archive,runtime,bind,value)

DIRECT=dict(FORWARD,disposition='connected',protocol='connected',
            paths=[dict(next_hop=None,interface='outside')])
TUNNEL=dict(RETURN,disposition='tunnel',protocol='static',
            paths=[dict(next_hop=None,interface='Tunnel400')])
ACL=dict(interface='inside',acl='USERS')
MATCH=dict(interface='inside',rule='USERS:1',decision='permit',effective=True)
TARGET={'ingress':'inside','egress':'outside'}
TRANSLATED=dict(FLOW,source='198.51.100.81')


def result(doc,packet=FLOW,**options):
    return project(investigate(runtime(doc),packet,**options))


def routing(doc,*,device='edge',packet=FLOW,out=DIRECT,back=RETURN):
    if back is RETURN and doc['resources'][device].get('ingress'):
        back=dict(RETURN,paths=[dict(next_hop=None,interface=doc['resources'][device]['ingress'])])
    for way,route in [('forward',out),('return',back)]:
        if route is None:
            continue
        params=dict(device=device,flow=packet,direction=way)
        archive(doc,'route.lookup',route,**params)
        stop=route['disposition'] in ('drop','missing')
        path=route['paths'][0] if not stop else {'interface':None,'next_hop':None}
        action='drop' if stop else 'deliver' if route['disposition']=='connected' else 'forward'
        archive(doc,'forwarding.decision',dict(path,action=action),**params)
    return doc


def firewall(controls=None,**extra):
    return settings(mode='replay',resources={'edge':entry('asa',controls or ['nat','policy'],ingress='inside')},**extra)


def policy(doc,packet=FLOW,device='edge',match=MATCH):
    params=dict(flow=packet,device=device)
    archive(doc,'policy.binding',ACL,selectors={'interface':'inside'},**params)
    archive(doc,'policy.acl',match,selectors=ACL,**params)
    archive(doc,'state.return',dict(rule='established',effective=True,decision='permit'),direction='return',**params)


def nat(doc,packet=FLOW,device='edge',translated=None):
    params=dict(flow=packet,device=device,selectors=TARGET)
    target=translated or packet
    archive(doc,'nat.rules',dict(action='translate' if translated else 'exempt',rule='nat10',ordered=True,
                                   translated=target),**params)
    archive(doc,'nat.translation',dict(translated=target,reverse=True),**params)


def ownership(doc,source='edge',target='fw',route=FORWARD,direction='forward',state='active',**params):
    path=route['paths'][0]
    sel={'ip':path['next_hop'],'interface':path['interface']}
    common=dict(device=source,selectors=sel,direction=direction,**params)
    f=dict(sel,segment='lan',mac='02:11:22:33:44:55')
    archive(doc,'neighbor.owner',f,**common)
    archive(doc,'inventory.discovery',dict(f,owner=target,context='edge',ha=state),
            provider='inventory',**common)


def site():
    doc=settings(mode='replay',resources={
        'edge':entry(addresses=['198.51.100.2']),
        'fw':entry('asa',['policy','nat'],addresses=['198.51.100.1'],ingress='inside')})
    back=dict(RETURN,disposition='via',paths=[dict(next_hop='198.51.100.2',interface='inside')])
    routing(doc,out=FORWARD)
    ownership(doc)
    routing(doc,device='fw',back=back)
    ownership(doc,'fw','edge',route=back,direction='return')
    policy(doc,device='fw')
    nat(doc,device='fw')
    return doc


def test_case_a_local_match_with_missing_nat_returns_no_plan():
    doc=firewall(['policy','nat','vpn'])
    archive(doc,'route.lookup',dict(FORWARD,paths=[dict(next_hop='198.51.100.1',interface='outside')]))
    archive(doc,'route.lookup',RETURN,direction='return')
    policy(doc,match=dict(MATCH,rule='USERS:99',effective=False))
    doc['archive'][3]['quality']='partial'
    archive(doc,'nat.rules',{},quality='truncated',selectors=TARGET)
    archive(doc,'memory.vpn',dict(tunnel='candidate',mode='policy',remote='203.0.113.0/24'),
            classification='historical')
    out=result(doc)
    details=out['targeting']
    assert out['verdict']=='INDETERMINATE' and not out['remediation'] and not out['root_causes']
    assessment=details['assessment']
    assert assessment['local_ingress_policy']=='PERMIT' and assessment['effective_nat']=='unknown'
    assert assessment['vpn_binding']=='unverified' and assessment['whole_return_path']=='unverified'
    assert out['budget']['commands']==0 and out['vpn'][0]['status']=='candidate'
    assert {'nat.rules','nat.translation','route.lookup','vpn.selectors','memory.reference'} <= {
        d['capability'] for d in details['demands']}
    assert any(d.get('selectors')==TARGET and d['capability']=='nat.rules' for d in details['demands'])


def test_case_b_recovered_route_no_assumed_firewall_or_tunnel():
    doc=settings(mode='replay',resources={'edge':entry(),'private-neighbor':entry('asa',['policy','nat'],
        addresses=['198.51.100.1'],ingress='inside')})
    archive(doc,'route.lookup',dict(FORWARD,reconciliation='recovered'))
    archive(doc,'route.lookup',TUNNEL,direction='return')
    out=result(doc)
    a=out['targeting']['assessment']
    assert a['forward_route_recovered'] and a['return_vti_route_observed']
    assert not any(a[k] for k in ('complete_rib','forwarding_verified','working_reference_verified',
                                   'second_device_read_for_parser_recovery','firewall_target'))
    assert 'private-neighbor' not in str(out)
    assert out['verdict']=='INDETERMINATE' and not out['remediation'] and not out['root_causes']
    needs=set(d['capability'] for d in out['targeting']['demands'])
    assert {'neighbor.owner','inventory.discovery','memory.reference'}<=needs
    assert not needs.intersection({'vpn.selectors','policy.acl','nat.rules','nat.translation'})
    assert out['budget']['commands']==out['budget']['tool_calls']==0


def test_a_bidirectional_multidevice_success_and_reverse_policy():
    doc=site()
    out=result(doc)
    assert out['verdict']=='ALLOWED' and out['verdict_scope']=='operationally-supported'
    assert [[h['device'] for h in p['hops']] for p in out['paths']]==[['edge','fw'],['fw','edge']]
    assert out['targeting']['assessment']['whole_return_path']=='verified'
    assert out['targeting']['assessment']['firewall_target']=='fw'
    assert out['ha'][0]['ha']=='active'
    doc['archive']=[i for i in doc['archive'] if i['query']['capability']!='state.return']
    assert result(doc)['verdict']=='INDETERMINATE'


@pytest.mark.parametrize('fault',['ambiguous','standby','wrong_mac','same_provider','disagreement','expired',
                                  'context','denied','duplicate'])
def test_disagreement_or_unauthorized_never_dispatches_to_next_device(fault):
    doc=site()
    match=next(i for i in doc['archive'] if i['query']['capability']=='inventory.discovery')
    if fault in ('ambiguous','standby'):
        match['fact']['ha']=fault
    elif fault=='wrong_mac':
        match['fact']['mac']='02:00:00:00:00:01'
    elif fault=='same_provider':
        match['integration']='operational'
        next(b for b in doc['bindings'] if b['capability']=='inventory.discovery')['integration']='operational'
    elif fault=='disagreement':
        match['fact']['segment']='other'
    elif fault=='expired':
        match['observed_ms']-=70000
    elif fault=='context':
        match['fact']['context']='other'
    elif fault=='duplicate':
        doc['resources']['other']=entry(addresses=['198.51.100.1'])
        match['fact']['ha']='standalone'
    seen=[]
    def allowed(actor,b,q):
        seen.append(q['resource'])
        return q['resource']!='fw'
    out=project(investigate(runtime(doc,authorize=allowed),FLOW))
    assert out['verdict']=='INDETERMINATE' and not out['root_causes']
    assert out['targeting']['assessment']['firewall_target'] is None
    assert "'fw'" not in str(out)
    if fault!='denied':
        assert 'fw' not in seen


def test_route_without_operational_forwarding_or_with_ambiguity_is_not_delivery():
    doc=settings(mode='replay')
    archive(doc,'route.lookup',DIRECT)
    archive(doc,'route.lookup',RETURN,direction='return')
    assert result(doc)['verdict']=='INDETERMINATE'
    doc=routing(settings(mode='replay'),out=dict(FORWARD,paths=FORWARD['paths']+[
        dict(next_hop='198.51.100.10',interface='GigabitEthernet3')]))
    assert result(doc)['verdict']=='INDETERMINATE'


def test_b_effective_block_is_cited_partial_or_conflicting_one_is_not():
    doc=firewall()
    policy(doc,match=dict(MATCH,decision='deny'))
    out=result(doc)
    assert out['verdict']=='BLOCKED' and out['root_causes'][0]['device']=='edge'
    assert out['root_causes'][0]['rule']=='USERS:1'
    assert out['remediation'][0]['advisory_only'] and out['remediation'][0]['evidence']
    archive(doc,'flow.observed',dict(outcome='success'))
    assert result(doc)['verdict']=='INDETERMINATE' and result(doc)['conflicts']
    doc['archive'][1]['quality']='partial'
    assert not result(doc)['root_causes']


def test_h_targeted_at_scale_and_partial_when_budget_runs_out():
    doc=settings(resources={'edge':entry(),**{'node'+str(i):entry() for i in range(300)}})
    bind(doc)
    bind(doc,'forwarding.decision')
    calls=[]
    def call(b,q,s):
        calls.append(q)
        route=DIRECT if q['direction']=='forward' else RETURN
        fact=route if q['capability']=='route.lookup' else dict(route['paths'][0],action='deliver')
        return Receipt(value(q,fact,capture='obs'+str(len(calls))),1,1)
    engine=runtime(doc,invoke=call)
    out=project(investigate(engine,FLOW))
    assert out['verdict']=='ALLOWED' and len(calls)==out['budget']['commands']==4
    assert out['budget']['device_queries']==1 and out['budget']['model_calls']==0
    assert out['targeting']['accounting']['confirmed_commands']==4
    doc['limits']['commands']=2
    calls.clear()
    out=project(investigate(runtime(doc,invoke=call),FLOW))
    assert out['verdict']=='INDETERMINATE' and len(calls)==2 and 'command_budget' in str(out)
    doc['limits']['tokens']=128
    out=project(investigate(runtime(doc,invoke=call),FLOW))
    assert estimate_tokens(out)<=128 and out['verdict']=='INDETERMINATE' and out['truncated']


def test_no_flow_or_context_expansion_and_no_disclosure_after_revocation():
    doc=site()
    for changes in [dict(vrf='other'),dict(tenant='other'),dict(source_device='fw'),dict(port=22),
                    dict(at='yesterday'),dict(destination_port=8443),dict(grant=True)]:
        with pytest.raises((Denied,ValueError)):
            result(doc,{**FLOW,**changes})
    allowed=[True]
    investigation=investigate(runtime(doc,authorize=lambda *args:allowed[0]),FLOW)
    allowed[0]=False
    with pytest.raises(Denied):
        project(investigation)


def vpn(doc,packet,*,visible=True,state='established',local='192.0.2.0/24',tunnel='site1'):
    archive(doc,'vpn.binding',dict(tunnel=tunnel,mode='policy',remote='203.0.113.0/24'),
            flow=packet,selectors={'interface':'outside'})
    archive(doc,'vpn.selectors',dict(tunnel=tunnel,local=local,remote='203.0.113.0/24'),
            flow=packet,selectors={'tunnel':tunnel})
    archive(doc,'vpn.state',dict(tunnel=tunnel,state=state,remote_visible=visible),
            flow=packet,selectors={'tunnel':tunnel})


def test_d_translation_breaks_current_vpn_selector():
    doc=firewall(['policy','nat','vpn'],flows=[FLOW,TRANSLATED])
    for packet in [FLOW,TRANSLATED]:
        routing(doc,packet=packet)
    policy(doc)
    nat(doc,translated=TRANSLATED)
    vpn(doc,TRANSLATED)
    out=result(doc)
    assert out['verdict']=='BLOCKED' and out['root_causes'][0]['category']=='nat-vpn'
    assert out['transformations'][0]['translated']==TRANSLATED and out['root_causes'][0]['rule']=='nat10'
    assert out['vpn'][0]['selector_match'] is False
    assert out['remediation'][0]['advisory_only'] and 'exemption' in out['remediation'][0]['action']
    for row in doc['archive']:
        if row['query']['capability']=='vpn.selectors':
            row['quality']='partial'
    assert result(doc)['verdict']=='INDETERMINATE' and not result(doc)['remediation']


@pytest.mark.parametrize('visible,state,expected',[(False,'established','INDETERMINATE'),
    (True,'inactive','INDETERMINATE'),(True,'on_demand','INDETERMINATE'),(True,'established','ALLOWED')])
def test_e_tunnel_status_and_visibility(visible,state,expected):
    doc=firewall(['nat','policy','vpn'])
    routing(doc)
    policy(doc)
    nat(doc)
    vpn(doc,FLOW,visible=visible,state=state)
    out=result(doc)
    assert out['verdict']==expected and not out['root_causes']
    assert out['vpn'][0]['state']==state and out['vpn'][0]['remote_visible']==visible
    assert out['targeting']['last_verified']['subject-forward']['resource']=='edge'


def test_f_vip_to_backend_has_own_verdict():
    backend=dict(FLOW,destination='203.0.113.66',destination_port=8443)
    doc=settings(mode='replay',flows=[FLOW,backend],resources={'edge':entry('netscaler',['service'])})
    routing(doc)
    archive(doc,'service.vip',dict(vip=FLOW['destination'],backend=backend,healthy=True))
    routing(doc,packet=backend,out={'disposition':'missing','paths':[]})
    out=result(doc)
    assert out['verdict']=='BLOCKED' and [l['status'] for l in out['legs']]==['ALLOWED','BLOCKED']
    assert out['root_causes'][0]['path']=='subject-backend-forward'
    assert out['root_causes'][0]['category']=='routing' and not out['remediation']


def test_apic_ise_and_deployed_require_current_effective_permits():
    doc=settings(mode='replay',resources={'edge':entry('nxos',['identity','deployment','fabric'])})
    routing(doc)
    for cap in ('identity.session','fabric.contract','policy.deployment'):
        for direction in ('forward','return'):
            archive(doc,cap,dict(rule='verified',effective=True,decision='permit'),direction=direction)
    out=result(doc)
    assert out['verdict']=='ALLOWED' and len(out['identity'])==len(out['fabric'])==2
    doc['archive'][-1]['classification']='simulation'
    assert result(doc)['verdict']=='INDETERMINATE'
    doc['archive'][-1].update(classification='operational',fact=dict(rule='denial',effective=True,decision='deny'))
    assert result(doc)['root_causes'][0]['path']=='subject-return'


def test_c_same_service_working_reference_and_routing_intent():
    doc=settings(mode='replay',flows=[FLOW,REF])
    routing(doc,out={'disposition':'missing','paths':[]})
    intent=dict(prefix='203.0.113.0/24',protocol='static',next_hop='198.51.100.19',
                interface='GigabitEthernet3',dependency='edge-peering')
    archive(doc,'route.intent',intent,classification='configuration')
    routing(doc,packet=REF)
    archive(doc,'flow.observed',{'outcome':'success'},flow=REF)
    archive(doc,'memory.reference',{'flow':REF},classification='historical',quality='partial')
    for kw in [dict(reference=REF),dict(compare=True)]:
        out=result(doc,**kw)
        assert out['verdict']=='BLOCKED' and out['targeting']['assessment']['working_reference_verified']
        assert out['references'][0]['flow']==REF
        assert out['divergences'][0]['capability']=='route.lookup' and out['divergences'][0]['earliest_confirmed']
        proposal=out['remediation'][0]
        assert proposal['vrf']=='BLUE' and all(proposal[k]==v for k,v in intent.items())
        assert proposal['advisory_only'] and proposal['requires_review']
    doc['archive']=[v for v in doc['archive'] if v['query']['capability']!='route.intent']
    assert not result(doc,reference=REF)['remediation']


@pytest.mark.parametrize('bad',[FLOW,dict(REF,destination='203.0.113.52'),dict(REF,destination_port=80),
                                dict(REF,tenant='other'),dict(REF,vrf='global'),dict(REF,grant='force')])
def test_reference_must_be_independent_same_service_and_authorized(bad):
    doc=routing(settings(mode='replay',flows=[FLOW,REF]))
    out=result(doc,reference=bad)
    assert not out['references'] and not out['divergences'] and not out['remediation']
    assert not out['targeting']['assessment']['working_reference_verified']


def test_comparison_distinguishes_nat_identity_and_vpn_without_assuming_failure():
    doc=firewall(['nat','policy','vpn','identity'],flows=[FLOW,REF])
    for packet in (FLOW,REF):
        policy(doc,packet,match=dict(MATCH,rule='USERS:1' if packet==FLOW else 'USERS:7'))
        routing(doc,packet=packet)
        nat(doc,packet)
        vpn(doc,packet,tunnel='branch1' if packet==FLOW else 'branch2')
        for way in ('forward','return'):
            archive(doc,'identity.session',dict(rule='employee' if packet==FLOW else 'system',effective=True,
                    decision='permit'),direction=way,flow=packet)
    rule=next(r for r in doc['archive'] if r['query']['flow']==REF and r['query']['capability']=='nat.rules')
    rule['fact']['action']='identity'
    missing=result(doc,reference=REF)
    assert not missing['references'] and not missing['divergences']
    archive(doc,'flow.observed',{'outcome':'success'},flow=REF)
    out=result(doc,reference=REF)
    assert {'policy.acl','identity.session','vpn.binding','nat.rules'}<={d['capability'] for d in out['divergences']}
    assert all(not d['earliest_confirmed'] for d in out['divergences']) and not out['remediation']
    assert out['reference_budget']['model_calls']==0 and out['reference_budget']['commands']==0


def test_asymmetric_return_cannot_inherit_state_of_other_interface():
    doc=firewall(['policy','nat','vpn'])
    routing(doc,back=deepcopy(RETURN))
    policy(doc)
    nat(doc)
    vpn(doc,FLOW)
    out=result(doc)
    assert out['verdict']=='INDETERMINATE'
    assert any(d['reason']=='asymmetric_state_dependency' for d in out['targeting']['demands'])


def test_live_conflicting_observation_has_same_effect_as_replayed_conflict():
    doc=routing(settings())
    bind(doc,'flow.observed')
    def conflicting(binding,query,seconds):
        return Receipt(value(query,{},quality='conflicting',capture='flow1'),1,1)
    out=project(investigate(runtime(doc,invoke=conflicting),FLOW))
    assert out['verdict']=='INDETERMINATE' and out['conflicts']
    assert out['targeting']['accounting']['confirmed_commands']==1
    assert out['targeting']['accounting']['unknown']==0


@pytest.mark.parametrize('fault',['nat_missing','different_egress','unknown_forwarding'])
def test_unproven_delivery_cannot_establish_backend_failure(fault):
    doc=firewall(['nat','policy','service'],flows=[FLOW,TRANSLATED])
    policy(doc)
    routing(doc)
    if fault=='different_egress':
        route=dict(DIRECT,paths=[dict(next_hop=None,interface='unreviewed')])
        routing(doc,packet=TRANSLATED,out=route)
        nat(doc,translated=TRANSLATED)
    if fault=='unknown_forwarding':
        nat(doc)
        row=next(i for i in doc['archive'] if i['query']['capability']=='forwarding.decision')
        row['fact']=dict(action='unknown',interface=None,next_hop=None)
    archive(doc,'service.vip',dict(vip=FLOW['destination'],backend=REF,healthy=False))
    out=result(doc)
    assert out['verdict']=='INDETERMINATE' and not out['root_causes'] and not out['remediation']
    assert not out['legs'] and not any(f['query']['capability']=='service.vip' for f in out['targeting']['facts'])
    assert out['targeting']['demands']
    if fault=='different_egress':
        assert out['targeting']['assessment']['effective_nat']=='unknown'
        assert not out['transformations']


def test_unknown_nat_prevents_ascribing_route_drop_to_destination_before_translation():
    doc=firewall()
    policy(doc)
    routing(doc,out={'disposition':'missing','paths':[]})
    out=result(doc)
    assert out['verdict']=='INDETERMINATE' and not out['root_causes']
    assert any(d['capability']=='nat.rules' for d in out['targeting']['demands'])


def test_vip_alias_must_not_skip_service_control():
    with pytest.raises(ValueError):
        result(routing(settings(mode='replay',resources={'edge':entry('big-ip')})))

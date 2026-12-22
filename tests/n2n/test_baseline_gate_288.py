"""Real named admission and HTTPS against local, synthetic ITSM, NetBox and RESTCONF peers."""
import asyncio
import json

import pytest

from bgp.federation import named_change, named_change_adapter as adapter, resource_catalog
from bgp.federation.protected_contract import ProtectedError
from test_named_baseline_288 import make_lab, approve
from test_named_restconf_206 import devices, DEVICE, IFACE
from test_named_reviews_206 import flush, decide


@pytest.fixture
def managed(devices,tmp_path,monkeypatch):
    owner,state,_,template=devices
    lab=make_lab(tmp_path,monkeypatch,owner=owner,clock=owner.now)
    scope={'device':[DEVICE],'other':'*'}
    lab.replace(lab.grants+[
        dict(lab.grants[0],role='Engineer',scope=scope,actions=['prepare','execute']),
        dict(lab.grants[1],role='Approver',scope=scope,actions=['approve'])])
    path=lab.folder/'blue.json'
    src=json.loads(path.read_text())
    src['resources'][0].update(id=DEVICE,attributes={'interface':IFACE,'inventory_role':'warehouse/role-3'})
    src['evidence'][0].update(resource=DEVICE,facts={'interface.description':'original'})
    path.write_text(json.dumps(src))
    lab.source,lab.path,lab.state=src,path,state
    lab.engine=lab.members['author']['cookie']
    lab.reviewer=lab.members['reviewer']['cookie']
    lab.template=template
    return lab


def install(lab, label='approved description', *, previous=None, severity='high'):
    rule={'id':'interface','fact':'interface.description','op':'equals','value':label,
          'evidence':'configuration','mode':'mandatory','severity':severity}
    doc={'id':'descriptions','scope':{'service':'interface-description'},'rules':[rule]}
    approved=approve(lab,lab.call('author','propose',{'definition':doc}))
    lab.call('author','activate',{'version':approved['version'],'previous':previous})
    return approved['version']


def publish(lab,after='approved description',rev=0):
    template=dict(lab.template(after),baseline_tenant='blue')
    lab.local.publish_catalog(lab.admin,'interface-change',template,rev)
    nonce='test-'+str(rev)
    plan=lab.local.catalog_plan(lab.engine,'interface-change',nonce)
    assert 'baseline_tenant' not in plan
    ref={'plan_id':'interface-change','client_nonce':nonce}
    return template,plan,ref


def test_missing_conflicting_and_incomplete_checks_refuse_a_real_named_plan(managed):
    lab=managed
    version=install(lab,label='different')
    template,plan,ref=publish(lab)
    def prepare():
        return lab.local.named_prepare(lab.engine,plan,catalog_ref=ref)
    with pytest.raises(ProtectedError,match='baseline'):
        prepare()
    install(lab,previous=version)
    original=lab.path.read_bytes()
    for edit in ({'complete':False},{'observed_ms':1},{'facts':{'interface.description':'other'}}):
        bad=dict(lab.source,evidence=[dict(lab.source['evidence'][0],**edit)])
        lab.path.write_text(json.dumps(bad))
        with pytest.raises(ProtectedError,match='baseline'):
            prepare()
    lab.path.write_bytes(original)
    # An absent policy source cannot change a gated template into an ungated one.
    lab.path.rename(lab.path.with_suffix('.held'))
    with pytest.raises(ProtectedError,match='baseline'):
        prepare()
    with pytest.raises(ProtectedError):
        lab.local.named_prepare(lab.engine,dict(plan,baseline_tenant='blue'),catalog_ref=ref)
    for tenant in ('organization','../other','',None):
        with pytest.raises(ProtectedError):
            resource_catalog.validate_template(dict(template,baseline_tenant=tenant))
    assert not lab.state['puts']


@pytest.mark.parametrize('changed_at',['approval','claim','send','none'])
def test_real_named_gate_checks_policy_through_last_conditional_send(managed,tmp_path,changed_at):
    lab=managed
    version=install(lab)
    template,plan,ref=publish(lab)
    local,directory=lab.local,lab.owner.directory
    row=local.named_prepare(lab.engine,plan,catalog_ref=ref)
    rid=plan['operation_id']
    opened=local.named_review(lab.reviewer,{'action':'review','review_id':rid})
    assert 'standards' in opened['summary'].lower()
    assert 'record-blue' not in str(opened)
    def change_policy():
        # Same expected value, different approved revision. The old authorization is stale.
        install(lab,previous=version,severity='critical')
    if changed_at=='approval':
        change_policy()
        with pytest.raises(ProtectedError,match='baseline'):
            decide(local,lab.reviewer,opened)
        assert not lab.state['puts']
        return
    decide(local,lab.reviewer,opened)
    flush(local,lab.admin,tmp_path)
    member=adapter.MemberChange(directory,plan,template['parameters_sha256'])
    checks={'read_change':lambda ref:adapter.read_current_cr(directory,ref),
            'observe_artifacts':lambda _:member.observe()}
    def claim():
        return named_change.claim_change(local,rid,row['digest'],'risk',**checks)
    if changed_at=='claim':
        change_policy()
        with pytest.raises(ProtectedError,match='baseline'):
            claim()
        assert not lab.state['puts']
        return
    claim()
    flush(local,lab.admin,tmp_path)
    marked=[]
    async def mark(proof):
        marked.append(proof)
        if changed_at=='send':
            await asyncio.to_thread(change_policy)
        named_change.mark_change_send(local,rid,row['digest'],'risk','e'*64,**checks)
    if changed_at=='send':
        with pytest.raises(ProtectedError,match='baseline'):
            asyncio.run(member.execute(mark))
        assert len(marked)==1 and not lab.state['puts'] and lab.state['value']=='original'
    else:
        result=asyncio.run(member.execute(mark))
        assert len(marked)==1
        assert result['outcome']=='verified_success'
        assert lab.state['puts']==[('"v1"','approved description')]
        assert {'change_request','task_ci','incident'}==set(lab.state['events'])
        local.named_effect_state(rid,row['digest'],'risk',result['outcome'],result['evidence_sha256'])
        with pytest.raises(ProtectedError):
            claim()


def test_binding_requires_active_description_rule_exact_inventory_and_explicit_tenant_grants(managed):
    lab=managed
    template,plan,ref=publish(lab)
    def prepare():
        return lab.local.named_prepare(lab.engine,plan,catalog_ref=ref)
    with pytest.raises(ProtectedError,match='baseline'):
        prepare()
    install(lab)
    initial=lab.path.read_bytes()
    for edit in ({'inventory_role':'warehouse/role-4'},{'interface':'GigabitEthernet0/2'}):
        target=lab.source['resources'][0]
        changed=dict(target,attributes=dict(target['attributes'],**edit))
        lab.path.write_text(json.dumps(dict(lab.source,resources=[changed])))
        with pytest.raises(ProtectedError,match='baseline_scope'):
            prepare()
    lab.path.write_bytes(initial)
    # The original role can still prepare the RESTCONF change but cannot read the policy.
    current=lab.local.resource_policy(lab.admin,{'action':'read'})
    lab.replace([rule for rule in current['bindings'] if rule['scope'].get('tool')!=['configuration-baseline']])
    with pytest.raises(ProtectedError,match='baseline_denied'):
        prepare()
    assert not lab.state['puts']


def test_provision_description_from_questionnaire_through_real_local_readback(managed,tmp_path):
    """No model or client can publish the review template. The installed owner does that here."""
    lab=managed
    lab.source['resources'][0]['attributes'].update(site='YOW',customer='ACME')
    lab.path.write_text(json.dumps(lab.source))
    label='YOW-ACME-BACKUP-02'
    fact='interface.description'
    service='interface-description'
    naming={'separator':'-','parts':[{'field':'site','chars':'upper','min':3,'max':3},
                                   {'field':'customer','chars':'upper'},
                                   {'field':'tier','values':['PRIMARY','BACKUP']},
                                   {'field':'line','chars':'digits','min':2,'max':2,'when':{'tier':'BACKUP'}}]}
    workflow={'id':adapter.TOOL,'version':'1','provider':'netclaw','action':'execute',
              'schema':{k:{'type':'text','required':True} for k in ['device','interface','after']},
              'map':{'device':'resource','interface':'port','after':fact}}
    svc={'id':service,'aliases':['interface description'],
         'parameters':[{'id':k,'type':'text','inventory':v,'required':True}
                       for k,v in [('customer','customer'),('site','site'),('port','interface')]]+[
             {'id':'tier','type':'enum','choices':['PRIMARY','BACKUP'],'required':True},
             {'id':'line','type':'label','required':True,'when':{'tier':'BACKUP'}}],
         'names_for':{fact:'description'},'outputs':{},'workflow':workflow,
         'verify':['Read back the description and check the new ETag'],
         'rollback':['Review the original value under a separate change']}
    doc={'id':'interfaces','scope':{'service':service},'services':[svc],'names':{'description':naming},'rules':[
        {'id':'description','fact':fact,'evidence':'configuration','mode':'mandatory','severity':'high',
         'op':'one_of','value':['YOW-ACME-PRIMARY',label]}]}
    approved=approve(lab,lab.call('author','propose',{'definition':doc}))
    lab.call('author','activate',{'version':approved['version'],'previous':None})
    args={'targets':[DEVICE],'request':'Set the interface description for customer ACME','answers':{}}
    def propose():
        return lab.call('alice','prepare',args)
    assert [q['field'] for q in propose()['questions']]==['tier']
    args['answers']['tier']='BACKUP'
    assert [q['field'] for q in propose()['questions']]==['line']
    args['answers']['line']='03'
    assert not propose()['validated']
    args['answers']['line']='02'
    proposal=propose()
    assert proposal['validated'] and not proposal['authorized']
    assert proposal['sources']['site']=='inventory' and proposal['validation']['satisfied']
    assert proposal['workflow']['id']==adapter.TOOL
    inputs=proposal['workflow']['inputs']
    assert inputs=={'device':DEVICE,'interface':IFACE,'after':label}
    # The owner selects a captured target. No request can choose its URL, CR, credentials or ETag.
    template,plan,ref=publish(lab,inputs['after'])
    assert all(template['description_change'][key]==value for key,value in inputs.items())
    local, directory = lab.local,lab.owner.directory
    with pytest.raises(ProtectedError):
        local.catalog_plan(lab.members['alice']['cookie'],'interface-change','unauthorized')
    row=local.named_prepare(lab.engine,plan,catalog_ref=ref)
    rid=plan['operation_id']
    assert not lab.state['puts']
    opened=local.named_review(lab.reviewer,{'action':'review','review_id':rid})
    assert label in opened['summary'] and 'standards' in opened['summary']
    decide(local,lab.reviewer,opened)
    flush(local,lab.admin,tmp_path)
    member=adapter.MemberChange(directory,plan,template['parameters_sha256'])
    checks={'read_change':lambda ref:adapter.read_current_cr(directory,ref),
            'observe_artifacts':lambda _:member.observe()}
    named_change.claim_change(local,rid,row['digest'],'risk',**checks)
    flush(local,lab.admin,tmp_path)
    async def mark(proof):
        named_change.mark_change_send(local,rid,row['digest'],'risk','e'*64,**checks)
    result=asyncio.run(member.execute(mark))
    assert result['outcome']=='verified_success' and lab.state['puts']==[('"v1"',label)]
    local.named_effect_state(rid,row['digest'],'risk',result['outcome'],result['evidence_sha256'])
    assert local.named_review(lab.engine,{'action':'status','review_id':rid})['state']=='verified_success'
    # Read the actual local fixture again without applying any reversal.
    capture=adapter.capture_description(directory,'risk',DEVICE,IFACE,'original')['description_change']
    assert capture['before']==label and capture['etag']!='"v1"'
    lab.source['evidence'][0].update(id='postcheck',observed_ms=lab.owner.now(),facts={fact:capture['before']})
    lab.path.write_text(json.dumps(lab.source))
    checked=lab.call('author','assess',{'targets':[DEVICE],'service':service})
    assert checked['coverage']['compliant']==1 and checked['reports'][0]['findings'][0]['version']==approved['version']

"""Actual signed Border to enrolled member to MCP. No deployment or live credentials."""
import hashlib
from pathlib import Path
import sys
import uuid

import pytest

from bgp.federation import named_baseline as named, named_reachability as courier
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import write_private
from attestors_209 import second_manager
from test_ha_group_identity_202 import OWNER
from test_named_reachability_290 import make_lab

FIXTURE=Path(__file__).parents[1]/'baselines/fixtures/field_service.py'


def setup(tmp_path,monkeypatch,*,hud=False):
    lab=make_lab(tmp_path,monkeypatch,hud=hud)
    border=lab.b.identity['installation_id']
    manager=second_manager(lab.local,lab.admin,OWNER)
    lab.local.attest_person(lab.admin,'reader',str(uuid.uuid4()))
    lab.local.attest_person(manager,'second',str(uuid.uuid4()))
    def grant(actor,actions,**extra):
        return dict(role='Administrator',subject={'account':actor},actions=actions,effect='allow',
                    scope=dict({'tool':[named.TOOL],'border':[border],'integration':['baseline:blue'],
                                'other':'*'},**extra),from_ms=0,until_ms=2**53-1)
    lab.src=dict(tenant='blue',resources=[dict(id='edge',platform='iosxe',role='branch',tenant='blue',
                                               attributes=dict(vrf='BLUE'))],evidence=[])
    lab.file=lab.b.owner.directory/'baselines/blue.json'
    write_private(lab.file,lab.src)
    doc=dict(schema=1,id='team',subject=lab.reader,tenant='blue',vrf='BLUE',entry='edge',
             engine_sha256=lab.doc['engine_sha256'],baseline_sha256=named.package_digest(),
             expires_ms=lab.pair.now+90000,resources={'edge':dict(platform='iosxe',context='router')},
             operations=['assess'],mode='adaptive',limits=lab.doc['limits'],archive=[],
             bindings=[dict(integration='trusted',adapter='fact',tool='read_fields',resource='edge',
                            fields=['ssh.version','unrelated'],capability='baseline.configuration',
                            member=lab.uid,commands=1,tools=1)])
    full=[grant(lab.reader,['read','administer','diagnose','prepare']),grant(lab.stranger,['read','approve'])]
    root=grant(lab.reader,['diagnose'],**courier.scope(border,doc),other='none')
    step=grant(lab.reader,['read'],**courier.scope(border,doc,doc['bindings'][0]),other='none')
    lab.granted=[*full,root,step]
    lab.apply(lab.granted)
    lab.machine([step])
    for folder in (lab.b.owner.directory,lab.m.named_state_dir):
        write_private(folder/'baseline-evidence/team.json',doc)
    client=dict(transport='stdio',python=sys.executable,script=str(FIXTURE),
                sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),environment=[])
    write_private(lab.m.named_state_dir/'baseline-evidence/team.clients.json',dict(schema=1,subject=lab.reader,
                  tenant='blue',vrf='BLUE',clients={'trusted':client}))

    def act(op,data,who=None,tenant='blue'):
        return lab.call(who or lab.auth,request=dict(action='baseline',tenant=tenant,operation=op,input=data))
    draft=act('draft',dict(name='management',kind='request',reference='review',text='Require SSH version 2'))
    review=act('review',dict(id=draft['id']),lab.foreign)
    version=act('decide',dict(id=draft['id'],digest=review['digest'],decision='approve',
                             confirmation=review['confirmation']),lab.foreign)
    act('activate',dict(previous=None,version=version['version']))
    lab.payload=dict(targets=['edge'],evidence_profile='team',client_nonce=str(uuid.uuid4()))
    lab.action=act
    return lab


def test_reuses_named_signed_reads_for_missing_policy_fields_only(tmp_path,monkeypatch):
    lab=setup(tmp_path,monkeypatch)
    assert lab.action('assess',{'targets':['edge']})['coverage']['unknown']==1
    out=lab.action('assess',lab.payload)
    assert len(lab.effects)==len(lab.claims)==1 and out['coverage']['compliant']==1
    receipt=out['collection']
    assert receipt['citations'][0]['fields']==['ssh.version']
    assert receipt['budget']['commands']==receipt['accounting']['confirmed_commands']==1
    assert out['reports'][0]['findings'][0]['evidence'][0]['id']==receipt['citations'][0]['capture']
    with pytest.raises(ProtectedError):
        lab.action('assess',lab.payload)
    assert len(lab.effects)==1
    for payload in (dict(lab.payload,targets=['unapproved']),dict(lab.payload,evidence_profile='branch'),
                    dict(lab.payload,client_nonce='never')):
        with pytest.raises(ProtectedError):
            lab.action('assess',payload)
    with pytest.raises(ProtectedError):
        lab.action('assess',lab.payload,tenant='red')
    with pytest.raises(ProtectedError):
        lab.action('assess',lab.payload,lab.foreign)
    assert len(lab.effects)==1


@pytest.mark.parametrize('fault',['revoke','source','member','machine','profile','root'])
def test_fail_closed_on_revocation_or_projection_change(tmp_path,monkeypatch,fault):
    lab=setup(tmp_path,monkeypatch)
    if fault=='revoke':
        lab.hooks['claim']=lambda:lab.apply(lab.granted[:2])
    elif fault=='source':
        lab.hooks['after']=lambda _:write_private(lab.file,dict(lab.src,max_age_ms=1))
    elif fault=='member':
        write_private(lab.m.named_state_dir/'baseline-evidence/team.json',dict(lab.doc,tenant='red'))
    elif fault=='machine':
        lab.machine([])
    elif fault=='profile':
        lab.hooks['after']=lambda _:write_private(lab.b.owner.directory/'baseline-evidence/team.json',lab.doc)
    elif fault=='root':
        lab.apply(lab.granted[:2])
    if fault in ('machine','member'):
        out=lab.action('assess',lab.payload)
        assert out['coverage']['unknown']==1 and out['collection']['accounting']['unknown']==1
        assert not lab.claims
    else:
        with pytest.raises(ProtectedError):
            lab.action('assess',lab.payload)
        assert not lab.action('history',dict(resource='edge'))['reports']
    if fault=='root':
        assert not lab.effects

def test_collected_history_requires_same_entitlement_and_current_profile(tmp_path,monkeypatch):
    lab=setup(tmp_path,monkeypatch)
    lab.action('assess',lab.payload)
    query={'resource':'edge'}
    assert lab.action('history',query)['reports'][0]['state']=='compliant'
    assert not lab.action('history',query,lab.foreign)['reports']
    write_private(lab.b.owner.directory/'baseline-evidence/team.json',lab.doc)
    assert not lab.action('history',query)['reports']
    assert not lab.action('assess',dict(targets=['edge']))['drift']


def test_extra_fields_cannot_initiate_profile_reads(tmp_path,monkeypatch):
    lab=setup(tmp_path,monkeypatch)
    with pytest.raises(ProtectedError):
        lab.action('assess',dict(lab.payload,source='unlisted'))
    assert not lab.effects

def test_offline_pins_match_both_signed_installations(tmp_path,monkeypatch):
    import json
    import subprocess
    lab=setup(tmp_path,monkeypatch)
    tool=FIXTURE.parents[3]/'scripts/reachability-profile.py'
    def run(*flags):
        return subprocess.run([sys.executable,str(tool),*flags],capture_output=True,check=True,text=True).stdout
    assert run('--baseline-sha256').strip()==named.package_digest()
    for role,path,args in (('border',lab.b.owner.directory,[]),('member',lab.m.named_state_dir,['--member',lab.uid])):
        out=json.loads(run('--baseline','--check',str(path/'baseline-evidence/team.json'),'--role',role,*args))
        assert out['valid'] and out['tool_calls']==0 and not out['permissions_checked']
        assert out['local_providers']==int(role=='member')
    assert not lab.effects


def activate(lab,definition,previous=None):
    row=lab.action('propose',dict(definition=definition))
    review=lab.action('review',dict(id=row['id']),lab.foreign)
    version=lab.action('decide',dict(id=row['id'],digest=review['digest'],decision='approve',
                                    confirmation=review['confirmation']),lab.foreign)['version']
    lab.action('activate',dict(previous=previous,version=version))
    return version


def test_ordinary_request_uses_named_policy_and_exact_member_read(tmp_path,monkeypatch):
    import json
    lab=setup(tmp_path,monkeypatch)
    path='baseline-evidence/team.json'
    profile=json.loads((lab.b.owner.directory/path).read_bytes())
    profile['operations']=['prepare']
    for directory in (lab.b.owner.directory,lab.m.named_state_dir):
        write_private(directory/path,profile)
    req=dict(lab.payload,request='Set SSH version 1 on edge',answers={})
    with pytest.raises(ProtectedError):
        lab.action('prepare',req,lab.foreign)
    assert not lab.effects
    result=lab.action('prepare',req)
    assert not result['validated'] and not result['authorized']
    assert result['diff'][0]['before']==2 and result['diff'][0]['after']==1
    assert result['validation']['findings'][0]['state']=='non_compliant'
    assert result['collection']['citations'][0]['fields']==['ssh.version']
    assert len(lab.effects)==len(lab.claims)==1


def routing_replay(lab):
    from test_named_reachability_290 import setup_profile
    folder=lab.b.owner.directory
    doc,rules=setup_profile(folder,lab.reader,lab.b.identity['installation_id'],lab.pair.now)
    doc['tenant']='blue'
    for item in doc['archive']:
        q=item['query']
        q['tenant']='blue'
        if q['direction']=='forward':
            item['fact']=(dict(disposition='missing',paths=[]) if q['capability']=='route.lookup'
                          else dict(action='drop',interface=None,next_hop=None))
    desired=dict(prefix='203.0.113.0/24',protocol='static',interface='GigabitEthernet3',
                 next_hop='198.51.100.19',dependency='peering')
    doc['bindings'].append(dict(doc['bindings'][0],capability='route.intent'))
    base=doc['archive'][0]
    doc['archive'].append(dict(base,query=dict(base['query'],capability='route.intent'),
                               capture='intent',classification='configuration',fact=desired))
    for rule in rules:
        rule['scope']['integration']=['reachability:blue']
    lab.apply(lab.granted+rules)
    write_private(folder/'reachability/branch.json',doc)
    src=lab.src
    src['resources'][0]['attributes'].update(context='edge',route_prefix=desired['prefix'])
    src['evidence']=[dict(id='before',source='backup',tenant='blue',resource='edge',kind='configuration',
                          observed_ms=lab.pair.now-5,complete=True,facts={'ssh.version':2},
                          covered=['route.'+key for key in desired])]
    write_private(lab.file,src)
    def policy(**changes):
        return dict(id='routing',scope={},rules=[
            dict(id=key,fact='route.'+key,op='equals',value=value,
                 mode='mandatory',severity='high',evidence='configuration')
            for key,value in dict(desired,**changes).items()])
    return policy,rules


def test_confirmed_route_advice_uses_active_standards_without_changing_verdict(tmp_path,monkeypatch):
    lab=setup(tmp_path,monkeypatch)
    policy,rules=routing_replay(lab)
    v1=activate(lab,policy(next_hop='198.51.100.20'))
    failed=lab.call()['result']
    assert failed['verdict']=='BLOCKED' and failed['remediation'][0]['next_hop']=='198.51.100.19'
    result,=failed['standards']
    assert result['state']=='standards_blocked' and result['authorized'] is False
    check=next(r for r in result['rules'] if r['rule']=='next_hop')
    assert check['version']==v1 and check['state']=='non_compliant' and check['expected']=='198.51.100.20'
    v2=activate(lab,policy(),v1)
    fixed=lab.call()['result']
    assert fixed['verdict']=='BLOCKED' and fixed['root_causes'] and not lab.effects
    plan,=fixed['standards']
    assert plan['state']=='review_required' and not plan['authorized']
    assert any(r['version']==v2 for r in plan['rules']) and v1 not in str(plan)
    lab.apply(rules)
    protected=lab.call()['result']
    assert protected['verdict']=='BLOCKED' and 'standards' not in protected and v2 not in str(protected)


def test_unavailable_or_mismatched_standards_cannot_validate_advice(tmp_path,monkeypatch):
    lab=setup(tmp_path,monkeypatch)
    policy,_=routing_replay(lab)
    active=activate(lab,policy())
    write_private(lab.file,dict(lab.src,evidence=[]))
    note=lab.call()['result']['standards'][0]
    assert note['state']!='review_required' and note['authorized'] is False
    for key,val in [('vrf','RED'),('context','other')]:
        target=lab.src['resources'][0]
        write_private(lab.file,dict(lab.src,resources=[dict(target,attributes=dict(target['attributes'],**{key:val}))]))
        out=lab.call()['result']
        assert out['verdict']=='BLOCKED' and 'standards' not in out and active not in str(out)


def test_protected_discovery_rechecks_the_sample_and_reuses_fresh_exports(tmp_path,monkeypatch):
    import json
    lab=setup(tmp_path,monkeypatch)
    lab.src['resources'].append(dict(lab.src['resources'][0],id='branch2'))
    lab.src['evidence']=[dict(id='archive',source='backup',resource='branch2',tenant='blue',
        observed_ms=lab.pair.now-10,kind='configuration',facts={'ssh.version':2},complete=True)]
    write_private(lab.file,lab.src)
    path='baseline-evidence/team.json'
    doc=json.loads((lab.b.owner.directory/path).read_bytes())
    doc['operations']=['discover','propose_discovery']
    doc['resources']['branch2']=dict(doc['resources']['edge'])
    doc['bindings'][0].update(fields=['ssh.version'],capability='baseline.backup')
    for directory in (lab.b.owner.directory,lab.m.named_state_dir):
        write_private(directory/path,doc)
    request=dict(lab.payload,name='mined',targets=['edge','branch2'])
    sample=lab.action('discover',request)
    stats=sample['groups'][0]['patterns']['ssh.version']
    assert stats['covered']==2 and stats['sources']==['backup','trusted']
    def stage():
        return lab.action('propose_discovery',dict(request,client_nonce=str(uuid.uuid4()),
                                                   group=0,report=sample['digest']))
    draft=stage()
    assert draft['state']=='pending' and draft['sources']['report']==sample['digest']
    assert draft['sources']['coverage']['patterns']['ssh.version']['newest_ms']>stats['newest_ms']
    assert len(lab.effects)==2 and len(lab.claims)==2
    assert len(lab.action('catalog',{})['versions'])==1
    lab.src['evidence'][0]['facts']['ssh.version']=1
    write_private(lab.file,lab.src)
    with pytest.raises(ProtectedError,match='discovery_changed'):
        stage()

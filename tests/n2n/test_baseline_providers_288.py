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


def setup(tmp_path,monkeypatch):
    lab=make_lab(tmp_path,monkeypatch)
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

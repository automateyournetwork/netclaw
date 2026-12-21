"""Two independently attested humans and tenant denials through actual named owner.access."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest

from bgp.federation.named_access import handle_access
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from bgp.federation.local_audit_delivery import flush
from bgp.federation.gait import TRAIL_FILE, named_head
from test_ha_group_identity_202 import OWNER, ENGINEER
from attestors_209 import second_manager

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def lab(tmp_path, monkeypatch):
    return make_lab(tmp_path,monkeypatch)


def make_lab(tmp_path, monkeypatch, *, clock=lambda:1800000000000, owner=None):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    now=clock()
    home=tmp_path.resolve()
    if owner is None:
        owner=OwnerAuthority(home/'netclaw-federation',str(uuid.uuid4()),clock_ms=clock)
    iid=owner.installation_id
    local=owner.local
    local.bootstrap('root','Manager',OWNER)
    admin=local.authenticate('root',OWNER)['cookie']
    local.resource_policy(admin,{'action':'seed','revision':0})
    folder=owner.directory/'baselines'
    folder.mkdir(mode=0o700)
    members,grants={},[]
    for name, tenant, actions in (
            ('author','blue',['read','administer','diagnose','prepare']),
            ('reviewer','blue',['read','approve']),('alias','blue',['read','approve']),
            ('alice','blue',['read','prepare']),('bob','red',['read','diagnose']),
            ('broad',None,['read','prepare','administer','approve'])):
        subject=local.administer(admin,'add',name=name,display=name.title(),password=ENGINEER,admin=False)['subject']
        members[name]=local.authenticate(name,ENGINEER)
        scope={'border':[iid],'other':'*'}
        if tenant:
            scope.update(integration=['baseline:'+tenant],tool=['configuration-baseline'])
        grants.append({'role':'Administrator','subject':{'account':subject},'actions':actions,'effect':'allow',
                       'scope':scope,'from_ms':0,'until_ms':2**53-1})
    audit={'role':'Auditor','subject':{'account':owner.session(admin)['principal']['subject']},'actions':['audit'],
           'effect':'allow','scope':{'border':[iid],'other':'*'},'from_ms':0,'until_ms':2**53-1}
    grants.append(audit)
    local.resource_policy(admin,{'action':'replace','revision':1,'bindings':grants})
    manager=second_manager(local,admin,OWNER)
    author=str(uuid.uuid4())
    for n,person,who in [('author',author,admin),('reviewer',str(uuid.uuid4()),manager),('alias',author,manager)]:
        local.attest_person(who,n,person)
    for tenant in ('blue','red'):
        source={'tenant':tenant, 'resources':[{'tenant':tenant,'id':'edge','role':'branch','platform':'iosxe',
                    'attributes':{'customer':'ACME','vrf':'BLUE' if tenant=='blue' else 'RED','site':'YOW'}}],
                'evidence':[{'id':'record-'+tenant,'tenant':tenant,'resource':'edge','observed_ms':now-200,
                             'kind':'configuration','source':'backup','complete':True,
                             'facts':{'ssh.version':1,'allocated.peers':[],'management.reachable':True},
                             'covered':['vpn.description','vpn.routing','vpn.vrf','vpn.peer','vpn.remote','vpn.asn']}]}
        path=folder/(tenant+'.json')
        path.write_text(json.dumps(source));path.chmod(0o600)
    service=SimpleNamespace(identity={'installation_id':iid},role='border',owner=owner,open_lab=False,
                            bridge=SimpleNamespace(state_dir=owner.directory),named_launch_opt_in=True)
    def call(name,op,payload=None,tenant='blue',csrf=None):
        auth=members[name]
        req={'action':'baseline','operation':op,'tenant':tenant,'input':payload or {}}
        return asyncio.run(handle_access(service,{'cookie':auth['cookie'],'csrf_token':csrf or auth['csrf_token'],
                                                 'request':{'action':'capabilities'} if op=='capabilities' else req}))
    def replace(items):
        revision=local.resource_policy(admin,{'action':'read'})['revision']
        local.resource_policy(admin,{'action':'replace','revision':revision,'bindings':items})
    return SimpleNamespace(**locals())


def approve(lab,draft,who='reviewer'):
    opened=lab.call(who,'review',{'id':draft['id']})
    assert 'origin' not in opened
    return lab.call(who,'decide',{'id':opened['id'],'digest':opened['digest'],
                                   'decision':'approve','confirmation':opened['confirmation']})


def test_real_named_lifecycle_isolation_expiration_and_audit(lab):
    call=lab.call
    assert 'baseline' in call('author','capabilities')['actions']
    assert 'baseline' not in call('broad','capabilities')['actions']
    with pytest.raises(ProtectedError):
        call('author','catalog',csrf='forged')
    request={'name':'management','kind':'request','reference':'private-source','text':'Require SSH version 2'}
    draft=call('author','draft',request)
    for name in ('author','alias','alice','broad','bob'):
        with pytest.raises(ProtectedError):
            approve(lab,draft,name)
    item=approve(lab,draft)
    call('author','activate',{'version':item['version'],'previous':None})
    report=call('author','assess',{'targets':['edge']})
    assert report['coverage']['non_compliant']==1 and report['recommendations'][0]['after']==2
    assert call('alice','history',{'resource':'edge'})['reports'][0]['state']=='non_compliant'
    assert not call('bob','catalog',tenant='red')['versions']
    assert not call('bob','history',{'resource':'edge'},tenant='red')['reports']
    for op,payload in [('catalog',{}),('history',{'resource':'edge'}),('export',{'version':item['version']})]:
        with pytest.raises(ProtectedError):
            call('bob',op,payload)
    exception=call('author','exception',{'version':item['version'],'rule':'rule-1','resource':'edge',
                                        'reason':'private-replacement','expires_ms':lab.now+1000})
    approve(lab,exception)
    assert call('author','assess',{'targets':['edge']})['coverage']['approved_exception']==1
    with pytest.raises(ProtectedError):
        call('alice','execute',{'approved':True})
    while flush(lab.owner,lab.admin,lab.home)['pending']:
        pass
    trail=(lab.home/'n2n/gait'/TRAIL_FILE).read_text()
    assert named_head(lab.home/'n2n/gait',[lab.iid,1])['sequence']>10
    for marker in ('private-replacement','private-source','Require SSH','record-blue','ACME'):
        assert marker not in trail
    assert 'baseline_' in trail


def test_protected_vpn_questionnaire_and_only_preparation(lab):
    path=ROOT/'mcp-servers/baseline-mcp/examples/vpn.json'
    data=json.loads(path.read_text())
    draft=lab.call('author','propose',{'definition':data})
    item=approve(lab,draft)
    lab.call('author','activate',{'version':item['version'],'previous':None})
    opts={'targets':['edge'],'request':'Create VPN for ACME','answers':{'routing':'bgp'}}
    questions=lab.call('alice','prepare',opts)['questions']
    assert {'peer','networks','asn'}=={q['field'] for q in questions}
    opts['answers'].update(peer='198.51.100.24',networks=['192.0.2.0/24'],asn=64512)
    result=lab.call('alice','prepare',opts)
    assert result['validated'] and result['workflow']['inputs']['vpn']['remote_asn']==64512
    assert not result['authorized']
    with pytest.raises(ProtectedError):
        lab.call('alice','execute',{'digest':result['digest']})
    assert 'ACME' not in str(lab.call('bob','catalog',tenant='red'))


def test_revocation_during_source_read_stops_release(lab,monkeypatch):
    from bgp.federation import named_baseline
    original=named_baseline.read_source
    def change(*args):
        answer=original(*args)
        lab.replace([lab.audit])
        return answer
    monkeypatch.setattr(named_baseline,'read_source',change)
    with pytest.raises(ProtectedError):
        lab.call('alice','catalog')


def test_device_deny_identity_and_protected_fail_closed(lab,monkeypatch):
    rule=dict(lab.grants[0],effect='deny',scope={'device':['edge'],'other':'*'})
    lab.replace(lab.grants+[rule])
    with pytest.raises(ProtectedError):
        lab.call('author','assess',{'targets':['edge']})
    with pytest.raises(ProtectedError):
        lab.call('alice','catalog',{'role':'administrator'})
    with pytest.raises(ProtectedError):
        lab.call('broad','catalog')
    lab.service.manifest={'unsupported':True}
    with pytest.raises(ProtectedError):
        lab.call('alice','catalog')
    del lab.service.manifest
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','0')
    with pytest.raises(ProtectedError):
        lab.call('alice','catalog')


def test_audit_correlates_approval_to_original_independent_requester(lab):
    draft=lab.call('author','draft',{'name':'ssh','kind':'request','reference':'private-source',
                                     'text':'Require SSH version 2'})
    approved=approve(lab,draft)
    page=lab.local.named_review(lab.admin,{'action':'audit','from_ms':lab.now-1,'to_ms':lab.now+1,'limit':20})
    rows=[e for e in page['events'] if e['event'] in ('baseline_draft','baseline_decide','baseline_review')]
    assert len(rows)==3
    assert {row['review_id'] for row in rows}=={str(uuid.UUID(draft['id']))}
    assert {row['requester'] for row in rows}=={draft['requester']}
    decided=next(row for row in rows if row['event']=='baseline_decide')
    assert decided['actor']==decided['approver']==approved['reviewer']!=draft['requester']
    assert decided['state']=='approved' and 'private-source' not in str(rows)


def test_grant_change_invalidates_opened_review_and_removes_requester_authority(lab):
    draft=lab.call('author','draft',{'name':'ssh','kind':'request','reference':'policy',
                                     'text':'Require SSH version 2'})
    opened=lab.call('reviewer','review',{'id':draft['id']})
    lab.replace(lab.grants[1:])
    with pytest.raises(ProtectedError):
        lab.call('reviewer','decide',{'id':draft['id'],'confirmation':opened['confirmation'],
                                      'digest':draft['digest'],'decision':'approve'})
    assert not lab.call('reviewer','catalog')['versions']

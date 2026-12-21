"""Authenticated operator and signed standalone member over the protocol test link."""
import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import uuid

import pytest

from bgp.federation import (named_evidence as wire, named_reachability as named,
                            protected_contract as c, protected_docker as docker)
from bgp.federation.named_access import handle_access
from bgp.federation.protected_owner import write_private
from protected_support_171 import OperationPair
from test_ha_group_identity_202 import OWNER, ENGINEER

ROOT=Path(__file__).resolve().parents[2]
FLOW=dict(source='192.0.2.12',destination='203.0.113.51',protocol='tcp',destination_port=443)
TOOL=ROOT/'tests/reachability/fixtures/evidence_service.py'


def setup_profile(directory,subject,border,now,*,member=None):
    """No credentials or client registry on the Border."""
    doc=dict(schema=1,subject=subject,id='branch',tenant='acme',vrf='BLUE',entry='edge',
        engine_sha256=docker.reachability_engine_digest(named.ROOT),mode='adaptive' if member else 'replay',
        expires_ms=now+180000,flows=[FLOW],resources={'edge':dict(platform='iosxe',context='edge',controls=[])},
        bindings=[],archive=[],limits=dict(devices=1,commands=4,tools=4,seconds=30,tokens=15000,age_ms=120000))
    for cap in ('route.lookup','forwarding.decision'):
        live=member and cap=='route.lookup'
        b=dict(resource='edge',capability=cap,integration='operational',tool='read_fact',tools=1,
               adapter='fact' if live else 'archive',commands=1 if live else 0)
        doc['bindings'].append(b)
        if live:
            b['member']=member
            continue
        for direction in ('forward','return'):
            path=dict(next_hop=None,interface='GigabitEthernet2' if direction=='forward' else 'GigabitEthernet1')
            route=dict(disposition='connected',protocol='connected',paths=[path],
                       prefix='203.0.113.0/24' if direction=='forward' else '192.0.2.0/24')
            q=dict(tenant='acme',vrf='BLUE',context='edge',resource='edge',capability=cap,
                   flow=FLOW,direction=direction,selectors={})
            doc['archive'].append(dict(query=q,integration='operational',tool='read_fact',observed_ms=now-1,
                capture='obs-'+str(len(doc['archive'])),classification='operational',quality='complete',
                fact=route if cap=='route.lookup' else dict(path,action='deliver')))
    def grant(effect,action):
        return dict(subject={'account':subject},effect='allow',role='Viewer',actions=[action],
                    scope=dict(effect,other='none'),from_ms=0,until_ms=2**53-1)
    grants=[grant(named.scope(border,doc),'diagnose')]
    for b in doc['bindings']:
        rule=grant(named.scope(border,doc,b),'read')
        if rule not in grants:
            grants.append(rule)
    write_private(directory/'reachability/branch.json',doc)
    return doc,grants


def make_lab(tmp_path,monkeypatch,*,live=True,hud=False):
    pair=OperationPair(tmp_path.resolve())
    pair.now=int(time.time()*1000)
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    b,m=pair.border,pair.member
    if hud:
        from bgp.federation.protected_owner import OwnerAuthority
        b.owner=pair.owner=OwnerAuthority(tmp_path/'netclaw-federation',b.identity['installation_id'])
        pair.owner.init('Synthetic owner',subject=pair.template['principal']['subject'])
        b.now=m.now=pair.owner.now
    b.named_state_dir=pair.owner.directory
    m.named_state_dir=tmp_path.resolve()/'member'
    for ops,signer in ((b,pair.border_signer),(m,pair.member_signer)):
        ops.named_launch_opt_in=True
        ops.signer=lambda schema,packet,key=signer['key_pem']: c.sign(schema,packet,key)
    uid=m.identity['member_id']
    b.named_change_binding=lambda member:m.identity if member==uid else None
    local=pair.owner.local
    local.bootstrap('admin','Administrator',OWNER,legacy_ticket=pair.owner.ticket())
    admin=local.authenticate('admin',OWNER)['cookie']
    reader=local.administer(admin,'add',name='reader',display='Reader',password=ENGINEER)['subject']
    stranger=local.administer(admin,'add',name='second',display='Foreign',password=ENGINEER)['subject']
    auth=local.authenticate('reader',ENGINEER)
    foreign=local.authenticate('second',ENGINEER)
    local.resource_policy(admin,{'action':'seed','revision':0})
    doc,rules=setup_profile(pair.owner.directory,reader,b.identity['installation_id'],pair.now,
                            member=uid if live else None)
    broad=dict(rules[0],subject={'account':stranger},scope={'other':'*'},actions=['read','diagnose'])
    def apply(grants):
        rev=local.resource_policy(admin,{'action':'read'})['revision']
        local.resource_policy(admin,{'action':'replace','revision':rev,'bindings':grants})
    apply(rules+[broad])
    def machine(grants):
        write_private(m.named_state_dir/'named-device-policy.json',dict(schema=1,border=b.identity,bindings=grants))
    machine(rules)
    if live:
        write_private(m.named_state_dir/'reachability/branch.json',doc)
        client=dict(transport='stdio',python=sys.executable,script=str(TOOL),
                    sha256=hashlib.sha256(TOOL.read_bytes()).hexdigest(),environment=[])
        write_private(m.named_state_dir/'reachability/branch.clients.json',dict(schema=1,subject=reader,
            tenant='acme',vrf='BLUE',clients={'operational':client}))
    effects=[]
    claims=[]
    hooks={}
    async def send(member,method,params):
        assert member==uid and method=='execution/named-evidence'
        effects.append(deepcopy(params))
        if 'before' in hooks:
            hooks['before'](params)
        reply=await m.named_evidence(pair.to_member,params)
        # The MCP fixture returns a real wall-time timestamp. Advance the pair's deterministic clock.
        pair.now=max(pair.now,time.time_ns()//1000000)
        if 'after' in hooks:
            hooks['after'](reply)
        return reply
    async def claim(method,params):
        assert method=='execution/named-evidence-claim'
        claims.append(deepcopy(params))
        if 'claim' in hooks:
            hooks['claim']()
        return await b.named_evidence_claim(pair.to_border,params)
    pair.to_member.call=claim
    b.transport=send
    def call(who=auth,*,nonce=None,request=None,csrf=None,**changes):
        payload=dict(action='reachability',profile='branch',flow=FLOW,compare=False,reference=None,
                     client_nonce=nonce or str(uuid.uuid4()))
        payload.update(changes)
        return asyncio.run(handle_access(b,dict(cookie=who['cookie'],csrf_token=csrf or who['csrf_token'],
                                                 request=request or payload)))
    return SimpleNamespace(**locals())


def test_named_signed_reachability_and_single_use(tmp_path,monkeypatch):
    lab=make_lab(tmp_path,monkeypatch)
    assert 'reachability' in lab.call(request={'action':'capabilities'})['actions']
    nonce=str(uuid.uuid4())
    out=lab.call(nonce=nonce)
    data=out['result']
    assert data['verdict']=='ALLOWED',data.get('limitations')
    assert len(lab.effects)==len(lab.claims)==2 and data['budget']['commands']==2
    assert data['targeting']['accounting']['confirmed_commands']==2
    assert len([e for e in lab.pair.audit_events if e[0]=='protected_named_integration_read'])==4
    assert not any(word in json.dumps(data) for word in (str(tmp_path),'cookie','password','credentials'))
    with pytest.raises(c.ProtectedError):
        lab.call(nonce=nonce)
    with pytest.raises(c.ProtectedError,match='already_attempted'):
        asyncio.run(lab.m.named_evidence(lab.pair.to_member,lab.effects[0]))
    with pytest.raises(c.ProtectedError,match='refused'):
        asyncio.run(lab.b.named_evidence_claim(lab.pair.to_border,lab.claims[0]))
    assert len(lab.effects)==len(lab.claims)==2


def test_no_unissued_access_or_fallback(tmp_path,monkeypatch):
    lab=make_lab(tmp_path,monkeypatch,live=False)
    assert 'reachability' not in lab.call(lab.foreign,request={'action':'capabilities'})['actions']
    for changes in (dict(who=lab.foreign),dict(flow=dict(FLOW,tenant='other')),
                    dict(profile='../branch'),dict(csrf='forged'),dict(command='show version'),
                    dict(reference=dict(FLOW,vrf='other')),dict(flow=dict(FLOW,vrf='RED')),
                    dict(flow=dict(FLOW,approval=True)),dict(flow=dict(FLOW,source_device='other'))):
        with pytest.raises(c.ProtectedError):
            lab.call(**changes)
    assert lab.call()['result']['verdict']=='ALLOWED'
    assert not lab.effects
    lab.apply([lab.rules[0]])
    out=lab.call()['result']
    assert out['verdict']=='INDETERMINATE' and not out['evidence']
    lab.apply(lab.rules+[dict(lab.rules[1],effect='deny')])
    assert not lab.call()['result']['evidence']
    lab.apply(lab.rules)
    lab.pair.now=lab.doc['expires_ms']
    with pytest.raises(c.ProtectedError):
        lab.call()
    lab.pair.now-=90000
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','0')
    with pytest.raises(c.ProtectedError):
        lab.call()


@pytest.mark.parametrize('change',['wrong_pin','secret','border_clients','broad','lab'])
def test_bad_source_and_open_lab_refused(tmp_path,monkeypatch,change):
    lab=make_lab(tmp_path,monkeypatch)
    path=lab.pair.owner.directory/'reachability/branch.json'
    if change=='wrong_pin':
        write_private(path,dict(lab.doc,engine_sha256='0'*64))
    elif change=='secret':
        write_private(path,dict(lab.doc,password='private'))
    elif change=='border_clients':
        write_private(path.with_name('branch.clients.json'),{})
    elif change=='broad':
        lab.apply([dict(lab.broad,subject={'account':lab.reader})])
    else:
        monkeypatch.setattr(type(lab.b),'open_lab',property(lambda self:True))
    with pytest.raises(c.ProtectedError):
        lab.call()
    assert not lab.effects


@pytest.mark.parametrize('failure',['machine','expired','assertion','permission','result','withdraw','trust'])
def test_both_authorities_fresh_and_signed_results_only(tmp_path,monkeypatch,failure):
    lab=make_lab(tmp_path,monkeypatch)
    if failure=='machine':
        lab.machine([dict(lab.rules[1],scope={'other':'*'})])
    elif failure=='expired':
        lab.hooks['before']=lambda payload:setattr(lab.pair,'now',payload['assertion']['payload']['expires_ms'])
    elif failure=='assertion':
        lab.hooks['before']=lambda params:params['assertion']['payload']['query'].update(tenant='other')
    elif failure=='permission':
        lab.hooks['claim']=lambda:lab.apply([])
    elif failure=='result':
        lab.hooks['after']=lambda reply:reply['payload']['item']['fact'].update(protocol='modified')
    elif failure=='withdraw':
        lab.hooks['after']=lambda reply:lab.apply([])
    else:
        lab.pair.to_member.trusted=False
    if failure in ('permission','withdraw'):
        with pytest.raises(c.ProtectedError):
            lab.call()
    else:
        out=lab.call()['result']
        assert out['verdict']=='INDETERMINATE'
        assert out['targeting']['accounting']['unknown']==1
        assert all(e['observation']!='route.lookup' for e in out['evidence'])
        assert not out['root_causes']
    assert len(lab.effects)==1 and len(lab.claims)==int(failure in ('result','withdraw','permission'))
    if failure in ('machine','expired','assertion','trust'):
        assert not lab.pair.audit_events

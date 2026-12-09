"""Post-effect audit recovery must publish the original signed result without another write."""
import asyncio
import time
import uuid

import pytest
from bgp.federation import protected_contract as c, named_change_wire as wire
from bgp.federation.protected_owner import write_private
from test_named_restconf_206 import devices, DEVICE, border_servicenow_only
from test_named_reviews_206 import decide
from test_ha_group_identity_202 import OWNER, ENGINEER
from protected_support_171 import OperationPair
from attestors_209 import second_manager


@pytest.mark.parametrize('fault', ['lost-audit','lost-border-audit','member-deny','stale-review',
                                   'off_lookup','off_staged','off_stored','off_rebind'])
def test_frozen_change_final_guard_and_original_after_unconfirmed_audit(devices,tmp_path,monkeypatch,fault):
    switch_off=fault.startswith('off_')
    failure={'off_staged':'lost-border-audit','off_lookup':'lost-audit','off_stored':'lost-audit',
             'off_rebind':'lost-audit'}.get(fault,fault)
    owner,fixture,_,template=devices
    pair=OperationPair(tmp_path/'machines')
    pair.now=int(time.time()*1000)
    b,m=pair.border,pair.member
    b.owner=owner
    b.named_state_dir=owner.directory
    # One destination fixture with separate authorities; the ServiceNow token is the member's only (FR-023).
    m.named_state_dir=border_servicenow_only(owner.directory,tmp_path/'member-state')
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    for s,cert in ((b,pair.border_signer),(m,pair.member_signer)):
        s.named_launch_opt_in=True
        s.signer=lambda schema,payload,key=cert['key_pem']:c.sign(schema,payload,key)
    local=owner.local
    local.bootstrap('admin','Admin',OWNER)
    admin=local.authenticate('admin',OWNER)['cookie']
    local.resource_policy(admin,{'action':'seed','revision':0})
    grants=[]
    cookies=[]
    second=second_manager(local,admin,OWNER)   # FR-031: a different manager vouches for the approver
    for name,role,actions in [('engineer','Engineer',['prepare','execute']),('reviewer','Approver',['approve'])]:
        u=local.administer(admin,'add',name=name,display=name,password=ENGINEER)
        local.attest_person(second if name=='reviewer' else admin,name,str(uuid.uuid4()))
        cookies.append(local.authenticate(name,ENGINEER)['cookie'])
        grants.append({'subject':{'account':u['subject']},'role':role,'effect':'allow','actions':actions,
                       'scope':{'other':'*','device':[DEVICE]},'from_ms':0,'until_ms':2**53-1})
    actor,reviewer=cookies
    local.resource_policy(admin,{'action':'replace','revision':3,'bindings':grants})
    # The adapter fixture installs the receiving member with the machine ID "risk".
    m.identity=dict(m.identity,member_id='risk')
    b.named_change_binding=lambda name:m.identity
    b.named_change_result_channel=lambda name:pair.to_border
    pair.accepted_bindings.append(m.identity)
    trust=lambda binding, historical=False:pair.border_signer['cert_pem'] if binding==b.identity else pair.member_signer['cert_pem']
    b.trust_resolver=m.trust_resolver=trust
    pair.to_border.protected_peer_binding=m.identity
    write_private(m.named_state_dir/'named-change-policy.json',
                  c.encode({'schema':1,'border':b.identity,'bindings':[] if fault=='member-deny' else [grants[0]]}))
    candidate=template('reviewed leaf')
    local.publish_catalog(admin,'plan',candidate,0)
    plan=local.catalog_plan(actor,'plan','nonce')
    row=local.named_prepare(actor,plan,catalog_ref={'plan_id':'plan','client_nonce':'nonce'})
    decide(local,reviewer,local.named_review(reviewer,{'action':'review','review_id':row['review_id']}))
    failed=[True]
    offline=[False]
    b.audit_writer=lambda event,record:None if failure=='lost-border-audit' and failed[0] and event=='protected_named_change_result' else 'signed-origin-gait'
    m.audit_writer=lambda event,record:None if failure=='lost-audit' and failed[0] and event=='protected_named_change_result' else 'signed-member-gait'
    calls=[]
    replace_attachment=[False]
    async def route(member,method,request):
        calls.append(method)
        assert member=='risk' and not offline[0], 'retired member contacted during recovery'
        if method=='execution/named-change':
            return await wire.member_apply(m,pair.to_member,request)
        response=wire.member_result(m,pair.to_member,request)
        if replace_attachment[0]:
            b.named_change_result_channel=lambda _:None
        return response
    async def proof(method,request):
        return wire.origin_permit(b,pair.to_border,request)
    b.transport=route
    pair.to_member.call=proof
    async def run():
        req={'action':'execute','review_id':row['review_id'],'revision':row['revision'],'digest':row['digest']}
        if fault=='stale-review':
            local.publish_catalog(admin,'plan',candidate,1)
            with pytest.raises(c.ProtectedError,match='approved_plan_changed'):
                await wire.start(b,actor,req)
            assert not fixture['puts']
            return
        assert wire.get(b,'border',row['review_id']) is None
        with b.store.connection() as db:
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='named_change_dispatch'").fetchone()
        first=await wire.start(b,actor,req)
        if fault=='member-deny':
            assert first['state']=='refused' and not fixture['puts']
            return
        assert first['state']=='unknown' and len(fixture['puts'])==1
        member=wire.get(m,'member',row['review_id'])
        original=c.decode(member['result'])
        assert original['payload']['state']=='verified_success'
        if failure=='lost-border-audit':
            pending=wire.pending_result(b,row['review_id'])
            assert pending and c.decode(pending[2])==original
            assert local.named_review(actor,{'action':'status','review_id':row['review_id']})['state']=='possibly_sent'
            offline[0]=True
        failed[0]=False
        if fault=='off_stored':
            assert (await wire.status(b,actor,row['review_id']))['state']=='verified_success'
            offline[0]=True
        if switch_off:
            b.named_launch_opt_in=m.named_launch_opt_in=False
            monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','0')
            (m.named_state_dir/'named-servicenow.json').unlink()
            assert wire.recovery_available(b,'border') and wire.recovery_available(m,'member')
            assert not wire.available(b,'border') and not wire.available(m,'member')
            with pytest.raises(c.ProtectedError,match='method_refused'):
                await wire.start(b,actor,req)
            with pytest.raises(c.ProtectedError,match='method_refused'):
                await wire.member_apply(m,pair.to_member,{'assertion':c.decode(member['assertion'])})
            with pytest.raises(c.ProtectedError,match='method_refused'):
                wire.origin_permit(b,pair.to_border,{})
            n=len(calls)
            # Unscoped root manager and missing originals have the same public refusal.
            for cookie,rid in [(admin,row['review_id']),(actor,str(uuid.uuid4()))]:
                with pytest.raises(c.ProtectedError,match='review_not_found') as absent:
                    await wire.status(b,cookie,rid)
                assert absent.value.status==404
            assert len(calls)==n
            if fault=='off_rebind':
                b.named_change_binding=lambda _:dict(m.identity,enrollment_generation=str(uuid.uuid4()))
                assert (await wire.status(b,actor,row['review_id']))['state']=='unknown'
                assert len(calls)==n
                b.named_change_binding=lambda _:m.identity
                replace_attachment[0]=True
                assert (await wire.status(b,actor,row['review_id']))['state']=='unknown'
                assert wire.get(b,'border',row['review_id'])['result'] is None
                assert wire.pending_result(b,row['review_id']) is None
                assert calls[n:]==['execution/named-change-result']
                n=len(calls)
                replace_attachment[0]=False
                b.named_change_result_channel=lambda _:pair.to_border
            if fault in ('off_stored','off_staged'):
                assert offline[0]
        recovered=await wire.status(b,actor,row['review_id'])
        assert recovered['state']=='verified_success'
        if switch_off:
            assert recovered==await wire.status(b,actor,row['review_id'])
            assert calls[n:]==(['execution/named-change-result'] if fault in ('off_lookup','off_rebind') else [])
            local.resource_policy(admin,{'action':'replace','revision':4,'bindings':[]})
            with pytest.raises(c.ProtectedError,match='review_not_found'):
                await wire.status(b,actor,row['review_id'])
        else:
            assert recovered==await wire.start(b,actor,req)
        assert c.decode(wire.get(b,'border',row['review_id'])['result'])==original
        assert len(fixture['puts'])==1
    asyncio.run(run())

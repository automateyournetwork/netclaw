"""A group-signed, real machine attachment and conditional HTTPS fixture across a leader change."""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import socket
import time
import uuid

import pytest

from bgp.federation import certs, exporter_tls, protected_contract as c, named_access, named_change_adapter as adapter
from bgp.federation.gait import emit_protected
from bgp.federation.ha import named_change as group
from bgp.federation.ha.admission import MemberAdmission
from bgp.federation.ha.authority import Authority
from bgp.federation.ha.border import ClusterBorderOperations
from bgp.federation.ha.config import sign_manifest,verify_manifest
from bgp.federation.ha.identity import GroupIdentity
from bgp.federation.ha.internal import MemberAttachments, accept_member, border_binding
from bgp.federation.ha.member import ClusterMemberOperations
from bgp.federation.ha.node import ClusterNode
from bgp.federation.protected_owner import write_private
from labs.ha.etcd_lab import private
from protected_support_171 import OperationPair
from test_ha_authority_179 import MemoryStore
from test_ha_contract_179 import manifest_fixture
from test_ha_group_identity_202 import OWNER,ENGINEER
from test_named_restconf_206 import DEVICE,IFACE,REF,fixture_device,install_endpoints
from test_resource_catalog_206 import inventory
from attestors_209 import second_manager


def memory_group(root):
    value, root_cert, root_key = manifest_fixture()
    value.update(identity_policy='named-local-v1')
    value['limits']['admission_ms']=9000
    ca, key = certs.create_risk_ca('ha-test')
    private(root/'transport-ca.crt',ca.encode())
    keys=[]
    for i,node in enumerate(value['nodes']):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            node['endpoints']['in2n']['port'] = sock.getsockname()[1]
        cert, priv=certs.issue_cert(ca,key,node['identity'],san=node['endpoints']['in2n']['server_name'])
        node.update(certificate=cert,key_id=c.key_id(cert))
        private(root/f'node{i}.crt',cert.encode())
        private(root/f'node{i}.key',priv.encode())
        keys.append(priv)
    m=verify_manifest(sign_manifest(value,root_key),root_cert,expected_key_id=c.key_id(root_cert))
    store=MemoryStore()
    return m,[Authority(store,m,node['node_id']) for node in m.nodes],keys,root


async def exercise(root, manifest, authorities, keys, transport, *, real=False, interrupt_send=None, lose_origin_audit=False, switch_off=False):
    with inventory(root) as (nb,_), fixture_device(root) as (origin,device):
        async with AsyncExitStack() as cleanup:
            states=[root/f'node-{i}'/'netclaw-federation' for i in range(3)]
            mstate=root/'member'/'netclaw-federation'
            member_id='risk/member'
            for state in [*states,mstate]:
                state.mkdir(mode=0o700,parents=True,exist_ok=True)
                install_endpoints(state,origin,device['ca_file'],device['device_token'],device['itsm_token'],nb,member_id)
                private(state/'resource-netbox.json',(root/'resource-netbox.json').read_bytes())
                private(state/'named-group-change.json',{'schema':1,'group':group.domain(manifest)})
                if state != mstate:   # Spec 209 FR-023: a Border node holds no ServiceNow token.
                    (state/'named-servicenow.json').unlink()
                    private(state/'named-servicenow.json',{'origin':origin})
            servers,ops=[],[]
            blocked_audit=[False]
            authorities[0].bootstrap(create=True)
            assert authorities[0].campaign()
            for i,authority in enumerate(authorities):
                node=ClusterNode(authority,private_key=keys[i],ca_file=str(transport/'transport-ca.crt'),
                                 cert_file=str(transport/f'node{i}.crt'),key_file=str(transport/f'node{i}.key'))
                def audit(event,rec,s=states[i]):
                    if blocked_audit[0] and event=='protected_named_change_result':
                        raise c.ProtectedError('audit_unavailable',503)
                    return emit_protected(event,record=rec,gait_dir=s.parent/'n2n/gait')
                service=ClusterBorderOperations(node,state_dir=states[i],member_channels={},audit_writer=audit)
                service.owner=GroupIdentity(authority,service.identity['installation_id'],current=lambda:None,state_dir=states[i])
                service.named_state_dir,service.named_launch_opt_in=states[i],True
                ops.append(service)
            local=ops[0].owner
            admin=local.bootstrap('manager','Manager',OWNER)
            admin=local.authenticate('manager',OWNER)['cookie']
            local.resource_policy(admin,{'action':'seed','revision':0})
            grants=[]
            second=second_manager(local,admin,OWNER)   # FR-031: a different manager vouches for the approver
            for name,role,actions in [('engineer','Engineer',['prepare','execute']),('reviewer','Approver',['approve'])]:
                account=local.administer(admin,'add',name=name,display=name,password=ENGINEER)
                local.attest_person(second if name=='reviewer' else admin,name,str(uuid.uuid4()))
                grants.append({'subject':{'account':account['subject']},'role':role,'effect':'allow','actions':actions,
                               'scope':{'device':[DEVICE],'other':'*'},'from_ms':0,'until_ms':2**53-1})
            local.resource_policy(admin,{'action':'replace','revision':3,'bindings':grants})
            private(mstate/'named-change-policy.json',{'schema':2,'group':group.domain(manifest),'bindings':[grants[0]]})
            actor=local.authenticate('engineer',ENGINEER)
            reviewer=ops[2].owner.authenticate('reviewer',ENGINEER)
            pair=OperationPair(root/'machine-sqlite')
            machine=pair.member
            member_cert,member_key=certs.create_self_signed('qualified-machine')
            binding={'installation_id':str(uuid.uuid4()),'member_id':member_id,'key_id':c.key_id(member_cert),
                     'enrollment_generation':str(uuid.uuid4())}
            machine.identity,machine.manifest,machine.named_state_dir=binding,manifest,mstate
            machine.named_launch_opt_in,machine.current=True,lambda:None
            machine.audit_writer=lambda event,rec:emit_protected(event,record=rec,gait_dir=mstate.parent/'n2n/gait')
            machine.now=lambda:int(time.time()*1000)
            machine.signer=lambda schema,p:c.sign(schema,p,member_key)
            machine._channel=ClusterMemberOperations._channel.__get__(machine)
            machine._trust=lambda border:member_cert if border==binding else next(n['certificate'] for n in manifest.nodes
                                                if border_binding(manifest,n['node_id'])==border)
            ops[0].node.ledger.enroll_member(binding,member_cert)
            async def current():
                pass
            audit_lost=[False]
            result_reads=[]
            async def result(ch,request):
                result_reads.append(ch.cluster_node_id)
                if audit_lost[0]:
                    raise RuntimeError('simulated withheld original')
                return group.member_result(machine,ch,request)
            async def submit(ch,request):
                reply=await group.member_apply(machine,ch,request)
                if audit_lost[0]:
                    raise RuntimeError('simulated lost response')
                return reply
            at=MemberAttachments(manifest,binding,member_key,ca_file=transport/'transport-ca.crt',current=current,
                                 handlers={'execution/named-group-change':submit,'execution/named-group-change-result':result})
            machine.attachments=at
            machine.journal=MemberAdmission(mstate/'journal',manifest,binding,contact_epoch=at.contact_epoch)
            cleanup.push_async_callback(at.close)
            for i,s in enumerate(ops):
                async def accept(reader,writer,s=s):
                    async def permit(ch,p):
                        if p['stage']=='send' and interrupt_send=='election':
                            await authorities[0].stop_renewal()
                            if authorities[0].lease_id:
                                authorities[0].store.revoke_lease(authorities[0].lease_id)
                            assert authorities[1].campaign()
                        elif p['stage']=='send' and interrupt_send=='withdraw':
                            local.resource_policy(admin,{'action':'replace','revision':4,'bindings':[]})
                        return await group.origin_permit(s,ch,p)
                    return await accept_member(s.node,reader,writer,handlers={'execution/named-group-change-permit':permit},
                                 on_authenticated=lambda ch:s.member_channels.update({member_id:ch}))
                server=await exporter_tls.start_server(accept,'127.0.0.1',manifest.nodes[i]['endpoints']['in2n']['port'],
                          cert_file=transport/f'node{i}.crt',key_file=transport/f'node{i}.key',close_clients=True)
                async def close_server(s):
                    s.close()
                    await s.wait_closed()
                cleanup.push_async_callback(close_server,server)
                await at.connect(s.node.node_id)
            async def access(service,session,body):
                return await named_access.handle_access(service,{'cookie':session['cookie'],'csrf_token':session['csrf_token'],
                                                                'request':body})
            async def open_review(after,revision):
                captured=adapter.capture_description(mstate,member_id,DEVICE,IFACE,after)
                template={**captured,'member':member_id,'tool':adapter.TOOL,'command_template':adapter.TEMPLATE,
                          'inventory_instance':'warehouse','inventory_origin':nb,'devices':[1],
                          'change_ref':REF,'expires_ms':int(time.time()*1000)+300000}
                local.publish_catalog(admin,'intent',template,revision)
                row=await access(ops[0],actor,{'action':'prepare','plan_id':'intent','client_nonce':'req'+str(revision)})
                view=await access(ops[2],reviewer,{'action':'review','review_id':row['review_id']})
                decision={k:view[k] for k in ('review_id','revision','confirmation','digest')}
                await access(ops[2],reviewer,dict(decision,action='decide',decision='approve'))
                return {k:row[k] for k in ('review_id','revision','digest')}
            if real:
                await authorities[0].start_renewal()
                cleanup.push_async_callback(authorities[0].stop_renewal)
            first=await open_review('forward change',0)
            if interrupt_send:
                try:
                    stopped=await access(ops[0],actor,dict(first,action='execute'))
                except c.ProtectedError:
                    assert interrupt_send=='withdraw'
                else:
                    assert stopped['state'] in ('refused','unknown')
                assert device['puts']==[] and device['value']=='original'
                return {'blocked':interrupt_send,'put_count':0}
            first_result=await access(ops[0],actor,dict(first,action='execute'))
            assert first_result['state']=='verified_success',first_result
            assert device['value']=='forward change' and len(device['puts'])==1
            # A stale/historical signer cannot get a new epoch-bound permit after election.
            second=await open_review('original',1)
            blocked_audit[0]=lose_origin_audit
            audit_lost[0]=not lose_origin_audit
            lost=await access(ops[0],actor,dict(second,action='execute'))
            assert lost['state']=='unknown' and len(device['puts'])==2 and device['value']=='original',lost
            await authorities[0].stop_renewal()
            if authorities[0].lease_id:
                authorities[0].store.revoke_lease(authorities[0].lease_id)
            assert authorities[1].campaign()
            recovered_actor=ops[1].owner.authenticate('engineer',ENGINEER)
            with pytest.raises(c.ProtectedError):
                await access(ops[1],actor,{'action':'execute_status','review_id':second['review_id']})
            audit_lost[0]=False
            if lose_origin_audit:
                staged=group._fetch(ops[1].owner,second['review_id'])
                assert staged['received_result']['payload']['state']=='verified_success' and staged['result'] is None
                assert ops[1].owner.named_review(recovered_actor['cookie'],{'action':'status','review_id':second['review_id']})['state']=='possibly_sent'
                blocked_audit[0]=False
                await at.channels[ops[1].node.node_id].close()
            read_count=len(result_reads)
            if switch_off:
                for service in [*ops,machine]:
                    service.named_launch_opt_in=False
                    (service.named_state_dir/'named-group-change.json').unlink()
                    (service.named_state_dir/'named-servicenow.json').unlink()
                    assert group.recovery_available(service,service.role) and not group.available(service,service.role)
                with pytest.raises(c.ProtectedError,match='method_refused'):
                    await access(ops[1],recovered_actor,dict(second,action='execute'))
                with pytest.raises(c.ProtectedError,match='method_refused'):
                    await group.member_apply(machine,None,{})
                with pytest.raises(c.ProtectedError,match='method_refused'):
                    await group.origin_permit(ops[1],None,{})
                # The historical original already settled by its issuer is readable on the successor.
                assert first_result==await access(ops[1],recovered_actor,{'action':'execute_status','review_id':first['review_id']})
                with pytest.raises(c.ProtectedError,match='review_not_found'):
                    await access(ops[1],recovered_actor,{'action':'execute_status','review_id':str(uuid.uuid4())})
                assert len(result_reads)==read_count
                if not lose_origin_audit:
                    serving_channel=ops[1].member_channels.pop(member_id)
                    try:
                        assert (await access(ops[1],recovered_actor,{'action':'execute_status','review_id':second['review_id']}))['state']=='unknown'
                        assert len(result_reads)==read_count
                    finally:
                        ops[1].member_channels[member_id]=serving_channel
            recovered=await access(ops[1],recovered_actor,{'action':'execute_status','review_id':second['review_id']})
            assert recovered['state']=='verified_success' and len(device['puts'])==2,recovered
            original=group._fetch(ops[1].owner,second['review_id'])
            old_authority=group._FencedIssuer(ops[0],original['assertion']['payload'])
            with pytest.raises(c.ProtectedError,match='change_leader_changed'):
                old_authority._snapshot(set())
            if switch_off:
                assert result_reads[read_count:]==([] if lose_origin_audit else [ops[1].node.node_id])
                ops[0].owner.resource_policy(admin,{'action':'replace','revision':4,'bindings':[]})
                with pytest.raises(c.ProtectedError,match='review_not_found'):
                    await access(ops[1],recovered_actor,{'action':'execute_status','review_id':second['review_id']})
            else:
                assert (await access(ops[1],recovered_actor,dict(second,action='execute')))==recovered
            assert len(device['puts'])==2
            return {'group':group.domain(manifest),'attachments':len(at.channels),'staged_recovery_with_member_offline':lose_origin_audit,'original':first_result,
                    'before_failover':lost,'recovered':recovered,'put_count':len(device['puts']),'switch_off':switch_off,
                    'successor_result_reads':len(result_reads)-read_count,
                    'original_assertion_sha256':c.sha256(original['assertion']),'machine_result_sha256':c.sha256(original['result'])}


def test_group_conditional_write_and_recovery(tmp_path,monkeypatch):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    tmp_path.chmod(0o700)
    result=asyncio.run(exercise(tmp_path,*memory_group(tmp_path)))
    assert result['attachments']==3


@pytest.mark.parametrize('fault',['election','withdraw'])
def test_authority_loss_during_final_handoff(tmp_path,monkeypatch,fault):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    tmp_path.chmod(0o700)
    assert asyncio.run(exercise(tmp_path,*memory_group(tmp_path),interrupt_send=fault))=={'blocked':fault,'put_count':0}


def test_group_stages_result_before_border_audit_and_recovers_without_member(tmp_path,monkeypatch):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    tmp_path.chmod(0o700)
    receipt=asyncio.run(exercise(tmp_path,*memory_group(tmp_path),lose_origin_audit=True))
    assert receipt['staged_recovery_with_member_offline'] and receipt['put_count']==2


@pytest.mark.parametrize('staged',[False,True])
def test_switch_off_only_recovers_exact_original_on_successor(tmp_path,monkeypatch,staged):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    tmp_path.chmod(0o700)
    receipt=asyncio.run(exercise(tmp_path,*memory_group(tmp_path),switch_off=True,lose_origin_audit=staged))
    assert receipt['put_count']==2 and receipt['switch_off']

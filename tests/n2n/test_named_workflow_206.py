"""Real named Border/member decision path, isolated synthetic native effect counter."""
import asyncio
import copy
import pytest

from bgp.federation import named_workflow as flow
from bgp.federation.protected_contract import ProtectedError, sha256
from test_named_delegation_206 import system as system  # pytest's isolated TLS identity and native admission fixture
from test_ha_group_identity_202 import OWNER


@pytest.fixture
def workflow(system):
    p=system
    accounts=p.owner.local
    p.admin=accounts.authenticate('operator-admin',OWNER)['cookie']
    direct=accounts.resource_policy(p.admin,{'action':'read'})['bindings'][0]
    p.workflow_grants=[direct,dict(direct,scope=dict(direct['scope'],workflow=[flow.NAME]))]
    accounts.resource_policy(p.admin,{'action':'replace','revision':2,'bindings':p.workflow_grants})
    first=p.catalog_entry['tools'][0]
    alternate={'cidr':'198.51.100.0/28'}
    p.catalog_entry['tools'].append(dict(first, arguments=alternate,arguments_sha256=sha256(alternate)))
    mid=p.member.identity['member_id']
    req={'action':'workflow','workflow':flow.NAME,'client_nonce':'original-workflow',
          'steps':[{'member_id':mid, 'cidr':first['arguments']['cidr']},{'member_id':mid,**alternate}]}
    return p,req


def test_complete_declared_read_and_spent_reconnect(workflow):
    p,req=workflow
    first=asyncio.run(flow.handle(p.border,p.auth,req))
    assert first['state']=='succeeded'
    signed_ref=p.packet['assertion']['payload']['workflow']
    assert signed_ref['parent']==first['operation_id'] and signed_ref['ordinal']==1 and signed_ref['workflow']==flow.NAME
    ids=[child['operation_id'] for child in first['children']]
    assert len(set(ids))==2 and p.effects==ids and first['operation_id'] not in ids
    original=asyncio.run(flow.handle(p.border,p.auth,{'action':'workflow_status','client_nonce':req['client_nonce']}))
    assert first==original==asyncio.run(flow.handle(p.border,p.auth,req))
    assert p.effects==ids
    with pytest.raises(ProtectedError,match='client_nonce_conflict'):
        asyncio.run(flow.handle(p.border,p.auth,dict(req,steps=req['steps'][::-1])))


def test_disabling_execution_retains_only_original_workflow(workflow, monkeypatch):
    pair, request = workflow
    original = asyncio.run(flow.handle(pair.border, pair.auth, request))
    calls = list(pair.effects)
    monkeypatch.delenv('NETCLAW_R17_NAMED_EXECUTION')
    lookup = {'action': 'workflow_status', 'client_nonce': request['client_nonce']}
    assert asyncio.run(flow.handle(pair.border, pair.auth, lookup)) == original
    with pytest.raises(ProtectedError, match='method_refused'):
        asyncio.run(flow.handle(pair.border, pair.auth, dict(request, client_nonce='after-disable')))
    with pytest.raises(ProtectedError, match='operation_not_found'):
        asyncio.run(flow.handle(pair.border, pair.auth, dict(lookup, client_nonce='absent')))
    assert pair.effects == calls


@pytest.mark.parametrize('fault',['mixed_scope','undeclared_tool','missing_member_profile','no_workflow_grant'])
def test_complete_plan_precedes_first_start(workflow,fault):
    p,req=workflow
    request=copy.deepcopy(req)
    if fault=='mixed_scope':
        request['steps'][1]['member_id']='outside-scope'
    elif fault=='undeclared_tool':
        request['steps'][1]['tool']='other'
    elif fault=='missing_member_profile':
        request['steps'][1]['cidr']='203.0.113.0/29'
    else:
        p.owner.local.resource_policy(p.admin,{'action':'replace','revision':3,'bindings':p.workflow_grants[:1]})
    with pytest.raises(ProtectedError):
        asyncio.run(flow.handle(p.border,p.auth,request))
    assert not p.effects


def test_withdrawal_between_children_preserves_first_and_fences_second(workflow,monkeypatch):
    p,req=workflow
    original=p.border.named_read
    async def read(command):
        result=await original(command)
        p.owner.local.resource_policy(p.admin,{'action':'replace','revision':3,'bindings':p.workflow_grants[:1]})
        return result
    monkeypatch.setattr(p.border,'named_read',read)
    with pytest.raises(ProtectedError,match='named_resource_refused'):
        asyncio.run(flow.handle(p.border,p.auth,req))
    assert len(p.effects)==1
    p.owner.local.resource_policy(p.admin,{'action':'replace','revision':4,'bindings':p.workflow_grants})
    prior=asyncio.run(flow.handle(p.border,p.auth,req))
    assert prior['state']=='refused' and [x['state'] for x in prior['children']]==['succeeded','not_started']
    assert len(p.effects)==1


def test_withdrawal_during_second_member_claim(workflow):
    p,req=workflow
    def at_claim():
        if len(p.effects)==1:
            p.owner.local.resource_policy(p.admin,{'action':'replace','revision':3,'bindings':p.workflow_grants[:1]})
    p.at_claim=at_claim
    with pytest.raises(ProtectedError):
        asyncio.run(flow.handle(p.border,p.auth,req))
    assert len(p.effects)==1


def test_lost_first_reply_reconciles_only_original(workflow):
    p,req=workflow
    p.drop_submit_reply=True
    unknown=asyncio.run(flow.handle(p.border,p.auth,req))
    assert unknown['state']=='outcome_unknown' and len(p.effects)==1
    assert [x['state'] for x in unknown['children']]==['outcome_unknown','not_started']
    prior=asyncio.run(flow.handle(p.border,p.auth,{'action':'workflow_status','client_nonce':req['client_nonce']}))
    assert [x['state'] for x in prior['children']]==['succeeded','not_started']
    assert prior['operation_id']==unknown['operation_id'] and len(p.effects)==1
    assert asyncio.run(flow.handle(p.border,p.auth,req))==prior and len(p.effects)==1


def test_concurrent_same_parent_starts_each_child_once(workflow,monkeypatch):
    p,req=workflow
    async def campaign():
        gate, entered=asyncio.Event(), asyncio.Event()
        read=p.border.named_read
        async def pause(command):
            entered.set()
            await gate.wait()
            return await read(command)
        monkeypatch.setattr(p.border,'named_read',pause)
        first=asyncio.create_task(flow.handle(p.border,p.auth,req))
        await entered.wait()
        second=await flow.handle(p.border,p.auth,req)
        assert second['state']=='outcome_unknown' and not p.effects
        gate.set()
        result=await first
        assert result['operation_id']==second['operation_id'] and len(p.effects)==2
    asyncio.run(campaign())


def test_substitution_after_complete_catalog_aborts_before_native(workflow,monkeypatch):
    p,req=workflow
    read=p.border.named_read
    async def changed(command):
        p.catalog_entry['tools'][0]['inventory_revision']='replacement-revision'
        return await read(command)
    monkeypatch.setattr(p.border,'named_read',changed)
    with pytest.raises(ProtectedError,match='workflow_changed'):
        asyncio.run(flow.handle(p.border,p.auth,req))
    assert not p.effects


def test_scoped_auditor_reads_parent_and_both_child_ids(workflow):
    p,req=workflow
    accounts=p.owner.local
    auditor=accounts.administer(p.admin,'add',name='workflowaudit',display='Reader',password=OWNER)
    who=accounts.authenticate('workflowaudit',OWNER)['cookie']
    rule=dict(p.workflow_grants[0],subject={'account':auditor['subject']},role='Auditor',actions=['audit'],
              scope={'border':[p.border.identity['installation_id']],'other':'*'})
    accounts.resource_policy(p.admin,{'action':'replace','revision':3,'bindings':p.workflow_grants+[rule]})
    result=asyncio.run(flow.handle(p.border,p.auth,req))
    page=accounts.named_review(who,{'action':'audit','from_ms':p.now-1,'to_ms':p.now+1,'limit':30})
    rows=[e for e in page['events'] if e['review_id']==result['operation_id']]
    assert {r['event'] for r in rows}=={'workflow_admitted','workflow_succeeded','workflow_status_read'}
    done=next(r for r in rows if r['event']=='workflow_succeeded')
    assert done['children']==p.effects and '192.0.2.' not in str(rows)


def test_failed_final_audit_recovered_without_effect_replay(workflow,monkeypatch):
    p,req=workflow
    original=flow.event
    def unavailable(ops,row,outcome,revision,children=None):
        if outcome=='succeeded':
            raise ProtectedError('audit_unavailable',503)
        return original(ops,row,outcome,revision,children)
    monkeypatch.setattr(flow,'event',unavailable)
    with pytest.raises(ProtectedError,match='audit_unavailable'):
        asyncio.run(flow.handle(p.border,p.auth,req))
    assert len(p.effects)==2
    monkeypatch.setattr(flow,'event',original)
    recovered=asyncio.run(flow.handle(p.border,p.auth,{'action':'workflow_status','client_nonce':req['client_nonce']}))
    assert recovered['state']=='succeeded' and len(p.effects)==2


def test_typed_named_agent_request_requires_the_original_cookie_and_csrf(workflow):
    from bgp.federation.named_access import handle_access
    from test_ha_group_identity_202 import ENGINEER
    p,request=workflow
    session=p.owner.local.authenticate('reader',ENGINEER)
    args={'cookie':session['cookie'],'csrf_token':session['csrf_token'],'request':request}
    with pytest.raises(ProtectedError,match='csrf_refused'):
        asyncio.run(handle_access(p.border,dict(args,csrf_token='wrong')))
    with pytest.raises(ProtectedError):
        asyncio.run(handle_access(p.border,dict(args,request=dict(request,prompt='read delegated inventory'))))
    assert not p.effects
    result=asyncio.run(handle_access(p.border,args))
    assert result['state']=='succeeded' and len(p.effects)==2

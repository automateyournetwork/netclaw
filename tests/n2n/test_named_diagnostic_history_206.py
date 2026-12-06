"""A switched-off Border may collect only its existing signed diagnostic originals."""
import asyncio
import secrets

import pytest

from bgp.federation import named_delegation as named, protected_contract as c
from bgp.federation.ha.named_peer import KEY
from bgp.federation.ha.named_records import key, lookup
from bgp.federation.protected_owner import write_private
from bgp.federation.protected_service import OperatorBridge
from test_ha_group_identity_202 import ENGINEER, OWNER
from test_named_delegation_206 import system as system
from test_named_external_206 import external as external
from test_named_internal_206 import identity


async def access(service, session, action, **params):
    from bgp.federation.named_access import handle_access
    return await handle_access(service, {'cookie':session['cookie'], 'csrf_token':session['csrf_token'],
                                         'request':dict(params,action=action)})


@pytest.mark.asyncio
async def test_standalone_bridge_off_collects_only_its_authorized_original(system, tmp_path):
    p = system
    token = secrets.token_urlsafe(32)
    write_private(tmp_path/'protected-operator.env', ('NETCLAW_PROTECTED_OPERATOR_TOKEN='+token+'\n').encode())
    bridge = OperatorBridge(p.border,tmp_path,p.border.identity['installation_id'])
    port = await bridge.start()
    session = p.owner.local.authenticate('reader',ENGINEER)
    async def post(action, params=None, who=session):
        r,w = await asyncio.open_connection('127.0.0.1',port)
        payload = c.encode({'method':'owner.access','params':{
            'request':dict(params or {},action=action),'csrf_token':who['csrf_token'],'cookie':who['cookie']}})
        w.write((f'POST /operator HTTP/1.1\r\nContent-Type: application/json\r\nAuthorization: Bearer {token}\r\n'
                 f'Content-Length: {len(payload)}\r\n\r\n').encode()+payload)
        await w.drain()
        raw=await r.read()
        w.close()
        await w.wait_closed()
        return c.decode(raw.split(b'\r\n\r\n',1)[1])
    try:
        status = {'client_nonce':p.request['client_nonce']}
        req = {k:v for k,v in p.request.items() if k!='auth_context'}
        p.border.named_launch_opt_in = False
        assert not {'diagnose','diagnose_status'} & set((await post('capabilities'))['result']['actions'])
        assert (await post('diagnose_status',status))['error']['code']=='operation_not_found'
        with p.border.store.connection() as db:
            assert not named.standalone_table_exists(db)
        p.border.named_launch_opt_in = True
        p.drop_submit_reply = True
        original = (await post('diagnose',req))['result']
        assert original['state']=='outcome_unknown'
        p.border.named_launch_opt_in = p.member.named_launch_opt_in = False
        actions = (await post('capabilities'))['result']['actions']
        assert 'diagnose_status' in actions and 'diagnose' not in actions
        assert (await post('diagnose',req))['error']['code']=='method_refused'
        assert (await post('diagnose_status',status))['result']==original
        p.member.named_launch_opt_in = True
        recovered = (await post('diagnose_status',status))['result']
        assert recovered['state']=='succeeded' and recovered['operation_id']==original['operation_id']
        assert (await post('diagnose_status',status,p.owner.local.authenticate('operator-admin',OWNER)))['error']['code']=='operation_not_found'
        p.withdraw_user()
        assert (await post('diagnose_status',status))['error']['code']=='named_resource_refused'
        assert p.effects==[original['operation_id']]
    finally:
        await bridge.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('across', [False,True],ids=['same-group','external-peer'])
async def test_group_original_after_switch_off_preserves_unknown_and_fences_claims(external, across):
    x = external
    if across:
        ops, remote = x.a.ops, x.b.ops
        user = ops.owner.authenticate('origin-operator',ENGINEER)
        plan, ref = dict(x.params), dict(x.status)
        start_action, status_action = 'peer_diagnose','peer_diagnose_status'
    else:
        identity(x)
        ops, remote = x.b.ops, x.member
        user = ops.owner.authenticate('local_reader',ENGINEER)
        plan, ref = dict(x.group_params),dict(x.group_status)
        start_action, status_action = 'diagnose','diagnose_status'
    plan.pop('auth_context')
    ref.pop('auth_context')
    ops.named_launch_opt_in = False
    capabilities = (await access(ops,user,'capabilities'))['actions']
    assert status_action in capabilities and start_action not in capabilities
    with pytest.raises(c.ProtectedError,match='operation_not_found'):
        await access(ops,user,status_action,**ref)
    if across:
        assert await lookup(ops.owner,KEY) is None
    ops.named_launch_opt_in = True
    x.loss = True
    before = await access(ops,user,start_action,**plan)
    assert before['state']=='outcome_unknown'
    ops.named_launch_opt_in = remote.named_launch_opt_in = False
    with pytest.raises(c.ProtectedError,match='method_refused'):
        await access(ops,user,start_action,**plan)
    assert await access(ops,user,status_action,**ref)==before
    remote.named_launch_opt_in=True
    old = await access(ops,user,status_action,**ref)
    assert old['state']=='succeeded' and old['operation_id']==before['operation_id']
    row = await lookup(ops.owner,key('origin' if across else 'group',old['operation_id']))
    cert = row['member_certificate' if across else 'certificate']
    assert c.verify(row['result'],cert,named.RESULT)['operation_id']==old['operation_id']
    assert row['confirmation']
    if across: x.withdraw()
    else: x.withdraw_group()
    with pytest.raises(c.ProtectedError,match='named_resource_refused'):
        await access(ops,user,status_action,**ref)
    assert x.effects==[old['operation_id']]


@pytest.mark.asyncio
async def test_standalone_switch_off_before_claim_has_no_tool_effect(system):
    p = system
    p.at_claim = lambda: setattr(p.border,'named_launch_opt_in',False)
    original = await p.border.named_read(p.request)
    assert original['state']=='refused' and not p.effects
    recovered = await p.border.named_read_status({k:p.request[k] for k in ('auth_context','client_nonce')})
    assert recovered==original


@pytest.mark.asyncio
@pytest.mark.parametrize('across',[False,True],ids=['same-group','external-peer'])
async def test_group_switch_off_before_claim_has_no_tool_effect(external, across):
    x = external
    if across:
        ops, method, params = x.a.ops, x.a.ops.named_peer_diagnose, x.params
    else:
        identity(x)
        ops, method, params = x.b.ops, x.b.ops.named_read, x.group_params
    x.at_spend = lambda: setattr(ops,'named_launch_opt_in',False)
    reply = await method(params)
    assert reply['state'] in ('refused','outcome_unknown') and not x.effects

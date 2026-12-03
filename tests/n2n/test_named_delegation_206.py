"""Real signed Border/member messages, local user and peer policies. Synthetic tool handoff."""
import asyncio
import copy

import pytest

from protected_support_171 import OperationPair
from bgp.federation import named_delegation as named
from bgp.federation.ha.effect import scope
from bgp.federation.manager import FederationManager
from bgp.federation.authorization import Authorizer
from bgp.federation.protected_contract import ProtectedError, sha256
from test_ha_group_identity_202 import OWNER, ENGINEER


@pytest.fixture
def system(tmp_path, monkeypatch):
    pair = OperationPair(tmp_path)
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION', '1')
    pair.member.named_launch_opt_in = pair.border.named_launch_opt_in = True
    local = pair.owner.local
    local.bootstrap('operator-admin', 'Admin', OWNER, legacy_ticket=pair.owner.ticket())
    admin = local.authenticate('operator-admin', OWNER)['cookie']
    local.resource_policy(admin, {'action': 'seed', 'revision': 0})
    user = local.administer(admin, 'add', name='reader', display='Named Reader', password=ENGINEER)
    state = local.authenticate('reader', ENGINEER)
    pair.auth = {key: state[key] for key in ('principal', 'auth_generation', 'session_hash')}
    pair.scope = named.scope(pair.border.identity['installation_id'], pair.member.identity['member_id'])
    grant = {'subject': {'account': user['subject']}, 'role':'Viewer', 'effect':'allow', 'actions':['diagnose'],
             'scope': dict(pair.scope[0], other='none'), 'from_ms': pair.now - 1, 'until_ms': pair.now + 600000}
    local.resource_policy(admin, {'action':'replace','revision':1,'bindings':[grant]})
    pair.withdraw_user = lambda: local.resource_policy(admin, {'action':'replace','revision':2,'bindings':[]})
    pair.member.named_peer_authorizer = Authorizer(FederationManager(base_dir=tmp_path/'peer-policy'))
    authz = pair.member.named_peer_authorizer
    authz.classify('tool', named.PEER_TOOL, 'read')
    authz.grant(pair.member.identity['member_id'], 'tool', named.PEER_TOOL, access_class='read')
    pair.withdraw_peer = lambda: authz.revoke(authz.list_grants()[0]['id'])
    args = {'cidr':'192.0.2.0/28'}
    pair.request = {'auth_context':pair.auth, 'client_nonce':'fixture-nonce',
                    'member_id':pair.member.identity['member_id'], 'tool':named.TOOL, 'arguments':args}
    pair.catalog_entry['tools'][0].update(tool=named.TOOL, arguments=args, arguments_sha256=sha256(args))
    pair.packet = None
    pair.at_claim = pair.at_pipe = lambda: None

    async def transport(member, method, params):
        if method == 'execution/named-catalog':
            return await pair.member.named_catalog(pair.to_member, params)
        if method == 'execution/named-ack':
            return await pair.member.named_ack(pair.to_member,params)
        if method == 'execution/named-result':
            return await pair.member.named_result(pair.to_member, params)
        assert method == 'execution/named-submit'
        pair.packet = copy.deepcopy(params)
        signed = await pair.member.named_submit(pair.to_member, params)
        if pair.drop_submit_reply:
            raise ConnectionError()
        return signed

    async def claim(method, params):
        assert method == 'execution/named-claim'
        pair.at_claim()
        return await pair.border.named_claim(pair.to_border, params)

    async def fixture_native(_, packet, admission):
        async def invoke():
            pair.at_pipe()
            scope('tool').handoff('tool')
            pair.effects.append(packet['operation_id'])
            return {'cidr': packet['tool_call']['arguments']['cidr']}
        return await admission(invoke)

    pair.border.transport, pair.to_member.call = transport, claim
    monkeypatch.setattr(named, 'native_read', fixture_native)
    return pair


def test_named_operation_is_signed_scoped_and_spent(system):
    pair = system
    result = asyncio.run(pair.border.named_read(pair.request))
    assert result['state'] == 'succeeded'
    assert result['output'] == pair.request['arguments']
    assert asyncio.run(pair.border.named_read(pair.request)) == result
    assert pair.effects == [result['operation_id']]
    with pair.border.store.connection() as db:
        row = db.execute("SELECT acceptance,confirmation FROM named_read_ack WHERE side='border'").fetchone()
        named.check_confirm(named.c.decode(row['confirmation']),pair.member_signer['cert_pem'],named.c.decode(row['acceptance']))
    assert 'display_name' not in str(pair.packet) and 'session_hash' not in str(pair.packet)
    reply = asyncio.run(pair.member.named_submit(pair.to_member, pair.packet))
    assert reply['payload']['operation_id'] == result['operation_id']
    assert pair.effects == [result['operation_id']]


@pytest.mark.parametrize('fault', ('peer-withdraw', 'user-withdraw', 'expired', 'member-off', 'legacy'))
def test_refusal_at_effect_and_disabled_paths(system, fault):
    pair = system
    if fault == 'peer-withdraw':
        pair.at_pipe = pair.withdraw_peer
    elif fault == 'user-withdraw':
        pair.at_claim = pair.withdraw_user
    elif fault == 'expired':
        pair.at_pipe = lambda: setattr(pair, 'now', pair.now + named.CLAIM_MS)
    elif fault == 'member-off':
        pair.member.named_launch_opt_in = False
    else:
        pair.request['tool'] = 'unknown'
    try:
        result = asyncio.run(pair.border.named_read(pair.request))
    except ProtectedError:
        pass
    else:
        assert result['state'] == 'refused'
    assert pair.effects == []


def test_lost_response_preserves_reference_and_zero_additional_effects(system):
    pair = system
    pair.drop_submit_reply = True
    result = asyncio.run(pair.border.named_read(pair.request))
    assert result['state'] == 'outcome_unknown'
    assert asyncio.run(pair.border.named_read(pair.request)) == result
    assert pair.effects == [result['operation_id']]
    with pytest.raises(ProtectedError, match='client_nonce_conflict'):
        asyncio.run(pair.border.named_read(dict(pair.request, arguments={'cidr':'192.0.2.0/27'})))
    assert len(pair.effects) == 1

    recovered = asyncio.run(pair.border.named_read_status({'auth_context':pair.auth,
                                                           'client_nonce':pair.request['client_nonce']}))
    assert recovered['operation_id'] == result['operation_id']
    assert recovered['state'] == 'succeeded'
    assert len(pair.effects) == 1


def test_scoped_auditor_reconstructs_diagnostic_without_raw_arguments(system, tmp_path):
    from bgp.federation.local_audit_delivery import flush
    from bgp.federation.gait import named_head, TRAIL_FILE
    p = system
    accounts = p.owner.local
    admin = accounts.authenticate('operator-admin',OWNER)['cookie']
    rule = accounts.resource_policy(admin,{'action':'read'})['bindings'][0]
    reviewer = accounts.administer(admin,'add',name='auditreader',display='Auditor',password=ENGINEER,admin=False)
    audit_cookie = accounts.authenticate('auditreader',ENGINEER)['cookie']
    audit_rule = dict(rule, role='Auditor',actions=['audit'], subject={'account':reviewer['subject']},
                      scope={'border':[p.border.identity['installation_id']], 'other':'*'})
    accounts.resource_policy(admin,{'action':'replace','revision':2,'bindings':[rule,audit_rule]})
    with pytest.raises(ProtectedError,match='named_effect_unavailable'):
        asyncio.run(p.border.named_read(dict(p.request,tool='canary-secret-command', member_id='canary-target')))
    result = asyncio.run(p.border.named_read(p.request))
    assert result['state'] == 'succeeded'
    query = {'action':'audit','from_ms':p.now-1,'to_ms':p.now+1,'limit':32}
    events = accounts.named_review(audit_cookie,query)['events']
    original = [e for e in events if e['review_id']==result['operation_id']]
    assert [e['event'] for e in reversed(original)] == [
        'diagnostic_requested','diagnostic_admitted','diagnostic_succeeded','diagnostic_status_read']
    assert [e['summary'] for e in events if e['event']=='diagnostic_refused'] == ['unclassified']
    home=tmp_path/'archive'
    while flush(p.owner,admin,home)['pending']: pass
    trail=(home/'n2n/gait'/TRAIL_FILE).read_text()
    assert '192.0.2.0/28' not in trail and 'canary-secret-command' not in trail and 'canary-target' not in trail
    with p.owner.locked() as db:
        generation=p.owner._meta(db)['generation']
    assert named_head(home/'n2n/gait',[p.owner.installation_id,generation])['sequence'] >= len(events)


def test_required_audit_failure_before_send_and_after_result(system, monkeypatch):
    pair=system
    original=pair.owner.local.named_diagnostic_event
    failing={'event':'requested'}
    def unavailable(*args):
        if args[6] == failing['event']:
            raise ProtectedError('named_audit_unavailable',503)
        return original(*args)
    monkeypatch.setattr(pair.owner.local, 'named_diagnostic_event', unavailable)
    with pytest.raises(ProtectedError, match='named_audit_unavailable'):
        asyncio.run(pair.border.named_read(pair.request))
    assert not pair.effects
    assert asyncio.run(pair.border.named_read(pair.request))['state']=='refused'
    failing['event']='succeeded'
    req=dict(pair.request,client_nonce='second-request')
    unknown=asyncio.run(pair.border.named_read(req))
    assert unknown['state']=='outcome_unknown' and pair.effects==[unknown['operation_id']]
    failing['event']=None
    actual=asyncio.run(pair.border.named_read_status({'auth_context':pair.auth,'client_nonce':'second-request'}))
    assert actual['state']=='succeeded' and pair.effects==[actual['operation_id']]


def test_withdrawal_during_gait_before_origin_claim_is_committed(system,monkeypatch):
    pair=system
    original=pair.border.audit_writer
    def withdraw(event, record):
        receipt=original(event,record)
        if event=='protected_named_claim':
            pair.withdraw_user()
        return receipt
    monkeypatch.setattr(pair.border,'audit_writer',withdraw)
    with pytest.raises(ProtectedError,match='named_resource_refused'):
        asyncio.run(pair.border.named_read(pair.request))
    assert not pair.effects


@pytest.mark.parametrize('fault', ['none', 'different_call', 'ambiguous', 'mixed_schema'])
def test_exact_profile_selection_precedes_native_tool(tmp_path, monkeypatch, fault):
    from types import SimpleNamespace
    from bgp.federation import protected_mcp as mcp
    pair = OperationPair(tmp_path)
    call = {k:v for k,v in pair.catalog_entry['tools'][0].items() if k != 'limits'}
    call.update(tool=named.TOOL, arguments={'cidr':'192.0.2.0/28'})
    binding = {'tool':named.TOOL, 'kind':'subnet_summary','selection_sha256':call['inventory_revision'],
               'endpoint_sha256':call['endpoint_sha256']}
    profile = {'model_profile_id':'protected-model','tool_call':copy.deepcopy(call),
               'runtime':{'mcp':binding, 'state_dir':str(tmp_path)}}
    config = {'schemaVersion':1,'profiles':[profile]}
    if fault == 'different_call':
        profile['tool_call']['arguments']['cidr'] = '192.0.2.0/29'
    if fault == 'ambiguous':
        config['profiles'].append(dict(profile, model_profile_id='other-model'))
    if fault == 'mixed_schema':
        config['mcp'] = binding
    monkeypatch.setattr(mcp,'validate_binding', lambda *a,**kw:None)
    monkeypatch.setattr(mcp,'contract_digest', lambda b:call['tool_schema_sha256'])
    native_calls = []
    async def invoke(selected, arguments, directory, *, ha_required, ha_admission):
        assert ha_required and ha_admission is gate
        native_calls.append((selected,arguments))
        return {'output':{'usable_hosts':14}}
    monkeypatch.setattr(mcp,'invoke_mcp', invoke)
    gate = object()
    op = SimpleNamespace(config={'runtime':config})
    task = named.native_read(op, {'operation_id':'named-test','tool_call':call}, gate)
    if fault == 'none':
        assert asyncio.run(task) == {'usable_hosts':14}
        assert native_calls == [(binding, call['arguments'])]
    else:
        with pytest.raises(ProtectedError):
            asyncio.run(task)
        assert native_calls == []


def test_member_gait_result_outage_retains_signed_original(system,monkeypatch):
    pair = system
    writer, blocked = pair.member.audit_writer, [True]
    def gated(event, value):
        if event == 'protected_named_member_result' and blocked[0]:
            raise ProtectedError('audit_unavailable',503)
        return writer(event,value)
    monkeypatch.setattr(pair.member,'audit_writer',gated)
    result = asyncio.run(pair.border.named_read(pair.request))
    rid = result['operation_id']
    assert result['state']=='outcome_unknown' and pair.effects==[rid]
    with pair.member.store.connection() as db:
        row = db.execute("SELECT result,state FROM named_read_operation WHERE side='member' AND operation_id=?",(rid,)).fetchone()
        original = row['result']
        assert original and row['state']=='result_audit_pending'
    st = {'auth_context':pair.auth,'client_nonce':pair.request['client_nonce']}
    assert asyncio.run(pair.border.named_read_status(st))['state']=='outcome_unknown'
    blocked[0] = False
    assert asyncio.run(pair.border.named_read_status(st))['state']=='succeeded'
    with pair.member.store.connection() as db:
        row = db.execute("SELECT result,state FROM named_read_operation WHERE side='member' AND operation_id=?",(rid,)).fetchone()
        assert row['result']==original and row['state']=='succeeded'
    assert pair.effects==[rid]

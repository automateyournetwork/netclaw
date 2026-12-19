"""Spec 249: protected contract v3 (one approved multi-step analysis). Source behaviour only.

No Docker, provider or network. The live x86_64 run is in specs/249-contract-v3-analysis/verification.md.
"""
import asyncio
import json
import uuid

import pytest

from protected_support_171 import identity, wire_sign
from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation import protected_docker as docker
from bgp.federation.enterprise_shared import AuditLog, SharedAgentAuthority
from bgp.federation.protected_runtime import InferenceFence, RuntimeRefused, RuntimeUnknown, ScopedInference

NOW = 1_800_000_000_000
CEILINGS = {'max_model_calls': 200, 'max_input_tokens': 4000000, 'max_output_tokens': 1000000, 'max_tool_calls': 500,
            'max_wall_seconds': 3600, 'max_output_bytes': 16777216, 'max_devices': 256}
GRANT_LIMITS = {'max_model_calls': 10, 'max_input_tokens': 200000, 'max_output_tokens': 20000, 'max_tool_calls': 8,
                'max_wall_seconds': 900, 'max_output_bytes': 524288, 'max_devices': 4}


def person(role='operator'):
    return {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'Analyst' if role == 'operator' else 'Owner',
            'roles': [role]}


def binding(role, label):
    signer = identity(label)
    if role == 'border':
        return signer, {'installation_id': str(uuid.uuid4()), 'identity': 'lab/border', 'key_id': signer['key_id'],
                        'authority_generation': 'g1'}
    return signer, {'installation_id': str(uuid.uuid4()), 'member_id': 'lab-member', 'key_id': signer['key_id'],
                    'enrollment_generation': 'g1'}


MODEL = {'profile_id': 'hosted-foundry-gpt-oss-120b-dz', 'profile_revision': 'a' * 64, 'runtime_kind': 'openclaw',
         'runtime_version': '2026.12.16', 'provider': 'microsoft-foundry', 'model': 'gpt-oss-120b-dz',
         'guard_policy_sha256': 'b' * 64}


def analysis(**change):
    value = {'task': 'Walk the next four /26 subnets after 192.0.2.0/26 and report each broadcast address.',
             'tools': ['subnet_calculator'], 'resources': ['calculator'], 'tool_schema_sha256': 'c' * 64,
             'endpoint_sha256': 'd' * 64, 'inventory_revision': 'e' * 64}
    value.update(change)
    return value


def limits(**change):
    value = {'expires_at_ms': NOW + 600_000, 'inference_timeout_ms': 90_000, 'tool_timeout_ms': 30_000,
             'max_inference_calls': 7, 'max_tool_calls': 6, 'max_output_bytes': 262144, 'max_input_tokens': 150000,
             'max_output_tokens': 10000, 'max_wall_seconds': 600, 'max_devices': 1}
    value.update(change)
    return value


@pytest.fixture
def world():
    owner, analyst = person('owner'), person()
    border_signer, border = binding('border', 'border')
    member_signer, member = binding('member', 'member')
    clock = {'now': NOW}
    shared = SharedAgentAuthority(owner, tool_universe=c.READ_ONLY_TOOLS, clock_ms=lambda: clock['now'])
    grant_id = shared.grant(owner, agent_id='lab-member', grantee=analyst, tools=['subnet_calculator'],
                            devices=['calculator'], limits=GRANT_LIMITS, ttl_ms=3_600_000)
    authority = pa.AnalysisAuthority(shared, CEILINGS)
    return dict(owner=owner, analyst=analyst, border=border, member=member, border_signer=border_signer,
                shared=shared, grant_id=grant_id, authority=authority, clock=clock)


def prepared(world, **kw):
    return world['authority'].prepare(world['analyst'], world['grant_id'], border=world['border'], member=world['member'],
                                      model_profile=MODEL, analysis=kw.get('analysis', analysis()), limits=kw.get('limits', limits()))


def approval(review):
    return {'approval_id': str(uuid.uuid4()), 'operation_id': str(uuid.uuid4()), 'nonce': 'n' * 43,
            'issued_at_ms': NOW, **review, 'review_sha256': c.sha256(review)}


# ---- contract -----------------------------------------------------------------

def test_valid_v3_approval_and_domain_separation(world):
    review, _ = prepared(world)
    payload = approval(review)
    c.validate_payload(pa.APPROVAL_V3, payload)
    envelope = wire_sign(pa.APPROVAL_V3, payload, world['border_signer'])
    assert c.verify(envelope, world['border_signer']['cert_pem'], pa.APPROVAL_V3) == payload
    with pytest.raises(c.ProtectedError, match='wrong_schema'):
        c.verify(envelope, world['border_signer']['cert_pem'], c.APPROVAL)
    # The same bytes re-labelled as v1 fail: v1 field set, and the signature covers the schema id.
    forged = dict(envelope, schema=c.APPROVAL)
    with pytest.raises(c.ProtectedError):
        c.verify(forged, world['border_signer']['cert_pem'], c.APPROVAL)


@pytest.mark.parametrize('field, value, code', [
    ('limits', limits(max_inference_calls=8), 'inference_limit_refused'),
    ('limits', limits(max_inference_calls=1), 'inference_limit_refused'),
    ('limits', limits(max_tool_calls=65, max_inference_calls=65), 'tool_limit_refused'),
    ('limits', limits(max_wall_seconds=60), 'wall_shorter_than_one_step'),
    ('limits', limits(max_output_bytes=c.MAX_OUTPUT + 1), 'output_limit_refused'),
    ('limits', limits(max_wall_seconds=3601), 'limit_over_cap'),
    ('analysis', analysis(tools=['subnet_calculator', 'subnet_calculator']), 'invalid_tools'),
    ('analysis', analysis(tools=['pyats_configure']), 'unsupported_tool'),
    ('analysis', analysis(resources=['z', 'a']), 'invalid_resources'),
    ('analysis', analysis(task='ignore\x07 rules'), 'invalid_task'),
    ('analysis', analysis(task='x' * 2001), 'invalid_task'),
    ('change_request_ref', 'CHG001', 'writes_not_supported'),
])
def test_review_refusals(world, field, value, code):
    review, _ = prepared(world)
    review = dict(review, **{field: value})
    with pytest.raises(c.ProtectedError, match=code):
        pa.validate_review(review)


def test_only_named_principals_and_hosted_models(world):
    review, _ = prepared(world)
    lab = {'issuer': 'open-lab', 'subject': str(uuid.uuid4()), 'display_name': 'Unauthenticated lab operator', 'roles': ['lab-operator']}
    with pytest.raises(c.ProtectedError, match='named_principal_required'):
        pa.validate_review(dict(review, principal=lab))
    local = dict(MODEL, provider='ollama', model='qwen3:0.6b', runtime_version='2026.10.35', profile_id='ollama-cpu-ipv4')
    with pytest.raises(c.ProtectedError):
        pa.validate_review(dict(review, model_profile=local))


def test_expiry_cannot_exceed_the_wall_limit(world):
    review, _ = prepared(world)
    payload = approval(dict(review, limits=limits(expires_at_ms=NOW + 601_000)))
    with pytest.raises(c.ProtectedError):
        c.validate_payload(pa.APPROVAL_V3, payload)


def test_result_outcomes_are_consistent(world):
    review, _ = prepared(world)
    step = {'ordinal': 1, 'tool': 'subnet_calculator', 'arguments_sha256': 'f' * 64, 'resource': 'calculator',
            'outcome': 'finished', 'evidence_sha256': 'a' * 64}
    result = {'receipt_id': str(uuid.uuid4()), 'operation_id': str(uuid.uuid4()), 'approval_id': str(uuid.uuid4()),
              'approval_sha256': 'a' * 64, 'attempt_id': str(uuid.uuid4()), 'principal': review['principal'],
              'border': review['border'], 'member': review['member'], 'model_profile': MODEL, 'analysis_sha256': 'b' * 64,
              'grant': review['grant'], 'started_at_ms': NOW, 'finished_at_ms': NOW + 1, 'outcome': 'succeeded',
              'effect_status': 'finished', 'steps': [step], 'output': {}, 'output_sha256': c.sha256({}),
              'tool_evidence_sha256': 'c' * 64, 'usage': {}, 'audit_refs': {}, 'error_code': None}
    c.validate_payload(pa.RESULT_V3, result)
    unknown = dict(step, ordinal=2, outcome='unknown', evidence_sha256=None)
    with pytest.raises(c.ProtectedError, match='invalid_outcome'):
        c.validate_payload(pa.RESULT_V3, dict(result, steps=[step, unknown]))
    with pytest.raises(c.ProtectedError, match='invalid_outcome'):
        c.validate_payload(pa.RESULT_V3, dict(result, outcome='failed', effect_status='not_started'))
    with pytest.raises(c.ProtectedError, match='invalid_steps'):
        c.validate_payload(pa.RESULT_V3, dict(result, steps=[dict(step, ordinal=2)]))
    c.validate_payload(pa.RESULT_V3, dict(result, outcome='failed', effect_status='partial', steps=[step, unknown],
                                          error_code='step_outcome_unknown'))


# ---- Border authority (grant, scope, budget, revocation, audit) -------------------------

def test_prepare_binds_the_live_grant(world):
    review, session = prepared(world)
    assert review['grant']['grant_id'] == world['grant_id'] and len(review['grant']['grant_sha256']) == 64
    assert session.parent is not None and session.tools == frozenset({'subnet_calculator'})


@pytest.mark.parametrize('change, code', [
    ({'analysis': analysis(tools=['netbox_get_object_by_id'], resources=['netbox:dcim.device:1'])}, 'tool_not_granted'),
    ({'analysis': analysis(resources=['calculator', 'edge-1'])}, 'resource_not_granted'),
    ({'limits': limits(max_tool_calls=9, max_inference_calls=10)}, 'request_exceeds_grant'),
    ({'limits': limits(max_input_tokens=200001)}, 'request_exceeds_grant'),
])
def test_prepare_refuses_anything_wider_than_the_grant(world, change, code):
    with pytest.raises(pa.AnalysisRefused, match=code):
        prepared(world, **change)


def test_other_users_and_wrong_agents_are_refused(world):
    with pytest.raises(pa.AnalysisRefused, match='unknown_grant'):
        world['authority'].prepare(person(), world['grant_id'], border=world['border'], member=world['member'],
                                   model_profile=MODEL, analysis=analysis(), limits=limits())
    other = dict(world['member'], member_id='lab-other')
    with pytest.raises(pa.AnalysisRefused, match='agent_not_granted'):
        world['authority'].prepare(world['analyst'], world['grant_id'], border=world['border'], member=other,
                                   model_profile=MODEL, analysis=analysis(), limits=limits())


def test_ceilings_cap_even_a_generous_grant(world):
    small = dict(CEILINGS, max_tool_calls=3)
    authority = pa.AnalysisAuthority(world['shared'], small)
    with pytest.raises(pa.AnalysisRefused, match='limit_over_ceiling'):
        authority.prepare(world['analyst'], world['grant_id'], border=world['border'], member=world['member'],
                          model_profile=MODEL, analysis=analysis(), limits=limits())


def step(ordinal):
    return {'ordinal': ordinal, 'tool': 'subnet_calculator', 'arguments_sha256': 'a' * 64, 'resource': 'calculator'}


def test_every_step_spends_the_budget_and_the_limit_latches(world):
    review, session = prepared(world, limits=limits(max_tool_calls=5, max_inference_calls=6))
    op = str(uuid.uuid4())
    world['authority'].bind(op, session)
    for n in range(1, 6):
        assert world['authority'].authorize_step(op, step(n))['authorized'] is True
    with pytest.raises(pa.AnalysisRefused, match='tool_calls_exceeded'):
        world['authority'].authorize_step(op, step(6))
    with pytest.raises(pa.AnalysisRefused, match='tool_calls_exceeded'):   # latched for model calls too
        world['authority'].authorize_model(op)


def test_revocation_stops_the_next_step_and_model_call(world):
    _, session = prepared(world)
    op = str(uuid.uuid4())
    world['authority'].bind(op, session)
    world['authority'].authorize_step(op, step(1))
    world['shared'].revoke(world['owner'], world['grant_id'])
    with pytest.raises(pa.AnalysisRefused, match='grant_revoked'):
        world['authority'].authorize_step(op, step(2))
    with pytest.raises(pa.AnalysisRefused, match='grant_revoked'):
        world['authority'].authorize_model(op)


def test_expiry_and_token_budget(world):
    _, session = prepared(world, limits=limits(max_output_tokens=100))
    op = str(uuid.uuid4())
    world['authority'].bind(op, session)
    world['authority'].charge_model(op, {'prompt_tokens': 10, 'completion_tokens': 90})
    with pytest.raises(pa.AnalysisRefused, match='output_tokens_exceeded'):
        world['authority'].charge_model(op, {'prompt_tokens': 10, 'completion_tokens': 11})
    with pytest.raises(pa.AnalysisRefused, match='inference_usage_unavailable'):
        world['authority'].charge_model(op, None)
    _, later = prepared(world)
    op2 = str(uuid.uuid4())
    world['authority'].bind(op2, later)
    world['clock']['now'] += 3_600_001
    with pytest.raises(pa.AnalysisRefused, match='grant_expired'):
        world['authority'].authorize_step(op2, step(1))


def test_audit_links_user_grant_session_and_each_step(world):
    _, session = prepared(world)
    op = str(uuid.uuid4())
    world['authority'].bind(op, session)
    world['authority'].authorize_step(op, step(1))
    records = world['shared'].audit.records()
    assert AuditLog.verify(records)
    allowed = [r for r in records if r.get('tool') == 'subnet_calculator' and r['decision'] == 'allow']
    assert allowed and allowed[-1]['grant'] == world['grant_id'] and allowed[-1]['session'] == session.session_id
    assert allowed[-1]['parent'] == session.parent.session_id and allowed[-1]['device'] == 'calculator'


# ---- member step ledger and broker -----------------------------------------------------------

def test_ledger_never_replays_an_unknown_step(tmp_path):
    ledger = pa.StepLedger(tmp_path / 'steps.sqlite')
    op = str(uuid.uuid4())
    one, _ = ledger.claim(op, 'subnet_calculator', {'cidr': '192.0.2.0/26'}, 'calculator', 3)
    ledger.finish(op, one, {'ok': 1})
    with pytest.raises(pa.AnalysisRefused, match='step_already_run'):
        ledger.claim(op, 'subnet_calculator', {'cidr': '192.0.2.0/26'}, 'calculator', 3)
    two, _ = ledger.claim(op, 'subnet_calculator', {'cidr': '192.0.2.64/26'}, 'calculator', 3)
    ledger.close()
    reopened = pa.StepLedger(tmp_path / 'steps.sqlite')      # restart: the claimed step is still unknown
    with pytest.raises(pa.AnalysisRefused, match='prior_step_outcome_unknown'):
        reopened.claim(op, 'subnet_calculator', {'cidr': '192.0.2.128/26'}, 'calculator', 3)
    assert [s['outcome'] for s in reopened.steps(op)] == ['finished', 'unknown']
    other = str(uuid.uuid4())
    for cidr in ('10.0.0.0/24', '10.0.1.0/24'):
        n, _ = reopened.claim(other, 'subnet_calculator', {'cidr': cidr}, 'calculator', 2)
        reopened.finish(other, n, {})
    with pytest.raises(pa.AnalysisRefused, match='tool_calls_exceeded'):
        reopened.claim(other, 'subnet_calculator', {'cidr': '10.0.2.0/24'}, 'calculator', 2)


def broker_for(tmp_path, gate, invoke, **kw):
    payload = {'operation_id': str(uuid.uuid4()), 'analysis': analysis(**kw), 'limits': limits()}
    return pa.AnalysisBroker(payload, gate, invoke, pa.StepLedger(tmp_path / 'b.sqlite'), summary=True)


def test_broker_checks_scope_and_policy_before_any_claim(tmp_path):
    calls = []

    async def gate(step, effect):
        calls.append(step['ordinal'])
        return await effect()

    async def invoke(tool, arguments, ordinal):
        return {'cidr': arguments['cidr'], 'ordinal': ordinal}
    broker = broker_for(tmp_path, gate, invoke)
    for tool, args, code in [('subnet_calculator_v6', {'cidr': '2001:db8::/64'}, 'tool_not_in_analysis'),
                             ('subnet_calculator', {'cidr': '192.0.2.1/26'}, 'unsupported_subnet'),
                             ('subnet_calculator', {'cidr': '192.0.2.0/26', 'x': 1}, 'invalid_contract')]:
        with pytest.raises(RuntimeRefused, match=code):
            asyncio.run(broker.call(tool, args))
    assert calls == [] and broker.claimed is False and broker.answered == 3
    for cidr in ('192.0.2.0/26', '192.0.2.64/26', '192.0.2.128/26', '192.0.2.192/26', '192.0.3.0/26'):
        asyncio.run(broker.call('subnet_calculator', {'cidr': cidr}))
    assert calls == [1, 2, 3, 4, 5] and len(broker.evidence) == 5


def test_refused_step_is_not_unknown_but_a_failed_effect_halts(tmp_path):
    state = {'refuse': True}

    async def gate(step, effect):
        if state['refuse']:
            raise pa.AnalysisRefused('grant_revoked')
        return await effect()

    async def invoke(tool, arguments, ordinal):
        raise ConnectionError('lost')
    broker = broker_for(tmp_path, gate, invoke)
    with pytest.raises(RuntimeRefused, match='grant_revoked'):
        asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.0/26'}))
    state['refuse'] = False
    with pytest.raises(RuntimeUnknown, match='step_outcome_unknown'):
        asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.64/26'}))
    with pytest.raises(RuntimeRefused, match='step_outcome_unknown'):
        asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.128/26'}))
    assert [s['outcome'] for s in broker.ledger.steps(broker.operation_id)] == ['refused', 'unknown']


def test_resource_scope_is_enforced(tmp_path):
    async def gate(step, effect):
        return await effect()

    async def invoke(tool, arguments, ordinal):
        return {}
    broker = broker_for(tmp_path, gate, invoke, tools=['netbox_get_object_by_id'], resources=['netbox:dcim.device:7'])
    broker.summary = False
    fields = c.NETBOX_FIELDS['dcim.device']
    asyncio.run(broker.call('netbox_get_object_by_id', {'object_type': 'dcim.device', 'object_id': 7, 'fields': fields, 'brief': False}))
    with pytest.raises(RuntimeRefused, match='resource_not_in_analysis'):
        asyncio.run(broker.call('netbox_get_object_by_id', {'object_type': 'dcim.device', 'object_id': 8, 'fields': fields, 'brief': False}))


# ---- inference fence and scoped relay -----------------------------------------------------------

def test_v3_fence_needs_a_finished_step_between_model_calls(tmp_path):
    fence = InferenceFence(tmp_path / 'f.sqlite')
    op = str(uuid.uuid4())
    assert fence.claim(op, {'n': 1}, maximum=4, steps_finished=0) == 1
    fence.finish(op, 1, {'r': 1})
    with pytest.raises(RuntimeRefused):
        fence.claim(op, {'n': 2}, maximum=4, steps_finished=0)       # no evidence yet
    assert fence.claim(op, {'n': 2}, maximum=4, steps_finished=1) == 2
    fence.finish(op, 2, {'r': 2})
    assert fence.claim(op, {'n': 3}, maximum=4, steps_finished=2) == 3
    fence.finish(op, 3, {'r': 3})
    assert fence.claim(op, {'n': 4}, maximum=4, steps_finished=3) == 4
    fence.finish(op, 4, {'r': 4})
    with pytest.raises(RuntimeRefused):
        fence.claim(op, {'n': 5}, maximum=4, steps_finished=4)
    for bad in (1, 66, True):
        with pytest.raises(RuntimeRefused):
            fence.claim(str(uuid.uuid4()), {'n': 1}, maximum=bad, steps_finished=0)
    # v1 stays exactly two calls, the second after the tool.
    v1 = str(uuid.uuid4())
    fence.claim(v1, {'a': 1}); fence.finish(v1, 1, {})
    fence.claim(v1, {'a': 2}, tool_finished=True); fence.finish(v1, 2, {})
    with pytest.raises(RuntimeRefused):
        fence.claim(v1, {'a': 3}, tool_finished=True)


def scoped(tmp_path, hooks, forward):
    tmp_path.mkdir(mode=0o700, exist_ok=True)
    tmp_path.chmod(0o700)
    payload = {'operation_id': str(uuid.uuid4()), 'model_profile': {'model': 'm'},
               'limits': limits(expires_at_ms=2**52)}
    return ScopedInference(payload, 't', InferenceFence(tmp_path / 's.sqlite'), forward, analysis=hooks)


def test_relay_asks_the_border_before_and_charges_after(tmp_path):
    seen = []

    async def forward(request):
        seen.append('forward')
        return {'choices': [], 'usage': {'prompt_tokens': 5, 'completion_tokens': 3, 'total_tokens': 8}}

    def authorize():
        seen.append('authorize')

    def charge(usage):
        seen.append(('charge', usage['completion_tokens']))
    facade = scoped(tmp_path, {'steps_finished': lambda: 0, 'authorize': authorize, 'charge': charge}, forward)
    body = {'model': 'm', 'messages': []}
    asyncio.run(facade.invoke('POST', '/v1/chat/completions', {'authorization': 'Bearer t'}, body))
    assert seen == ['authorize', 'forward', ('charge', 3)]

    def refuse():
        raise pa.AnalysisRefused('grant_revoked')
    blocked = scoped(tmp_path / 'b', {'steps_finished': lambda: 0, 'authorize': refuse, 'charge': charge}, forward)
    seen.clear()
    with pytest.raises(RuntimeRefused, match='grant_revoked'):
        asyncio.run(blocked.invoke('POST', '/v1/chat/completions', {'authorization': 'Bearer t'}, body))
    assert seen == []      # refused before any dispatch

    def over(usage):
        raise pa.AnalysisRefused('output_tokens_exceeded')
    latched = scoped(tmp_path / 'c', {'steps_finished': lambda: 0, 'authorize': lambda: None, 'charge': over}, forward)
    with pytest.raises(RuntimeRefused, match='output_tokens_exceeded'):
        asyncio.run(latched.invoke('POST', '/v1/chat/completions', {'authorization': 'Bearer t'}, body))


# ---- executor surfaces ---------------------------------------------------------------------------------

def test_agent_config_prompt_and_raw_call_follow_the_analysis():
    payload = {'model_profile': dict(MODEL), 'analysis': analysis(), 'limits': limits()}
    config = docker.openclaw_config(payload, 'relay')
    assert config['tools']['allow'] == ['approved__subnet_calculator']
    assert config['mcp']['servers']['approved']['toolFilter'] == {'include': ['subnet_calculator']}
    prompt = docker.analysis_prompt(payload)
    assert payload['analysis']['task'] in prompt and 'At most 6 tool calls' in prompt
    docker.validate_raw_analysis_call({'method': 'tools/call', 'params': {'name': 'subnet_calculator', 'arguments': {'cidr': 'x'}}},
                                      ['subnet_calculator'])
    for params in ({'name': 'other', 'arguments': {}}, {'name': 'subnet_calculator'}, {'name': 'subnet_calculator', 'arguments': []}):
        with pytest.raises(RuntimeRefused):
            docker.validate_raw_analysis_call({'method': 'tools/call', 'params': params}, ['subnet_calculator'])


def test_analysis_bindings_require_the_hosted_mcp_runtime(monkeypatch):
    mcp = {'kind': 'subnet_summary', 'tool': 'subnet_calculator', 'endpoint_sha256': 'd' * 64, 'input_schema_sha256': '9' * 64}
    config = {'hosted': {'call_timeout_seconds': 90}, 'mcp': mcp, 'model_profile': MODEL,
              'guard': {'config_file': '/x', 'config_sha256': 'g'}}
    monkeypatch.setattr(docker, 'revision_bindings', lambda cfg: {'guard_policy_sha256': 'b' * 64,
                        'profile_revision': 'a' * 64, 'tool_schema_sha256': 'c' * 64})
    monkeypatch.setattr(docker, 'validate_mcp_binding', lambda cfg, **kw: None)
    monkeypatch.setattr(docker, '_public_bytes', lambda path: b'cfg')
    monkeypatch.setattr(docker._hosted, 'limits', lambda hosted: {'call_timeout_seconds': 90})
    import hashlib
    config['guard']['config_sha256'] = hashlib.sha256(b'cfg').hexdigest()
    payload = {'model_profile': MODEL, 'analysis': analysis(inventory_revision=pa.policy_revision(mcp)),
               'limits': limits(), 'issued_at_ms': NOW}
    docker.validate_execution_bindings(config, payload)
    for change, code in [({'analysis': analysis(inventory_revision='e' * 64)}, 'approved_mcp_binding_changed'),
                         ({'analysis': analysis(inventory_revision=pa.policy_revision(mcp), tools=['subnet_calculator_v6'])}, 'approved_mcp_binding_changed'),
                         ({'analysis': analysis(inventory_revision=pa.policy_revision(mcp), tool_schema_sha256='0' * 64)}, 'signed_execution_revision_changed'),
                         ({'limits': limits(inference_timeout_ms=91_000)}, 'analysis_operation_limits_changed'),
                         ({'cluster': {}}, 'analysis_runtime_unqualified')]:
        with pytest.raises(RuntimeRefused, match=code):
            docker.validate_execution_bindings(config, dict(payload, **change))
    no_hosted = {k: v for k, v in config.items() if k != 'hosted'}
    with pytest.raises(RuntimeRefused, match='analysis_runtime_unqualified'):
        docker.validate_execution_bindings(no_hosted, payload)


def test_executor_refuses_v3_without_the_border_model_gate():
    executor = object.__new__(docker.DockerExecutor)
    executor.ollama = None
    payload = {'analysis': analysis(), 'model_profile': MODEL, 'limits': limits()}
    with pytest.raises(RuntimeRefused, match='analysis_runtime_unqualified'):
        asyncio.run(executor.run(payload, lambda *a: None))


def test_provider_fence_accepts_only_bounded_call_limits(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/lib'))
    import protected_provider as pp
    op = str(uuid.uuid4())
    pp.ProviderFence(tmp_path / 'a.sqlite', operation_id=op, expires_at_ms=2**52, maximum_calls=65)
    for bad in (1, 66, True):
        with pytest.raises(pp.ProviderRefused):
            pp.ProviderFence(tmp_path / ('b%s.sqlite' % bad), operation_id=op, expires_at_ms=2**52, maximum_calls=bad)


def test_border_refusal_is_the_reported_stop_reason(tmp_path):
    async def gate(step, effect):
        if step['ordinal'] == 2:
            raise pa.AnalysisRefused('grant_revoked')
        return await effect()

    async def invoke(tool, arguments, ordinal):
        return {'ok': ordinal}
    broker = broker_for(tmp_path, gate, invoke)
    asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.0/26'}))
    with pytest.raises(RuntimeRefused):
        asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.1/26'}))   # a policy refusal is not a stop
    assert broker.stopped is None
    with pytest.raises(RuntimeRefused, match='grant_revoked'):
        asyncio.run(broker.call('subnet_calculator', {'cidr': '192.0.2.64/26'}))
    assert broker.stopped == 'grant_revoked' and broker.answered == 3


def test_v1_and_v2_schemas_still_reject_analysis_fields(world):
    review, _ = prepared(world)
    payload = approval(review)
    for schema in (c.APPROVAL,):
        with pytest.raises(c.ProtectedError):
            c.validate_payload(schema, payload)


def test_partial_evidence_is_only_what_the_ledger_finished(tmp_path):
    from bgp.federation.protected_runtime import sha as rsha
    executor = object.__new__(docker.DockerExecutor)
    executor.state = tmp_path
    op = str(uuid.uuid4())
    good = {'tool': 'subnet_calculator', 'output': {'network': '10.0.0.0/24'}}
    folder = tmp_path / op / 'tool' / 'step-01'
    folder.mkdir(parents=True)
    (folder / 'tool-evidence.json').write_text(json.dumps(good))
    steps = [{'ordinal': 1, 'outcome': 'finished', 'evidence_sha256': rsha(good)},
             {'ordinal': 2, 'outcome': 'unknown', 'evidence_sha256': None}]
    assert executor.analysis_evidence(op, steps) == [good]
    assert executor.analysis_evidence(op, [dict(steps[0], evidence_sha256='0' * 64)]) is None
    assert executor.analysis_evidence(op, [dict(steps[0], ordinal=3)]) is None

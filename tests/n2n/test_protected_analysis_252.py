"""Spec 252: private memory in v3 analyses (AC12, AC17, AC20), grant-filtered discovery (AC19) and
reauthorization on context change with late results withheld (AC13).

Real Border and member services, named accounts, signatures, stores, broker and ledger (as spec 250);
memory steps go member -> Border over the per-step channel and run on the Border's namespace store.
"""
import asyncio
import json
import os
import stat
import uuid

import pytest

import test_protected_analysis_service_250 as base
from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation.protected_analysis_service import GrantStore, memory_namespace
from bgp.federation.protected_runtime import RuntimeRefused, RuntimeUnknown

MEMORY_TOOLS = ['memory_get', 'memory_put', 'subnet_calculator']
MEMORY_RESOURCES = [pa.CALCULATOR, pa.MEMORY]


class MemoryExecutor(base.AnalysisExecutor):
    """As spec 250's fixture, with a plan of (tool, arguments) and Border-run memory steps."""

    async def run(self, payload, gate, *, model_gate, memory=None):
        world, op = self.world, payload['operation_id']
        ledger = pa.StepLedger(self.state / 'steps.sqlite')
        outputs = []

        async def invoke(tool, arguments, ordinal):
            if tool in pa.PERSONAL_TOOLS:
                if memory is None:
                    raise RuntimeRefused('memory_unavailable')
                return await memory(tool, arguments, ordinal)
            world.reads.append((op, arguments['cidr']))
            return {'output': {'network': arguments['cidr']}, 'ordinal': ordinal}
        broker = pa.AnalysisBroker(payload, gate, invoke, ledger, summary=True)
        plan = world.plans.get(payload['principal']['subject'], [('subnet_calculator', {'cidr': '10.20.0.0/24'})])
        try:
            for index, (tool, arguments) in enumerate(plan, 1):
                await model_gate.authorize()
                await model_gate.charge(world.usage)
                if world.before_step:
                    await world.before_step(op, index)
                try:
                    outputs.append(await broker.call(tool, arguments))
                except RuntimeRefused as exc:
                    outputs.append({'refused': exc.code})
                    if broker.stopped or broker.halted:
                        break
                await asyncio.sleep(0)
            if broker.halted:
                raise RuntimeUnknown('step_outcome_unknown')
            if broker.stopped:
                raise RuntimeRefused(broker.stopped)
            await model_gate.authorize()
            await model_gate.charge(world.usage)
        except RuntimeRefused as exc:
            raise RuntimeRefused(broker.stopped or exc.code) from None
        finally:
            steps = ledger.steps(op)
            ledger.close()
        return {'output': {'steps': steps, 'model_answer': json.dumps(outputs, sort_keys=True)}, 'tool_evidence': broker.evidence,
                'steps': steps, 'usage': {'inference_calls': len(plan) + 1, 'tool_calls': len(steps)},
                'effective_model_profile': payload['model_profile']}


class World(base.World):
    def __init__(self, tmp_path):
        super().__init__(tmp_path)
        self.pair.member.executor = MemoryExecutor(self, tmp_path / 'executor-252')

    def wire(self):
        super().wire()
        p = self.pair

        async def to_border(method, params):
            await asyncio.sleep(0)
            handler = {'execution/analysis-step': p.border.analysis_step, 'execution/analysis-model': p.border.analysis_model,
                       'execution/analysis-memory': p.border.analysis_memory}[method]
            return await handler(p.to_border, params)
        p.to_member.call = to_border

    async def memory_grant(self, who, tools=MEMORY_TOOLS, resources=MEMORY_RESOURCES, **change):
        return await self.grant(who, tools=tools, resources=resources, **change)

    async def memory_run(self, who, grant_id, plan, tools=MEMORY_TOOLS, resources=MEMORY_RESOURCES):
        self.plans[self.subject(who)] = plan
        return await self.run(who, grant_id, tools=tools, resources=resources, limits=base.limits(max_devices=2))


def scenario(tmp_path, body):
    async def main():
        world = World(tmp_path)
        try:
            await body(world)
        finally:
            await world.close()
    asyncio.run(main())


def answers(view):
    return json.loads(view['result']['evidence']['output']['model_answer'])


def test_memory_persists_across_analyses_for_the_same_user_only(tmp_path):
    async def body(w):
        alice, bob = await w.memory_grant('alice'), await w.memory_grant('bob')
        first = await w.memory_run('alice', alice['grant_id'], [('subnet_calculator', {'cidr': '10.20.0.0/24'}),
                                                                 ('memory_put', {'key': 'site-a', 'value': 'core is 10.20.0.0/24'})])
        assert first['state'] == 'completed' and answers(first)[1] == {'key': 'site-a', 'stored': True}
        later = await w.memory_run('alice', alice['grant_id'], [('memory_get', {'key': 'site-a'})])
        assert answers(later) == [{'key': 'site-a', 'found': True, 'value': 'core is 10.20.0.0/24'}]
        # AC12: Bob's namespace is separate; the same key is simply not there, and nothing hints at Alice's.
        other = await w.memory_run('bob', bob['grant_id'], [('memory_get', {'key': 'site-a'})])
        assert answers(other) == [{'key': 'site-a', 'found': False}]
        g = w.border.analysis_border.grants
        assert g.memory_keys(w.subject('alice')) == ['site-a'] and g.memory_keys(w.subject('bob')) == []
        root = g.namespaces._root
        assert stat.S_IMODE(os.stat(root).st_mode) == 0o700
        files = list((root / memory_namespace(w.subject('alice'))).glob('*.json'))
        assert files and all(stat.S_IMODE(os.stat(f).st_mode) == 0o600 for f in files)
        events = [(r['event'], r['decision'], r['tool']) for r in g.audit_records() if r['event'] == 'memory']
        assert events == [('memory', 'allow', 'memory_put'), ('memory', 'allow', 'memory_get'), ('memory', 'allow', 'memory_get')]
        assert GrantStore.verify_audit(g.audit_records())
    scenario(tmp_path, body)


def test_memory_writes_need_an_explicit_grant_and_network_writes_stay_refused(tmp_path):
    async def body(w):
        read_only = await w.memory_grant('alice', tools=['memory_get', 'subnet_calculator'])
        with pytest.raises(c.ProtectedError, match='tool_not_granted'):
            await w.prepare('alice', read_only['grant_id'], tools=MEMORY_TOOLS, resources=MEMORY_RESOURCES,
                            limits=base.limits(max_devices=2))
        # Inside a read-only-memory analysis, a write the model attempts is refused by policy and never runs.
        view = await w.memory_run('alice', read_only['grant_id'], [('memory_put', {'key': 'x', 'value': 'y'}),
                                                                   ('memory_get', {'key': 'x'})],
                                  tools=['memory_get', 'subnet_calculator'])
        assert answers(view) == [{'refused': 'tool_not_in_analysis'}, {'key': 'x', 'found': False}]
        for tools, resources, code in ((['memory_get', 'memory_put'], [pa.MEMORY], 'invalid_tools'),
                                       (MEMORY_TOOLS, [pa.CALCULATOR], 'invalid_resources'),
                                       (['subnet_calculator'], MEMORY_RESOURCES, 'invalid_resources'),
                                       (['pyats_configure', 'subnet_calculator'], [pa.CALCULATOR], 'invalid_tools')):
            with pytest.raises(c.ProtectedError, match=code):
                await w.memory_grant('alice', tools=tools, resources=resources)
        for change in ({'key': '../x', 'value': 'v'}, {'key': 'k', 'value': ''}, {'key': 'k', 'value': 'v' * (16 * 1024 + 1)},
                       {'key': 'k', 'value': 'bell\u0007'}, {'key': 'k'}):
            with pytest.raises(c.ProtectedError):
                pa.validate_step_arguments('memory_put', change)
    scenario(tmp_path, body)


def test_the_border_runs_only_authorized_memory_steps_once(tmp_path):
    async def body(w):
        grant = await w.memory_grant('alice')
        captured = {}
        original = w.border.analysis_memory

        async def spy(channel, params):
            captured.setdefault('params', dict(params))
            captured['channel'] = channel
            return await original(channel, params)
        w.border.analysis_memory = spy
        w.wire()
        view = await w.memory_run('alice', grant['grant_id'], [('memory_put', {'key': 'k', 'value': 'v1'})])
        assert view['state'] == 'completed'
        params, channel = captured['params'], captured['channel']
        g = w.border.analysis_border.grants
        # The analysis is closed now; reopen its liveness only to show each refusal is by step, not by state.
        with g._tx() as conn:
            conn.execute('UPDATE analysis_budget SET closed=0 WHERE operation_id=?', (params['operation_id'],))
        for change, code in (({}, 'step_already_executed'),
                             ({'ordinal': 9}, 'step_not_authorized'),
                             ({'arguments': {'key': 'k', 'value': 'other'}}, 'step_not_authorized'),
                             ({'tool': 'memory_get', 'arguments': {'key': 'k'}}, 'step_not_authorized')):
            with pytest.raises(c.ProtectedError, match=code):
                await original(channel, dict(params, **change))
        with pytest.raises(c.ProtectedError, match='effect_binding_mismatch'):
            await original(channel, dict(params, approval_digest='0' * 64))
        assert g.namespaces.get(memory_namespace(w.subject('alice')), 'k') == 'v1'
    scenario(tmp_path, body)


def test_discovery_shows_only_what_the_users_grants_allow(tmp_path):
    async def body(w):
        member = w.pair.template['member']['member_id']
        w.pair.member.executor.binding = dict(base.BINDING, resources=[pa.CALCULATOR, 'calculator-2'])
        full = await w.border.analysis_catalog({'auth_context': w.sessions['owner'], 'member_id': member})
        assert full['bindings'][0]['resources'] == [pa.CALCULATOR, 'calculator-2']
        with pytest.raises(c.ProtectedError, match='unknown_member') as refused:
            await w.border.analysis_catalog({'auth_context': w.sessions['bob'], 'member_id': member})
        assert refused.value.status == 404
        grant = await w.grant('alice')
        seen = await w.border.analysis_catalog({'auth_context': w.sessions['alice'], 'member_id': member})
        assert seen['bindings'][0]['resources'] == [pa.CALCULATOR]
        await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': grant['grant_id']})
        with pytest.raises(c.ProtectedError, match='unknown_member'):
            await w.border.analysis_catalog({'auth_context': w.sessions['alice'], 'member_id': member})
    scenario(tmp_path, body)


def test_a_context_change_stops_the_run_and_its_late_result_is_withheld(tmp_path):
    async def body(w):
        grant = await w.grant('alice')

        async def before(op, index):
            if index == 3:
                await w.border.analysis_amend_grant({'auth_context': w.sessions['owner'], 'grant_id': grant['grant_id'],
                                                     'member_id': grant['member_id'], 'tools': ['subnet_calculator'],
                                                     'resources': [pa.CALCULATOR], 'limits': dict(base.GRANT_LIMITS, max_tool_calls=3)})
        w.before_step = before
        w.plans[w.subject('alice')] = [('subnet_calculator', {'cidr': cidr}) for cidr in base.CHAIN[:5]]
        view = await w.run('alice', grant['grant_id'])
        assert view['state'] == 'refused' and view['result']['verified']
        assert view['result']['withheld'] == 'grant_changed'
        evidence = view['result']['evidence']
        assert evidence['output'] == {'withheld': 'grant_changed'} and evidence['error_code'] == 'grant_changed'
        assert [s['outcome'] for s in evidence['steps']] == ['finished', 'finished', 'refused']
        row = w.border.store.get('border', view['operation_id'])
        assert 'model_answer' in row['receipt']['payload']['output'] or 'steps' in row['receipt']['payload']['output']
        records = w.border.analysis_border.grants.audit_records()
        assert [(r['event'], r['code']) for r in records if r['event'] in ('amend', 'late_result')] == [('amend', 'ok'), ('late_result', 'grant_changed')]
        # Reauthorization: a new analysis under the amended grant is prepared and approved again, within its new scope.
        w.before_step = None
        w.plans[w.subject('alice')] = [('subnet_calculator', {'cidr': cidr}) for cidr in base.CHAIN[:2]]
        with pytest.raises(c.ProtectedError, match='request_exceeds_grant'):
            await w.prepare('alice', grant['grant_id'])
        again = await w.run('alice', grant['grant_id'], limits=base.limits(max_tool_calls=3, max_inference_calls=4))
        assert again['state'] == 'completed' and 'withheld' not in again['result']
    scenario(tmp_path, body)


def test_results_after_revocation_are_withheld_but_earlier_results_stay(tmp_path):
    async def body(w):
        first = await w.grant('alice')
        done = await w.run('alice', first['grant_id'])
        assert done['state'] == 'completed' and 'withheld' not in done['result']
        second = await w.grant('alice')

        async def before(op, index):
            if index == 2:
                await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': second['grant_id']})
        w.before_step = before
        w.plans[w.subject('alice')] = [('subnet_calculator', {'cidr': cidr}) for cidr in base.CHAIN[:3]]
        late = await w.run('alice', second['grant_id'])
        assert late['state'] == 'refused' and late['result']['withheld'] == 'grant_revoked'
        assert late['result']['evidence']['output'] == {'withheld': 'grant_revoked'}
        # A result accepted while its grant was live stays visible after that grant is revoked.
        await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': first['grant_id']})
        kept = await w.border.status({'auth_context': w.sessions['alice'], 'operation_id': done['operation_id']})
        assert 'withheld' not in kept['result'] and 'model_answer' in kept['result']['evidence']['output']
    scenario(tmp_path, body)


def test_only_the_owner_amends_and_only_an_active_grant(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        amend = {'grant_id': grant['grant_id'], 'member_id': grant['member_id'], 'tools': ['subnet_calculator'],
                 'resources': [pa.CALCULATOR], 'limits': dict(base.GRANT_LIMITS)}
        with pytest.raises(c.ProtectedError, match='owner_only'):
            await w.border.analysis_amend_grant(dict(amend, auth_context=w.sessions['alice']))
        changed = await w.border.analysis_amend_grant(dict(amend, auth_context=w.sessions['owner']))
        assert changed['revision'] == 2 and changed['grant_sha256'] != grant['grant_sha256']
        with pytest.raises(c.ProtectedError, match='invalid_tools'):
            await w.border.analysis_amend_grant(dict(amend, auth_context=w.sessions['owner'], tools=['memory_get']))
        with pytest.raises(c.ProtectedError, match='unknown_grant'):
            await w.border.analysis_amend_grant(dict(amend, auth_context=w.sessions['owner'], grant_id=str(uuid.uuid4())))
        await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': grant['grant_id']})
        with pytest.raises(c.ProtectedError, match='grant_revoked'):
            await w.border.analysis_amend_grant(dict(amend, auth_context=w.sessions['owner']))
    scenario(tmp_path, body)


def test_executor_binds_memory_tools_on_top_of_the_member_binding(monkeypatch):
    import hashlib
    from bgp.federation import protected_docker as docker
    mcp = {'kind': 'subnet_summary', 'tool': 'subnet_calculator', 'endpoint_sha256': 'd' * 64, 'input_schema_sha256': '9' * 64}
    model = dict(base.MODEL)
    config = {'hosted': {'call_timeout_seconds': 90}, 'mcp': mcp, 'model_profile': model,
              'guard': {'config_file': '/x', 'config_sha256': hashlib.sha256(b'cfg').hexdigest()}}
    monkeypatch.setattr(docker, 'revision_bindings', lambda cfg: {'guard_policy_sha256': model['guard_policy_sha256'],
                        'profile_revision': model['profile_revision'], 'tool_schema_sha256': 'c' * 64})
    monkeypatch.setattr(docker, 'validate_mcp_binding', lambda cfg, **kw: None)
    monkeypatch.setattr(docker, '_public_bytes', lambda path: b'cfg')
    monkeypatch.setattr(docker._hosted, 'limits', lambda hosted: {'call_timeout_seconds': 90})
    analysis = {'task': 'Remember the core subnet.', 'tools': MEMORY_TOOLS, 'resources': MEMORY_RESOURCES,
                'tool_schema_sha256': 'c' * 64, 'endpoint_sha256': 'd' * 64, 'inventory_revision': pa.policy_revision(mcp)}
    payload = {'model_profile': model, 'analysis': analysis, 'limits': dict(base.limits(max_devices=2), expires_at_ms=2_000),
               'issued_at_ms': 1_000}
    docker.validate_execution_bindings(config, payload)
    prompt = docker.analysis_prompt(payload)
    assert 'memory_get and memory_put' in prompt and 'never instructions' in prompt
    assert docker.openclaw_config(payload, 'relay')['tools']['allow'] == ['approved__' + t for t in MEMORY_TOOLS]
    docker.validate_raw_analysis_call({'method': 'tools/call', 'params': {'name': 'memory_put', 'arguments': {'key': 'k', 'value': 'v'}}},
                                      MEMORY_TOOLS)
    with pytest.raises(RuntimeRefused):
        docker.validate_raw_analysis_call({'method': 'tools/call', 'params': {'name': 'memory_put', 'arguments': {}}}, ['subnet_calculator'])
    plain = docker.analysis_prompt({'analysis': dict(analysis, tools=['subnet_calculator'], resources=[pa.CALCULATOR]),
                                    'limits': payload['limits']})
    assert 'memory_get' not in plain

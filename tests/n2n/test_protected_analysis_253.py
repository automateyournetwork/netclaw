"""Spec 253: sub-agents and background analyses under the initiating user (issue #472: AC9, AC14).

Real Border and member services, named accounts, signatures, stores, broker and ledger. A parent analysis
calls `delegate_task`; the Border signs a child analysis for the same user, grant and budget pool, the member
runs it as its own analysis, and the parent receives the child's answer.
"""
import asyncio
import json

import pytest

import test_protected_analysis_service_250 as base
import test_protected_analysis_252 as m252
from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation.protected_analysis_service import GrantStore
from bgp.federation.protected_runtime import RuntimeRefused

TOOLS = ['delegate_task', 'subnet_calculator']
RESOURCES = [pa.CALCULATOR, pa.SUBAGENT]
SUBTASK = 'Summarise 10.50.0.0/24 and 10.50.1.0/24.'


def calc(cidr):
    return ('subnet_calculator', {'cidr': cidr})


def delegate(task=SUBTASK, resources=(pa.CALCULATOR,), max_tool_calls=2):
    return ('delegate_task', {'task': task, 'resources': list(resources), 'max_tool_calls': max_tool_calls})


class DelegatingExecutor(m252.MemoryExecutor):
    """As spec 252's fixture; a sub-agent's plan is chosen by its task."""

    async def run(self, payload, gate, *, model_gate, memory=None, delegate=None):
        world = self.world
        task = payload['analysis']['task']
        subject = payload['principal']['subject']
        if task in world.task_plans:
            saved = world.plans.get(subject)
            world.plans[subject] = world.task_plans[task]
            world.runs.append(('child', payload['operation_id'], subject, payload['grant']['grant_id']))
        else:
            world.runs.append(('parent', payload['operation_id'], subject, payload['grant']['grant_id']))
        if delegate is not None:
            self._delegates[payload['operation_id']] = delegate
        try:
            return await m252.MemoryExecutor.run(self, payload, gate, model_gate=model_gate, memory=memory)
        finally:
            if task in world.task_plans:
                world.plans[subject] = saved

    def __init__(self, world, state):
        super().__init__(world, state)
        self._delegates = {}


class World(m252.World):
    def __init__(self, tmp_path):
        self.task_plans, self.runs = {}, []
        super().__init__(tmp_path)
        executor = DelegatingExecutor(self, tmp_path / 'executor-253')
        self.pair.member.executor = executor
        owner = self.pair.owner
        self.owner_cookie = owner.local.authenticate('owner', base.PASS)['cookie']

    def wire(self):
        super().wire()
        p = self.pair

        async def to_border(method, params):
            await asyncio.sleep(0)
            handler = {'execution/analysis-step': p.border.analysis_step, 'execution/analysis-model': p.border.analysis_model,
                       'execution/analysis-memory': p.border.analysis_memory,
                       'execution/analysis-delegate': p.border.analysis_delegate}[method]
            return await handler(p.to_border, params)
        p.to_member.call = to_border

    async def delegating_grant(self, who, **change):
        return await self.grant(who, **dict({'tools': TOOLS, 'resources': RESOURCES}, **change))

    async def delegating_run(self, who, grant_id, plan, child_plan, *, task_plans=None, **change):
        self.plans[self.subject(who)] = plan
        self.task_plans.update(task_plans or {SUBTASK: child_plan})
        params = dict({'tools': TOOLS, 'resources': RESOURCES, 'limits': base.limits(max_devices=2)}, **change)
        return await self.run(who, grant_id, **params)


# The fixture executor routes `delegate_task` through the member's delegate callable, as DockerExecutor does.
async def _run_with_delegation(self, payload, gate, *, model_gate, memory=None):
    world, op = self.world, payload['operation_id']
    ledger = pa.StepLedger(self.state / 'steps.sqlite')
    outputs = []
    delegate_fn = getattr(self, '_delegates', {}).get(op)

    async def invoke(tool, arguments, ordinal):
        if tool in pa.PERSONAL_TOOLS:
            if memory is None:
                raise RuntimeRefused('memory_unavailable')
            return await memory(tool, arguments, ordinal)
        if tool in pa.DELEGATION_TOOLS:
            if delegate_fn is None:
                raise RuntimeRefused('delegation_unavailable')
            return await delegate_fn(arguments, ordinal)
        world.reads.append((op, arguments['cidr']))
        return {'output': {'network': arguments['cidr']}, 'ordinal': ordinal}
    broker = pa.AnalysisBroker(payload, gate, invoke, ledger, summary=True)
    plan = world.plans.get(payload['principal']['subject'], [calc('10.20.0.0/24')])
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


@pytest.fixture(autouse=True)
def delegation_aware(monkeypatch):
    monkeypatch.setattr(m252.MemoryExecutor, 'run', _run_with_delegation)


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


async def child_view(w, who, parent):
    child = parent['subagents'][0]
    return await w.border.status({'auth_context': w.sessions[who], 'operation_id': child})


def test_a_sub_agent_runs_as_the_same_user_grant_and_budget(tmp_path):
    async def body(w):
        grant = await w.delegating_grant('alice')
        view = await w.delegating_run('alice', grant['grant_id'], [calc('10.20.0.0/24'), delegate()],
                                      [calc('10.50.0.0/24'), calc('10.50.1.0/24')])
        assert view['state'] == 'completed' and view['parent_operation_id'] is None and len(view['subagents']) == 1
        parent_answer = answers(view)
        sub = parent_answer[1]
        assert sub['outcome'] == 'succeeded' and sub['child_operation_id'] == view['subagents'][0]
        assert [s[1] for s in sub['steps']] == ['subnet_calculator', 'subnet_calculator']
        assert [step['output']['network'] for step in json.loads(sub['answer'])] == ['10.50.0.0/24', '10.50.1.0/24']
        child = await child_view(w, 'alice', view)
        assert child['state'] == 'completed' and child['parent_operation_id'] == view['operation_id']
        ce, pe = child['result']['evidence'], view['result']['evidence']
        assert ce['principal'] == pe['principal'] and ce['grant'] == pe['grant'] and ce['principal']['subject'] == w.subject('alice')
        assert child['review']['analysis']['tools'] == ['subnet_calculator'] and child['review']['analysis']['task'] == SUBTASK
        assert child['review']['limits']['expires_at_ms'] <= view['review']['limits']['expires_at_ms']
        # One pool: the parent's budget counts its own steps, the delegation and the sub-agent's steps and model calls.
        g = w.border.analysis_border.grants
        parent_used, child_used = g.budget(view['operation_id'])['used'], g.budget(child['operation_id'])['used']
        assert child_used['tool_calls'] == 2 and parent_used['tool_calls'] == 2 + 2
        assert parent_used['model_calls'] == 3 + child_used['model_calls'] and child_used['model_calls'] == 3
        assert [r[0] for r in w.runs] == ['parent', 'child'] and len({(r[2], r[3]) for r in w.runs}) == 1
        records = g.audit_records()
        assert GrantStore.verify_audit(records)
        assert [(r['event'], r['operation_id']) for r in records if r['event'] == 'delegate'] == [('delegate', view['operation_id'])]
        # Another user can see neither the parent nor the sub-agent.
        for op in (view['operation_id'], child['operation_id']):
            with pytest.raises(c.ProtectedError) as refused:
                await w.border.status({'auth_context': w.sessions['bob'], 'operation_id': op})
            assert refused.value.status == 404
    scenario(tmp_path, body)


def test_delegation_needs_the_grant_and_the_approval_and_cannot_nest_or_widen(tmp_path):
    async def body(w):
        plain = await w.grant('alice')
        with pytest.raises(c.ProtectedError, match='tool_not_granted'):
            await w.prepare('alice', plain['grant_id'], tools=TOOLS, resources=RESOURCES, limits=base.limits(max_devices=2))
        # Not in the approved analysis: the model's attempt is refused by policy and starts nothing.
        w.plans[w.subject('alice')] = [delegate(), calc('10.20.0.0/24')]
        view = await w.run('alice', plain['grant_id'])
        assert answers(view)[0] == {'refused': 'tool_not_in_analysis'} and view['subagents'] == []
        grant = await w.delegating_grant('alice')
        # A sub-agent cannot delegate again, nor touch a resource its parent was not approved for.
        view = await w.delegating_run('alice', grant['grant_id'], [delegate(), delegate(resources=['other'])],
                                      [delegate(task='deeper'), calc('10.50.0.0/24')])
        first, second = answers(view)
        assert first['outcome'] == 'succeeded'
        assert json.loads(first['answer'])[0] == {'refused': 'tool_not_in_analysis'}
        assert second == {'refused': 'resource_not_in_analysis'}
        assert len(view['subagents']) == 1
        for tools, resources in ((['delegate_task', 'subnet_calculator'], [pa.CALCULATOR]),
                                 (['subnet_calculator'], [pa.CALCULATOR, pa.SUBAGENT]),
                                 (['delegate_task', 'subnet_calculator'], [pa.SUBAGENT])):
            with pytest.raises(c.ProtectedError, match='invalid_resources'):
                await w.grant('alice', tools=tools, resources=resources)
        for bad in ({'task': '', 'resources': ['calculator'], 'max_tool_calls': 1},
                    {'task': 'x', 'resources': ['memory'], 'max_tool_calls': 1},
                    {'task': 'x', 'resources': ['b', 'a'], 'max_tool_calls': 1},
                    {'task': 'x', 'resources': ['calculator'], 'max_tool_calls': 0},
                    {'task': 'x', 'resources': ['calculator']}):
            with pytest.raises(c.ProtectedError):
                pa.validate_step_arguments('delegate_task', bad)
    scenario(tmp_path, body)


def test_the_sub_agent_spends_the_parents_pool(tmp_path):
    async def body(w):
        grant = await w.delegating_grant('alice')
        view = await w.delegating_run('alice', grant['grant_id'],
                                      [calc('10.20.0.0/24'), delegate(max_tool_calls=2), calc('10.20.1.0/24')],
                                      [calc('10.50.0.0/24'), calc('10.50.1.0/24')],
                                      limits=base.limits(max_tool_calls=4, max_inference_calls=4, max_devices=2))
        # Parent: 2 model calls and 2 tool calls (a read and the delegation) of 4 each. The sub-agent's two
        # reads and two model calls come from the same pool, so its closing model call exceeds it, and the
        # parent then has none left either.
        child = (await child_view(w, 'alice', view))['result']['evidence']
        assert child['outcome'] == 'refused' and child['error_code'] == 'model_calls_exceeded'
        assert [s['outcome'] for s in child['steps']] == ['finished', 'finished']
        assert view['state'] == 'refused' and view['result']['evidence']['error_code'] == 'model_calls_exceeded'
        g = w.border.analysis_border.grants
        used = g.budget(view['operation_id'])['used']
        assert used['tool_calls'] == 4 and used['model_calls'] == 4
        assert [r['code'] for r in g.audit_records() if r['decision'] == 'deny'][:2] == ['model_calls_exceeded', 'model_calls_exceeded']
    scenario(tmp_path, body)


def test_cancelling_the_parent_stops_its_sub_agent_and_withholds_both(tmp_path):
    async def body(w):
        grant = await w.delegating_grant('alice')
        parents = []

        async def before(op, index):
            if not parents:
                parents.append(op)
            elif op != parents[0] and index == 2:
                # The initiating user cancels the background analysis while its sub-agent runs.
                await w.border.revoke({'auth_context': w.sessions['alice'], 'operation_id': parents[0]})
        w.before_step = before
        view = await w.delegating_run('alice', grant['grant_id'], [delegate(max_tool_calls=3)],
                                      [calc('10.50.0.0/24'), calc('10.50.1.0/24'), calc('10.50.2.0/24')])
        child = await child_view(w, 'alice', view)
        assert child['state'] == 'refused' and child['result']['evidence']['error_code'] == 'operation_revoked'
        assert [s['outcome'] for s in child['result']['evidence']['steps']] == ['finished', 'refused']
        assert child['result']['withheld'] == 'operation_revoked'
        assert view['state'] == 'refused' and view['result']['withheld'] == 'operation_revoked'
    scenario(tmp_path, body)


def test_revoking_the_grant_stops_a_running_sub_agent(tmp_path):
    async def body(w):
        grant = await w.delegating_grant('alice')
        seen = []

        async def before(op, index):
            seen.append(op)
            if len(set(seen)) == 2 and index == 2:
                await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': grant['grant_id']})
        w.before_step = before
        view = await w.delegating_run('alice', grant['grant_id'], [delegate(max_tool_calls=3)],
                                      [calc('10.50.0.0/24'), calc('10.50.1.0/24')])
        child = await child_view(w, 'alice', view)
        assert child['result']['evidence']['error_code'] == 'grant_revoked' and child['result']['withheld'] == 'grant_revoked'
        assert view['result']['withheld'] == 'grant_revoked'
    scenario(tmp_path, body)


def test_disabling_the_account_stops_its_background_analysis(tmp_path):
    async def body(w):
        grant = await w.grant('alice')

        async def before(op, index):
            if index == 3:
                w.pair.owner.local.administer(w.owner_cookie, 'disable', name='alice')
        w.before_step = before
        w.plans[w.subject('alice')] = [calc(cidr) for cidr in base.CHAIN[:5]]
        prepared = await w.prepare('alice', grant['grant_id'])
        await w.approve('alice', prepared)
        await w.pair.drain()
        row = w.border.store.get('border', prepared['operation_id'])
        assert row['state'] in ('member_admitted', 'approved', 'dispatch_pending')   # not yet reconciled
        g = w.border.analysis_border.grants
        assert g.budget(prepared['operation_id'])['stopped'] == 'principal_disabled'
        assert [r['code'] for r in g.audit_records() if r['event'] == 'step'][-1] == 'principal_disabled'
        member = w.member.store.get('member', prepared['operation_id'])
        assert member['receipt']['payload']['error_code'] == 'principal_disabled'
        assert [s['outcome'] for s in member['receipt']['payload']['steps']] == ['finished', 'finished', 'refused']
        # The disabled user cannot read it back (their session ended); the owner re-enabling them does not resume it.
        with pytest.raises(c.ProtectedError):
            await w.border.status({'auth_context': w.sessions['alice'], 'operation_id': prepared['operation_id']})
    scenario(tmp_path, body)


def test_the_border_starts_a_sub_agent_only_for_its_authorized_delegate_step(tmp_path):
    async def body(w):
        grant = await w.delegating_grant('alice')
        captured = {}
        original = w.border.analysis_delegate

        async def spy(channel, params):
            captured.setdefault('params', dict(params))
            captured['channel'] = channel
            return await original(channel, params)
        w.border.analysis_delegate = spy
        w.wire()
        view = await w.delegating_run('alice', grant['grant_id'], [delegate()], [calc('10.50.0.0/24')])
        assert view['state'] == 'completed'
        params, channel = captured['params'], captured['channel']
        g = w.border.analysis_border.grants
        with g._tx() as conn:
            conn.execute('UPDATE analysis_budget SET closed=0 WHERE operation_id=?', (params['operation_id'],))
        for change, code in (({}, 'step_already_executed'), ({'ordinal': 9}, 'step_not_authorized'),
                             ({'arguments': dict(params['arguments'], max_tool_calls=1)}, 'step_not_authorized')):
            with pytest.raises(c.ProtectedError, match=code):
                await original(channel, dict(params, **change))
        with pytest.raises(c.ProtectedError, match='effect_binding_mismatch'):
            await original(channel, dict(params, approval_digest='0' * 64))
        assert len(g.children(params['operation_id'])) == 1
    scenario(tmp_path, body)


def test_executor_offers_delegate_task_only_when_approved():
    from bgp.federation import protected_docker as docker
    limits = dict(base.limits(max_devices=2), expires_at_ms=2_000)
    analysis = {'task': 'Split the work.', 'tools': TOOLS, 'resources': RESOURCES, 'tool_schema_sha256': 'c' * 64,
                'endpoint_sha256': 'd' * 64, 'inventory_revision': 'e' * 64}
    prompt = docker.analysis_prompt({'analysis': analysis, 'limits': limits})
    assert 'delegate_task(task, resources, max_tool_calls)' in prompt and 'cannot delegate again' in prompt
    payload = {'analysis': analysis, 'model_profile': dict(base.MODEL)}
    assert docker.openclaw_config(payload, 'relay')['tools']['allow'] == ['approved__delegate_task', 'approved__subnet_calculator']
    plain = docker.analysis_prompt({'analysis': dict(analysis, tools=['subnet_calculator'], resources=[pa.CALCULATOR]),
                                    'limits': limits})
    assert 'delegate_task' not in plain
    assert pa.network_tools(TOOLS) == ['subnet_calculator'] and pa.network_resources(RESOURCES) == [pa.CALCULATOR]

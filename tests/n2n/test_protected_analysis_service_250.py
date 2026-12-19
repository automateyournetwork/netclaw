"""Spec 250: contract v3 on the Border and member services (named non-owner users, per-step authority).

Real ProtectedOperations on both sides, real named accounts and sessions, real signatures, real
SQLite stores, the real v3 broker and step ledger. The executor is a fixture that drives the broker
and the model gate the way the Docker executor does; containers and a provider are covered live in
specs/249 and specs/250 verification.
"""
import asyncio
import copy
import json
import uuid
from pathlib import Path

import pytest

from protected_support_171 import OperationPair
from bgp.federation import protected_analysis as pa
from bgp.federation import protected_contract as c
from bgp.federation.protected_analysis_service import GrantStore
from bgp.federation.protected_runtime import RuntimeRefused, RuntimeUnknown

PASS = 'analysis fixture password'
CEILINGS = json.loads((Path(__file__).resolve().parents[2] / 'config/enterprise-budgets.json').read_text())['ceilings']
MODEL = {'profile_id': 'hosted-foundry-gpt-oss-120b-dz', 'profile_revision': 'a' * 64, 'runtime_kind': 'openclaw',
         'runtime_version': '2026.12.16', 'provider': 'microsoft-foundry', 'model': 'gpt-oss-120b-dz',
         'guard_policy_sha256': 'b' * 64}
BINDING = {'tools': ['subnet_calculator'], 'resources': [pa.CALCULATOR], 'tool_schema_sha256': 'c' * 64,
           'endpoint_sha256': 'd' * 64, 'inventory_revision': 'e' * 64}
GRANT_LIMITS = {'max_model_calls': 20, 'max_input_tokens': 200000, 'max_output_tokens': 20000, 'max_tool_calls': 10,
                'max_wall_seconds': 900, 'max_output_bytes': 524288, 'max_devices': 2}
CHAIN = ['10.20.%d.0/24' % i for i in range(8)]


def limits(**change):
    value = {'inference_timeout_ms': 90_000, 'tool_timeout_ms': 30_000, 'max_inference_calls': 7, 'max_tool_calls': 6,
             'max_output_bytes': 262144, 'max_input_tokens': 150000, 'max_output_tokens': 10000,
             'max_wall_seconds': 600, 'max_devices': 1}
    value.update(change)
    return value


class AnalysisExecutor:
    """Drives the real AnalysisBroker/StepLedger and the model gate like DockerExecutor.run does."""

    def __init__(self, world, state):
        self.world, self.state = world, Path(state)
        self.state.mkdir(mode=0o700, exist_ok=True)
        self.binding = copy.deepcopy(BINDING)

    def analysis_catalog(self):
        return {'model_profiles': [MODEL], 'bindings': [copy.deepcopy(self.binding)]}

    def analysis_steps(self, operation_id):
        ledger = pa.StepLedger(self.state / 'steps.sqlite')
        try:
            return ledger.steps(operation_id)
        finally:
            ledger.close()

    async def run(self, payload, gate, *, model_gate):
        world, op = self.world, payload['operation_id']
        ledger = pa.StepLedger(self.state / 'steps.sqlite')

        async def invoke(tool, arguments, ordinal):
            if world.lose_step == ordinal:
                raise ConnectionError('result lost after the read')
            world.reads.append((op, arguments['cidr']))
            return {'output': {'network': arguments['cidr']}, 'ordinal': ordinal}
        broker = pa.AnalysisBroker(payload, gate, invoke, ledger, summary=True)
        plan = world.plans.get(payload['principal']['subject'], CHAIN[:5])
        try:
            for index, cidr in enumerate(plan, 1):
                await model_gate.authorize()
                await model_gate.charge(world.usage)
                if world.before_step:
                    await world.before_step(op, index)
                try:
                    await broker.call('subnet_calculator', {'cidr': cidr})
                except RuntimeRefused:
                    if broker.stopped or broker.halted:
                        break
                await asyncio.sleep(0)       # interleave concurrent analyses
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
        return {'output': {'steps': steps, 'model_answer': 'listed'}, 'tool_evidence': broker.evidence,
                'steps': steps, 'usage': {'inference_calls': len(plan) + 1, 'tool_calls': len(steps)},
                'effective_model_profile': payload['model_profile']}


class World:
    def __init__(self, tmp_path):
        self.pair = pair = OperationPair(tmp_path)
        self.reads, self.plans, self.usage = [], {}, {'prompt_tokens': 100, 'completion_tokens': 20}
        self.lose_step, self.before_step = None, None
        owner = pair.owner
        owner.local.bootstrap('owner', 'Owner', PASS, owner.ticket())
        cookie = owner.local.authenticate('owner', PASS)['cookie']
        for name in ('alice', 'bob'):
            owner.local.administer(cookie, 'add', name=name, display=name.title(), password=PASS)
        self.sessions = {name: self.context(owner.local.authenticate(name, PASS)) for name in ('owner', 'alice', 'bob')}
        pair.border.analysis_ceilings = CEILINGS
        pair.member.executor = AnalysisExecutor(self, tmp_path / 'executor')
        self.wire()

    @staticmethod
    def context(session):
        return {k: session[k] for k in ('principal', 'session_hash', 'auth_generation')}

    def wire(self):
        pair = self
        p = self.pair
        old_transport = p.border.transport

        async def transport(member, method, params):
            if method == 'execution/analysis-catalog':
                return await p.member.member_analysis_catalog(p.to_member, params)
            return await old_transport(member, method, params)
        p.border.transport = transport

        async def to_border(method, params):
            await asyncio.sleep(0)
            handler = {'execution/analysis-step': p.border.analysis_step,
                       'execution/analysis-model': p.border.analysis_model}[method]
            return await handler(p.to_border, params)
        p.to_member.call = to_border
        self.border, self.member = p.border, p.member
        del pair

    def subject(self, name):
        return self.sessions[name]['principal']['subject']

    async def grant(self, grantee, **change):
        params = {'auth_context': self.sessions['owner'], 'grantee_subject': self.subject(grantee),
                  'member_id': self.pair.template['member']['member_id'], 'tools': ['subnet_calculator'],
                  'resources': [pa.CALCULATOR], 'limits': dict(GRANT_LIMITS), 'ttl_ms': 3_600_000}
        params.update(change)
        return await self.border.analysis_grant(params)

    async def prepare(self, who, grant_id, nonce=None, **change):
        params = {'auth_context': self.sessions[who], 'client_nonce': nonce or str(uuid.uuid4()), 'grant_id': grant_id,
                  'member_id': self.pair.template['member']['member_id'], 'model_profile_id': MODEL['profile_id'],
                  'task': 'Walk adjacent /24 subnets from 10.20.0.0/24.', 'tools': ['subnet_calculator'],
                  'resources': [pa.CALCULATOR], 'limits': limits()}
        params.update(change)
        return await self.border.analysis_prepare(params)

    async def approve(self, who, prepared, decision='approve'):
        return await self.border.analysis_decision({'auth_context': self.sessions[who], 'operation_id': prepared['operation_id'],
                                                    'revision': prepared['revision'], 'review_digest': prepared['review_digest'],
                                                    'decision': decision})

    async def settle(self, who, operation_id):
        await self.pair.drain()
        return await self.border.reconcile({'auth_context': self.sessions[who], 'operation_id': operation_id})

    async def run(self, who, grant_id, **change):
        prepared = await self.prepare(who, grant_id, **change)
        await self.approve(who, prepared)
        return await self.settle(who, prepared['operation_id'])

    async def close(self):
        await self.border.close()
        await self.member.close()


def scenario(tmp_path, body):
    async def main():
        world = World(tmp_path)
        try:
            await body(world)
        finally:
            await world.close()
    asyncio.run(main())


def receipt(view):
    return view['result']['evidence']


def test_named_operator_runs_a_five_step_analysis_end_to_end(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        assert grant['state'] == 'active' and grant['grantee_subject'] == w.subject('alice')
        view = await w.run('alice', grant['grant_id'])
        assert view['state'] == 'completed' and view['result']['verified'] and view['result']['durable_ack']
        r = receipt(view)
        assert r['outcome'] == 'succeeded' and r['principal']['roles'] == ['operator']
        assert [s['outcome'] for s in r['steps']] == ['finished'] * 5 and r['grant']['grant_id'] == grant['grant_id']
        assert [cidr for _, cidr in w.reads] == CHAIN[:5]
        member_row = w.member.store.get('member', view['operation_id'])
        assert member_row['state'] == 'acknowledged'
        budget = w.border.analysis_border.grants.budget(view['operation_id'])
        assert budget['used']['tool_calls'] == 5 and budget['used']['model_calls'] == 6
        assert budget['used']['output_tokens'] == 120 and budget['stopped'] == 'session_closed'
        records = w.border.analysis_border.grants.audit_records()
        assert GrantStore.verify_audit(records)
        steps = [r for r in records if r['event'] == 'step']
        assert len(steps) == 5 and all(s['subject'] == w.subject('alice') and s['grant_id'] == grant['grant_id']
                                       and s['operation_id'] == view['operation_id'] and s['resource'] == pa.CALCULATOR
                                       for s in steps)
        accepted = [e for e, rec in w.pair.audit_events if e == 'protected_result_accepted']
        assert accepted
    scenario(tmp_path, body)


def test_only_the_owner_issues_and_revokes_grants(tmp_path):
    async def body(w):
        with pytest.raises(c.ProtectedError, match='owner_only'):
            await w.border.analysis_grant({'auth_context': w.sessions['alice'], 'grantee_subject': w.subject('bob'),
                                           'member_id': w.pair.template['member']['member_id'], 'tools': ['subnet_calculator'],
                                           'resources': [pa.CALCULATOR], 'limits': dict(GRANT_LIMITS), 'ttl_ms': 1000})
        with pytest.raises(c.ProtectedError, match='grantee_is_owner'):
            await w.grant('owner')
        with pytest.raises(c.ProtectedError, match='grant_limits_invalid'):
            await w.grant('alice', limits=dict(GRANT_LIMITS, max_tool_calls=CEILINGS['max_tool_calls'] + 1))
        with pytest.raises(c.ProtectedError, match='invalid_tools'):
            await w.grant('alice', tools=['pyats_configure'])
        grant = await w.grant('alice')
        with pytest.raises(c.ProtectedError, match='owner_only'):
            await w.border.analysis_revoke_grant({'auth_context': w.sessions['alice'], 'grant_id': grant['grant_id']})
        listed = await w.border.analysis_grants({'auth_context': w.sessions['bob']})
        assert listed['grants'] == []
        assert len((await w.border.analysis_grants({'auth_context': w.sessions['alice']}))['grants']) == 1
        assert len((await w.border.analysis_grants({'auth_context': w.sessions['owner']}))['grants']) == 1
    scenario(tmp_path, body)


def test_users_cannot_use_or_see_each_others_grants_and_analyses(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        with pytest.raises(c.ProtectedError, match='unknown_grant'):
            await w.prepare('bob', grant['grant_id'])
        with pytest.raises(c.ProtectedError, match='unknown_grant'):
            await w.prepare('bob', str(uuid.uuid4()))
        prepared = await w.prepare('alice', grant['grant_id'])
        for action in (w.border.status, w.border.reconcile):
            with pytest.raises(c.ProtectedError) as refused:
                await action({'auth_context': w.sessions['bob'], 'operation_id': prepared['operation_id']})
            assert refused.value.status == 404
        with pytest.raises(c.ProtectedError) as refused:
            await w.approve('bob', prepared)
        assert refused.value.status == 404
    scenario(tmp_path, body)


def test_concurrent_users_run_isolated_analyses(tmp_path):
    async def body(w):
        alice, bob = await w.grant('alice'), await w.grant('bob')
        w.plans[w.subject('bob')] = ['10.30.%d.0/24' % i for i in range(5)]
        a, b = await asyncio.gather(w.prepare('alice', alice['grant_id']), w.prepare('bob', bob['grant_id']))
        await asyncio.gather(w.approve('alice', a), w.approve('bob', b))
        va, vb = await asyncio.gather(w.settle('alice', a['operation_id']), w.settle('bob', b['operation_id']))
        assert va['state'] == vb['state'] == 'completed'
        reads = {op: [cidr for o, cidr in w.reads if o == op] for op in (a['operation_id'], b['operation_id'])}
        assert reads[a['operation_id']] == CHAIN[:5] and reads[b['operation_id']] == w.plans[w.subject('bob')]
        assert receipt(va)['principal']['subject'] == w.subject('alice') and receipt(vb)['principal']['subject'] == w.subject('bob')
        g = w.border.analysis_border.grants
        assert g.budget(a['operation_id'])['used']['tool_calls'] == g.budget(b['operation_id'])['used']['tool_calls'] == 5
        # Revoking one user's grant leaves the other's untouched.
        await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': alice['grant_id']})
        assert (await w.run('bob', bob['grant_id']))['state'] == 'completed'
        with pytest.raises(c.ProtectedError, match='grant_revoked'):
            await w.prepare('alice', alice['grant_id'])
    scenario(tmp_path, body)


def test_users_keep_several_independent_analyses(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        first = await w.prepare('alice', grant['grant_id'], nonce='conversation-1')
        second = await w.prepare('alice', grant['grant_id'], nonce='conversation-2', task='A different question.')
        assert first['operation_id'] != second['operation_id']
        again = await w.prepare('alice', grant['grant_id'], nonce='conversation-1')
        assert again['operation_id'] == first['operation_id']          # resume, not a new analysis
        with pytest.raises(c.ProtectedError, match='client_nonce_conflict'):
            await w.prepare('alice', grant['grant_id'], nonce='conversation-1', task='Changed.')
        await w.approve('alice', second)
        done = await w.settle('alice', second['operation_id'])
        assert done['state'] == 'completed'
        assert (await w.border.status({'auth_context': w.sessions['alice'], 'operation_id': first['operation_id']}))['state'] == 'review_pending'
    scenario(tmp_path, body)


def test_revoking_the_grant_mid_run_stops_the_next_step(tmp_path):
    async def body(w):
        grant = await w.grant('alice')

        async def before(op, index):
            if index == 3:
                await w.border.analysis_revoke_grant({'auth_context': w.sessions['owner'], 'grant_id': grant['grant_id']})
        w.before_step = before
        view = await w.run('alice', grant['grant_id'])
        r = receipt(view)
        assert view['state'] == 'refused' and r['error_code'] == 'grant_revoked' and r['effect_status'] == 'partial'
        assert [s['outcome'] for s in r['steps']] == ['finished', 'finished', 'refused']
        assert len(w.reads) == 2
    scenario(tmp_path, body)


def test_revoking_the_operation_mid_run_stops_the_next_model_call(tmp_path):
    async def body(w):
        grant = await w.grant('alice')

        async def before(op, index):
            if index == 2:
                await w.border.revoke({'auth_context': w.sessions['alice'], 'operation_id': op})
        w.before_step = before
        view = await w.run('alice', grant['grant_id'])
        assert receipt(view)['error_code'] == 'operation_revoked' and len(w.reads) == 1
    scenario(tmp_path, body)


def test_budgets_are_enforced_by_the_border_and_survive_restart(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        w.plans[w.subject('alice')] = CHAIN[:4]
        w.usage = {'prompt_tokens': 100, 'completion_tokens': 400}
        view = await w.run('alice', grant['grant_id'], limits=limits(max_output_tokens=1000))
        r = receipt(view)
        assert r['error_code'] == 'output_tokens_exceeded' and len(w.reads) == 2
        g = w.border.analysis_border.grants
        again = GrantStore(g.db_path, CEILINGS)                         # a Border restart
        state = again.budget(view['operation_id'])
        assert state['used']['output_tokens'] == 1200 and state['stopped'] == 'output_tokens_exceeded'
        with pytest.raises(c.ProtectedError, match='output_tokens_exceeded'):
            again.authorize_model(view['operation_id'])
        # Without usage the spend cannot be accounted: refused and latched.
        w.usage, w.reads[:] = None, []
        view = await w.run('alice', grant['grant_id'])
        assert receipt(view)['error_code'] == 'inference_usage_unavailable_exceeded' and w.reads == []
    scenario(tmp_path, body)


def test_tool_budget_and_scope_refusals_at_the_border(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        w.plans[w.subject('alice')] = CHAIN[:4]
        view = await w.run('alice', grant['grant_id'], limits=limits(max_tool_calls=3, max_inference_calls=4))
        r = receipt(view)
        assert r['error_code'] == 'tool_calls_exceeded' and [s['outcome'] for s in r['steps']] == ['finished'] * 3
        with pytest.raises(c.ProtectedError, match='request_exceeds_grant'):
            await w.prepare('alice', grant['grant_id'], limits=limits(max_tool_calls=11, max_inference_calls=12))
        with pytest.raises(c.ProtectedError, match='selection_not_supported'):
            await w.prepare('alice', grant['grant_id'], resources=['calculator', 'edge-1'])
        with pytest.raises(c.ProtectedError, match='selection_not_supported'):
            await w.prepare('alice', grant['grant_id'], tools=['subnet_calculator_v6'])
    scenario(tmp_path, body)


def test_unknown_step_is_reported_and_never_replayed(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        w.lose_step = 3
        view = await w.run('alice', grant['grant_id'])
        r = receipt(view)
        assert view['state'] == 'failed' and r['error_code'] == 'step_outcome_unknown' and r['effect_status'] == 'partial'
        assert [s['outcome'] for s in r['steps']] == ['finished', 'finished', 'unknown']
        ledger = pa.StepLedger(w.member.executor.state / 'steps.sqlite')
        with pytest.raises(pa.AnalysisRefused, match='prior_step_outcome_unknown'):
            ledger.claim(view['operation_id'], 'subnet_calculator', {'cidr': '10.99.0.0/24'}, pa.CALCULATOR, 6)
        # Reconciling again returns the same receipt; nothing re-runs.
        reads = list(w.reads)
        again = await w.settle('alice', view['operation_id'])
        assert again['result']['digest'] == view['result']['digest'] and w.reads == reads
    scenario(tmp_path, body)


def test_member_refuses_a_v3_approval_for_a_changed_binding(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        prepared = await w.prepare('alice', grant['grant_id'])
        w.member.executor.binding['tool_schema_sha256'] = '0' * 64
        view = await w.approve('alice', prepared)
        assert view['state'] == 'reconciliation_required' and w.reads == []
    scenario(tmp_path, body)


def test_denial_and_expiry(tmp_path):
    async def body(w):
        grant = await w.grant('alice')
        prepared = await w.prepare('alice', grant['grant_id'])
        denied = await w.approve('alice', prepared, 'deny')
        assert denied['state'] == 'refused' and denied['error_code'] == 'user_denied'
        prepared = await w.prepare('alice', grant['grant_id'])
        w.pair.now += 601_000
        with pytest.raises(c.ProtectedError, match='approval_expired'):
            await w.approve('alice', prepared)
    scenario(tmp_path, body)


def test_v1_routes_keep_their_named_mode_rule(tmp_path):
    """Named mode still refuses the legacy single-call route (spec 209); v3 is the named path."""
    async def body(w):
        w.pair.auth = w.sessions['owner']
        with pytest.raises(c.ProtectedError, match='named_review_required'):
            await w.pair.prepare()
    scenario(tmp_path, body)


def test_open_lab_cannot_use_analyses(tmp_path):
    async def body(w):
        from bgp.federation.protected_access import OpenLabAccess
        w.border.owner = object.__new__(OpenLabAccess)
        with pytest.raises(c.ProtectedError, match='named_review_required'):
            await w.border.analysis_grants({'auth_context': w.sessions['owner']})
    scenario(tmp_path, body)

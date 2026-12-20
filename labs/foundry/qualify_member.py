#!/usr/bin/env python3
"""Spec 246: live qualification of the protected member path on OpenClaw 2026.12.16 (x86_64, no emulation)
behind DefenseClaw 1.0.4 and Microsoft Foundry. Maintainer lab tool, not an installer.

It drives the production DockerExecutor with real containers: the official OpenClaw image, the relay image, the
Foundry guard image and the qualified native subnet calculator. The approval payload has the shape the Border signs;
signature, enrollment and HUD steps are not exercised here (they are unchanged and qualified by spec 233).

  qualify_member.py schema   LAB              # write the calculator inputSchema from a real tools/list
  qualify_member.py run      LAB  --host H --deployment D --agent-image ID --relay-image ID --guard-image ID
                                  --policy-manifest-sha256 X --cidr 192.0.2.0/26
  qualify_member.py analysis LAB  (same image flags) --scenario chain|revoke|budget|unknown   # spec 249, contract v3

LAB holds calc/, skill/subnet-calculator/SKILL.md, guard-config.yaml (0600), guard.env (0600, FOUNDRY_API_KEY and
DEFENSECLAW_GATEWAY_TOKEN), mcp-profile.json. The gateway token is read from guard.env for the broker; the Foundry
key is never read by this script.
"""

import argparse
import asyncio
import base64
import hashlib
import json
import os
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'mcp-servers/protocol-mcp'))


def schema(lab):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def main():
        params = StdioServerParameters(command=sys.executable, args=['-B', str(lab / 'calc/servers/subnetcalculator_mcp.py')],
                                       env={'PATH': os.defpath, 'HOME': str(lab)})
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                tool = next(t for t in tools if t.name == 'subnet_calculator')
                (lab / 'schema.json').write_text(json.dumps(tool.input_schema))
                print(json.dumps({'tools': sorted(t.name for t in tools)}))
    asyncio.run(main())


def token_from(env_file):
    for line in Path(env_file).read_text().splitlines():
        if line.startswith('DEFENSECLAW_GATEWAY_TOKEN='):
            return line.split('=', 1)[1]
    raise SystemExit('gateway token missing')


def build_config(lab, a):
    from bgp.federation import protected_docker as d
    from bgp.federation import protected_hosted as h
    from bgp.federation import protected_openclaw as oc
    os.environ['NETCLAW_LAB246_GUARD_TOKEN'] = token_from(lab / 'guard.env')
    hosted = {'schema_version': 1, 'provider': h.FOUNDRY_PROVIDER, 'model': a.deployment, 'egress_host': a.host,
              'max_output_tokens': 1024, 'call_timeout_seconds': 90, 'task_timeout_seconds': 180}
    h.validate_profile(hosted)
    guard_raw = (lab / 'guard-config.yaml').read_bytes()
    mcp = json.loads((lab / 'mcp-profile.json').read_text())
    config = {'state_dir': str(lab / 'state'), 'agent_image': a.agent_image, 'relay_image': a.relay_image,
              'docker': '/usr/bin/docker', 'docker_host': 'unix:///run/docker.sock',
              'guard_token_env': 'NETCLAW_LAB246_GUARD_TOKEN', 'sandbox_address_pool': '198.18.0.0/15',
              'relay_transport': 'unix', 'hosted': hosted, 'mcp': mcp,
              'guard': {'image': a.guard_image, 'config_file': str(lab / 'guard-config.yaml'),
                        'config_sha256': hashlib.sha256(guard_raw).hexdigest(),
                        'policy_manifest_sha256': a.policy_manifest_sha256, 'env_file': str(lab / 'guard.env')},
              'model_profile': {'provider': h.FOUNDRY_PROVIDER, 'model': a.deployment, 'runtime_kind': 'openclaw',
                                'runtime_version': oc.CURRENT, 'profile_id': h.profile_id(hosted),
                                'guard_policy_sha256': '0' * 64, 'profile_revision': '0' * 64}}
    d.validate_runtime_fields(config)
    bindings = d.revision_bindings(config)
    config['model_profile'].update({k: bindings[k] for k in ('guard_policy_sha256', 'profile_revision')})
    return config, mcp, bindings


def calculator_payload(config, cidr):
    """Local, unsigned executor preflight. This is never a Border enrollment or a user grant."""
    from bgp.federation import protected_docker as d
    from bgp.federation.protected_runtime import sha
    mcp, bindings = config['mcp'], d.revision_bindings(config)
    now = int(time.time() * 1000)
    arguments = {'cidr': cidr}
    review = {
        'principal': {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'Lab owner', 'roles': ['owner']},
        'border': {'installation_id': str(uuid.uuid4()), 'identity': 'lab246/border', 'key_id': 'lab246-border',
                   'authority_generation': 'lab246-1'},
        'member': {'installation_id': str(uuid.uuid4()), 'member_id': 'lab246/member', 'key_id': 'lab246-member',
                   'enrollment_generation': 'lab246-1'},
        'model_profile': dict(config['model_profile']),
        'tool_call': {'tool': mcp['tool'], 'tool_schema_sha256': bindings['tool_schema_sha256'], 'arguments': arguments,
                      'arguments_sha256': sha(arguments), 'device_ref': cidr,
                      'inventory_revision': mcp['selection_sha256'], 'endpoint_sha256': mcp['endpoint_sha256']},
        'limits': {'expires_at_ms': now + min(170, config['hosted']['task_timeout_seconds']) * 1000,
                   'inference_timeout_ms': config['hosted']['call_timeout_seconds'] * 1000, 'tool_timeout_ms': 30_000,
                   'max_inference_calls': 2, 'max_tool_calls': 1, 'max_output_bytes': 262_144},
        'change_request_ref': None}
    payload = {'approval_id': str(uuid.uuid4()), 'operation_id': str(uuid.uuid4()),
               'nonce': base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), 'issued_at_ms': now,
               **review, 'review_sha256': sha(review)}
    d.validate_catalog_bindings(config, payload)
    return payload


def run(lab, a):
    from bgp.federation import protected_docker as d
    from bgp.federation import protected_openclaw as oc
    config, mcp, bindings = build_config(lab, a)
    payload = calculator_payload(config, a.cidr)
    executor = d.DockerExecutor(config, manager=SimpleNamespace())
    approvals = []

    async def gate(proposed, invoke):
        # The owner approved exactly this call in the review; refuse anything else.
        if proposed != payload['tool_call']:
            raise SystemExit('gate: proposed call differs from the approved call')
        approvals.append(proposed['tool'])
        return await invoke()
    started = time.monotonic()
    try:
        result = asyncio.run(executor.run(payload, gate))
        outcome = {'status': 'completed', 'result': result}
    except Exception as exc:  # report the fixed code, never a secret
        outcome = {'status': 'refused_or_unknown', 'error': type(exc).__name__, 'code': getattr(exc, 'code', str(exc)[:200])}
    finally:
        executor.fence.close()
    outcome.update(operation_id=payload['operation_id'], seconds=round(time.monotonic() - started, 1),
                   gate_calls=approvals, runtime_version=oc.CURRENT, agent_image=a.agent_image,
                   profile_id=config['model_profile']['profile_id'], profile_revision=bindings['profile_revision'])
    print(json.dumps(outcome, indent=1, default=str))


TASK = ('Make exactly five subnet_calculator calls, one at a time. Call 1: 10.20.0.0/24. Each later call: the /24 '
        "whose network address is one address after the previous result's last_address (for example 10.20.0.255 "
        'is followed by 10.20.1.0/24). Then list each subnet with its first and last address, using only results '
        'the tool returned.')
OPEN_TASK = ('Starting at 10.20.0.0/24, call subnet_calculator on each adjacent /24 in turn (the next network '
             "address is one after the previous result's last_address) until you reach 10.20.9.0/24, then list them.")
SCENARIOS = {
    # name: (max_tool_calls, max_inference_calls, max_output_tokens, revoke_after, unknown_at)
    'chain': (6, 7, 30_000, None, None),      # >= 5 dependent calls, every one authorized by the Border
    'revoke': (6, 7, 30_000, 2, None),        # owner revokes the grant after step 2: later calls refused
    'budget': (3, 4, 30_000, None, None),     # 3 tool calls approved for a 10-call task: a 4th is refused
    'tokens': (6, 7, 600, None, None),        # output-token budget too small: the Border latches mid-run
    'unknown': (6, 7, 30_000, None, 3),       # step 3's outcome is lost after it started: stop, never replay
}


def analysis(lab, a):
    """Spec 249: one approved multi-step analysis on contract v3, for a named non-owner user."""
    from bgp.federation import protected_analysis as pa
    from bgp.federation import protected_contract as pc
    from bgp.federation import protected_docker as d
    from bgp.federation import protected_openclaw as oc
    from bgp.federation.enterprise_shared import AuditLog, SharedAgentAuthority
    config, mcp, bindings = build_config(lab, a)
    tools_max, inference_max, output_tokens, revoke_after, unknown_at = SCENARIOS[a.scenario]
    ceilings = json.loads((REPO / 'config/enterprise-budgets.json').read_text())['ceilings']
    owner = {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'Lab owner', 'roles': ['owner']}
    analyst = {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'Lab analyst', 'roles': ['operator']}
    member = {'installation_id': str(uuid.uuid4()), 'member_id': 'lab249-member', 'key_id': hashlib.sha256(b'lab249-member').hexdigest(),
              'enrollment_generation': 'lab249-1'}
    border = {'installation_id': str(uuid.uuid4()), 'identity': 'lab249/border', 'key_id': hashlib.sha256(b'lab249-border').hexdigest(),
              'authority_generation': 'lab249-1'}
    shared = SharedAgentAuthority(owner, tool_universe=pc.READ_ONLY_TOOLS)
    grant_id = shared.grant(owner, agent_id=member['member_id'], grantee=analyst, tools=[mcp['tool']], devices=[pa.CALCULATOR],
                            limits={'max_model_calls': 10, 'max_input_tokens': 400_000, 'max_output_tokens': 40_000,
                                    'max_tool_calls': 8, 'max_wall_seconds': 900, 'max_output_bytes': 1_048_576,
                                    'max_devices': 1}, ttl_ms=3_600_000)
    authority = pa.AnalysisAuthority(shared, ceilings)
    now = int(time.time() * 1000)
    limits = {'expires_at_ms': now + 590_000, 'inference_timeout_ms': 90_000, 'tool_timeout_ms': 30_000,
              'max_inference_calls': inference_max, 'max_tool_calls': tools_max, 'max_output_bytes': 262_144,
              'max_input_tokens': 300_000, 'max_output_tokens': output_tokens, 'max_wall_seconds': 600, 'max_devices': 1}
    spec = {'task': OPEN_TASK if a.scenario == 'budget' else TASK, 'tools': [mcp['tool']], 'resources': [pa.CALCULATOR],
            'tool_schema_sha256': bindings['tool_schema_sha256'], 'endpoint_sha256': mcp['endpoint_sha256'],
            'inventory_revision': pa.policy_revision(mcp)}
    review, session = authority.prepare(analyst, grant_id, border=border, member=member,
                                        model_profile=dict(config['model_profile']), analysis=spec, limits=limits)
    payload = {'approval_id': str(uuid.uuid4()), 'operation_id': str(uuid.uuid4()),
               'nonce': base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), 'issued_at_ms': now,
               **review, 'review_sha256': pc.sha256(review)}
    pc.validate_payload(pa.APPROVAL_V3, payload)
    d.validate_catalog_bindings(config, payload)
    operation = payload['operation_id']
    authority.bind(operation, session)
    decisions = []

    async def gate(step, effect):
        try:
            authority.authorize_step(operation, step)
        except pa.AnalysisRefused as exc:
            decisions.append({'ordinal': step['ordinal'], 'decision': 'refused', 'code': exc.code})
            raise
        decisions.append({'ordinal': step['ordinal'], 'decision': 'authorized'})
        evidence = await effect()
        if unknown_at == step['ordinal']:
            raise ConnectionError('injected: result lost after the read ran')
        if revoke_after == step['ordinal']:
            shared.revoke(owner, grant_id)
            decisions.append({'ordinal': step['ordinal'], 'decision': 'grant_revoked_by_owner'})
        return evidence

    model = SimpleNamespace(authorize=lambda: authority.authorize_model(operation),
                            charge=lambda usage: authority.charge_model(operation, usage))
    executor = d.DockerExecutor(config, manager=SimpleNamespace())
    started = time.monotonic()
    try:
        result = asyncio.run(executor.run(payload, gate, model_gate=model))
        outcome = {'status': 'completed', 'steps': result['steps'], 'usage': result['usage'],
                   'model_answer': result['output']['model_answer'],
                   'evidence': [{'network': e['output'].get('network'), 'first_address': e['output'].get('first_address'),
                                 'last_address': e['output'].get('last_address'),
                                 'independent_verification': e.get('independent_verification')}
                                for e in result['tool_evidence'] or []]}
    except Exception as exc:  # fixed codes only, never a secret
        outcome = {'status': 'refused_or_unknown', 'error': type(exc).__name__, 'code': getattr(exc, 'code', str(exc)[:200])}
    inference_calls = executor.fence.count(operation)
    executor.fence.close()
    ledger = pa.StepLedger(Path(config['state_dir']) / 'analysis-steps.sqlite')
    steps, replay = ledger.steps(operation), None
    if any(step['outcome'] == 'unknown' for step in steps):
        try:   # a restarted member trying to continue the same analysis
            ledger.claim(operation, mcp['tool'], {'cidr': '10.99.0.0/24'}, pa.CALCULATOR, limits['max_tool_calls'])
            replay = 'claimed'
        except pa.AnalysisRefused as exc:
            replay = exc.code
    records = shared.audit.records()
    outcome.update(scenario=a.scenario, operation_id=operation, seconds=round(time.monotonic() - started, 1),
                   gate=decisions, ledger=steps, inference_calls=inference_calls, replay_after_run=replay,
                   budget_remaining=session.budget.remaining(), budget_latched=session.budget.exhausted,
                   audit={'records': len(records), 'chain_valid': AuditLog.verify(records),
                          'events': [(r['event'], r['decision'], r['code']) for r in records]},
                   runtime_version=oc.CURRENT, profile_id=config['model_profile']['profile_id'],
                   limits={k: limits[k] for k in ('max_tool_calls', 'max_inference_calls', 'max_wall_seconds')})
    authority.close(operation)
    print(json.dumps(outcome, indent=1, default=str))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('step', choices=('schema', 'run', 'analysis'))
    p.add_argument('lab', type=Path)
    for flag in ('--host', '--deployment', '--agent-image', '--relay-image', '--guard-image', '--policy-manifest-sha256', '--cidr'):
        p.add_argument(flag)
    p.add_argument('--scenario', choices=sorted(SCENARIOS), default='chain')
    a = p.parse_args()
    os.umask(0o077)
    lab = a.lab.resolve()
    {'schema': lambda: schema(lab), 'run': lambda: run(lab, a), 'analysis': lambda: analysis(lab, a)}[a.step]()


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Spec 246: live qualification of the protected member path on OpenClaw 2026.12.16 (x86_64, no emulation)
behind DefenseClaw 1.0.4 and Microsoft Foundry. Maintainer lab tool, not an installer.

It drives the production DockerExecutor with real containers: the official OpenClaw image, the relay image, the
Foundry guard image and the qualified native subnet calculator. The approval payload has the shape the Border signs;
signature, enrollment and HUD steps are not exercised here (they are unchanged and qualified by spec 233).

  qualify_member.py schema   LAB              # write the calculator inputSchema from a real tools/list
  qualify_member.py run      LAB  --host H --deployment D --agent-image ID --relay-image ID --guard-image ID
                                  --policy-manifest-sha256 X --cidr 192.0.2.0/26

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


def run(lab, a):
    from bgp.federation import protected_docker as d
    from bgp.federation import protected_hosted as h
    from bgp.federation import protected_openclaw as oc
    from bgp.federation.protected_runtime import canonical, sha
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
    now = int(time.time() * 1000)
    arguments = {'cidr': a.cidr}
    review = {
        'principal': {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': 'Lab owner', 'roles': ['owner']},
        'border': {'installation_id': str(uuid.uuid4()), 'identity': 'lab246/border', 'key_id': 'lab246-border',
                   'authority_generation': 'lab246-1'},
        'member': {'installation_id': str(uuid.uuid4()), 'member_id': 'lab246/member', 'key_id': 'lab246-member',
                   'enrollment_generation': 'lab246-1'},
        'model_profile': dict(config['model_profile']),
        'tool_call': {'tool': mcp['tool'], 'tool_schema_sha256': bindings['tool_schema_sha256'], 'arguments': arguments,
                      'arguments_sha256': sha(arguments), 'device_ref': a.cidr,
                      'inventory_revision': mcp['selection_sha256'], 'endpoint_sha256': mcp['endpoint_sha256']},
        'limits': {'expires_at_ms': now + 170_000, 'inference_timeout_ms': 90_000, 'tool_timeout_ms': 30_000,
                   'max_inference_calls': 2, 'max_tool_calls': 1, 'max_output_bytes': 262_144},
        'change_request_ref': None}
    payload = {'approval_id': str(uuid.uuid4()), 'operation_id': str(uuid.uuid4()),
               'nonce': base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), 'issued_at_ms': now,
               **review, 'review_sha256': sha(review)}
    d.validate_catalog_bindings(config, payload)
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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('step', choices=('schema', 'run'))
    p.add_argument('lab', type=Path)
    for flag in ('--host', '--deployment', '--agent-image', '--relay-image', '--guard-image', '--policy-manifest-sha256', '--cidr'):
        p.add_argument(flag)
    a = p.parse_args()
    os.umask(0o077)
    lab = a.lab.resolve()
    schema(lab) if a.step == 'schema' else run(lab, a)


if __name__ == '__main__':
    main()

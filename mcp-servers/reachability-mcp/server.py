#!/usr/bin/env python3
"""reachability MCP server: communication analysis (issue #481, spec 262). Transport: stdio.

"Can this source reach this destination on this port, and if not, why?" Each answer is a verdict
(ALLOWED, BLOCKED, CONDITIONAL or INDETERMINATE), with its scope, every forward and return path hop by hop
with cited evidence, root causes, hypotheses, limitations and advisory remediation.

Read-only. The server runs only allowlisted `show` commands (IOS and IOS-XE over SSH) and REST GETs (BIG-IP).
It never changes a device and stores no credentials. The operator, not the agent, decides what it may reach:
every source comes from the environment, and the agent passes only the question.

    REACHABILITY_SNAPSHOT    a saved snapshot JSON (offline analysis; no device is contacted)
    REACHABILITY_TESTBED     a pyATS testbed (IOS/IOS-XE devices; credentials may be %ENV{NAME})
    REACHABILITY_BIGIP       comma-separated BIG-IP list, each `name=host[:port]` or `host[:port]` (named BIGIP_1, ...)
    REACHABILITY_KNOWN_HOSTS an OpenSSH known_hosts file: only pinned device host keys are accepted (recommended)
    REACHABILITY_F5_USER / REACHABILITY_F5_PASSWORD   BIG-IP REST credentials (read-only role recommended)
    REACHABILITY_INVENTORY   inventory JSON for targeted collection at scale (spec 260)
    REACHABILITY_CACHE       evidence cache directory (reused while fresh)
    REACHABILITY_INSECURE    "1" to accept a self-signed BIG-IP or ISE certificate (lab only)
    REACHABILITY_ISE         a Cisco ISE node host[:port] for endpoint sessions and downloadable ACLs (spec 267)
    REACHABILITY_ISE_USER / REACHABILITY_ISE_PASSWORD   ISE credentials (a read-only admin is enough)
    REACHABILITY_ACTIVE_KEY_FILE  the approval key (0600) that active-check authorizations are signed with (spec 276);
                             held by the approver and this server, never passed by or returned to the agent
    REACHABILITY_REQUESTER   who this server asks for (default netclaw-agent); an approver must be someone else
    REACHABILITY_NETSCALER   comma-separated NetScaler hosts (name=host[:port] or host): ADC virtual servers, members,
                             SNIPs, extended ACLs and HA state over NITRO, read-only (spec 274)
    REACHABILITY_NS_USER / REACHABILITY_NS_PASSWORD       NetScaler credentials (a read-only user is enough)
    REACHABILITY_APIC        a Cisco APIC host[:port]: ACI EPG, L3Out and contract policy between the endpoints (spec 272)
    REACHABILITY_APIC_USER / REACHABILITY_APIC_PASSWORD   APIC credentials (a read-only user is enough)
    REACHABILITY_FMC         a Cisco FMC host[:port]: configured access policies and deployment state of FTD devices (spec 271)
    REACHABILITY_FMC_USER / REACHABILITY_FMC_PASSWORD   FMC credentials (a read-only user is enough)

Protected, multi-user analyses use the contract v3 tool `reachability_analyze` instead (spec 261). It runs the
same engine over only the brokered device reads of that analysis.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analyze as cli  # noqa: E402
from reachability.model import Clarification, parse_natural  # noqa: E402

PROTOCOLS = ('icmp', 'tcp', 'udp')
LIMITS = {'max_devices': (1, 50), 'max_commands': (1, 200), 'max_age_minutes': (1, 1440), 'max_references': (1, 8),
          'max_result_tokens': (0, 200000)}
DEFAULT_RESULT_TOKENS = 24000           # spec 268: keep a result within an agent's context by default
MAX_RESULT_PATHS = 16


def sources() -> dict[str, Any]:
    """What the operator configured: names and kinds only, never credentials or file contents."""
    env = os.environ
    bigip = [h.strip() for h in env.get('REACHABILITY_BIGIP', '').split(',') if h.strip()]
    return {
        'snapshot': bool(env.get('REACHABILITY_SNAPSHOT')),
        'testbed': bool(env.get('REACHABILITY_TESTBED')),
        'bigip_hosts': len(bigip),
        'bigip_credentials': bool(env.get('REACHABILITY_F5_USER') and env.get('REACHABILITY_F5_PASSWORD')),
        'inventory': bool(env.get('REACHABILITY_INVENTORY')),
        'cache': bool(env.get('REACHABILITY_CACHE')),
        'ssh_host_keys_pinned': bool(env.get('REACHABILITY_KNOWN_HOSTS')),
        'ise': bool(env.get('REACHABILITY_ISE')),
        'ise_credentials': bool(env.get('REACHABILITY_ISE_USER') and env.get('REACHABILITY_ISE_PASSWORD')),
        'netscaler_hosts': len([h for h in env.get('REACHABILITY_NETSCALER', '').split(',') if h.strip()]),
        'netscaler_credentials': bool(env.get('REACHABILITY_NS_USER') and env.get('REACHABILITY_NS_PASSWORD')),
        'apic': bool(env.get('REACHABILITY_APIC')),
        'apic_credentials': bool(env.get('REACHABILITY_APIC_USER') and env.get('REACHABILITY_APIC_PASSWORD')),
        'fmc': bool(env.get('REACHABILITY_FMC')),
        'fmc_credentials': bool(env.get('REACHABILITY_FMC_USER') and env.get('REACHABILITY_FMC_PASSWORD')),
    }


def _named_bigips(value):
    """Each BIG-IP gets a name that carries no address: `name=host` as given, otherwise BIGIP_1, BIGIP_2, ..."""
    hosts = [h.strip() for h in value.split(',') if h.strip()]
    return [h if '=' in h else f'BIGIP_{i}={h}' for i, h in enumerate(hosts, 1)]


def _bounded(name, value):
    low, high = LIMITS[name]
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer from {low} to {high}')
    return value


def _request(request, source, destination, protocol, port, tenant):
    if request and (source or destination):
        raise ValueError('give either request (plain language) or source and destination, not both')
    if request:
        raw = parse_natural(request)
    elif source and destination:
        raw = {'source': source, 'destination': destination}
        if protocol:
            if protocol not in PROTOCOLS:
                raise ValueError(f'protocol must be one of {", ".join(PROTOCOLS)}')
            raw['protocol'] = protocol
        if port:
            raw['port'] = port
    else:
        raise ValueError('give request, or source and destination')
    if tenant:
        raw['tenant'] = tenant
    return raw


def analyze_flow(request: str = '', source: str = '', destination: str = '', protocol: str = '', port: int = 0,
                 tenant: str = '', compare: bool = False, reference: dict | None = None, max_devices: int = 20,
                 max_commands: int = 60, max_age_minutes: int = 15, max_references: int = 4,
                 remembered: list | None = None, max_result_tokens: int = DEFAULT_RESULT_TOKENS, visual: str = '',
                 active_authorization: str = '') -> dict[str, Any]:
    env = os.environ
    if visual and visual not in ('mermaid', 'svg', 'html'):
        return {'outcome': 'invalid_request', 'question': 'visual must be mermaid, svg or html'}
    try:
        for name, value in (('max_devices', max_devices), ('max_commands', max_commands),
                            ('max_age_minutes', max_age_minutes), ('max_references', max_references),
                            ('max_result_tokens', max_result_tokens)):
            _bounded(name, value)
        if reference is not None and (not isinstance(reference, dict) or not reference.get('source') or not reference.get('destination')):
            raise ValueError('reference must be a flow with at least source and destination')
        if remembered is not None and (not isinstance(remembered, list) or len(remembered) > 64):
            raise ValueError('remembered must be a list of at most 64 memory facts')
        raw = _request(request, source, destination, protocol, port, tenant)
    except (ValueError, Clarification) as exc:
        detail = exc.as_dict() if isinstance(exc, Clarification) else {'question': str(exc)}
        return {'outcome': 'invalid_request', **detail}
    have = sources()
    if not (have['snapshot'] or have['testbed'] or have['bigip_hosts'] or have['inventory'] or have.get('apic') or have.get('netscaler_hosts')):
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'the operator has not configured a snapshot, testbed, BIG-IP or inventory for this server'}
    if have['bigip_hosts'] and not have['bigip_credentials'] and not have['snapshot']:
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'BIG-IP hosts are set but REACHABILITY_F5_USER/REACHABILITY_F5_PASSWORD are not'}
    if have.get('ise') and not have.get('ise_credentials'):
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'REACHABILITY_ISE is set but REACHABILITY_ISE_USER/REACHABILITY_ISE_PASSWORD are not'}
    if have.get('netscaler_hosts') and not have.get('netscaler_credentials') and not have['snapshot']:
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'REACHABILITY_NETSCALER is set but REACHABILITY_NS_USER/REACHABILITY_NS_PASSWORD are not'}
    if have.get('netscaler_credentials'):
        os.environ['NS_USER'], os.environ['NS_PASS'] = env['REACHABILITY_NS_USER'], env['REACHABILITY_NS_PASSWORD']
    if have.get('apic') and not have.get('apic_credentials'):
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'REACHABILITY_APIC is set but REACHABILITY_APIC_USER/REACHABILITY_APIC_PASSWORD are not'}
    if have.get('apic_credentials'):
        os.environ['APIC_USER'], os.environ['APIC_PASS'] = env['REACHABILITY_APIC_USER'], env['REACHABILITY_APIC_PASSWORD']
    if have.get('fmc') and not have.get('fmc_credentials'):
        return {'outcome': 'not_configured', 'sources': have,
                'detail': 'REACHABILITY_FMC is set but REACHABILITY_FMC_USER/REACHABILITY_FMC_PASSWORD are not'}
    if have.get('fmc_credentials'):
        os.environ['FMC_USER'], os.environ['FMC_PASS'] = env['REACHABILITY_FMC_USER'], env['REACHABILITY_FMC_PASSWORD']
    if have.get('ise_credentials'):
        os.environ['ISE_USERNAME'], os.environ['ISE_PASSWORD'] = env['REACHABILITY_ISE_USER'], env['REACHABILITY_ISE_PASSWORD']
    if have['bigip_credentials']:
        # The collector reads F5_USER/F5_PASS; set them for this process only, from this server's own settings.
        os.environ['F5_USER'], os.environ['F5_PASS'] = env['REACHABILITY_F5_USER'], env['REACHABILITY_F5_PASSWORD']
    args = SimpleNamespace(
        snapshot=env.get('REACHABILITY_SNAPSHOT') or None, testbed=env.get('REACHABILITY_TESTBED') or None,
        bigip=_named_bigips(env.get('REACHABILITY_BIGIP', '')) or None,
        ise=(env.get('REACHABILITY_ISE') or None) if not env.get('REACHABILITY_SNAPSHOT') else None,
        fmc=(env.get('REACHABILITY_FMC') or None) if not env.get('REACHABILITY_SNAPSHOT') else None,
        apic=(env.get('REACHABILITY_APIC') or None) if not env.get('REACHABILITY_SNAPSHOT') else None,
        netscaler=None if env.get('REACHABILITY_SNAPSHOT') else
        [h if '=' in h else f'NS_{i}={h}' for i, h in enumerate([x.strip() for x in env.get('REACHABILITY_NETSCALER', '').split(',') if x.strip()], 1)] or None,
        insecure=env.get('REACHABILITY_INSECURE') == '1', cache=env.get('REACHABILITY_CACHE') or None,
        inventory=None if env.get('REACHABILITY_SNAPSHOT') else env.get('REACHABILITY_INVENTORY') or None,
        tenant=None, max_age_min=max_age_minutes, max_devices=max_devices, max_commands=max_commands,
        reference=reference, compare=compare, max_references=max_references, remembered=remembered,
        max_tool_calls=64, max_retries=4, max_concurrency=4, max_result_tokens=max_result_tokens,
        requester=env.get('REACHABILITY_REQUESTER') or 'netclaw-agent', active_authorization=active_authorization or None,
        active_key_file=env.get('REACHABILITY_ACTIVE_KEY_FILE') or None)
    try:
        code, payload = cli.run(args, raw)
    except Exception as exc:     # a collection failure is reported by type only, so no credential can leak
        return {'outcome': 'collection_failed', 'error_type': type(exc).__name__}
    if code == 3:
        return {'outcome': 'clarification', **payload['clarification']}
    if code == 4:
        return {'outcome': 'budget_exhausted', **payload}
    from reachability.model import fit_tokens
    result = payload.as_dict(max_age_ms=max_age_minutes * 60000)
    result['paths'] = result.get('paths', [])[:MAX_RESULT_PATHS]
    result = fit_tokens(result, max_result_tokens)
    from reachability.memory import facts
    out = {'outcome': 'result', 'explanation': payload.explanation, 'result': result, 'memory_facts': facts(payload)}
    if visual:
        # Spec 275 (AC36): a rendering of the same (fitted) result, with its evidence; device text is escaped.
        from reachability.render import render
        out['visual'] = {'format': visual, 'content': render(result, visual)}
    return out


def build():
    from fastmcp import FastMCP
    mcp = FastMCP('reachability')

    @mcp.tool()
    def reachability_analyze(request: str = '', source: str = '', destination: str = '', protocol: str = '',
                             port: int = 0, tenant: str = '', compare: bool = False, reference: dict | None = None,
                             max_devices: int = 20, max_commands: int = 60, max_age_minutes: int = 15,
                             max_references: int = 4, remembered: list | None = None,
                             max_result_tokens: int = DEFAULT_RESULT_TOKENS, visual: str = '',
                             active_authorization: str = '') -> dict[str, Any]:
        """Analyze whether a source can reach a destination, and why not. Read-only.

        Give either `request` in plain language ("can 10.0.12.85 reach 10.0.13.212 on tcp 443") or `source`,
        `destination`, `protocol` (icmp, tcp, udp) and `port`. A missing port or an ambiguous source is answered
        with a clarifying question (outcome `clarification`), never guessed. `compare` derives a known-working
        reference flow from the evidence and reports the earliest divergence; `reference` supplies one.
        Device and command budgets bound collection; an exhausted budget returns `budget_exhausted`.
        Outcomes: result, clarification, budget_exhausted, invalid_request, not_configured, collection_failed.
        Remediation in a result is advisory only: nothing is ever changed.

        Memory (spec 263): pass `remembered`, the facts `memory_get_facts` returned for the flow entity
        (`flow:<source>-><destination>`) and for the VPN devices involved. Remembered working references are tried first
        and used only if they still work now; remembered VPN topology adds hypotheses and change detection, never a
        confirmed root cause. Each result carries `memory_facts` to store with `memory_record_fact`.

        Budgets (spec 268): `max_result_tokens` (default 24000, 0 for no limit) shortens long lists in the result and
        records what was cut under `truncated`; the verdict, root causes and limitations are always complete.

        Visual output (spec 275): `visual` = mermaid (a flowchart for chat or Markdown), svg (one lane per path, a box per
        hop with its evidence) or html (a self-contained, script-free report with the evidence table) adds `visual`.

        Active checks (spec 276): a live result proposes `active_verification.plan` (ping and traceroute from the first
        managed router). They send traffic, so they run only when `active_authorization` carries an authorization a
        person other than the requester issued for that exact plan with approve_active.py. Never mint, guess or reuse
        one; ask the operator. Without it the checks are only proposed."""
        return analyze_flow(request, source, destination, protocol, port, tenant, compare, reference,
                            max_devices, max_commands, max_age_minutes, max_references, remembered, max_result_tokens, visual,
                            active_authorization)

    @mcp.tool()
    def reachability_sources() -> dict[str, Any]:
        """Which evidence sources the operator configured for this server (kinds and counts only)."""
        return {'sources': sources(), 'read_only': True,
                'platforms': ['ios', 'iosxe', 'bigip', 'netscaler'],
                'collection': 'allowlisted show commands over SSH and REST GETs; no configuration changes'}
    return mcp


if __name__ == '__main__':
    build().run(transport='stdio')

#!/usr/bin/env python3
"""Read-only communication analysis from the command line (issue #481, spec 248).

  analyze.py --snapshot snap.json "can 10.0.12.85 reach 10.0.13.212 on tcp 443"
  analyze.py --testbed testbed.yaml --bigip HOST:PORT --cache DIR --json '{"source":..., ...}'

Live mode uses allowlisted SSH reads and REST queries. APIC and FMC also perform a login.
The operator selects a testbed with pinned SSH host keys or private REST source profiles.
Legacy single-endpoint settings use environment references. Keep evidence and conclusions private.
"""

import argparse
import json
import os
import re
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reachability import collect, nxos, platforms  # noqa: E402
from source_profiles import SourceRefused, bind, require  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget, BudgetExhausted, Clarification, normalize, parse_natural, redact  # noqa: E402


def _env(value):
    m = re.fullmatch(r'%ENV\{(\w+)\}', str(value or ''))
    return os.environ.get(m.group(1), '') if m else value


def _ssh_binding(args, device, entry=None):
    """Only the testbed supplies the SSH destination and credentials, even in targeted mode."""
    from functools import partial
    from source_profiles import cache_root
    cred = (device.get('credentials') or {}).get('default') or {}
    conn = next((v for v in device.get('connections', {}).values() if isinstance(v, dict)
                 and v.get('ip') and v.get('protocol', 'ssh') == 'ssh'), None)
    require(conn, 'testbed_ssh_connection_required')
    address, port = str(conn['ip']), int(conn.get('port', 22))
    if entry is not None:
        require(entry.get('host', address) == address and int(entry.get('port', port)) == port,
                'inventory_source_mismatch')
    tenant = device.get('tenant') or (device.get('custom') or {}).get('tenant')
    require(tenant is None or tenant == args.tenant, 'source_tenant_mismatch')
    known = os.environ.get('REACHABILITY_KNOWN_HOSTS') or None
    lab = getattr(args, 'lab_allow_unknown_ssh', False)
    require(known or lab is True, 'ssh_known_hosts_required')
    require(not (known and lab), 'conflicting_ssh_policy')
    stamp = None
    if known:
        st = Path(known).stat()
        stamp = (st.st_dev, st.st_ino, st.st_mtime_ns)
    user, password = _env(cred.get('username')), _env(cred.get('password'))
    require(user and password, 'source_credentials_required')
    run = partial(collect.ssh_runner, address, user, password, port=port, known_hosts=known, lab_allow_unknown=lab)
    cache = cache_root(args.cache, args.tenant, device.get('os'), address, port, lab, stamp)
    return run, cache


def live_snapshot(args, budget):
    import yaml
    from reachability import asa as _asa
    sources = args.rest_sources if hasattr(args, 'rest_sources') else bind(args, {})
    jobs_ios, jobs_f5, jobs_asa = [], [], []
    gaps = []
    age = getattr(args, 'max_age_min', 15) * 60000
    args.asa_runners = {}
    args.ios_runner_factory = {}
    if args.testbed:
        tb = yaml.safe_load(Path(args.testbed).read_text())
        for name, device in (tb.get('devices') or {}).items():
            if not isinstance(device, dict):
                gaps.append(platforms.gap(name, None, 'invalid_evidence', 'testbed', args.tenant))
                continue
            tenant = device.get('tenant') or (device.get('custom') or {}).get('tenant')
            if tenant and args.tenant and args.tenant != tenant:
                continue
            kind = platforms.canonical(device.get('os'))
            if kind not in platforms.SSH:
                gaps.append(platforms.gap(name, kind, 'unsupported_platform' if kind else 'missing_platform',
                                          'testbed', tenant or args.tenant))
                continue
            require(all(s.name != name for s in sources), 'duplicate_source')
            factory, cache = _ssh_binding(args, device)
            if kind in ('asa', 'ftd'):
                run = collect.with_retries(factory(allow=_asa.allowed), budget)
                args.asa_runners[name] = run
                if kind == 'ftd':
                    args.ftd_names = getattr(args, 'ftd_names', []) + [name]
                jobs_asa.append((name, lambda name=name, run=run, cache=cache: collect.collect_asa(
                    name, run, budget=budget, cache=cache, max_age_ms=age, tenant=args.tenant)))
                continue
            if kind == 'nxos':
                run = collect.with_retries(factory(allow=nxos.allowed), budget)
                jobs_ios.append((name, lambda name=name, run=run, cache=cache: collect.collect_nxos(
                    name, run, budget=budget, cache=cache, max_age_ms=age, tenant=args.tenant, ipv6=getattr(args, 'ipv6', False))))
                continue
            run = collect.with_retries(factory(), budget)
            args.ios_runner_factory[name] = lambda allow, factory=factory: factory(allow=allow)
            jobs_ios.append((name, lambda name=name, run=run, cache=cache: collect.collect_iosxe(
                name, run, budget=budget, cache=cache, max_age_ms=age, tenant=args.tenant, ipv6=getattr(args, 'ipv6', False))))
    for source in sources:
        if source.kind == 'bigip':
            get = collect.with_retries(source.client(collect.rest_getter), budget)
            jobs_f5.append((source.name, lambda s=source, get=get: collect.collect_bigip(
                s.name, get, budget=budget, cache=s.cache(args.cache), max_age_ms=age, tenant=s.tenant)))
    done = collect.collect_all(jobs_ios + jobs_f5 + jobs_asa, budget)
    last = len(jobs_ios) + len(jobs_f5)
    snap = collect.snapshot(done[:len(jobs_ios)], done[len(jobs_ios):last])
    if gaps:
        snap['platform_gaps'] = gaps
    if jobs_asa:
        snap['asa'] = dict(done[last:])
    for source in sources:
        name = source.name
        options = dict(budget=budget, cache=source.cache(args.cache), max_age_ms=age, tenant=source.tenant)
        if source.kind == 'ise':
            get = collect.with_retries(source.client(collect.ise_getter), budget)
            snap['ise'] = dict(collect.collect_ise(name, get, getattr(args, 'ise_addresses', []), **options), name=name)
        elif source.kind == 'netscaler':
            get = collect.with_retries(source.client(collect.nitro_getter), budget)
            snap.setdefault('netscaler', {})[name] = collect.collect_netscaler(name, get, **options)
        elif source.kind == 'apic':
            snap['aci'] = collect.collect_aci(name, lambda s=source: s.client(collect.ApicApi), **options)
        elif source.kind == 'fmc':
            snap['fmc'] = collect.collect_fmc(name, lambda s=source: s.client(collect.FmcApi),
                                              devices=getattr(args, 'ftd_names', None) or None, **options)
    return snap


def _asa_traces(a, request, snap, budget, kw, result):
    """Spec 270 (AC27): with --asa-trace, run the packet-tracer commands the analysis names on each ASA it crossed, then
    analyze again with that simulation evidence."""
    runners = getattr(a, 'asa_runners', None) or {}
    want = {}
    for sim in result.device_simulations:
        if sim['status'] == 'not_collected' and sim['device'] in runners:
            want.setdefault(sim['device'], []).append(sim['command'])
    if not want:
        return result
    for name, cmds in want.items():
        out = snap['asa'][name]['outputs']
        for c in cmds:
            budget.charge(1, new_device=False)
            out[c] = redact(runners[name](c))
    return analyze(request, snap, **kw)


def _active(a, request, snap, budget, result):
    """Spec 276 (AC51): propose active checks; run them only under a valid independent authorization of the exact plan."""
    from reachability import active as _act
    from reachability.model import Evidence, EvidenceClass
    platforms = {n: d.get('platform', 'iosxe') for n, d in (snap.get('devices') or {}).items()}
    plan = _act.plan(result.as_dict(), platforms)
    av = {'plan': plan, 'status': 'proposed' if plan else 'not_applicable', 'requester': getattr(a, 'requester', None)}
    token = getattr(a, 'active_authorization', None)
    if token and plan:
        try:
            key_file = getattr(a, 'active_key_file', None) or os.environ.get('REACHABILITY_ACTIVE_KEY_FILE')
            if not key_file:
                raise _act.AuthorizationError('no approval key is configured (REACHABILITY_ACTIVE_KEY_FILE)')
            if a.snapshot or a.inventory:
                raise _act.AuthorizationError('active checks need live device access (a testbed), not a snapshot')
            factory = getattr(a, 'ios_runner_factory', {}) or {}
            if any(i['device'] not in factory for i in plan['items']):
                raise _act.AuthorizationError('a planned device has no live connection in this run')
            ledger = os.environ.get('REACHABILITY_ACTIVE_LEDGER') or str(Path(key_file).with_name('active-ledger'))
            payload = _act.verify(token, plan, _act.read_key(key_file), requester=a.requester, ledger=ledger)
        except (_act.AuthorizationError, OSError) as exc:
            av.update(status='refused', reason=str(exc))
            result.active_verification = av
            result.limitations.append(f'active verification refused: {exc}')
            return result
        av.update(status='executed', approver=payload['approver'], authorization_expires_ms=payload['expires_ms'], checks=[])
        allowed = {i['command'] for i in plan['items']}
        now = int(time.time() * 1000)
        for n, item in enumerate(plan['items'], 1):
            budget.charge(1, new_device=False)
            run = factory[item['device']](lambda c: c in allowed)
            out = redact(run(item['command']))
            chk = _act.compare(item, out)
            eid = f'ev-active-{n}'
            result.evidence.append(Evidence(eid, EvidenceClass.OPERATIONAL, item['device'], 'active-verification', item['command'],
                                            f"{item['kind']}: {chk['status']}" + (f" ({chk['observed']['success_percent']}% echo replies)"
                                                                                  if item['kind'] == 'icmp-echo' and chk.get('observed') else ''),
                                            now, now, platform=platforms.get(item['device'])))
            chk['evidence'] = [eid]
            av['checks'].append(chk)
            if chk['status'] == 'disagrees':
                result.conflicts.append({'kind': 'active_verification_disagrees', 'device': item['device'], 'command': item['command'],
                                         'analysis': item['analysis_status'], 'observed': chk['observed'], 'evidence': [eid],
                                         'explanation': 'the probe and the passive analysis differ; ICMP may be treated unlike the flow, and the probe '
                                                        "is sourced from the router's interface, not the client: neither is assumed right"})
            elif chk['status'] == 'agrees':
                result.contributing.append({'statement': f"active check on {item['device']} agrees: {item['command']}", 'evidence': [eid]})
    elif token:
        av.update(status='refused', reason='no active checks can be planned for this flow')
    result.active_verification = av
    return result


def targeted_fetch(args, budget):
    import yaml
    tb = (yaml.safe_load(Path(args.testbed).read_text()) or {}).get('devices', {}) if args.testbed else {}

    age = getattr(args, 'max_age_min', 15) * 60000

    def fetch(name, entry):
        from source_profiles import targeted_bigip
        require(entry.get('tenant') in (None, args.tenant), 'source_tenant_mismatch')
        if entry.get('platform') == 'bigip':
            source = targeted_bigip(args, name, entry)
            get = collect.with_retries(source.client(collect.rest_getter), budget)
            return collect.collect_bigip(name, get, budget=budget, cache=source.cache(args.cache), max_age_ms=age, tenant=source.tenant)
        device = tb.get(name)
        require(device, 'missing_testbed_device')
        if platforms.canonical(device.get('os')) == entry.get('platform') == 'nxos':
            factory, cache = _ssh_binding(args, device, entry)
            run = collect.with_retries(factory(allow=nxos.allowed), budget)
            return collect.collect_nxos(name, run, budget=budget, cache=cache, max_age_ms=age, tenant=args.tenant,
                                        ipv6=getattr(args, 'ipv6', False))
        if platforms.canonical(device.get('os')) not in platforms.IOS or entry.get('platform') not in platforms.IOS:
            raise platforms.UnsupportedTarget(device.get('os'))
        factory, cache = _ssh_binding(args, device, entry)
        run = collect.with_retries(factory(), budget)
        return collect.collect_iosxe(name, run, budget=budget, cache=cache, max_age_ms=age, tenant=args.tenant,
                                     ipv6=getattr(args, 'ipv6', False))
    return fetch


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('request', help='plain-language request, or JSON with --json')
    p.add_argument('--json', action='store_true')
    p.add_argument('--snapshot')
    p.add_argument('--evidence-profile',default=os.environ.get('REACHABILITY_EVIDENCE_PROFILE') or None,
                   help='single private subject-bound evidence profile, no native fallback')
    p.add_argument('--testbed')
    p.add_argument('--bigip', action='append')
    p.add_argument('--source-profiles', default=os.environ.get('REACHABILITY_SOURCE_PROFILES') or None,
                   help='private JSON file binding one tenant to REST sources and credential files')
    p.add_argument('--lab-allow-unknown-ssh', action='store_true',
                   help='LAB ONLY: skip SSH identity verification, incompatible with known hosts or source profiles')
    p.add_argument('--insecure', action='store_true', help='LAB ONLY: disable certificate and hostname checks for legacy REST')
    p.add_argument('--ise', help='Cisco ISE host[:port]: read the endpoints\' sessions and downloadable ACLs (spec 267); '
                                  'credentials from ISE_USERNAME/ISE_PASSWORD (a read-only admin is enough)')
    p.add_argument('--cache')
    p.add_argument('--conclusions', help='stored conclusions file (default: conclusions.json in --cache); earlier conclusions '
                                         'for the flow are checked and invalidated when their evidence changed (spec 269)')
    p.add_argument('--netscaler', action='append', help='NetScaler (Citrix ADC) name=host[:port]: virtual servers, services, '
                   'members, SNIPs, routes, extended ACLs and HA state over NITRO (spec 274); credentials from NS_USER/NS_PASS')
    p.add_argument('--apic', help='Cisco APIC host[:port]: evaluate ACI EPGs, L3Out external EPGs and contracts between the '
                                   'endpoints (spec 272); credentials from APIC_USER/APIC_PASS (a read-only user is enough)')
    p.add_argument('--fmc', help='Cisco FMC host[:port]: compare the configured access policy with the policy deployed on FTD '
                                  'devices (spec 271); credentials from FMC_USER/FMC_PASS (a read-only user is enough)')
    p.add_argument('--asa-trace', action='store_true', help='run ASA packet-tracer for each ASA hop and compare it with the analysis (spec 270)')
    p.add_argument('--tenant')
    p.add_argument('--max-age-min', type=int, default=15)
    p.add_argument('--max-devices', type=int, default=20)
    p.add_argument('--max-commands', type=int, default=60)
    p.add_argument('--max-tool-calls', type=int, default=64, help='engine runs: the analysis, references and targeted rounds (spec 268)')
    p.add_argument('--max-retries', type=int, default=4, help='retries of transient collection failures (spec 268)')
    p.add_argument('--max-concurrency', type=int, default=4, help='devices collected at the same time (spec 268)')
    p.add_argument('--max-result-tokens', type=int, default=0, help='shorten the JSON result to this many tokens (0: no limit)')
    p.add_argument('--requester', default=os.environ.get('REACHABILITY_REQUESTER') or os.environ.get('USER') or 'unknown',
                   help='who asks; an active-check authorization must be approved by someone else (spec 276)')
    p.add_argument('--active-authorization', help='an authorization from approve_active.py for the proposed active-check plan '
                   '(spec 276); without it active checks are only proposed')
    p.add_argument('--active-key-file', help='the approval key file (0600); default REACHABILITY_ACTIVE_KEY_FILE')
    p.add_argument('--output', choices=('text', 'json', 'mermaid', 'svg', 'html'), default='text',
                   help='text, json, or a visual rendering with its evidence: mermaid, svg or a self-contained html report (spec 275)')
    p.add_argument('--reference', help='a known-working flow as JSON, e.g. {"source":..., "destination":..., "port":...} (spec 258)')
    p.add_argument('--compare', action='store_true', help='derive a working reference flow from the evidence and compare (spec 258)')
    p.add_argument('--max-references', type=int, default=4, help='reference analyses allowed when deriving (spec 258)')
    p.add_argument('--remembered', help='JSON list of facts from the memory MCP (memory_get_facts) to reuse (spec 263)')
    p.add_argument('--memory-facts', action='store_true', help='print memory-ready facts with the result (spec 263)')
    p.add_argument('--inventory', help='JSON {name: {platform, host, port, addresses, tenant}}: collect only the devices the '
                                       'flow reaches, starting at the source (spec 260). IOS and NX-OS credentials come from --testbed '
                                       'by device name; BIG-IP credentials from F5_USER/F5_PASS')
    a = p.parse_args(argv)
    if not a.snapshot and (a.insecure or a.lab_allow_unknown_ssh):
        print('LAB ONLY. A peer verification check was explicitly disabled.', file=sys.stderr)
    try:
        if a.evidence_profile is not None:
            require(not (a.remembered or a.memory_facts),'broker_memory_uses_authorized_provider')
        if a.remembered:
            a.remembered = json.loads(Path(a.remembered).read_text())
        code, payload = run(a, json.loads(a.request) if a.json else parse_natural(a.request))
    except SourceRefused as exc:
        print(json.dumps({'outcome': 'collection_refused', 'reason': str(exc)}))
        return 2
    except Exception as exc:  # Library diagnostics can include an endpoint, path or login response.
        print(json.dumps({'outcome': 'collection_failed', 'error_type': type(exc).__name__}))
        return 2
    if code == 0:
        result = payload
        from reachability.model import fit_tokens
        if a.evidence_profile is not None:
            from reachability.adaptive import project
            try:
                out = project(result)
                view = out['explanation']
                if a.output == 'json':
                    view = json.dumps(out)
                elif a.output in ('mermaid', 'svg', 'html') and not out.get('truncated'):
                    from reachability.render import render
                    rendered = render(out, a.output)
                    if (len(rendered.encode())+3)//4 <= result.budget.max_result_tokens:
                        view = rendered
                result._broker.verify_disclosure()
            except Exception:
                print(json.dumps({'outcome':'collection_refused','reason':'evidence_profile_refused'}))
                return 2
            print(view)
            return 0
        out = fit_tokens(result.as_dict(max_age_ms=a.max_age_min * 60000), a.max_result_tokens)
        if a.memory_facts:
            from reachability.memory import facts
            out['memory_facts'] = facts(result)
        if a.output in ('mermaid', 'svg', 'html') and not a.memory_facts:
            from reachability.render import render
            print(render(out, a.output))
        else:
            print(json.dumps(out, indent=2, default=str) if a.output == 'json' or a.memory_facts else out.get('explanation',result.explanation))
    else:
        print(json.dumps(payload, indent=2))
    return code


def _conclude(a, result):
    """Spec 269 (AC16): check stored conclusions for this flow against the current evidence, invalidate the ones whose
    evidence changed, and store this one. The store is `--conclusions`, or `conclusions.json` in the cache."""
    path = getattr(a, 'conclusions', None) or (str(Path(a.cache) / 'conclusions.json') if getattr(a, 'cache', None) else None)
    if path:
        from reachability.conclusions import Store
        Store(path).apply(result, int(time.time() * 1000), a.max_age_min * 60000)
    return result


def _profiled(a,raw):
    from reachability.adaptive import investigate
    from reachability.evidence_runtime import standalone
    require(not any(getattr(a,k,None) for k in ('snapshot','source_profiles','testbed','inventory','cache',
        'bigip','apic','fmc','ise','netscaler','insecure','lab_allow_unknown_ssh','asa_trace','active_authorization',
        'remembered','memory_facts','conclusions')), 'evidence_profile_conflict')
    if a.tenant:
        require(raw.get('tenant',a.tenant)==a.tenant,'source_tenant_mismatch')
        raw['tenant']=a.tenant
    budget=Budget(max_device_queries=a.max_devices,max_commands=a.max_commands,max_tool_calls=a.max_tool_calls,
                  max_retries=0,max_concurrency=1,max_result_tokens=a.max_result_tokens)
    try:
        require(a.evidence_profile and a.requester and a.max_age_min>0 and a.max_references>=1 and
                min(a.max_devices,a.max_commands,a.max_tool_calls,a.max_result_tokens)>=0,'profile_limits')
        broker=standalone(a.evidence_profile,a.requester,budget=budget)
        broker.age=min(broker.age,a.max_age_min*60000)
        reference=json.loads(a.reference) if isinstance(a.reference,str) else a.reference
        return 0, investigate(broker,raw,reference=reference,compare=a.compare)
    except Clarification as c:
        return 3, {'clarification':c.as_dict()}
    except Exception:
        raise SourceRefused('evidence_profile_refused') from None


def run(a, raw):
    """One analysis (shared by the CLI and the MCP server, spec 262). Returns (0, result), (3, clarification)
    or (4, budget exhausted)."""
    raw = dict(raw)
    if getattr(a,'evidence_profile',None) is not None:
        return _profiled(a, raw)
    from reachability import memory as _memory
    remembered = getattr(a, 'remembered', None)
    remembered = None if remembered is None else _memory.parse(remembered, int(time.time() * 1000), a.max_age_min * 60000)
    if a.tenant and 'tenant' not in raw:
        raw['tenant'] = a.tenant
    budget = Budget(max_device_queries=a.max_devices, max_commands=a.max_commands,
                    max_tool_calls=getattr(a, 'max_tool_calls', 64), max_retries=getattr(a, 'max_retries', 4),
                    max_concurrency=getattr(a, 'max_concurrency', 4), max_result_tokens=getattr(a, 'max_result_tokens', 0))
    try:
        if not a.snapshot:
            a.rest_sources = bind(a, raw)
        request = normalize(raw)
        a.ipv6 = request.source.family == 6            # spec 265: collect IPv6 evidence only for IPv6 questions
        a.ise_addresses = [e.address for e in (request.source, request.destination) if not e.is_network]
        if a.inventory and not a.snapshot:
            from reachability.targeted import Inventory, analyze_targeted
            inv = Inventory(json.loads(Path(a.inventory).read_text()))
            # A request may narrow a trusted inventory. It cannot expand an operator's bound tenant.
            if a.tenant is not None:
                require(request.tenant == a.tenant, 'source_tenant_mismatch')
            a.tenant = request.tenant
            if not getattr(a, 'source_profiles', None):
                require(sum(d.get('platform') == 'bigip' for d in inv.entries.values()) <= 1,
                        'multiple_hosts_require_source_profiles')
            result, _ = analyze_targeted(request, inv, targeted_fetch(a, budget), budget=budget,
                                         max_age_ms=a.max_age_min * 60000, mode='targeted-live')
            return 0, _conclude(a, _memory.apply(result, remembered))
        snap = json.loads(Path(a.snapshot).read_text()) if a.snapshot else live_snapshot(a, budget)
        snap.setdefault('devices', {})
        kw = dict(max_age_ms=a.max_age_min * 60000, mode='snapshot' if a.snapshot else 'targeted-live', budget=budget)
        if a.reference or a.compare:
            from reachability.reference import compare
            reference = a.reference if isinstance(a.reference, dict) else json.loads(a.reference) if a.reference else None
            refs = _memory.reference_requests(remembered, request) if remembered and not reference else ()
            return 0, _conclude(a, _memory.apply(compare(request, snap, reference, max_references=a.max_references, remembered=refs, **kw), remembered))
        result = analyze(request, snap, **kw)
        if getattr(a, 'asa_trace', False) and not a.snapshot:
            result = _asa_traces(a, request, snap, budget, kw, result)
        result = _active(a, request, snap, budget, result)
        return 0, _conclude(a, _memory.apply(result, remembered))
    except Clarification as c:
        return 3, {'clarification': c.as_dict()}
    except BudgetExhausted as b:
        return 4, {'budget_exhausted': b.which, 'budget': budget.as_dict()}

if __name__ == '__main__':
    sys.exit(main())

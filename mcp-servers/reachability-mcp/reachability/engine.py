# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Analyze one communication request against collected evidence.

Milestone 1 (spec 248) evaluates routing and forwarding on IOS/IOS-XE and
F5 BIG-IP, and load-balancer legs. Dimensions it does not evaluate yet (interface
ACLs, NAT rules, VPN, firewalls) are never assumed permissive: if they are
configured on the path the verdict is CONDITIONAL and says what is unevaluated.
"""

from __future__ import annotations

import ipaddress
import time

from . import f5 as _f5
from . import iosxe
from .model import (AnalysisResult, Clarification, Evidence, EvidenceClass, Hop, Path, Scope, Verdict, redact)
from .routing import Device, Route, walk

STALE_DEFAULT_MS = 15 * 60 * 1000
_ROUTE_CMDS = ('show ip route vrf *', 'show ip route')
_CONFIG_PREFIX = 'show running-config'


def _ev(result, counter, cls, device, source, observation, summary, observed, collected, **kw):
    counter[0] += 1
    return result.add_evidence(Evidence(f'ev{counter[0]}', cls, device, source, observation, redact(summary),
                                        observed, collected, **kw))


def build(snapshot, result, counter, tenant):
    """Parse evidence into Devices. Parse failures and other tenants' devices never enter the model."""
    devices, configs, failures, vips = {}, {}, [], {}
    for name, d in (snapshot.get('devices') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        out = d.get('outputs') or {}
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        src = d.get('source', 'iosxe-ssh')
        ver = iosxe.parse_version(out.get('show version', ''))
        try:
            route_cmd = next((c for c in _ROUTE_CMDS if c in out), None)
            if route_cmd is None:
                raise iosxe.ParseError('route_output_missing')
            tables = iosxe.parse_routes(out[route_cmd])
            brief = iosxe.parse_interface_brief(out.get('show ip interface brief'))
            cfg_cmd = next((c for c in out if c.startswith(_CONFIG_PREFIX)), None)
            cfg = iosxe.parse_config(out[cfg_cmd]) if cfg_cmd else None
        except iosxe.ParseError as exc:
            failures.append(f'{name}: evidence could not be parsed ({exc.what}); the device is excluded, not assumed empty')
            continue
        ribs = {vrf: [Route(ipaddress.ip_network(r['prefix']), r['protocol'], r['code'], r['ad'], r['metric'], r['next_hops'])
                      for r in routes] for vrf, routes in tables.items()}
        interfaces = {}
        for iname, b in brief.items():
            c = (cfg or {}).get('interfaces', {}).get(iname, {})
            addrs = list(c.get('addresses') or [])
            if b['ip'] and not any(a.startswith(b['ip'] + '/') for a in addrs):
                # Address learned (for example DHCP): take its length from the connected route.
                plen = next((r.prefix.prefixlen for rs in ribs.values() for r in rs
                             if r.protocol == 'connected' and r.next_hops[0]['interface'] == iname), 32)
                addrs.append(f"{b['ip']}/{plen}")
            interfaces[iname] = dict(c, addresses=addrs, up=b['up'], status=b['status'])
        dev = Device(name, ver['platform'] or d.get('platform', 'iosxe'), d.get('tenant'), ribs, interfaces)
        dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, route_cmd,
            f'{sum(len(v) for v in ribs.values())} routes in {len(ribs)} routing table(s)', collected, collected,
            platform=dev.platform, version=ver['version'], tenant=d.get('tenant'))
        dev.evidence_ids['interfaces'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, 'show ip interface brief',
            ', '.join(f"{k} {v['status']}" for k, v in brief.items()), collected, collected, platform=dev.platform, version=ver['version'])
        if cfg is not None:
            dev.evidence_ids['config'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, src, cfg_cmd,
                f"{len(cfg['interfaces'])} interfaces, {len(cfg['static_routes'])} static routes, {len(cfg['nat'])} NAT statements, {len(cfg['acls'])} ACLs",
                collected, collected, platform=dev.platform, version=ver['version'])
        devices[name] = dev
        configs[name] = cfg
    for name, d in (snapshot.get('bigip') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        rest = d.get('rest') or {}
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        try:
            dev = _f5.device_from_rest(name, rest, d.get('tenant'))
            vs = _f5.virtuals(rest)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f'{name}: BIG-IP evidence could not be parsed ({exc}); excluded')
            continue
        version = d.get('version')
        dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, 'f5-icontrol', 'GET net/self, net/route, net/self-allow',
            f'{len(dev.interfaces)} self IPs, {sum(len(v) for v in dev.ribs.values())} routes', collected, collected, platform='bigip', version=version)
        dev.evidence_ids['ltm'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'f5-icontrol', 'GET ltm/virtual, ltm/pool (members, monitor state)',
            f'{len(vs)} virtual servers, {len(_f5.pools(rest))} pools', collected, collected, platform='bigip', version=version)
        dev.self_allow_defaults = (rest.get('net/self-allow') or {}).get('defaults')
        for v in vs:
            vips[(v['address'], 'default' if not v['route_domain'] else f"rd{v['route_domain']}")] = (name, v)
            vrf = 'default' if not v['route_domain'] else f"rd{v['route_domain']}"
            dev.interfaces[f"vip:{v['name']}"] = {'addresses': [f"{v['address']}/{32 if ':' not in v['address'] else 128}"], 'vrf': vrf, 'up': True}
        devices[name] = dev
        configs[name] = None
    return devices, configs, failures, vips


def _configured_not_effective(devices, configs, result, counter):
    """Configuration that the routing table does not reflect (AC20). Recorded as conflicts, never silently resolved."""
    findings = []
    for name, cfg in configs.items():
        if not cfg:
            continue
        dev = devices[name]
        for iname, i in cfg['interfaces'].items():
            vrf = i.get('vrf') or 'default'
            for a in i.get('addresses', []):
                net = ipaddress.ip_interface(a).network
                if not any(r.prefix == net and r.protocol == 'connected' for r in dev.ribs.get(vrf, [])):
                    why = 'administratively down' if i.get('shutdown') else (dev.interfaces.get(iname) or {}).get('status', 'not up')
                    findings.append({'device': name, 'vrf': vrf, 'prefix': str(net), 'interface': iname, 'route_kind': 'connected',
                                     'reason': f'{iname} is {why}', 'evidence': [dev.evidence_ids.get('config'), dev.evidence_ids.get('routes')]})
        for s in cfg['static_routes']:
            rib = dev.ribs.get(s['vrf'], [])
            if not any(str(r.prefix) == s['prefix'] and r.protocol == 'static' for r in rib):
                findings.append({'device': name, 'vrf': s['vrf'], 'prefix': s['prefix'], 'interface': s['interface'], 'route_kind': 'static',
                                 'reason': 'configured static route is not installed (next hop unresolved, interface down or a better route exists)',
                                 'evidence': [dev.evidence_ids.get('config'), dev.evidence_ids.get('routes')]})
    for f in findings:
        result.conflicts.append({'kind': 'configured_not_effective', **f,
                                 'explanation': f"configuration has {f['prefix']} ({f['route_kind']}) on {f['device']} but the routing table does not; the routing table is used for forwarding"})
    return findings


def locate(devices, endpoint, vrf):
    """Devices and VRFs where an endpoint is attached or owned. Never picks one of several silently."""
    hits = []
    for d in devices.values():
        for v, rib in d.ribs.items():
            if vrf is not None and v != vrf:
                continue
            if d.owns(endpoint.address, v):
                hits.append((d.name, v, 'owned'))
                continue
            for r in rib:
                if r.protocol == 'connected' and endpoint.host in r.prefix:
                    hits.append((d.name, v, 'attached'))
                    break
    return hits


def _hops(steps):
    return [Hop(s.device, s.vrf, s.decision, s.detail, list(filter(None, s.evidence)), s.egress, s.next_hop) for s in steps]


def _status(steps):
    last = steps[-1].decision
    return {'deliver': Verdict.ALLOWED, 'drop': Verdict.BLOCKED, 'loop': Verdict.BLOCKED}.get(last, Verdict.INDETERMINATE)


def _path_features(devices, configs, steps):
    """Interface ACLs and NAT roles on traversed interfaces: not evaluated in this milestone."""
    unevaluated = []
    for s in steps:
        cfg = configs.get(s.device)
        if not cfg or not s.egress:
            continue
        i = cfg['interfaces'].get(s.egress, {})
        if i.get('acl_out'):
            unevaluated.append(f"ACL {i['acl_out']} outbound on {s.device} {s.egress}")
        if i.get('nat') and cfg['nat']:
            unevaluated.append(f"NAT ({i['nat']}) on {s.device} {s.egress}")
    for prev, nxt in zip(steps, steps[1:]):
        cfg = configs.get(nxt.device)
        if not cfg:
            continue
        for iname, i in cfg['interfaces'].items():
            if prev.next_hop and any(a.startswith(prev.next_hop + '/') for a in i.get('addresses', [])):
                if i.get('acl_in'):
                    unevaluated.append(f"ACL {i['acl_in']} inbound on {nxt.device} {iname}")
                if i.get('nat') and cfg['nat']:
                    unevaluated.append(f"NAT ({i['nat']}) on {nxt.device} {iname}")
    return unevaluated


def analyze(request, snapshot, *, max_age_ms=STALE_DEFAULT_MS, now_ms=None, mode='snapshot', budget=None):
    now_ms = now_ms or int(time.time() * 1000)
    result = AnalysisResult(request, mode)
    if budget is not None:
        result.budget = budget
    counter = [0]
    tenants = {d.get('tenant') for d in list((snapshot.get('devices') or {}).values()) + list((snapshot.get('bigip') or {}).values())}
    tenants.discard(None)
    if request.tenant is None and len(tenants) > 1:
        raise Clarification('tenant', 'The evidence covers several tenants. Which tenant or customer applies?', sorted(tenants))
    devices, configs, failures, vips = build(snapshot, result, counter, request.tenant)
    result.integrations = sorted({e.source for e in result.evidence})
    result.limitations.extend(failures)
    stale = [e for e in result.evidence if e.age_ms(now_ms) > max_age_ms]
    if stale:
        result.limitations.append(f'{len(stale)} evidence item(s) are older than {max_age_ms // 60000} minutes; refresh before acting')
    cne = _configured_not_effective(devices, configs, result, counter)
    if not devices:
        result.explanation = 'No usable evidence for this request.'
        result.limitations.append('no managed device evidence available')
        return result

    sources = locate(devices, request.source, request.vrf)
    if request.source.device:
        declared = [s for s in sources if s[0] == request.source.device]
        if not declared and request.source.device in devices:
            declared = [(request.source.device, request.vrf or 'default', 'declared')]
        sources = declared
    owned = [s for s in sources if s[2] in ('owned', 'declared')]
    if owned:
        sources = owned[:1]
    elif len({s[1] for s in sources}) > 1 and request.vrf is None:
        raise Clarification('vrf', f'{request.source.address} is attached in several routing domains. Which VRF applies?',
                            sorted({f'{s[0]}:{s[1]}' for s in sources}))
    elif len({s[0] for s in sources}) > 1:
        raise Clarification('source_device', f'{request.source.address} is on a network attached to several devices. '
                            'Which one is its gateway (first hop)?', sorted({s[0] for s in sources}))
    if not sources:
        result.explanation = f'The source {request.source.address} is not attached to any managed device in the evidence.'
        result.limitations.append('source network not found in authorized evidence; first-hop device unknown')
        result.hypotheses.append({'statement': 'the source is behind an unmanaged or undiscovered segment',
                                  'needs': 'the first-hop device or a discovery of the source network'})
        return result

    start, start_vrf, _how = sources[0]
    # Load-balanced destination: two legs (AC32/AC33).
    vip = vips.get((request.destination.address, start_vrf)) or vips.get((request.destination.address, 'default'))
    unevaluated = []
    forward_paths = walk(devices, start, start_vrf, request.destination.address,
                         interface_up=lambda d, i: (d.interfaces.get(i) or {}).get('up', True) if not i.startswith(('self:', 'vip:')) else True)
    for n, steps in enumerate(forward_paths, 1):
        result.paths.append(Path(f'forward-{n}', 'forward', _hops(steps), _status(steps), steps[-1].detail))
        unevaluated += _path_features(devices, configs, steps)

    _self_ip_policy(result, devices, request)
    fwd = [p.status for p in result.paths if p.direction == 'forward']
    verdict = Verdict.INDETERMINATE
    if fwd and all(s is Verdict.ALLOWED for s in fwd):
        verdict = Verdict.ALLOWED
    elif fwd and all(s is Verdict.BLOCKED for s in fwd):
        verdict = Verdict.BLOCKED
    elif Verdict.ALLOWED in fwd and Verdict.BLOCKED in fwd:
        verdict = Verdict.CONDITIONAL
        result.contributing.append({'statement': 'equal-cost or alternative paths have different outcomes',
                                    'paths': [p.id for p in result.paths if p.direction == 'forward']})

    for p in result.paths:
        last = p.hops[-1]
        if p.status is Verdict.BLOCKED:
            cause = {'device': last.device, 'vrf': last.vrf, 'statement': last.detail, 'evidence': last.evidence, 'path': p.id}
            hint = [f for f in cne if f['device'] == last.device and request.destination.host in ipaddress.ip_network(f['prefix'])]
            if hint:
                cause['related_configuration'] = hint
            result.root_causes.append(cause)
        elif last.decision == 'unmanaged':
            prev = p.hops[-2] if len(p.hops) > 1 else last
            result.limitations.append(f'{p.id}: forwarding leaves managed evidence at next hop {last.device}; last verified hop is {prev.device} ({prev.egress})')
    # Destination inside a configured-but-not-effective network: traffic follows another route.
    for f in cne:
        if request.destination.host in ipaddress.ip_network(f['prefix']) and f['route_kind'] == 'connected':
            result.contributing.append({'statement': f"{f['prefix']} is configured on {f['device']} {f['interface']} but {f['reason']}; "
                                                     'traffic to it follows the routing table instead', 'evidence': f['evidence']})
            result.remediation.append({'kind': 'advisory', 'device': f['device'],
                                       'action': f"If {f['prefix']} should be reachable through {f['interface']}, confirm the intent and bring the interface up; this analysis changes nothing",
                                       'evidence': f['evidence']})

    if vip is not None:
        _legs(result, devices, configs, request, vip, start, start_vrf, unevaluated)
        legs = [l['status'] for l in result.legs]
        if result.paths and verdict is Verdict.ALLOWED:
            if all(s == Verdict.BLOCKED.value for s in legs[1:]) and len(legs) > 1:
                verdict = Verdict.BLOCKED
            elif any(s != Verdict.ALLOWED.value for s in legs[1:]) or len(legs) == 1:
                verdict = Verdict.CONDITIONAL

    # Return path from where the forward path ended.
    for p in [p for p in result.paths if p.direction == 'forward' and p.status is Verdict.ALLOWED][:4]:
        end = p.hops[-1].device
        if end not in devices:
            continue
        ret = walk(devices, end, p.hops[-1].vrf or 'default', request.source.address,
                   interface_up=lambda d, i: (d.interfaces.get(i) or {}).get('up', True) if not i.startswith(('self:', 'vip:')) else True)
        for n, steps in enumerate(ret, 1):
            rp = Path(f'return-{p.id.split("-")[1]}-{n}', 'return', _hops(steps), _status(steps), steps[-1].detail)
            result.paths.append(rp)
            fwd_devs = [h.device for h in p.hops if h.decision != 'unmanaged']
            ret_devs = [h.device for h in rp.hops if h.decision != 'unmanaged']
            if set(fwd_devs) != set(ret_devs) and rp.status is Verdict.ALLOWED:
                result.contributing.append({'statement': f'asymmetric routing: forward through {fwd_devs}, return through {ret_devs}; '
                                                         'a stateful device on one direction only would drop the return traffic', 'paths': [p.id, rp.id]})
                if verdict is Verdict.ALLOWED:
                    verdict = Verdict.CONDITIONAL
            if rp.status is Verdict.BLOCKED:
                result.root_causes.append({'device': rp.hops[-1].device, 'statement': 'return path: ' + rp.hops[-1].detail,
                                           'evidence': rp.hops[-1].evidence, 'path': rp.id})
                verdict = Verdict.BLOCKED
        if devices[end].owns(request.destination.address, p.hops[-1].vrf) is None and vip is None:
            result.limitations.append(f'the destination host is not managed; its own default gateway is assumed to be {end} for the return path')

    unevaluated = sorted(set(unevaluated))
    if unevaluated:
        result.limitations.extend(f'not evaluated in this release: {u}' for u in unevaluated)
        if verdict is Verdict.ALLOWED:
            verdict = Verdict.CONDITIONAL
            result.hypotheses.append({'statement': 'security policy or address translation on the path may change the outcome',
                                      'needs': unevaluated})
    if stale and verdict in (Verdict.ALLOWED, Verdict.BLOCKED):
        # AC81: stale evidence never yields a confirmed root cause or verdict.
        result.hypotheses.extend({'statement': c['statement'], 'needs': 'fresh evidence'} for c in result.root_causes)
        result.root_causes = []
        verdict = Verdict.INDETERMINATE
    if any(e.classification is EvidenceClass.OPERATIONAL for e in result.evidence):
        result.scope = Scope.OPERATIONAL
    result.verdict = verdict
    if verdict is Verdict.ALLOWED:
        result.limitations.append('ALLOWED covers routing, forwarding and the policies evaluated here; it does not prove that a '
                                  'service is listening or that the application works')
    result.explanation = _explain(result)
    return result


def _self_ip_policy(result, devices, request):
    """Traffic delivered to a BIG-IP self IP is subject to its port lockdown (a destination security policy)."""
    from . import f5 as f5mod
    for p in [p for p in result.paths if p.direction == 'forward' and p.status is Verdict.ALLOWED]:
        last = p.hops[-1]
        dev = devices.get(last.device)
        if dev is None or dev.platform != 'bigip':
            continue
        iface = dev.owns(request.destination.address, last.vrf)
        if not iface or not iface.startswith('self:'):
            continue
        port = request.destination_ports.low if request.destination_ports else None
        if request.destination_ports and request.destination_ports.low != request.destination_ports.high:
            result.limitations.append('port lockdown evaluated for the first port of the range only')
        ok, why = f5mod.self_allows(dev.interfaces[iface].get('allow_service'), getattr(dev, 'self_allow_defaults', None),
                                    request.protocol, port)
        ev = list(filter(None, [dev.evidence_ids.get('routes')]))
        last.detail += f'; {why}'
        if ok is False:
            last.decision = 'drop'
            p.status = Verdict.BLOCKED
            p.reason = f"{last.device} {iface[5:]}: {why}"
        elif ok is None:
            result.limitations.append(f'{last.device}: {why}')
            result.hypotheses.append({'statement': f'{last.device} port lockdown may refuse {request.protocol}/{port}', 'needs': 'GET net/self-allow'})
            p.status = Verdict.CONDITIONAL


def _legs(result, devices, configs, request, vip, start, start_vrf, unevaluated):
    bigip, v = vip
    vrf = 'default' if not v['route_domain'] else f"rd{v['route_domain']}"
    ev = list(filter(None, [devices[bigip].evidence_ids.get('ltm')]))
    front = [p for p in result.paths if p.direction == 'forward']
    fstatus = Verdict.ALLOWED if front and all(p.status is Verdict.ALLOWED for p in front) else \
              Verdict.BLOCKED if front and all(p.status is Verdict.BLOCKED for p in front) else Verdict.INDETERMINATE
    if not v['enabled']:
        fstatus = Verdict.BLOCKED
        result.root_causes.append({'device': bigip, 'statement': f"virtual server {v['name']} is disabled", 'evidence': ev})
    result.legs.append({'leg': 'client-to-vip', 'from': request.source.address, 'to': f"{v['address']}:{v['port'] or 'any'}",
                        'virtual': v['name'], 'status': fstatus.value, 'paths': [p.id for p in front]})
    if not v['pool']:
        result.limitations.append(f"virtual server {v['name']} has no default pool; backend selection is decided by an iRule or policy that is not evaluated")
        return
    snat = {'automap': 'source becomes a BIG-IP self IP (SNAT automap)', 'snat': f"source becomes an address of SNAT pool {v['snat_pool']}",
            'none': 'source address unchanged'}.get(v['snat'], f"source translation {v['snat']}")
    healthy = 0
    for m in v['members']:
        health = _f5.member_health(m, v['pool_monitor'])
        dst_port = m['port'] if v['translate_port'] else (request.destination_ports.low if request.destination_ports else 0)
        result.transformations.append({'device': bigip, 'rule': f"virtual {v['name']} -> pool {v['pool']}",
            'original': {'src': request.source.address, 'dst': v['address'], 'dst_port': str(request.destination_ports)},
            'translated': {'src': snat, 'dst': m['address'] if v['translate_address'] else v['address'], 'dst_port': dst_port},
            'evidence': ev})
        paths = walk(devices, bigip, vrf, m['address'])
        ids = []
        for n, steps in enumerate(paths, 1):
            pid = f"backend-{m['name']}-{n}"
            result.paths.append(Path(pid, f"leg:vip-to-backend:{m['name']}", _hops(steps), _status(steps), steps[-1].detail))
            ids.append(pid)
        route_ok = bool(paths) and all(_status(s) is Verdict.ALLOWED for s in paths)
        route_bad = bool(paths) and all(_status(s) is Verdict.BLOCKED for s in paths)
        if health in ('down', 'disabled') or route_bad:
            status = Verdict.BLOCKED
        elif health == 'up' and route_ok:
            status = Verdict.ALLOWED; healthy += 1
        else:
            status = Verdict.CONDITIONAL
        why = {'down': 'pool member is marked down by its health monitor', 'disabled': 'pool member is disabled',
               'unmonitored': 'pool member has no monitor result (unchecked); its availability is not known',
               'up': 'pool member is up'}[health]
        result.legs.append({'leg': 'vip-to-backend', 'member': m['name'], 'to': f"{m['address']}:{dst_port}", 'health': health,
                            'status': status.value, 'reason': why, 'paths': ids, 'evidence': ev})
    members = [l for l in result.legs if l['leg'] == 'vip-to-backend']
    if members and all(l['status'] == Verdict.BLOCKED.value for l in members):
        result.root_causes.append({'device': bigip, 'statement': f"no backend of pool {v['pool']} is available: " +
                                   '; '.join(f"{l['member']} {l['reason']}" for l in members), 'evidence': ev})
    if v['snat'] == 'none':
        result.hypotheses.append({'statement': f"virtual {v['name']} does not translate the source; each backend must route return traffic for {request.source.address} back through {bigip}",
                                  'needs': 'backend routing evidence'})


def _explain(r):
    fw = [p for p in r.paths if p.direction == 'forward']
    lines = [f"Verdict {r.verdict.value} ({r.scope.value}) for {r.request.source.address} -> {r.request.destination.address} "
             f"{r.request.protocol}{'/' + str(r.request.destination_ports) if r.request.destination_ports else ''}."]
    for p in fw:
        lines.append(f"{p.id}: " + ' -> '.join(f"{h.device}[{h.decision}]" for h in p.hops) + f" ({p.reason})")
    for l in r.legs:
        lines.append(f"leg {l['leg']} {l.get('member', l.get('virtual', ''))}: {l['status']}" + (f" ({l['reason']})" if l.get('reason') else ''))
    for c in r.root_causes:
        lines.append('root cause: ' + c['statement'])
    for c in r.contributing:
        lines.append('contributing: ' + c['statement'])
    for l in r.limitations:
        lines.append('limitation: ' + l)
    return '\n'.join(lines)

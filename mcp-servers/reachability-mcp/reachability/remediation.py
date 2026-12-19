# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Evidence-based routing recommendations (spec 263+1, issue #481 AC59 and AC60).

Only a confirmed routing root cause (no route, a discard route, a down egress interface, an unresolved recursive
next hop, a forwarding loop) gets a recommendation, and each one names, from the collected evidence:
- the prefix: the connected network that holds the destination on a managed device, or the most specific managed
  route covering it; never a guess;
- the VRF on the failing device, and whether the prefix lives in another VRF (route leaking);
- the next hop: a managed neighbor on an up, attached link that itself forwards toward the prefix and does not
  send it straight back;
- the routing mechanism: a dynamic protocol both sides already run, otherwise a static route;
- the dependencies: next-hop resolution, the egress interface, the return route to the source, and re-analysis
  of security policy and translation once routing is fixed.

When the evidence does not support one of these, the recommendation says what is missing instead of guessing.
Every recommendation is advisory; nothing is ever changed.
"""
from __future__ import annotations

import ipaddress

from .routing import lookup, resolve

DYNAMIC = ('ospf', 'ospfv3', 'eigrp', 'bgp', 'isis', 'rip')


def _attached_networks(dev, vrf):
    for name, i in dev.interfaces.items():
        if (i.get('vrf') or 'default') != (vrf or 'default') or i.get('up') is False:
            continue
        for a in i.get('addresses', []):
            a = ipaddress.ip_interface(a)
            if not a.ip.is_link_local:
                yield name, a


def _target_prefix(devices, dst, vrf):
    """(prefix, device, vrf, how) for the destination, from managed evidence only."""
    ip = ipaddress.ip_address(dst)
    best = None
    for name, dev in devices.items():
        for v, rib in dev.ribs.items():
            for r in rib:
                if r.protocol == 'connected' and r.prefix.version == ip.version and ip in r.prefix:
                    cand = (r.prefix.prefixlen, v == (vrf or 'default'), str(r.prefix), name, v, 'connected')
                    best = max(best, cand) if best else cand
    if best:
        return {'prefix': best[2], 'device': best[3], 'vrf': best[4], 'how': f'connected on {best[3]}'}
    for name, dev in devices.items():
        for v, rib in dev.ribs.items():
            for r in rib:
                if r.discard or r.prefix.prefixlen == 0 or r.prefix.version != ip.version or ip not in r.prefix:
                    continue
                cand = (r.prefix.prefixlen, v == (vrf or 'default'), str(r.prefix), name, v, r.protocol)
                best = max(best, cand) if best else cand
    if best:
        return {'prefix': best[2], 'device': best[3], 'vrf': best[4], 'how': f'{best[5]} route on {best[3]}'}
    return None


def _neighbors(devices, name, vrf, family=4):
    """Managed devices sharing an attached, up subnet with `name` in `vrf`: (local iface, neighbor, its address, its vrf)."""
    dev = devices[name]
    out = []
    for iface, local in _attached_networks(dev, vrf):
        if local.version != family:
            continue
        if local.network.prefixlen >= local.max_prefixlen:
            continue
        for other_name, other in devices.items():
            if other_name == name:
                continue
            for oiface, addr in ((n, a) for n, i in other.interfaces.items() if i.get('up') is not False
                                 for a in (ipaddress.ip_interface(x) for x in i.get('addresses', []))):
                if addr.ip.version == local.version and not addr.ip.is_link_local and addr.ip in local.network and addr.ip != local.ip:
                    out.append((iface, other_name, str(addr.ip), other.vrf_of_interface(oiface), str(local.ip)))
    return out


def _forwards_toward(devices, nbr, nvrf, dst, back_to):
    """True when the neighbor delivers or forwards dst, and not straight back to `back_to`."""
    dev = devices[nbr]
    if dev.owns(dst, nvrf) is not None:
        return True
    rib = dev.ribs.get(nvrf or 'default')
    if rib is None:
        return False
    entries, _ = resolve(rib, dst)
    good = [e for e in entries if not e.get('discard') and e.get('next_hop') != back_to]
    return bool(good)


def _protocols(dev, vrf):
    return sorted({r.protocol for r in dev.ribs.get(vrf or 'default', []) if r.protocol in DYNAMIC})


def _return_ok(devices, target, src):
    if target is None or target['device'] not in devices:
        return None
    rib = devices[target['device']].ribs.get(target['vrf'])
    if rib is None:
        return None
    entries, _ = resolve(rib, src)
    return any(not e.get('discard') for e in entries)


def _routing_kind(step):
    d = step.detail or ''
    if step.decision == 'loop':
        return 'loop'
    if d.startswith('no route to'):
        return 'no_route'
    if d.startswith('matched discard route'):
        return 'discard'
    if d.startswith('egress interface') and d.endswith('is down'):
        return 'interface_down'
    if 'resolving next hop' in d or d in ('recursive_next_hop_loop', 'recursion_limit'):
        return 'recursive'
    return None


def recommend(result, devices, request, steps_by_path):
    """Append routing recommendations for each confirmed routing root cause (AC59, AC60)."""
    done = set()
    for cause in result.root_causes:
        steps = steps_by_path.get(cause.get('path'))
        if not steps:
            continue
        last = steps[-1]
        kind = _routing_kind(last)
        if kind is None:
            continue
        direction = 'return' if str(cause.get('path', '')).startswith('return') else 'forward'
        dst = request.destination.address if direction == 'forward' else request.source.address
        src = request.source.address if direction == 'forward' else request.destination.address
        key = (last.device, last.vrf, kind, dst)
        if key in done or last.device not in devices:
            continue
        done.add(key)
        result.remediation.append(_one(devices, last, steps, kind, dst, src, direction, cause))


def _one(devices, last, steps, kind, dst, src, direction, cause):
    name, vrf = last.device, last.vrf or 'default'
    dev = devices[name]
    target = _target_prefix(devices, dst, vrf)
    rec = {'kind': 'advisory', 'category': 'routing', 'problem': kind, 'direction': direction, 'device': name, 'vrf': vrf,
           'evidence': list(filter(None, last.evidence)), 'path': cause.get('path'), 'needs': []}
    if target:
        rec['prefix'] = target['prefix']
        rec['prefix_source'] = target['how']
        if target['vrf'] != vrf:
            rec['route_leak'] = {'from_vrf': target['vrf'], 'to_vrf': vrf}
    else:
        rec['prefix'] = None
        rec['needs'].append(f'the prefix that holds {dst}: no managed device has it connected or routed; collect the device that owns it')

    nhs = []
    if kind == 'interface_down':
        nhs = [{'next_hop': last.next_hop, 'interface': last.egress, 'neighbor': None}] if last.next_hop or last.egress else []
    else:
        for iface, nbr, addr, nvrf, mine in _neighbors(devices, name, vrf, ipaddress.ip_address(dst).version):
            if kind == 'loop' and any(s.device == nbr for s in steps[:-1]) and nbr != (target or {}).get('device'):
                continue
            if _forwards_toward(devices, nbr, nvrf, dst, mine):
                nhs.append({'next_hop': addr, 'interface': iface, 'neighbor': nbr, 'neighbor_vrf': nvrf,
                            'delivers': devices[nbr].owns(dst, nvrf) is not None or (target or {}).get('device') == nbr})
        nhs.sort(key=lambda n: (not n['delivers'], n['neighbor']))
    if nhs:
        rec['next_hop'] = nhs[0]['next_hop']
        rec['egress_interface'] = nhs[0]['interface']
        rec['next_hop_device'] = nhs[0].get('neighbor')
        if len(nhs) > 1:
            rec['alternative_next_hops'] = [n['next_hop'] for n in nhs[1:4]]
    else:
        rec['next_hop'] = None
        rec['needs'].append(f'a next hop: no managed neighbor of {name} in VRF {vrf} forwards toward {dst}; '
                            'the next hop is outside the collected evidence')

    mine = _protocols(dev, vrf)
    theirs = _protocols(devices[nhs[0]['neighbor']], nhs[0].get('neighbor_vrf')) if nhs and nhs[0].get('neighbor') in devices else []
    shared = [p for p in mine if p in theirs]
    if kind == 'interface_down':
        rec['mechanism'] = 'interface'
    elif kind == 'discard':
        rec['mechanism'] = 'more-specific route'
    elif rec.get('route_leak'):
        rec['mechanism'] = 'route leaking'
    elif shared:
        rec['mechanism'] = shared[0]
    else:
        rec['mechanism'] = 'static'

    rec['dependencies'] = _dependencies(devices, rec, target, src, kind, last)
    rec['action'] = _action(rec, kind, last, dst, steps)
    return rec


def _dependencies(devices, rec, target, src, kind, last):
    deps = []
    if rec.get('next_hop') and rec.get('egress_interface'):
        deps.append(f"{rec['egress_interface']} on {rec['device']} up and {rec['next_hop']} resolvable on it")
    if rec.get('next_hop_device'):
        deps.append(f"{rec['next_hop_device']} keeps forwarding {rec.get('prefix') or 'the destination'} onward, not back to {rec['device']}")
    if rec['mechanism'] in DYNAMIC:
        deps.append(f"a {rec['mechanism']} adjacency between {rec['device']} and {rec.get('next_hop_device') or 'the next hop'}, "
                    f"and {target['device'] if target else 'the owning device'} advertising {rec.get('prefix') or 'the prefix'} into {rec['mechanism']}")
    if rec.get('route_leak'):
        deps.append(f"import of {rec['prefix']} from VRF {rec['route_leak']['from_vrf']} into VRF {rec['route_leak']['to_vrf']}, "
                    'and a route back in the other direction; route leaking itself is not evaluated in this release')
    back = _return_ok(devices, target, src)
    if back is False:
        deps.append(f"a return route on {target['device']} (VRF {target['vrf']}) to {src}: none exists today")
    elif back is None:
        deps.append(f'a return route to {src} from the destination side (not in the collected evidence)')
    if kind == 'discard':
        deps.append('the discard route is usually a summary or aggregate; keep it for the other prefixes it covers')
    deps.append('re-run the analysis afterwards: access lists, translation and VPN selectors on the new path are not yet evaluated')
    return deps


def _action(rec, kind, last, dst, steps):
    where = f"on {rec['device']} (VRF {rec['vrf']})"
    p = rec.get('prefix') or f'the prefix holding {dst}'
    nh = f" via {rec['next_hop']}" if rec.get('next_hop') else ''
    if kind == 'interface_down':
        return (f"Restore {last.egress} {where}; the {p} route uses it{nh}. If the outage is intended, provide another route to {p}. "
                'This analysis changes nothing.')
    if kind == 'discard':
        return (f"{last.detail} {where}: add a more specific route to {p}{nh}, or bring up the component route the summary depends on. "
                'This analysis changes nothing.')
    if kind == 'loop':
        ring = ' -> '.join(s.device for s in steps)
        return (f"Forwarding loop ({ring}): correct the route to {p} {where} so it points{nh or ' toward the device that owns it'}. "
                'This analysis changes nothing.')
    if kind == 'recursive':
        return f"{last.detail} {where}: provide a route to that next hop, or point the route at a directly attached next hop{nh}. This analysis changes nothing."
    if rec.get('route_leak'):
        return (f"{p} exists only in VRF {rec['route_leak']['from_vrf']}: leak it into VRF {rec['vrf']} {where}{nh}. "
                'This analysis changes nothing.')
    if rec['mechanism'] in DYNAMIC:
        return (f"Add {p} to {rec['mechanism']} so that {rec['device']} learns it{nh}; {rec['device']} already runs {rec['mechanism']}. "
                'This analysis changes nothing.')
    return f"Add a route to {p} {where}{nh}. This analysis changes nothing."

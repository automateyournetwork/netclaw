# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Deterministic forwarding: longest-prefix match, recursive next-hop resolution,
ECMP, discard routes, loops and walking between managed devices.

The result of a walk is one or more candidate paths. A path ends delivered,
dropped, at an unmanaged next hop (the last verified hop) or unknown. Nothing
is invented: when the evidence does not say where a packet goes, the path says
unknown and why.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field

MAX_RECURSION = 8
MAX_HOPS = 32
MAX_PATHS = 16


@dataclass
class Route:
    prefix: ipaddress._BaseNetwork
    protocol: str
    code: str
    ad: int | None
    metric: int
    next_hops: list           # [{'ip': str|None, 'interface': str|None}]

    @property
    def discard(self):
        return any(nh.get('interface') in ('Null0', 'Null 0') for nh in self.next_hops)

    @property
    def attached(self):
        return self.protocol in ('connected', 'local')


@dataclass
class Device:
    name: str
    platform: str
    tenant: str | None
    ribs: dict                  # vrf -> [Route]
    interfaces: dict            # name -> {'addresses': ['ip/len'], 'vrf':..., 'up': bool, 'nat':..., 'acl_in':...}
    evidence_ids: dict = field(default_factory=dict)   # kind -> evidence id

    def owns(self, address, vrf):
        ip = ipaddress.ip_address(address)
        for name, i in self.interfaces.items():
            if (i.get('vrf') or 'default') != (vrf or 'default'):
                continue
            for a in i.get('addresses', []):
                if ipaddress.ip_interface(a).ip == ip:
                    return name
        return None

    def vrf_of_interface(self, iface):
        return (self.interfaces.get(iface) or {}).get('vrf') or 'default'


def lookup(rib, address):
    """Longest-prefix match. Returns the matching routes of the best prefix (ECMP stays a list)."""
    ip = ipaddress.ip_address(address)
    best_len, best = -1, []
    for r in rib:
        if r.prefix.version == ip.version and ip in r.prefix:
            if r.prefix.prefixlen > best_len:
                best_len, best = r.prefix.prefixlen, [r]
            elif r.prefix.prefixlen == best_len:
                best.append(r)
    if len(best) > 1:
        lowest = min((r.ad if r.ad is not None else 255) for r in best)
        best = [r for r in best if (r.ad if r.ad is not None else 255) == lowest]
    return best


def resolve(rib, address, depth=0, seen=None, ribs=None):
    """Resolve a destination to (interface, next-hop-ip|None) pairs, recursing through next hops.

    A next hop that names another VRF (route leaking, spec 266: `via A (VRF-B)` or a static route's `global`) is
    resolved in that VRF's table, given `ribs`; the entry carries `via_vrf`.

    Returns (list of forwarding entries, problem or None). A forwarding entry is
    {'interface', 'next_hop', 'route', 'attached', 'discard'}.
    """
    seen = set() if seen is None else seen
    if depth > MAX_RECURSION:
        return [], 'recursion_limit'
    if address in seen:
        return [], 'recursive_next_hop_loop'
    seen = seen | {address}
    routes = lookup(rib, address)
    if not routes:
        return [], 'no_route'
    out = []
    problems = []
    for route in routes:
        if any(nh.get('unsupported') for nh in route.next_hops):
            problems.append('unsupported forwarding encapsulation or incomplete route')
            continue
        if route.discard:
            out.append({'interface': 'Null0', 'next_hop': None, 'route': route, 'attached': False, 'discard': True})
            continue
        for nh in route.next_hops:
            if route.attached:
                out.append({'interface': nh['interface'], 'next_hop': None, 'route': route, 'attached': True,
                            'discard': False, 'local': route.protocol == 'local'})
            elif nh.get('interface') and nh.get('ip'):
                out.append({'interface': nh['interface'], 'next_hop': nh['ip'], 'route': route, 'attached': False, 'discard': False})
            elif nh.get('interface'):
                # Static route to an interface: the destination itself is the next hop on that link.
                out.append({'interface': nh['interface'], 'next_hop': None, 'route': route, 'attached': True,
                            'discard': False, 'via_interface_route': True})
            elif nh.get('ip') and nh.get('vrf') and ribs is not None:
                other = ribs.get(nh['vrf'])
                if other is None:
                    problems.append(f"next hop {nh['ip']} of {route.prefix} is in VRF {nh['vrf']}, which has no routing table here")
                    continue
                entries, problem = resolve(other, nh['ip'], depth + 1, seen, ribs)
                if problem:
                    problems.append(f"{problem} resolving next hop {nh['ip']} of {route.prefix} in VRF {nh['vrf']}")
                for e in entries:
                    if e.get('discard'):
                        out.append(dict(e, route=route, recursive_via=nh['ip'], via_vrf=nh['vrf']))
                    else:
                        out.append({'interface': e['interface'], 'next_hop': e['next_hop'] or nh['ip'], 'route': route,
                                    'attached': False, 'discard': False, 'recursive_via': nh['ip'], 'via_vrf': nh['vrf']})
            elif nh.get('ip'):
                entries, problem = resolve(rib, nh['ip'], depth + 1, seen, ribs)
                if problem:
                    problems.append(f"{problem} resolving next hop {nh['ip']} of {route.prefix}")
                for e in entries:
                    if e.get('discard'):
                        out.append(dict(e, route=route, recursive_via=nh['ip']))
                    else:
                        out.append({'interface': e['interface'], 'next_hop': e['next_hop'] or nh['ip'], 'route': route,
                                    'attached': False, 'discard': False, 'recursive_via': nh['ip']})
            else:
                problems.append(f'route {route.prefix} has no next hop')
    if not out and problems:
        return [], problems[0]
    return out, (problems[0] if problems else None)


@dataclass
class Step:
    device: str
    vrf: str
    decision: str          # forward | deliver | drop | unmanaged | unknown | loop
    detail: str
    egress: str | None = None
    next_hop: str | None = None
    route: str | None = None
    protocol: str | None = None
    evidence: list = field(default_factory=list)
    ingress: str | None = None       # interface the packet entered on (None at the first hop)
    packet_in: dict | None = None    # identity entering the device (spec 257)
    packet_out: dict | None = None   # identity leaving the device, after any translation
    nat: list = field(default_factory=list)
    pbr: dict | None = None          # policy-based routing decision at this hop (spec 266)
    leak: dict | None = None         # the packet changes VRF here (route leaking or PBR, spec 266)


def _shared_networks(a_iface, b_iface):
    nets = lambda i: {ipaddress.ip_interface(x).network for x in (i or {}).get('addresses', [])  # noqa: E731
                      if not ipaddress.ip_interface(x).ip.is_link_local}
    return nets(a_iface) & nets(b_iface)


def _link_local_owner(devices, dev, iface, owners):
    """A link-local next hop is meaningful only on its link (spec 265). Keep the owner whose interface shares a global
    network with ours; with a single owner, that one; otherwise None (ambiguous)."""
    if len(owners) == 1:
        return owners
    mine = dev.interfaces.get(iface) or {}
    linked = [(d, i) for d, i in owners if _shared_networks(mine, devices[d].interfaces.get(i))]
    return linked[:1] if len(linked) == 1 else None


def walk(devices, start_device, vrf, destination, *, interface_up=None, nat=None, packet=None, first_ingress=None, pbr=None):
    """All candidate paths from start_device toward destination across managed devices.

    With `nat` (spec 257) the packet identity is carried hop by hop: `nat.inbound` may translate it when it enters
    a device (IOS outside-to-inside: translate, then route) and `nat.outbound` when it leaves (IOS inside-to-outside:
    route, then translate). `nat.aliases()` adds addresses a device answers for, such as static NAT globals.
    With `pbr` (spec 266) a packet entering a policed interface is routed by policy before the routing table."""
    owner_index = {}
    for d in devices.values():
        for iname, i in d.interfaces.items():
            for a in i.get('addresses', []):
                owner_index.setdefault((i.get('vrf') or 'default', str(ipaddress.ip_interface(a).ip)), []).append((d.name, iname))
    if nat is not None:
        for dev_name, a_vrf, addr, iname in nat.aliases():
            owner_index.setdefault((a_vrf, addr), []).append((dev_name, iname))
    paths = []
    state0 = dict(packet or {}, dst=str(destination))
    stack = [(start_device, vrf or 'default', [], frozenset(), first_ingress, state0)]
    while stack and len(paths) < MAX_PATHS:
        name, cur_vrf, steps, visited, ingress, state = stack.pop()
        dev = devices[name]
        ev = [dev.evidence_ids.get('routes')] if dev.evidence_ids.get('routes') else []
        if dev.platform == 'nxos':
            ev.extend(dev.evidence_ids[k] for k in ('interfaces', 'vlans', 'bundles', 'vpc') if k in dev.evidence_ids)
        records = []
        state_in = state
        if nat is not None:
            translated = nat.inbound(name, ingress, state)
            if translated is not None:
                state, rec = translated
                records.append(rec)
        destination = state['dst']

        def mark(step, out_state=None):
            step.ingress, step.packet_in, step.nat = ingress, dict(state_in), list(records)
            step.packet_out = dict(out_state if out_state is not None else state)
            return step
        if (name, cur_vrf, destination) in visited:
            paths.append(steps + [mark(Step(name, cur_vrf, 'loop', f'forwarding loop: {name} ({cur_vrf}) is reached again', evidence=ev))])
            continue
        if len(steps) >= MAX_HOPS:
            paths.append(steps + [mark(Step(name, cur_vrf, 'unknown', 'hop limit reached', evidence=ev))])
            continue
        visited = visited | {(name, cur_vrf, destination)}
        if dev.platform == 'nxos' and ingress and dev.interfaces.get(ingress, {}).get('up') is False:
            paths.append(steps + [mark(Step(name, cur_vrf, 'drop', f'ingress interface {ingress} is down', evidence=ev))])
            continue
        if dev.owns(destination, cur_vrf):
            paths.append(steps + [mark(Step(name, cur_vrf, 'deliver', f'{destination} is an address of {name}', evidence=ev))])
            continue
        policy = pbr.route(name, ingress, state, cur_vrf) if pbr is not None else None
        pbr_rec = (policy or {}).get('record')
        if policy and 'unknown' in policy:
            st = mark(Step(name, cur_vrf, 'unknown', policy['unknown'], evidence=ev + [dev.evidence_ids.get('config')]))
            st.pbr = pbr_rec
            paths.append(steps + [st])
            continue
        lookup_vrf = (policy or {}).get('vrf') or cur_vrf
        rib = dev.ribs.get(lookup_vrf)
        if rib is None:
            paths.append(steps + [mark(Step(name, cur_vrf, 'unknown', f'no routing table for VRF {lookup_vrf} on {name}', evidence=ev))])
            continue
        if policy and policy.get('entries'):
            entries, problem = policy['entries'], None
        else:
            entries, problem = resolve(rib, destination, ribs=dev.ribs)
        if dev.platform == 'nxos' and problem and problem != 'no_route':
            paths.append(steps + [mark(Step(name, cur_vrf, 'unknown', problem, evidence=ev))])
            continue
        if not entries:
            reason = {'no_route': f'no route to {destination} in VRF {lookup_vrf}'}.get(problem, problem or 'unresolved')
            st = mark(Step(name, cur_vrf, 'drop', reason, evidence=ev))
            st.pbr = pbr_rec
            paths.append(steps + [st])
            continue
        for e in entries:
            r = e['route']
            if e.get('discard'):
                paths.append(steps + [mark(Step(name, cur_vrf, 'drop', f'matched discard route {r.prefix} (Null0)',
                                                'Null0', None, str(r.prefix), r.protocol, ev))])
                continue
            iface = e['interface']
            if dev.platform == 'nxos' and (iface not in dev.interfaces or
                    any(h.get('vrf') and h['vrf'] != dev.vrf_of_interface(iface) for h in r.next_hops)):
                paths.append(steps + [mark(Step(name, cur_vrf, 'unknown', 'NX-OS egress or VRF is unverified',
                                                iface, e['next_hop'], str(r.prefix), r.protocol, ev))])
                continue
            if interface_up is not None and iface and interface_up(dev, iface) is False:
                paths.append(steps + [mark(Step(name, cur_vrf, 'drop', f'egress interface {iface} is down',
                                                iface, e['next_hop'], str(r.prefix), r.protocol, ev))])
                continue
            out_state, out_records = state, []
            if nat is not None:
                translated = nat.outbound(name, ingress, iface, state)
                if translated is not None:
                    out_state, rec = translated
                    out_records.append(rec)

            egress_vrf = dev.vrf_of_interface(iface) if iface else cur_vrf
            leak = None
            if egress_vrf != cur_vrf:
                how = ('policy-based routing' if e.get('pbr') or lookup_vrf != cur_vrf
                       else f"next hop {e.get('recursive_via')} in VRF {e['via_vrf']}" if e.get('via_vrf')
                       else f'route {r.prefix} in VRF {cur_vrf} points to {iface} in VRF {egress_vrf}')
                leak = {'device': name, 'from_vrf': cur_vrf, 'to_vrf': egress_vrf, 'how': how, 'route': str(r.prefix)}

            def mark_out(step):
                mark(step, out_state)
                step.nat = step.nat + out_records
                step.pbr, step.leak = pbr_rec, leak
                if e.get('pbr'):
                    step.evidence = step.evidence + [dev.evidence_ids.get('config')]
                    step.detail = (f"policy-based routing: route-map {e['pbr']['route_map']} {e['pbr']['seq']} on {ingress} "
                                   + (f"sends {destination} to next hop {e['next_hop']} on {iface}" if e['next_hop']
                                      else f"sends {destination} out {iface}"))
                elif lookup_vrf != cur_vrf:
                    step.detail += f' (route-map {pbr_rec["route_map"]} {pbr_rec["seq"]} on {ingress} selected VRF {lookup_vrf})'
                if leak and not e.get('pbr'):
                    step.detail += f'; the packet leaves VRF {cur_vrf} for VRF {egress_vrf} (route leaking)'
                return step
            if e['attached'] and e['next_hop'] is None:
                target = destination
                owners = owner_index.get((egress_vrf, target), [])
                if e.get('local'):
                    paths.append(steps + [mark_out(Step(name, cur_vrf, 'deliver', f'{destination} is local on {iface}',
                                                        iface, None, str(r.prefix), r.protocol, ev))])
                elif owners:
                    nxt, nxt_if = owners[0]
                    step = mark_out(Step(name, cur_vrf, 'forward', f'{destination} is on attached network {r.prefix} via {iface}',
                                         iface, target, str(r.prefix), r.protocol, ev))
                    stack.append((nxt, egress_vrf, steps + [step], visited, nxt_if, out_state))
                else:
                    paths.append(steps + [mark_out(Step(name, cur_vrf, 'deliver',
                        f'{destination} is on attached network {r.prefix} via {iface}; the host itself is not managed',
                        iface, None, str(r.prefix), r.protocol, ev))])
                continue
            nh = e['next_hop']
            step = mark_out(Step(name, cur_vrf, 'forward', f'{r.protocol} route {r.prefix} via {nh}' + (f' on {iface}' if iface else ''),
                                 iface, nh, str(r.prefix), r.protocol, ev))
            owners = owner_index.get((egress_vrf, nh), [])
            if owners and ipaddress.ip_address(nh).is_link_local:
                owners = _link_local_owner(devices, dev, iface, owners)
                if owners is None:
                    paths.append(steps + [step, Step(nh, egress_vrf, 'unknown',
                        f'link-local next hop {nh} on {iface} is configured on more than one managed device and the evidence '
                        f'does not show which one shares the link with {name}; {name} is the last verified hop')])
                    continue
            if not owners:
                paths.append(steps + [step, Step(nh, egress_vrf, 'unmanaged',
                    f'next hop {nh} is not a managed device; {name} is the last verified hop')])
                continue
            nxt_dev, nxt_if = owners[0]
            stack.append((nxt_dev, devices[nxt_dev].vrf_of_interface(nxt_if), steps + [step], visited, nxt_if, out_state))
    return paths

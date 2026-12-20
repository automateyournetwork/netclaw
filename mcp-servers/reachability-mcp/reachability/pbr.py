# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco IOS and IOS-XE policy-based routing (spec 266, AC19).

`ip policy route-map NAME` on an interface routes packets that ENTER that interface by the route map before the
routing table. Route-map entries are read in sequence order. An entry with no match clause matches everything;
`match ip address` lists are ORed within one statement; separate match statements are ANDed. The first entry that
matches decides: `deny` means normal routing, `permit` applies its set clauses. No matching entry means normal routing.

Set clauses evaluated here:
  set ip next-hop A [B ...]      the first listed next hop that is on an attached, up network of the packet's VRF;
                                 none usable means normal routing
  set ip default next-hop A ...  used only when the routing table has no explicit route (a default route does not count)
  set ip vrf V next-hop A ...    as set ip next-hop, with A resolved in VRF V (policy route leaking)
  set vrf V                      the destination is looked up in VRF V's routing table (VRF selection)
  set interface X ...            the first listed interface that is up; the destination is its next hop on that link

Anything else (`verify-availability`, tracking, `match length`, recursive next hops, IPv6 policies) is named and makes
the hop unknown: policy routing that cannot be evaluated is never assumed to be absent.
"""

from __future__ import annotations

import ipaddress
import re

from . import acl as _acl
from .routing import Route, lookup

_IP = r'\d+\.\d+\.\d+\.\d+'


def parse(text):
    """Route maps and the interfaces they police, from the running-config section.

    Returns {'maps': {name: [entry]}, 'applied': {interface: name}, 'applied6': {interface: name}}.
    An entry is {'name', 'action', 'seq', 'match': [[acl, ...]], 'set': {...}, 'unsupported': [line]}."""
    maps, applied, applied6 = {}, {}, {}
    entry = iface = None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(' '):
            entry = iface = None
        m = re.match(r'^route-map (\S+)(?: (permit|deny))?(?: (\d+))?\s*$', line)
        if m:
            entry = {'name': m.group(1), 'action': m.group(2) or 'permit', 'seq': int(m.group(3) or 10),
                     'match': [], 'set': {}, 'unsupported': [], 'lines': [line]}
            maps.setdefault(m.group(1), []).append(entry)
            continue
        m = re.match(r'^interface (\S+)$', line)
        if m:
            iface = m.group(1)
            continue
        s = line.strip()
        if iface is not None:
            m = re.match(r'^ip policy route-map (\S+)$', s)
            if m:
                applied[iface] = m.group(1)
            m = re.match(r'^ipv6 policy route-map (\S+)$', s)
            if m:
                applied6[iface] = m.group(1)
            continue
        if entry is None:
            continue
        entry['lines'].append(s)
        if s.startswith('description '):
            continue
        m = re.match(r'^match ip address (?!prefix-list)(.+)$', s)
        if m:
            entry['match'].append(m.group(1).split())
            continue
        m = re.match(r'^set ip next-hop ((?:' + _IP + r'\s*)+)$', s)
        if m:
            entry['set'].setdefault('next_hop', []).extend(m.group(1).split())
            continue
        m = re.match(r'^set ip default next-hop ((?:' + _IP + r'\s*)+)$', s)
        if m:
            entry['set'].setdefault('default_next_hop', []).extend(m.group(1).split())
            continue
        m = re.match(r'^set ip vrf (\S+) next-hop ((?:' + _IP + r'\s*)+)$', s)
        if m:
            entry['set']['vrf_next_hop'] = {'vrf': m.group(1), 'next_hops': m.group(2).split()}
            continue
        m = re.match(r'^set vrf (\S+)$', s)
        if m:
            entry['set']['vrf'] = m.group(1)
            continue
        m = re.match(r'^set interface (.+)$', s)
        if m:
            entry['set'].setdefault('interface', []).extend(m.group(1).split())
            continue
        entry['unsupported'].append(s)
    for entries in maps.values():
        entries.sort(key=lambda e: e['seq'])
    return {'maps': maps, 'applied': applied, 'applied6': applied6}


def _family(state):
    try:
        return ipaddress.ip_address(str(state.get('dst'))).version
    except ValueError:
        return None


def _match(entry, pkt, acls, groups):
    """True, False or None (cannot tell) for one route-map entry."""
    result = True
    for statement in entry['match']:
        any_true, any_unknown = False, False
        for name in statement:
            r = _acl.evaluate(acls.get(name), pkt, groups) if name in acls else {'decision': 'unknown'}
            if r['decision'] == 'permit':
                any_true = True
                break
            if r['decision'] == 'unknown':
                any_unknown = True
        if any_true:
            continue
        if any_unknown:
            result = None
        else:
            return False
    return result


def _usable_next_hop(dev, rib, nh, up):
    """A PBR next hop must be on an attached, up network (IOS does not recurse without `recursive`)."""
    for r in lookup(rib or [], nh):
        if r.protocol in ('connected',) and r.next_hops:
            iface = r.next_hops[0].get('interface')
            if iface and (up is None or up(dev, iface) is not False):
                return iface
    return None


def _synthetic(dst, entry):
    return Route(ipaddress.ip_network(dst), 'policy', 'PBR', None, 0, [])


class IosPbr:
    """The `pbr` hook for routing.walk."""

    def __init__(self, devices, configs, up=None):
        self.devices, self.up = devices, up
        self.dev = {}
        for name, cfg in configs.items():
            if not cfg or not cfg.get('pbr'):
                continue
            p = cfg['pbr']
            if p['applied'] or p['applied6']:
                ev = (cfg.get('acl_eval') or {})
                self.dev[name] = {'pbr': p, 'acls': ev.get('acls') or _acl.from_config(cfg), 'groups': ev.get('groups') or {}}

    def route(self, name, ingress, state, vrf):
        """None (normal routing) or {'entries', 'vrf', 'record'} or {'unknown': reason, 'record'}."""
        d = self.dev.get(name)
        if d is None or ingress is None:
            return None
        dev = self.devices[name]
        fam = _family(state)
        if fam == 6:
            rm = d['pbr']['applied6'].get(ingress)
            if rm:
                return {'unknown': f'IPv6 policy-based routing (route-map {rm}) is applied on {ingress} and is not evaluated '
                                   'in this release; the routing table may not decide this packet',
                        'record': {'device': name, 'interface': ingress, 'route_map': rm, 'family': 6, 'decision': 'unknown'}}
            return None
        rm = d['pbr']['applied'].get(ingress)
        if not rm:
            return None
        base = {'device': name, 'interface': ingress, 'route_map': rm, 'vrf': vrf}
        entries = d['pbr']['maps'].get(rm)
        if entries is None:
            # IOS: a policy that names an undefined route map does not policy-route.
            return {'normal': True, 'record': dict(base, decision='normal', note=f'route-map {rm} is applied but not defined; '
                                                                                  'packets follow the routing table')}
        pkt = _acl.packet(state.get('src'), state.get('dst'), state.get('protocol'), state.get('dport'), state.get('sport'))
        if state.get('src_unknown') or state.get('src_range'):
            pkt['src'] = None if state.get('src_unknown') else tuple(state['src_range'])
        for e in entries:
            m = _match(e, pkt, d['acls'], d['groups'])
            where = dict(base, seq=e['seq'], action=e['action'], entry=' / '.join(e['lines']))
            if m is None:
                return {'unknown': f'route-map {rm} {e["seq"]} on {ingress} may or may not match this packet; '
                                   'policy-based routing is undecided', 'record': dict(where, decision='unknown')}
            if m is False:
                continue
            if e['action'] == 'deny':
                return {'normal': True, 'record': dict(where, decision='normal', note=f'route-map {rm} {e["seq"]} is a deny entry; '
                                                                                      'the packet follows the routing table')}
            if e['unsupported']:
                return {'unknown': f'route-map {rm} {e["seq"]} on {ingress} matches and uses clause(s) this release does not '
                                   f'evaluate: {"; ".join(e["unsupported"])}', 'record': dict(where, decision='unknown')}
            return self._apply(dev, e, state, vrf, where)
        return {'normal': True, 'record': dict(base, decision='normal', note=f'no entry of route-map {rm} matches; '
                                                                              'the packet follows the routing table')}

    def _apply(self, dev, e, state, vrf, where):
        dst = state['dst']
        s = e['set']
        rib = dev.ribs.get(vrf)
        if 'vrf' in s:
            target = s['vrf']
            if target not in dev.ribs:
                return {'unknown': f'route-map {where["route_map"]} {e["seq"]} selects VRF {target}, which has no routing table '
                                   f'on {dev.name}', 'record': dict(where, decision='unknown')}
            return {'entries': None, 'vrf': target, 'record': dict(where, decision='vrf', lookup_vrf=target,
                    note=f'route-map {where["route_map"]} {e["seq"]} selects VRF {target} for the destination lookup')}
        for key in ('next_hop', 'vrf_next_hop'):
            if key not in s:
                continue
            nh_vrf = s['vrf_next_hop']['vrf'] if key == 'vrf_next_hop' else vrf
            nhs = s['vrf_next_hop']['next_hops'] if key == 'vrf_next_hop' else s['next_hop']
            for nh in nhs:
                iface = _usable_next_hop(dev, dev.ribs.get(nh_vrf), nh, self.up)
                if iface:
                    rec = dict(where, decision='next_hop', next_hop=nh, egress=iface, next_hop_vrf=nh_vrf,
                               skipped=nhs[:nhs.index(nh)])
                    return {'entries': [{'interface': iface, 'next_hop': nh, 'route': _synthetic(dst, e), 'attached': False,
                                         'discard': False, 'pbr': rec}], 'vrf': vrf, 'record': rec}
            return {'normal': True, 'record': dict(where, decision='normal',
                    note=f'none of the next hops {", ".join(nhs)} of route-map {where["route_map"]} {e["seq"]} is on an attached, '
                         'up network; the packet follows the routing table')}
        if 'interface' in s:
            for iface in s['interface']:
                if iface in dev.interfaces and (self.up is None or self.up(dev, iface) is not False):
                    rec = dict(where, decision='interface', egress=iface)
                    return {'entries': [{'interface': iface, 'next_hop': None, 'route': _synthetic(dst, e), 'attached': True,
                                         'discard': False, 'via_interface_route': True, 'pbr': rec}], 'vrf': vrf, 'record': rec}
            return {'normal': True, 'record': dict(where, decision='normal',
                    note=f'no interface of route-map {where["route_map"]} {e["seq"]} is up; the packet follows the routing table')}
        if 'default_next_hop' in s:
            explicit = [r for r in lookup(rib or [], dst) if r.prefix.prefixlen > 0]
            if explicit:
                return {'normal': True, 'record': dict(where, decision='normal',
                        note=f'route-map {where["route_map"]} {e["seq"]} sets a default next hop, but the routing table has an '
                             f'explicit route ({explicit[0].prefix}); the explicit route is used')}
            for nh in s['default_next_hop']:
                iface = _usable_next_hop(dev, rib, nh, self.up)
                if iface:
                    rec = dict(where, decision='default_next_hop', next_hop=nh, egress=iface)
                    return {'entries': [{'interface': iface, 'next_hop': nh, 'route': _synthetic(dst, e), 'attached': False,
                                         'discard': False, 'pbr': rec}], 'vrf': vrf, 'record': rec}
            return {'normal': True, 'record': dict(where, decision='normal', note='no default next hop is usable; the routing table decides')}
        # A permit entry with no set clause: policy matched, nothing changes.
        return {'normal': True, 'record': dict(where, decision='normal', note=f'route-map {where["route_map"]} {e["seq"]} matches '
                                                                              'but sets nothing; the routing table decides')}


__all__ = ['parse', 'IosPbr']

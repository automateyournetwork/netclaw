"""Cisco IOS and IOS-XE NAT (issue #481: AC62, AC63, AC64, AC67).

IOS order of operations, encoded here:
  * inside to outside (enters an `ip nat inside` interface, leaves an `ip nat outside` one): routing, then
    translation. Inside source rules change the source; outside source rules change the destination.
  * outside to inside (enters an `ip nat outside` interface): translation, then routing. Inside source rules
    change the destination (static rules, or an existing translation); outside source rules change the source.
  * packets the router originates, and packets that do not cross from inside to outside or back, are not
    translated.
A dynamic rule translates only what its access list permits: a deny is a NAT exemption. Replies are
reverse-translated by the translation the forward packet created. Rules this module cannot evaluate
(route-maps, NVI `ip nat source`, `inside destination`) are kept and make the identity unknown, never ignored.
"""

from __future__ import annotations

import ipaddress
import re

from . import acl as _acl

_IP = r'\d+\.\d+\.\d+\.\d+'


def _int(a):
    return int(ipaddress.IPv4Address(a))


def parse_rules(lines):
    """`ip nat ...` lines from running configuration."""
    rules, pools, unsupported = [], {}, []
    for line in lines or []:
        s = line.strip()
        m = re.match(rf'^ip nat pool (\S+) ({_IP}) ({_IP}) (?:netmask ({_IP})|prefix-length (\d+))', s)
        if m:
            pools[m.group(1)] = {'start': m.group(2), 'end': m.group(3), 'line': s}
            continue
        m = re.match(rf'^ip nat (inside|outside) source static (?:(tcp|udp) )?({_IP})(?: (\d+))? ({_IP}|interface \S+)(?: (\d+))?(.*)$', s)
        if m:
            side, proto, local, lport, glob, gport, rest = m.groups()
            if 'route-map' in rest or 'redundancy' in rest:
                unsupported.append(s); continue
            vrf = re.search(r'vrf (\S+)', rest)
            rules.append({'kind': f'{side}-static', 'protocol': proto, 'local': local, 'local_port': int(lport) if lport else None,
                          'global': glob, 'global_port': int(gport) if gport else None, 'vrf': vrf.group(1) if vrf else None,
                          'line': s})
            continue
        m = re.match(rf'^ip nat inside source static network ({_IP}) ({_IP}) /?(\d+)(.*)$', s)
        if m:
            rules.append({'kind': 'inside-static-network', 'local': m.group(1), 'global': m.group(2), 'len': int(m.group(3)),
                          'protocol': None, 'line': s})
            continue
        m = re.match(r'^ip nat inside source list (\S+) (pool (\S+)|interface (\S+))(.*)$', s)
        if m:
            rest = m.group(5)
            vrf = re.search(r'vrf (\S+)', rest)
            rules.append({'kind': 'inside-dynamic', 'acl': m.group(1), 'pool': m.group(3), 'interface': m.group(4),
                          'overload': 'overload' in rest, 'vrf': vrf.group(1) if vrf else None, 'line': s})
            continue
        if s.startswith(('ip nat inside source', 'ip nat outside source', 'ip nat source', 'ip nat inside destination')):
            unsupported.append(s)
    return {'rules': rules, 'pools': pools, 'unsupported': unsupported}


def _rec(device, rule, kind, order, before, after, certainty='certain', note=None):
    r = {'device': device, 'rule': rule, 'kind': kind, 'order': order,
         'original': {k: before.get(k) for k in ('src', 'dst', 'sport', 'dport')},
         'translated': {k: after.get(k) for k in ('src', 'dst', 'sport', 'dport')}, 'certainty': certainty}
    if note:
        r['note'] = note
    return r


def acl_packet(state, *, established=None):
    """Turn a hop identity into an access-list packet (pool ranges become address ranges)."""
    p = _acl.packet(state.get('src') if not state.get('src_range') else '0.0.0.0', state.get('dst'),
                    state.get('protocol'), state.get('dport'), state.get('sport'), established=established)
    if state.get('src_range'):
        p['src'] = tuple(state['src_range'])
    if state.get('src_unknown'):
        p['src'] = None
    return p


class IosNat:
    """The `nat` hook for routing.walk: per-device rules, interface roles and the translation table."""

    def __init__(self, devices, configs, translations=None, evidence=None):
        self.devices, self.evidence = devices, evidence or {}
        self.dev = {}
        for name, cfg in configs.items():
            if not cfg:
                continue
            roles = {i: c.get('nat') for i, c in cfg['interfaces'].items() if c.get('nat')}
            if not roles:
                continue
            parsed = parse_rules(cfg['nat'])
            parsed['roles'] = roles
            parsed['acls'] = (cfg.get('acl_eval') or {}).get('acls', {})
            parsed['groups'] = (cfg.get('acl_eval') or {}).get('groups', {})
            parsed['table'] = (translations or {}).get(name, [])
            self.dev[name] = parsed
        self.flows = []          # translations created by packets walked through this object (for replies)

    def unsupported(self, device):
        return list((self.dev.get(device) or {}).get('unsupported', []))

    def aliases(self):
        """Static inside globals a device answers for (IOS adds an alias on the outside interface's network)."""
        out = []
        for name, d in self.dev.items():
            outside = [i for i, r in d['roles'].items() if r == 'outside']
            for r in d['rules']:
                if r['kind'] == 'inside-static' and not r['global'].startswith('interface'):
                    for i in outside:
                        for a in (self.devices[name].interfaces.get(i) or {}).get('addresses', []):
                            if ipaddress.ip_address(r['global']) in ipaddress.ip_interface(a).network:
                                out.append((name, self.devices[name].vrf_of_interface(i), r['global'], i))
        return out

    def _role(self, device, iface):
        return (self.dev.get(device) or {}).get('roles', {}).get(iface)

    def _iface_addr(self, device, iface):
        addrs = (self.devices[device].interfaces.get(iface) or {}).get('addresses', [])
        return str(ipaddress.ip_interface(addrs[0]).ip) if addrs else None

    def _port_ok(self, rule, state, which):
        if rule.get('protocol') is None:
            return True
        if state.get('protocol') != rule['protocol']:
            return False
        want = rule['local_port'] if which == 'local' else rule['global_port']
        have = state.get('sport') if which == 'local' else state.get('dport')
        if want is None:
            return True
        if have is None:
            return None
        return have[0] == have[1] == want

    def inbound(self, device, ingress, state):
        """Outside to inside: translation before routing."""
        if self._role(device, ingress) != 'outside':
            return None
        d = self.dev[device]
        new, recs = dict(state), []
        # Reply to a flow this object translated (reverse translation).
        for f in self.flows:
            if f['device'] == device and f['global'] == state.get('dst') and f['field'] == 'src':
                new['dst'] = f['local']
                if f.get('global_port') is not None and state.get('dport') == (f['global_port'],) * 2:
                    new['dport'] = (f['local_port'],) * 2
                return new, _rec(device, f['rule'], 'reverse', 'translation then routing (outside to inside)', state, new,
                                 note='reply translated back by the translation the forward packet created')
        for r in d['rules']:
            if r['kind'] == 'inside-static':
                glob = self._iface_addr(device, r['global'].split()[1]) if r['global'].startswith('interface') else r['global']
                if glob != state.get('dst'):
                    continue
                ok = self._port_ok(r, state, 'global')
                if ok is False:
                    continue
                new['dst'] = r['local']
                if r['global_port'] is not None:
                    new['dport'] = (r['local_port'],) * 2
                return new, _rec(device, r['line'], 'inside-static', 'translation then routing (outside to inside)', state, new,
                                 'certain' if ok else 'unknown', None if ok else 'the request does not fix the port the static rule needs')
            if r['kind'] == 'inside-static-network':
                g = ipaddress.ip_network(f"{r['global']}/{r['len']}", strict=False)
                if state.get('dst') and ipaddress.ip_address(state['dst']) in g:
                    offset = _int(state['dst']) - int(g.network_address)
                    new['dst'] = str(ipaddress.IPv4Address(int(ipaddress.ip_network(f"{r['local']}/{r['len']}", strict=False).network_address) + offset))
                    return new, _rec(device, r['line'], 'inside-static-network', 'translation then routing (outside to inside)', state, new)
        for row in d['table']:
            if row.get('inside_global', '').split(':')[0] == state.get('dst'):
                new['dst'] = row['inside_local'].split(':')[0]
                return new, _rec(device, f"translation table: {row['inside_local']} <-> {row['inside_global']}", 'table',
                                 'translation then routing (outside to inside)', state, new,
                                 note='an existing translation (show ip nat translations); it may expire')
        for r in d['rules']:
            if r['kind'] == 'outside-static' and r['global'] == state.get('src'):
                new['src'] = r['local']
                recs.append(_rec(device, r['line'], 'outside-static', 'translation then routing (outside to inside)', state, new))
        if recs:
            return new, recs[0]
        dyn = [r for r in d['rules'] if r['kind'] == 'inside-dynamic']
        if dyn and state.get('dst') != self._iface_addr(device, ingress):
            return state, _rec(device, '; '.join(r['line'] for r in dyn), 'no-translation', 'translation then routing (outside to inside)',
                               state, state, note='no static rule or existing translation matches; dynamic rules translate only connections opened from inside')
        return None

    def outbound(self, device, ingress, egress, state):
        """Inside to outside: routing, then translation."""
        if self._role(device, ingress) != 'inside' or self._role(device, egress) != 'outside':
            return None
        d = self.dev[device]
        new = dict(state)
        for r in d['rules']:
            if r['kind'] == 'inside-static' and r['local'] == state.get('src'):
                ok = self._port_ok(r, state, 'local')
                if ok is False:
                    continue
                glob = self._iface_addr(device, r['global'].split()[1]) if r['global'].startswith('interface') else r['global']
                new['src'] = glob
                if r['global_port'] is not None:
                    new['sport'] = (r['global_port'],) * 2
                self.flows.append({'device': device, 'field': 'src', 'local': state['src'], 'global': glob, 'rule': r['line'],
                                   'local_port': r['local_port'], 'global_port': r['global_port']})
                return self._outside_dst(d, device, new, _rec(device, r['line'], 'inside-static', 'routing then translation (inside to outside)', state, new,
                                         'certain' if ok else 'unknown'))
            if r['kind'] == 'inside-static-network':
                l = ipaddress.ip_network(f"{r['local']}/{r['len']}", strict=False)
                if state.get('src') and ipaddress.ip_address(state['src']) in l:
                    offset = _int(state['src']) - int(l.network_address)
                    new['src'] = str(ipaddress.IPv4Address(int(ipaddress.ip_network(f"{r['global']}/{r['len']}", strict=False).network_address) + offset))
                    self.flows.append({'device': device, 'field': 'src', 'local': state['src'], 'global': new['src'], 'rule': r['line']})
                    return self._outside_dst(d, device, new, _rec(device, r['line'], 'inside-static-network', 'routing then translation (inside to outside)', state, new))
        for r in [r for r in d['rules'] if r['kind'] == 'inside-dynamic']:
            lst = d['acls'].get(r['acl'])
            decision = _acl.evaluate(lst, acl_packet(state), d['groups'])
            if lst is None:
                decision = {'decision': 'unknown', 'entry': None}
            if decision['decision'] == 'deny':
                exempt = _rec(device, r['line'], 'exempt', 'routing then translation (inside to outside)', state, state,
                              note=f"access list {r['acl']} denies this packet"
                                   + (f" ({decision['entry']['text']})" if decision.get('entry') else ' (implicit deny)')
                                   + ': not translated by this rule (NAT exemption)')
                exempt['acl'] = r['acl']
                result = self._outside_dst(d, device, new, exempt)
                if len([x for x in d['rules'] if x['kind'] == 'inside-dynamic']) == 1:
                    return result
                continue
            if decision['decision'] == 'unknown':
                new['src_unknown'] = True
                return new, _rec(device, r['line'], 'inside-dynamic', 'routing then translation (inside to outside)', state, new,
                                 'unknown', f"access list {r['acl']} {'is not defined' if lst is None else 'may or may not permit this packet'}; the source after this device is not certain")
            if r['interface']:
                new['src'] = self._iface_addr(device, r['interface'])
                note = f"overload to {r['interface']}; the source port is chosen by the router"
                new['sport'] = None
            else:
                pool = d['pools'].get(r['pool'])
                if pool is None:
                    new['src_unknown'] = True
                    return new, _rec(device, r['line'], 'inside-dynamic', 'routing then translation (inside to outside)', state, new,
                                     'unknown', f"pool {r['pool']} is not defined")
                if pool['start'] == pool['end']:
                    new['src'] = pool['start']
                else:
                    new['src'] = f"{pool['start']}-{pool['end']}"
                    new['src_range'] = (_int(pool['start']), _int(pool['end']))
                note = f"one address of pool {r['pool']}" + ('; the source port is chosen by the router' if r['overload'] else '')
                if r['overload']:
                    new['sport'] = None
            self.flows.append({'device': device, 'field': 'src', 'local': state['src'], 'global': new['src'], 'rule': r['line']})
            return self._outside_dst(d, device, new, _rec(device, r['line'], 'inside-dynamic', 'routing then translation (inside to outside)', state, new, note=note))
        return self._outside_dst(d, device, new, None)

    def _outside_dst(self, d, device, state, rec):
        for r in d['rules']:
            if r['kind'] == 'outside-static' and r['local'] == state.get('dst'):
                before = dict(state)
                state = dict(state, dst=r['global'])
                out = _rec(device, r['line'], 'outside-static', 'routing then translation (inside to outside)', before, state,
                           note='the destination changes after routing; without add-route the route was chosen for the local address')
                return state, out if rec is None else dict(rec, also=out)
        return (state, rec) if rec is not None else None

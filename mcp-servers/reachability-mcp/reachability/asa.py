# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco ASA (spec 270: AC24-AC27, AC31, AC62-AC69, AC71).

Evidence: `show version`, `show route`, `show interface ip brief`, `show running-config`, `show failover`, and in
the system context of a multi-context unit `show context`. Each security context is analyzed as its own logical
device (`UNIT/context`). Interfaces are named by `nameif`, as the routing table and every policy statement name them.

Platform behavior encoded here (ASA 8.3 and later, routed mode):
  * an inbound access-group on the ingress interface is evaluated first, then the global access-group; the implicit
    deny applies at the end of the last list. With no access list at all, traffic from a higher to a lower security
    level is allowed and from a lower to a higher level is denied; equal levels need `same-security-traffic permit
    inter-interface` (or `intra-interface` to leave on the interface it entered);
  * access lists match REAL (untranslated) addresses: the destination after static un-NAT, the source before
    translation (the platform-specific packet identity, AC31);
  * the ASA is stateful: replies of a permitted connection are allowed without an access list;
  * NAT is evaluated in order: twice NAT (section 1), object NAT (section 2: static before dynamic, then longer
    prefixes), twice NAT `after-auto` (section 3). A static destination is un-translated at ingress, before the route
    lookup; the source is translated at egress. An identity rule (real equal to mapped) is a NAT exemption;
  * transparent-mode contexts are layer-2 firewalls and are not analyzed in this release.

`packet-tracer` output is a simulation the device runs on itself. It is recorded as simulation evidence and compared
with the analysis; a disagreement is reported, never hidden (AC27).
"""

from __future__ import annotations

import ipaddress
import re

from . import acl as _acl
from .nat import _rec

COMMANDS = ('show version', 'show route', 'show interface ip brief', 'show running-config', 'show failover')
SYSTEM_COMMANDS = ('show context', 'show failover')
_TRACE = (re.compile(r'^packet-tracer input [A-Za-z0-9_.-]{1,48} (?:tcp|udp) \d{1,3}(?:\.\d{1,3}){3} \d{1,5} \d{1,3}(?:\.\d{1,3}){3} \d{1,5}$'),
          re.compile(r'^packet-tracer input [A-Za-z0-9_.-]{1,48} icmp \d{1,3}(?:\.\d{1,3}){3} 8 0 \d{1,3}(?:\.\d{1,3}){3}$'))

# ASA port names that differ from, or are missing in, the IOS list.
PORTS = dict(_acl.PORTS, **{'http': 80, 'https': 443, 'www': 80, 'ldap': 389, 'ldaps': 636, 'sqlnet': 1521, 'netbios-ssn': 139,
                            'imap4': 143, 'kerberos': 88, 'lotusnotes': 1352, 'h323': 1720, 'sip': 5060, 'citrix-ica': 1494,
                            'ctiqbe': 2748, 'rsh': 514, 'aol': 5190, 'pptp': 1723, 'radius': 1645, 'radius-acct': 1646,
                            'secureid-udp': 5510, 'nfs': 2049, 'cifs': 3020, 'rtsp': 554, 'pcanywhere-data': 5631,
                            'pcanywhere-status': 5632, 'vxlan': 4789, 'domain': 53, 'echo': 7, 'ntp': 123})


class AsaParseError(ValueError):
    pass


def allowed(command):
    return command in COMMANDS or command in SYSTEM_COMMANDS or any(rx.match(command or '') for rx in _TRACE)


def tracer_command(nameif, protocol, src, sport, dst, dport):
    cmd = (f'packet-tracer input {nameif} icmp {src} 8 0 {dst}' if protocol == 'icmp'
           else f'packet-tracer input {nameif} {protocol} {src} {sport} {dst} {dport}')
    if not allowed(cmd):
        raise AsaParseError(f'packet-tracer command not allowed: {cmd!r}')
    return cmd


def _len(mask):
    return ipaddress.IPv4Network(f'0.0.0.0/{mask}').prefixlen


def _wild(mask):
    return str(ipaddress.IPv4Address(int(ipaddress.IPv4Address(mask)) ^ 0xFFFFFFFF))


# ── routing table and interfaces ──

_ROUTE = re.compile(r'^(?P<code>[A-Za-z]{1,2}(?: [A-Za-z0-9]{1,2})?)(?P<star>\*)?\s+(?P<net>\d+\.\d+\.\d+\.\d+) (?P<mask>\d+\.\d+\.\d+\.\d+)\s*(?P<rest>.*)$')
_VIA = re.compile(r'^(?:\[(?P<ad>\d+)/(?P<metric>\d+)\]\s+)?via (?P<nh>\d+\.\d+\.\d+\.\d+)(?:,\s*[^,]+)*?,\s*(?P<iface>[A-Za-z][\w.-]*)\s*$')
PROTO = {'L': 'local', 'C': 'connected', 'S': 'static', 'O': 'ospf', 'IA': 'ospf', 'E1': 'ospf', 'E2': 'ospf', 'N1': 'ospf',
         'N2': 'ospf', 'B': 'bgp', 'D': 'eigrp', 'EX': 'eigrp', 'R': 'rip', 'i': 'isis', 'V': 'vpn', 'U': 'static', 'P': 'static'}


def parse_routes(text):
    """`show route` -> {'default': [route]} in the same shape as the IOS parser."""
    if not text or 'Codes:' not in text and not _ROUTE.search(text):
        raise AsaParseError('route_output_unrecognized')
    routes, cur = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if not s or s.startswith(('Codes:', 'Gateway of last resort', 'Routing Table')) or line.startswith('       ') and not s.startswith('['):
            if s.startswith('% '):
                raise AsaParseError('route_command_error')
            continue
        if s.startswith('[') and cur is not None:
            m = _VIA.match(s)
            if not m:
                raise AsaParseError(f'route_line_unrecognized: {line!r}')
            cur['next_hops'].append({'ip': m.group('nh'), 'interface': m.group('iface')})
            continue
        m = _ROUTE.match(s)
        if not m:
            if re.match(r'^[a-z]', s) or '-' in s.split()[0]:
                continue                            # legend continuation lines
            raise AsaParseError(f'route_line_unrecognized: {line!r}')
        code = m.group('code').split()[0]
        rest = m.group('rest').strip()
        route = {'prefix': f"{m.group('net')}/{_len(m.group('mask'))}", 'code': code, 'protocol': PROTO.get(code, 'unknown'),
                 'candidate_default': bool(m.group('star')), 'ad': None, 'metric': 0, 'next_hops': []}
        mc = re.match(r'^(?:\[(\d+)/(\d+)\]\s+)?is directly connected,\s*(?:[^,]+,\s*)?(?P<iface>[A-Za-z][\w.-]*)$', rest)
        mv = re.match(r'^connected by VPN(?: \(advertised\))?,\s*(?P<iface>[A-Za-z][\w.-]*)$', rest)
        if mc:
            route['ad'] = 0
            route['next_hops'].append({'ip': None, 'interface': mc.group('iface')})
        elif mv:
            route['ad'] = 1
            route['next_hops'].append({'ip': None, 'interface': mv.group('iface')})
        else:
            m2 = _VIA.match(rest)
            if not m2:
                raise AsaParseError(f'route_line_unrecognized: {line!r}')
            route['ad'] = int(m2.group('ad')) if m2.group('ad') else 1
            route['metric'] = int(m2.group('metric')) if m2.group('metric') else 0
            route['next_hops'].append({'ip': m2.group('nh'), 'interface': m2.group('iface')})
        routes.append(route)
        cur = route
    return {'default': routes}


def parse_failover(text):
    """`show failover` -> {'enabled', 'this', 'other'} with role and state, or None when not readable."""
    if not text:
        return None
    on = re.search(r'^Failover (On|Off)', text, re.M)
    this = re.search(r'This host:\s+(Primary|Secondary)\s+-\s+([A-Za-z ]+?)\s*$', text, re.M)
    other = re.search(r'Other host:\s+(Primary|Secondary)\s+-\s+([A-Za-z ]+?)\s*$', text, re.M)
    if not on:
        return None
    return {'enabled': on.group(1) == 'On',
            'this': {'unit': this.group(1).lower(), 'state': this.group(2).strip().lower()} if this else None,
            'other': {'unit': other.group(1).lower(), 'state': other.group(2).strip().lower()} if other else None}


def parse_contexts(text):
    """`show context` -> [{'name', 'admin', 'mode', 'interfaces'}]."""
    out = []
    for line in (text or '').splitlines():
        m = re.match(r'^\s?(\*?)([A-Za-z0-9_.-]+)\s+(\S+)\s+(.*?)\s+(Routed|Transparent)\s+(\S+)\s*$', line)
        if m and m.group(2) != 'Context':
            out.append({'name': m.group(2), 'admin': m.group(1) == '*', 'mode': m.group(5).lower(),
                        'interfaces': [i.strip() for i in m.group(4).split(',') if i.strip()]})
    return out


# ── configuration ──

def parse_config(text):
    """Interfaces (by nameif), objects and groups, access lists and groups, routes, NAT, VPN text and mode."""
    hw, objects, svc_objects, net_groups, svc_groups = {}, {}, {}, {}, {}
    acl_lines, access_groups, routes, twice, obj_nat = {}, {'in': {}, 'out': {}, 'global': None}, [], [], []
    same = {'inter': False, 'intra': False}
    mode = 'routed'
    hostname = None
    failover_cfg = False
    vpn_lines = []
    rule_names = {}
    objects6 = {}
    inspect_icmp = False
    cur, kind = None, None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip() or line.startswith(('!', ':')):
            continue
        s = line.strip()
        if not line.startswith(' '):
            cur, kind = None, None
            m = re.match(r'^interface (\S+)$', s)
            if m:
                cur, kind = hw.setdefault(m.group(1), {'hw': m.group(1), 'nameif': None, 'security_level': None, 'addresses': [],
                                                       'standby': [], 'shutdown': False, 'tunnel': [], 'description': None}), 'iface'
                continue
            m = re.match(r'^object network (\S+)$', s)
            if m:
                cur, kind = objects.setdefault(m.group(1), {'name': m.group(1), 'members': [], 'nat': []}), 'objnet'
                continue
            m = re.match(r'^object service (\S+)$', s)
            if m:
                cur, kind = svc_objects.setdefault(m.group(1), []), 'objsvc'
                continue
            m = re.match(r'^object-group network (\S+)$', s)
            if m:
                cur, kind = net_groups.setdefault(m.group(1), []), 'grpnet'
                continue
            m = re.match(r'^object-group service (\S+)(?: (tcp|udp|tcp-udp))?$', s)
            if m:
                cur, kind = svc_groups.setdefault(m.group(1), []), ('grpsvc', m.group(2))
                continue
            m = re.match(r'^object-group protocol (\S+)$', s)
            if m:
                cur, kind = svc_groups.setdefault(m.group(1), []), 'grpproto'
                continue
            m = re.match(r'^access-list (\S+) (?:line \d+ )?(extended|advanced|standard|remark|webtype|ethertype)\b ?(.*)$', s)
            if m:
                if m.group(2) in ('extended', 'advanced', 'standard'):
                    acl_lines.setdefault(m.group(1), {'type': m.group(2), 'entries': []})['entries'].append(m.group(3))
                elif m.group(2) == 'remark':
                    # FTD (spec 271): `remark rule-id N: L7 RULE: name` names the FMC rule an entry was deployed from.
                    r = re.match(r'^rule-id (\d+):\s*(.*)$', m.group(3))
                    if r and (r.group(1) not in rule_names or re.search(r'\b(?:L4|L7) RULE:', r.group(2))):
                        rule_names[r.group(1)] = r.group(2).strip()
                continue
            m = re.match(r'^access-group (\S+) (in|out) interface (\S+)', s)
            if m:
                access_groups[m.group(2)][m.group(3)] = m.group(1)
                continue
            m = re.match(r'^access-group (\S+) global$', s)
            if m:
                access_groups['global'] = m.group(1)
                continue
            m = re.match(r'^route (\S+) (\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+)(?: (\d+))?', s)
            if m:
                routes.append({'vrf': 'default', 'interface': m.group(1), 'prefix': f'{m.group(2)}/{_len(m.group(3))}',
                               'next_hop': m.group(4), 'ad': int(m.group(5) or 1), 'line': s})
                continue
            m = re.match(r'^nat \(([^,]+),([^)]+)\) (.*)$', s)
            if m:
                twice.append({'real_if': m.group(1), 'mapped_if': m.group(2), 'text': m.group(3), 'line': s})
                continue
            m = re.match(r'^same-security-traffic permit (inter|intra)-interface$', s)
            if m:
                same[m.group(1)] = True
                continue
            if s == 'firewall transparent':
                mode = 'transparent'
            elif s.startswith('hostname '):
                hostname = s.split()[1]
            elif s.startswith('failover lan unit') or s == 'failover':
                failover_cfg = True
            elif s.startswith(('crypto map', 'crypto ipsec', 'crypto ikev')):
                vpn_lines.append(line)
            continue
        # indented lines
        if s == 'inspect icmp':
            inspect_icmp = True
        if kind == 'iface':
            if s.startswith('nameif '):
                cur['nameif'] = s.split()[1]
            elif s.startswith('security-level '):
                cur['security_level'] = int(s.split()[1])
            elif s == 'shutdown':
                cur['shutdown'] = True
            elif s.startswith('description '):
                cur['description'] = s[12:]
            elif s.startswith('tunnel '):
                cur['tunnel'].append(s)
            else:
                m = re.match(r'^ip address (\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+)(?: standby (\d+\.\d+\.\d+\.\d+))?$', s)
                if m:
                    cur['addresses'].append(f'{m.group(1)}/{_len(m.group(2))}')
                    if m.group(3):
                        cur['standby'].append(m.group(3))
        elif kind == 'objnet':
            t = s.split()
            if t[0] in ('host', 'subnet') and len(t) > 1 and ':' in t[1]:
                objects6.setdefault(cur['name'], []).append(('host6' if t[0] == 'host' else 'net6', t[1]))   # IPv6 (spec 273)
                continue
            if t[0] == 'host':
                cur['members'].append(('net', _acl._ip(t[1]), 0xFFFFFFFF))
            elif t[0] == 'subnet':
                cur['members'].append(('net', _acl._ip(t[1]), _acl._ip(t[2])))
            elif t[0] == 'range':
                cur['members'].append(('range', _acl._ip(t[1]), _acl._ip(t[2])))
            elif t[0] == 'nat':
                m = re.match(r'^nat \(([^,]+),([^)]+)\) (static|dynamic) (.*)$', s)
                if m:
                    cur['nat'].append({'real_if': m.group(1), 'mapped_if': m.group(2), 'type': m.group(3), 'text': m.group(4), 'line': s})
            elif t[0] != 'description':
                cur['members'].append(('unsupported', s))
        elif kind == 'objsvc':
            cur.extend(_service_line(s.split()[1:]) if s.startswith('service ') else [])
        elif kind == 'grpnet':
            t = s.split()
            gname = next(k for k, v in net_groups.items() if v is cur)
            if t[0] == 'network-object' and len(t) > 2 and t[1] == 'host' and ':' in t[2]:
                objects6.setdefault(gname, []).append(('host6', t[2]))
                continue
            if t[0] == 'network-object' and ':' in t[1]:
                objects6.setdefault(gname, []).append(('net6', t[1]))
                continue
            if t[0] in ('network-object', 'group-object') and t[1] == 'object' or t[0] == 'group-object':
                objects6.setdefault(gname, []).append(('group', t[-1]))
            if t[0] == 'network-object' and t[1] == 'host':
                cur.append(('net', _acl._ip(t[2]), 0xFFFFFFFF))
            elif t[0] == 'network-object' and t[1] == 'object':
                cur.append(('group', t[2]))
            elif t[0] == 'network-object' and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', t[1]):
                cur.append(('net', _acl._ip(t[1]), _acl._ip(t[2])))
            elif t[0] == 'group-object':
                cur.append(('group', t[1]))
            elif t[0] != 'description':
                cur.append(('unsupported', s))
        elif isinstance(kind, tuple) and kind[0] == 'grpsvc':
            t = s.split()
            if t[0] == 'port-object' and kind[1]:
                cond, _ = _ports(t, 1)
                cur.append(('svc', kind[1], cond, False))
            elif t[0] == 'service-object' and len(t) > 1 and t[1] == 'object':
                cur.append(('group', t[2]))
            elif t[0] == 'service-object':
                cur.extend(_service_line(t[1:]))
            elif t[0] == 'group-object':
                cur.append(('group', t[1]))
            elif t[0] != 'description':
                cur.append(('unsupported', s))
        elif kind == 'grpproto':
            t = s.split()
            if t[0] == 'protocol-object':
                cur.append(('proto', t[1]))
    interfaces = {}
    for h in hw.values():
        if h['nameif']:
            interfaces[h['nameif']] = {'addresses': h['addresses'], 'vrf': None, 'nat': None, 'shutdown': h['shutdown'],
                                       'acl_in': access_groups['in'].get(h['nameif']), 'acl_out': access_groups['out'].get(h['nameif']),
                                       'dhcp': False, 'description': h['description'], 'security_level': h['security_level'],
                                       'standby': h['standby'], 'hw': h['hw'], 'tunnel': h['tunnel']}
    groups = {'network': {n: list(o['members']) for n, o in objects.items()}, 'service': dict(svc_objects)}
    groups['network'].update(net_groups)
    groups['service'].update(svc_groups)
    return {'platform': 'asa', 'hostname': hostname, 'mode': mode, 'interfaces': interfaces, 'hw': hw, 'static_routes': routes,
            'nat': [], 'acls': {}, 'vrfs': [], 'asa_acls': acl_lines, 'access_groups': access_groups, 'groups': groups,
            'objects': objects, 'twice_nat': twice, 'same_security': same, 'failover_configured': failover_cfg,
            'vpn_lines': vpn_lines, 'inspect_icmp': inspect_icmp, 'rule_names': rule_names,
            'objects6': {**{n: [] for n in objects}, **{n: [] for n in net_groups}, **objects6},
            'platform_variant': 'ftd' if any(a['type'] == 'advanced' for a in acl_lines.values()) else 'asa'}


def _ports(t, i):
    return _acl._ports([str(PORTS.get(x, x)) if x in PORTS else x for x in t], i)


def _service_line(t):
    """`tcp destination eq 443` / `tcp-udp destination range 1 2` / `icmp` / `ip` -> service members."""
    if not t:
        return []
    proto = t[0]
    if proto in ('tcp', 'udp', 'tcp-udp'):
        rest = t[1:]
        if rest and rest[0] == 'source':
            cond, j = _ports(rest, 1)
            if j < len(rest) and rest[j] == 'destination':
                return [('unsupported', ' '.join(t))]
            return [('svc', proto, cond, True)]
        if rest and rest[0] == 'destination':
            cond, _ = _ports(rest, 1)
            return [('svc', proto, cond, False)]
        return [('proto', proto)] if proto != 'tcp-udp' else [('proto', 'tcp'), ('proto', 'udp')]
    if proto in _acl.PROTOCOLS or proto.isdigit():
        return [('proto', proto)]
    return [('unsupported', ' '.join(t))]


def vpn_config(cfg):
    """ASA crypto maps (one line per setting) and VTI tunnels, in the shape vpn.parse_config returns."""
    maps, entries, applied = {}, {}, {}
    for line in cfg['vpn_lines']:
        m = re.match(r'^crypto map (\S+) interface (\S+)', line)
        if m:
            applied[m.group(2)] = m.group(1)
            continue
        m = re.match(r'^crypto map (\S+) (\d+) (.*)$', line)
        if not m:
            continue
        key = (m.group(1), int(m.group(2)))
        e = entries.get(key)
        if e is None:
            e = entries[key] = {'map': key[0], 'seq': key[1], 'kind': 'ipsec-isakmp', 'peers': [], 'acl': None, 'dynamic': None, 'line': line}
            maps.setdefault(key[0], []).append(e)
        t = m.group(3).split()
        if t[:2] == ['match', 'address']:
            e['acl'] = t[2]
        elif t[:2] == ['set', 'peer']:
            e['peers'] += t[2:]
        elif t[:1] == ['ipsec-isakmp'] and 'dynamic' in t:
            e['dynamic'] = t[t.index('dynamic') + 1]
    tunnels = {}
    for h in cfg['hw'].values():
        if not h['nameif'] or not h['tunnel']:
            continue
        t = {'interface': h['nameif'], 'source': None, 'destination': None, 'mode': 'gre', 'protection': None,
             'vrf': None, 'tunnel_vrf': None, 'addresses': [a.split('/')[0] for a in h['addresses']]}
        for x in h['tunnel']:
            w = x.split()
            if w[:2] == ['tunnel', 'source'] and len(w) >= 4 and w[2] == 'interface':
                t['source'] = w[3]
            elif w[:2] == ['tunnel', 'destination']:
                t['destination'] = w[2]
            elif w[:2] == ['tunnel', 'mode']:
                t['mode'] = ' '.join(w[2:])
            elif w[:4] == ['tunnel', 'protection', 'ipsec', 'profile']:
                t['protection'] = w[4]
        if t['protection'] or 'ipsec' in t['mode']:
            tunnels[h['nameif']] = t
    return {'maps': maps, 'tunnels': tunnels, 'applied': applied}


def _address(t, i, ifaddr):
    """One ASA address -> (IOS tokens, next index)."""
    x = t[i]
    if x in ('any', 'any4'):
        return ['any'], i + 1
    if x == 'any6' or ':' in x:
        return ['host', '0.0.0.0'], (i + 2 if ':' in x and '/' not in x and i + 1 < len(t) and ':' in t[i + 1] else i + 1)   # never an IPv4 packet
    if x == 'host':
        if ':' in t[i + 1]:
            return ['host', '0.0.0.0'], i + 2
        return ['host', t[i + 1]], i + 2
    if x in ('object', 'object-group'):
        return ['object-group', t[i + 1]], i + 2
    if x == 'interface':
        a = ifaddr(t[i + 1])
        if a is None:
            raise AsaParseError(f'interface {t[i + 1]} has no address')
        return ['host', a], i + 2
    if re.fullmatch(r'\d+\.\d+\.\d+\.\d+', x) and i + 1 < len(t):
        return [x, _wild(t[i + 1])], i + 2
    raise AsaParseError(f'unsupported address {x!r}')


def _port_tokens(t, i):
    if i >= len(t):
        return [], i
    op = t[i]
    if op in ('eq', 'neq', 'lt', 'gt'):
        return [op, str(PORTS.get(t[i + 1], t[i + 1]))], i + 2
    if op == 'range':
        return [op, str(PORTS.get(t[i + 1], t[i + 1])), str(PORTS.get(t[i + 2], t[i + 2]))], i + 3
    if op == 'object-group':
        return ['@group', t[i + 1]], i + 2
    return [], i


def _flat_ports(groups, name, proto, depth=0):
    """Port members of a service object-group for one protocol, or None when a member is not a port condition."""
    items = groups['service'].get(name)
    if items is None or depth > 6:
        return None
    out = []
    for m in items:
        if m[0] == 'svc' and not m[3] and m[1] in (proto, 'tcp-udp'):
            out.append(m[2])
        elif m[0] == 'svc' and m[1] not in (proto, 'tcp-udp'):
            continue
        elif m[0] == 'group':
            sub = _flat_ports(groups, m[1], proto, depth + 1)
            if sub is None:
                return None
            out += sub
        else:
            return None
    return out


def rewrite_entry(text, ifaddr=lambda n: None, groups=None):
    """An ASA `access-list NAME extended ...` body -> an IOS-syntax entry the access-list evaluator reads, or None for an
    inactive entry. Raises AsaParseError for what is not evaluated."""
    t = text.split()
    if 'inactive' in t:
        return None
    # options at the end: log [level] [interval N] | log disable | time-range X (kept: not evaluated)
    if 'time-range' in t:
        k = t.index('time-range')
        t = t[:k] + t[k + 2:]
    if 'log' in t:
        t = t[:t.index('log')]
    action = t[0]
    if t[1] in ('object', 'object-group'):
        proto, i = ['object-group', t[2]], 3
    else:
        proto, i = [t[1]], 2
    src, i = _address(t, i, ifaddr)
    sp, i = _port_tokens(t, i) if proto[0] in ('tcp', 'udp', 'object-group') else ([], i)
    dst, i = _address(t, i, ifaddr)
    dp, i = _port_tokens(t, i) if proto[0] in ('tcp', 'udp', 'object-group') else ([], i)
    if sp[:1] == ['@group']:
        raise AsaParseError('a source-port object-group is not evaluated')
    if dp[:1] == ['@group']:
        # `tcp A B object-group PORTS`: the protocol and the group's ports become one generated service group.
        if proto[0] not in ('tcp', 'udp') or groups is None:
            raise AsaParseError('a port object-group needs tcp or udp')
        ports = _flat_ports(groups, dp[1], proto[0])
        if ports is None:
            raise AsaParseError(f'service object-group {dp[1]} has members that are not port conditions')
        synth = f'{proto[0]}@{dp[1]}'
        groups['service'][synth] = [('svc', proto[0], c, False) for c in ports]
        proto, dp = ['object-group', synth], []
    rest = t[i:]
    if proto[0] == 'icmp' and rest:
        rest = [rest[0]] + rest[1:]
    return ' '.join([action] + proto + src + sp + dst + dp + rest)


def access_lists(cfg):
    """ASA access lists rewritten and parsed. An entry that cannot be rewritten stays, as an undecidable entry."""
    def ifaddr(n):
        a = (cfg['interfaces'].get(n) or {}).get('addresses') or []
        return a[0].split('/')[0] if a else None
    out = {}
    for name, a in cfg['asa_acls'].items():
        entries = []
        for body in a['entries']:
            rule_id = ifc = None
            orig = body
            if a['type'] == 'advanced':
                # FTD LINA (spec 271): rule-id and event-log are bookkeeping; `ifc X` limits the entry to traffic entering X;
                # `trust` is a permit that bypasses Snort.
                w = body.split()
                for key in ('rule-id', 'event-log', 'ifc'):
                    while key in w:
                        k = w.index(key)
                        if key == 'rule-id':
                            rule_id = w[k + 1]
                        if key == 'ifc':
                            ifc = w[k + 1]
                        w = w[:k] + w[k + 2:]
                if w and w[0] == 'trust':
                    w[0] = 'permit'
                body = ' '.join(w)
            try:
                if a['type'] in ('extended', 'advanced'):
                    ios = rewrite_entry(body, ifaddr, cfg['groups'])
                else:                                   # standard: a network and a mask (not a wildcard)
                    w = body.split()
                    ios = ' '.join([w[0]] + _address(w, 1, ifaddr)[0])
            except (AsaParseError, IndexError, ValueError) as exc:
                entries.append({'seq': None, 'text': f'access-list {name} {a["type"]} {orig}', 'hits': None, 'rule_id': rule_id, 'ifc': ifc,
                                'action': body.split()[0] if body.split() and body.split()[0] in ('permit', 'deny') else None,
                                'unsupported': str(exc)})
                continue
            if ios is None:
                continue
            e = _acl.parse_entry(ios, a['type'])
            if e is not None:
                tr = re.search(r'\btime-range (\S+)', body)
                if tr:
                    e['time_range'] = tr.group(1)
                e['text'] = f'access-list {name} {a["type"]} {orig}'
                if rule_id:
                    e['rule_id'], e['rule_name'] = rule_id, cfg['rule_names'].get(rule_id)
                    if e['rule_name'] and 'L7 RULE:' in e['rule_name']:
                        e['conditional'] = 'an FTD rule with application, URL or user conditions; Snort decides it'
                if ifc:
                    e['ifc'] = ifc
                if orig.split()[:1] == ['trust']:
                    e['trust'] = True
                entries.append(e)
        out[name] = {'type': a['type'], 'entries': entries}
    return out


# ── security decision at one hop ──

def decide(cfg, ingress, egress, pkt, *, acls, groups):
    """The ASA decision for a new connection from `ingress` to `egress` (nameifs). Returns a check fragment:
    {'decision', 'acl', 'entry', 'note', 'undecided', 'basis'}."""
    i = cfg['interfaces'].get(ingress) or {}
    name = i.get('acl_in')
    glob = cfg['access_groups'].get('global')
    lists = [x for x in (name, glob) if x]
    if lists:
        maybe = []
        for k, lst in enumerate(lists):
            acl = acls.get(lst)
            if acl is None:
                return {'decision': 'unknown', 'acl': lst, 'note': f'access-group {lst} is applied but the access list is not defined',
                        'basis': 'access-list'}
            if any(e.get('ifc') for e in acl['entries']):
                acl = dict(acl, entries=[e for e in acl['entries'] if not e.get('ifc') or e['ifc'] == ingress])
            r = _acl.evaluate(acl, pkt, groups)
            last = k == len(lists) - 1
            maybe += r.get('undecided') or []
            if r['decision'] == 'unknown':
                return {'decision': 'unknown', 'acl': lst, 'basis': 'access-list',
                        'undecided': [x['text'] + (f" ({x['conditional']})" if x.get('conditional') else '') for x in maybe]
                                     + ([r['entry']['text'] + (f" ({r['entry']['conditional']})" if r['entry'].get('conditional') else '')]
                                        if r['entry'] is not None and r['entry'] not in maybe else []),
                        'note': r.get('reason') or ('an entry may match first and is not decided' if r['entry'] is not None or not last
                                                    else 'an entry may match before the implicit deny')}
            if r['entry'] is not None:
                return {'decision': r['decision'], 'acl': lst, 'entry': _entry(r['entry']),
                        'undecided': [x['text'] for x in maybe], 'basis': 'access-list'}
            if not last:
                continue                 # no explicit match in the interface list: the global list is next
            return {'decision': 'deny', 'acl': lst, 'entry': {'seq': None, 'text': 'implicit deny (end of the access lists)', 'hits': None},
                    'basis': 'access-list', 'undecided': [x['text'] for x in maybe]}
    # No access list: security levels.
    e = cfg['interfaces'].get(egress) or {}
    lin, lout = i.get('security_level'), e.get('security_level')
    if lin is None or lout is None:
        return {'decision': 'unknown', 'acl': 'security-level', 'basis': 'security-level',
                'note': 'an interface has no security level in the evidence'}
    if ingress == egress:
        ok = cfg['same_security']['intra']
        return {'decision': 'permit' if ok else 'deny', 'acl': 'security-level', 'basis': 'security-level',
                'note': 'traffic leaves the interface it entered: ' + ('allowed by same-security-traffic permit intra-interface' if ok
                                                                         else 'denied without same-security-traffic permit intra-interface')}
    if lin > lout:
        return {'decision': 'permit', 'acl': 'security-level', 'basis': 'security-level',
                'note': f'no access list: security level {lin} to {lout} (higher to lower) is allowed'}
    if lin < lout:
        return {'decision': 'deny', 'acl': 'security-level', 'basis': 'security-level',
                'entry': {'seq': None, 'text': f'implicit deny: security level {lin} to {lout} (lower to higher) without an access list', 'hits': None},
                'note': f'no access list: security level {lin} to {lout} (lower to higher) is denied'}
    ok = cfg['same_security']['inter']
    return {'decision': 'permit' if ok else 'deny', 'acl': 'security-level', 'basis': 'security-level',
            'entry': None if ok else {'seq': None, 'text': f'implicit deny: equal security level {lin} without same-security-traffic permit inter-interface', 'hits': None},
            'note': f'equal security level {lin}: ' + ('allowed by same-security-traffic permit inter-interface' if ok else 'denied')}


def _entry(e):
    out = {k: e.get(k) for k in ('seq', 'text', 'hits')}
    for k in ('rule_id', 'rule_name', 'trust'):
        if e.get(k):
            out[k] = e[k]
    return out


def decide6(cfg, ingress, egress, pkt6):
    """The ASA decision for an IPv6 packet (spec 273): the unified interface and global access lists, evaluated for
    IPv6 (`any`, `any6`, IPv6 hosts, prefixes and objects), then the implicit deny; without lists, security levels."""
    from . import acl6 as _acl6
    i = cfg['interfaces'].get(ingress) or {}
    lists = [x for x in (i.get('acl_in'), cfg['access_groups'].get('global')) if x]
    if not lists:
        return decide(cfg, ingress, egress, None, acls={}, groups={})
    objs = _acl6.asa_objects(cfg)
    maybe = []
    for k, lst in enumerate(lists):
        a = cfg['asa_acls'].get(lst)
        if a is None:
            return {'decision': 'unknown', 'acl': lst, 'note': f'access-group {lst} is applied but the access list is not defined',
                    'basis': 'access-list'}
        entries = []
        for body in a['entries']:
            b, meta = _acl6.asa_prepare(body)
            if meta.get('ifc') and meta['ifc'] != ingress:
                continue
            e = _acl6.parse_entry(b, asa=True, objects=objs)
            if e is None:
                continue
            e['text'] = f'access-list {lst} {a["type"]} {body}'
            if meta.get('time_range'):
                e['time_range'] = meta['time_range']
            if meta.get('rule_id'):
                e['rule_id'], e['rule_name'] = meta['rule_id'], cfg['rule_names'].get(meta['rule_id'])
                if e['rule_name'] and 'L7 RULE:' in e['rule_name']:
                    e['time_range'] = 'snort'          # decided by Snort: undecided here
            if meta.get('trust'):
                e['trust'] = True
            entries.append(e)
        r = _acl6.evaluate({'entries': entries}, pkt6, implicit=False)
        maybe += r.get('undecided') or []
        if r['decision'] == 'unknown':
            return {'decision': 'unknown', 'acl': lst, 'basis': 'access-list', 'family': 6,
                    'undecided': [x['text'] + (f" ({x['unsupported']})" if x.get('unsupported') else '') for x in maybe],
                    'note': r.get('reason') or 'an entry may match first and is not decided'}
        if r['entry'] is not None:
            return {'decision': r['decision'], 'acl': lst, 'entry': _entry(r['entry']), 'basis': 'access-list', 'family': 6,
                    'undecided': [x['text'] for x in maybe]}
        if k == len(lists) - 1:
            return {'decision': 'deny', 'acl': lst, 'basis': 'access-list', 'family': 6,
                    'entry': {'seq': None, 'text': 'implicit deny (end of the access lists)', 'hits': None}}
    return {'decision': 'unknown', 'acl': '?', 'basis': 'access-list'}


def decide_out(cfg, egress, pkt, *, acls, groups):
    name = (cfg['interfaces'].get(egress) or {}).get('acl_out')
    if not name:
        return None
    acl = acls.get(name)
    if acl is None:
        return {'decision': 'unknown', 'acl': name, 'note': f'access-group {name} out is applied but not defined', 'basis': 'access-list'}
    r = _acl.evaluate(acl, pkt, groups)
    out = {'decision': r['decision'], 'acl': name, 'basis': 'access-list', 'undecided': [x['text'] for x in r.get('undecided') or []]}
    if r['entry'] is not None:
        out['entry'] = _entry(r['entry'])
    if r['implicit']:
        out['entry'] = {'seq': None, 'text': 'implicit deny (end of the access list)', 'hits': None}
    return out


# ── NAT ──

def _members(groups, name, depth=0):
    """Addresses of a network object or group as [(lo, hi)] integer ranges; None if something is not resolvable."""
    if name in ('any', 'any4'):
        return [(0, 0xFFFFFFFF)]
    if re.fullmatch(r'\d+\.\d+\.\d+\.\d+', name or ''):
        v = _acl._ip(name)
        return [(v, v)]
    items = groups['network'].get(name)
    if items is None or depth > 6:
        return None
    out = []
    for m in items:
        if m[0] == 'net':
            lo = m[1] & m[2]
            out.append((lo, lo | (~m[2] & 0xFFFFFFFF)))
        elif m[0] == 'range':
            out.append((m[1], m[2]))
        elif m[0] == 'group':
            sub = _members(groups, m[1], depth + 1)
            if sub is None:
                return None
            out += sub
        else:
            return None
    return out


def _in(ranges, ip):
    v = _acl._ip(ip)
    return any(lo <= v <= hi for lo, hi in ranges)


def _map(real, mapped, ip):
    """Static mapping of `ip` from the real ranges to the mapped ranges (same size: by offset; one mapped host: it)."""
    v = _acl._ip(ip)
    for (rlo, rhi), (mlo, mhi) in zip(real, mapped):
        if rlo <= v <= rhi:
            if mlo == mhi:
                return str(ipaddress.IPv4Address(mlo))
            return str(ipaddress.IPv4Address(mlo + (v - rlo)))
    return None


def nat_rules(cfg):
    """Ordered ASA NAT rules: section 1 twice NAT, section 2 object NAT (static first, then longer prefixes), section 3."""
    groups = cfg['groups']
    s1, s2, s3, unsupported = [], [], [], []
    for r in cfg['twice_nat']:
        t = r['text'].split()
        after = 'after-auto' in t
        t = [x for x in t if x not in ('after-auto',) and not x.isdigit() or x.isdigit() and False]
        if t and t[0] == 'line':
            t = t[2:]
        try:
            j = t.index('source')
            stype, sreal, smapped = t[j + 1], t[j + 2], t[j + 3]
            rule = {'section': 3 if after else 1, 'kind': 'twice', 'real_if': r['real_if'], 'mapped_if': r['mapped_if'],
                    'type': stype, 'src_real': sreal, 'src_mapped': smapped, 'line': r['line'],
                    'dst_mapped': None, 'dst_real': None, 'unsupported': None}
            if 'destination' in t:
                k = t.index('destination')
                if t[k + 1] != 'static':
                    rule['unsupported'] = 'destination dynamic'
                rule['dst_mapped'], rule['dst_real'] = t[k + 2], t[k + 3]
            if 'service' in t:
                rule['unsupported'] = 'service translation'
            if stype not in ('static', 'dynamic'):
                rule['unsupported'] = f'source {stype}'
        except (ValueError, IndexError):
            unsupported.append(r['line'])
            continue
        (s3 if after else s1).append(rule)
    for name, o in cfg['objects'].items():
        for n in o['nat']:
            t = n['text'].split()
            rule = {'section': 2, 'kind': 'object', 'real_if': n['real_if'], 'mapped_if': n['mapped_if'], 'type': n['type'],
                    'src_real': name, 'src_mapped': t[0] if t else None, 'line': f'object network {name} / {n["line"]}',
                    'dst_mapped': None, 'dst_real': None, 'unsupported': 'service translation' if 'service' in t else None}
            s2.append(rule)
    def plen(r):
        m = _members(groups, r['src_real']) or [(0, 0xFFFFFFFF)]
        return -min(hi - lo for lo, hi in m)
    s2.sort(key=lambda r: (r['type'] != 'static', -plen(r)))
    return s1 + s2 + s3, unsupported


class AsaNat:
    """The `nat` hook for routing.walk on ASA devices (spec 270)."""

    def __init__(self, devices, configs):
        self.devices, self.dev, self.flows = devices, {}, []
        for name, cfg in configs.items():
            if cfg and cfg.get('platform') == 'asa':
                rules, unsupported = nat_rules(cfg)
                self.dev[name] = {'rules': rules, 'unsupported': unsupported, 'groups': cfg['groups'], 'cfg': cfg}

    def unsupported(self, device):
        d = self.dev.get(device) or {}
        return list(d.get('unsupported', [])) + [r['line'] for r in d.get('rules', []) if r['unsupported']]

    def _ifaddr(self, device, nameif):
        a = (self.devices[device].interfaces.get(nameif) or {}).get('addresses') or []
        return a[0].split('/')[0] if a else None

    def _ranges(self, device, name, mapped_if=None):
        if name == 'interface':
            a = self._ifaddr(device, mapped_if)
            return [(_acl._ip(a), _acl._ip(a))] if a else None
        return _members(self.dev[device]['groups'], name)

    @staticmethod
    def _if_ok(rule_if, iface):
        return rule_if == 'any' or rule_if == iface

    def aliases(self):
        out = []
        for name, d in self.dev.items():
            for r in d['rules']:
                if r['type'] == 'static' and r['src_mapped'] not in (None, 'interface') and r['src_mapped'] != r['src_real'] \
                        and r['mapped_if'] != 'any' and not r['unsupported']:
                    for lo, hi in self._ranges(name, r['src_mapped']) or []:
                        if hi - lo < 256:
                            for v in range(lo, hi + 1):
                                out.append((name, 'default', str(ipaddress.IPv4Address(v)), r['mapped_if']))
        return out

    def inbound(self, device, ingress, state):
        """Destination un-NAT at ingress, before the route lookup."""
        d = self.dev.get(device)
        if d is None or ingress is None or not state.get('dst'):
            return None
        for f in self.flows:
            if f['device'] == device and f['mapped'] == state['dst'] and f['mapped_if'] == ingress:
                new = dict(state, dst=f['real'])
                if f.get('mapped_port') is not None:
                    new['dport'] = f['real_port']
                return new, _rec(device, f['rule'], 'reverse', 'un-NAT before the route lookup (ASA)', state, new,
                                 note='reply translated back by the connection the forward packet created')
        for r in d['rules']:
            if r['unsupported']:
                continue
            # A static source rule, seen from the mapped side: mapped address -> real address.
            if r['type'] == 'static' and self._if_ok(r['mapped_if'], ingress) and r['src_mapped'] != r['src_real']:
                mapped = self._ranges(device, r['src_mapped'], r['mapped_if'])
                real = self._ranges(device, r['src_real'])
                if mapped and real and _in(mapped, state['dst']):
                    new = dict(state, dst=_map(mapped, real, state['dst']))
                    return new, _rec(device, r['line'], f"{r['kind']}-static", 'un-NAT before the route lookup (ASA)', state, new)
            # Twice NAT destination static, seen from the real side.
            if r['dst_mapped'] and self._if_ok(r['real_if'], ingress) and r['dst_mapped'] != r['dst_real']:
                mapped = self._ranges(device, r['dst_mapped'])
                real = self._ranges(device, r['dst_real'])
                src_real = self._ranges(device, r['src_real'])
                if mapped and real and src_real and _in(mapped, state['dst']) and state.get('src') and _in(src_real, state['src']):
                    new = dict(state, dst=_map(mapped, real, state['dst']))
                    return new, _rec(device, r['line'], 'twice-destination', 'un-NAT before the route lookup (ASA)', state, new)
        return None

    def outbound(self, device, ingress, egress, state):
        """Source translation at egress (first matching rule in NAT order)."""
        d = self.dev.get(device)
        if d is None or not state.get('src') or state.get('src_range') or state.get('src_unknown'):
            return None
        for r in d['rules']:
            if not (self._if_ok(r['real_if'], ingress) and self._if_ok(r['mapped_if'], egress)):
                continue
            real = self._ranges(device, r['src_real'])
            if real is None:
                if r['src_real'] not in d['groups']['network'] and r['src_real'] not in ('any', 'any4'):
                    continue
                new = dict(state, src_unknown=True)
                return new, _rec(device, r['line'], 'unknown', 'routing then translation (ASA)', state, new, 'unknown',
                                 f"object {r['src_real']} cannot be resolved; the source after this device is not certain")
            if not _in(real, state['src']):
                continue
            if r['dst_mapped']:
                dm = self._ranges(device, r['dst_mapped'])
                if dm is None:
                    continue
                if not _in(dm, state.get('dst') or '0.0.0.0') and not _in(self._ranges(device, r['dst_real']) or [], state.get('dst') or '0.0.0.0'):
                    continue
            if r['unsupported']:
                new = dict(state, src_unknown=True)
                return new, _rec(device, r['line'], 'unknown', 'routing then translation (ASA)', state, new, 'unknown',
                                 f"{r['unsupported']} is not evaluated in this release")
            if r['src_mapped'] == r['src_real'] and r['type'] == 'static':
                rec = _rec(device, r['line'], 'exempt', 'routing then translation (ASA)', state, state,
                           note='identity NAT: the source is not translated (NAT exemption)')
                rec['acl'] = r['src_real']
                return state, rec
            mapped = self._ranges(device, r['src_mapped'], r['mapped_if'])
            if not mapped:
                new = dict(state, src_unknown=True)
                return new, _rec(device, r['line'], 'unknown', 'routing then translation (ASA)', state, new, 'unknown',
                                 f"mapped object {r['src_mapped']} cannot be resolved")
            new = dict(state)
            if r['type'] == 'static':
                new['src'] = _map(real, mapped, state['src'])
                note = None
            else:
                lo, hi = mapped[0][0], mapped[-1][1]
                if lo == hi:
                    new['src'] = str(ipaddress.IPv4Address(lo))
                else:
                    new['src'] = f'{ipaddress.IPv4Address(lo)}-{ipaddress.IPv4Address(hi)}'
                    new['src_range'] = (lo, hi)
                new['sport'] = None
                note = ('port address translation to the interface address' if r['src_mapped'] == 'interface'
                        else f"dynamic translation to {r['src_mapped']}") + '; the source port is chosen by the ASA'
            self.flows.append({'device': device, 'real': state['src'], 'mapped': new['src'].split('-')[0], 'mapped_if': egress,
                               'rule': r['line'], 'mapped_port': None, 'real_port': state.get('sport')})
            if r['dst_mapped'] and r['dst_mapped'] != r['dst_real'] and state.get('dst'):
                dm, dr = self._ranges(device, r['dst_mapped']), self._ranges(device, r['dst_real'])
                if dm and dr and _in(dm, state['dst']):
                    new['dst'] = _map(dm, dr, state['dst'])
            return new, _rec(device, r['line'], f"{r['kind']}-{r['type']}", 'routing then translation (ASA)', state, new, note=note)
        return None


class CombinedNat:
    """One `nat` hook over several platform hooks: each device is handled by the hook that knows it."""

    def __init__(self, *hooks):
        self.hooks = hooks

    def _for(self, device):
        for h in self.hooks:
            if device in getattr(h, 'dev', {}):
                return h
        return None

    def aliases(self):
        return [a for h in self.hooks for a in h.aliases()]

    def inbound(self, device, ingress, state):
        h = self._for(device)
        return h.inbound(device, ingress, state) if h else None

    def outbound(self, device, ingress, egress, state):
        h = self._for(device)
        return h.outbound(device, ingress, egress, state) if h else None

    def unsupported(self, device):
        h = self._for(device)
        return h.unsupported(device) if h else []

    @property
    def flows(self):
        return [f for h in self.hooks for f in getattr(h, 'flows', [])]


# ── packet-tracer ──

def parse_packet_tracer(text):
    """`packet-tracer` text output -> {'phases': [...], 'action', 'drop_reason', 'input', 'output'}."""
    if not text or 'Phase' not in text and 'Action:' not in text:
        raise AsaParseError('packet_tracer_unrecognized')
    phases, cur = [], None
    for raw in text.splitlines():
        s = raw.strip()
        m = re.match(r'^Phase:\s*(\d+)', s)
        if m:
            cur = {'phase': int(m.group(1)), 'type': None, 'subtype': None, 'result': None, 'config': []}
            phases.append(cur)
            continue
        if cur is not None:
            for key in ('Type', 'Subtype', 'Result'):
                if s.startswith(key + ':'):
                    v = s.split(':', 1)[1].strip() or None
                    if key == 'Result' and v is None:
                        cur = None            # the final 'Result:' block follows
                    else:
                        cur[key.lower()] = v
                    break
            else:
                if cur is not None and s and not s.startswith(('Config:', 'Additional Information:')):
                    cur['config'].append(s)
    action = re.search(r'^\s*Action:\s*(\w+)', text, re.M)
    drop = re.search(r'^\s*Drop-reason:\s*(.+)$', text, re.M)
    inp = re.search(r'^\s*input-interface:\s*(\S+)', text, re.M)
    outp = re.search(r'^\s*output-interface:\s*(\S+)', text, re.M)
    if not action:
        raise AsaParseError('packet_tracer_without_action')
    return {'phases': phases, 'action': action.group(1).lower(), 'drop_reason': drop.group(1).strip() if drop else None,
            'input': inp.group(1) if inp else None, 'output': outp.group(1) if outp else None,
            'drop_phase': next((p for p in phases if (p['result'] or '').upper() == 'DROP'), None)}


__all__ = ['COMMANDS', 'SYSTEM_COMMANDS', 'allowed', 'tracer_command', 'parse_routes', 'parse_failover', 'parse_contexts',
           'parse_config', 'vpn_config', 'access_lists', 'decide', 'decide_out', 'nat_rules', 'AsaNat', 'CombinedNat', 'parse_packet_tracer']

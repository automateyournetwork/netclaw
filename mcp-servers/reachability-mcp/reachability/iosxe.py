# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco IOS and IOS-XE parsers for the read-only evidence the engine uses.

Each parser returns plain data or raises ParseError. A parse failure becomes a
visibility limitation in the result; it is never treated as an empty table.
"""

from __future__ import annotations

import ipaddress
import re

# The only commands the collector may run. All are read-only show commands.
COMMANDS = (
    'show version',
    'show ip interface brief',
    'show vrf',
    'show ip route vrf *',
    'show ipv6 route vrf *',
    'show running-config | section ^interface|^ip route|^ipv6 route|^ip nat|^ip access-list|^access-list|^vrf definition|^route-map|^router|^object-group|^crypto map|^crypto ipsec',
    'show ip nat translations',
    'show ip nat statistics',
    'show ip access-lists',
    'show crypto session brief',
    'show ip arp',
)

PROTO = {'L': 'local', 'C': 'connected', 'S': 'static', 'R': 'rip', 'B': 'bgp', 'D': 'eigrp', 'EX': 'eigrp',
         'O': 'ospf', 'IA': 'ospf', 'N1': 'ospf', 'N2': 'ospf', 'E1': 'ospf', 'E2': 'ospf', 'i': 'isis',
         'L1': 'isis', 'L2': 'isis', 'ia': 'isis', 'U': 'static', 'o': 'odr', 'P': 'static', 'H': 'nhrp',
         'l': 'lisp', 'a': 'application', 'm': 'omp', 'n': 'nat', 'Ni': 'nat', 'No': 'nat', 'Nd': 'nat',
         'M': 'mobile', 'G': 'nhrp', 'g': 'nhrp', 'su': 'isis'}


class ParseError(ValueError):
    def __init__(self, what, line=None):
        super().__init__(f'{what}: {line!r}' if line else what)
        self.what = what


_AGE = r'(?:\d+:\d+:\d+|\d+[ywdh]\d+[wdhm]?|\d+[ywdh])'
_V4_ROUTE = re.compile(
    r'^(?P<code>[A-Za-z]{1,2}(?:\s[A-Za-z0-9]{1,2})?)(?P<star>\*)?\s*(?P<flag>[+%&p]?)\s+'
    r'(?P<prefix>\d+\.\d+\.\d+\.\d+(?:/\d+)?)'
    r'(?:\s+\[(?P<ad>\d+)/(?P<metric>\d+)\])?'
    r'(?:\s+via\s+(?P<nh>\d+\.\d+\.\d+\.\d+))?'
    r'(?:,\s+' + _AGE + r')?'
    r'(?:,\s+(?P<iface>[A-Za-z][\w./:-]*))?\s*$')
_V4_CONNECTED = re.compile(
    r'^(?P<code>[A-Za-z]{1,2})(?P<star>\*)?\s+(?P<prefix>\d+\.\d+\.\d+\.\d+(?:/\d+)?)'
    r'(?:\s+\[(?P<ad>\d+)/(?P<metric>\d+)\])?\s+is directly connected,\s+(?:' + _AGE + r',\s+)?(?P<iface>\S+)\s*$')
_V4_SUMMARY = re.compile(
    r'^(?P<code>[A-Za-z]{1,2})(?P<star>\*)?\s+(?P<prefix>\d+\.\d+\.\d+\.\d+/\d+)\s+is a summary,.*?(?P<iface>Null0)\s*$')
_CONT = re.compile(r'^\s+\[(?P<ad>\d+)/(?P<metric>\d+)\]\s+via\s+(?P<nh>\d+\.\d+\.\d+\.\d+)(?:,\s+' + _AGE + r')?(?:,\s+(?P<iface>[A-Za-z][\w./:-]*))?\s*$')
_SUBNETTED = re.compile(r'^\s+(?P<net>\d+\.\d+\.\d+\.\d+)/(?P<len>\d+) is (?:variably )?subnetted')
_VRF_HDR = re.compile(r'^Routing Table:\s+(?P<vrf>\S+)')


def parse_routes(text):
    """`show ip route` / `show ip route vrf *` -> {vrf: [route]}. Default table is 'default'."""
    if text is None:
        raise ParseError('route_output_missing')
    tables = {}
    vrf = 'default'
    current = None
    inherited_len = None
    seen_header = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = _VRF_HDR.match(line)
        if m:
            vrf = m.group('vrf'); current = None; tables.setdefault(vrf, []); continue
        if line.startswith(('Codes:', '       ', 'Gateway of last resort', '%')) and not _CONT.match(line):
            seen_header = seen_header or line.startswith(('Codes:', 'Gateway'))
            if line.startswith('% '):
                raise ParseError('route_command_error', line)
            continue
        m = _SUBNETTED.match(line)
        if m:
            inherited_len = int(m.group('len')) if 'variably' not in line else None
            continue
        m = _CONT.match(line)
        if m and current is not None:
            current['next_hops'].append({'ip': m.group('nh'), 'interface': m.group('iface')})
            continue
        stripped = line.strip()
        for rx in (_V4_CONNECTED, _V4_SUMMARY, _V4_ROUTE):
            m = rx.match(stripped)
            if m:
                break
        else:
            if re.match(r'^\d+\.\d+\.\d+\.\d+/\d+\s+is\s', stripped):
                continue  # 'x/y is subnetted' variants without leading spaces
            raise ParseError('route_line_unrecognized', line)
        prefix = m.group('prefix')
        if '/' not in prefix:
            if inherited_len is None:
                raise ParseError('route_prefix_length_unknown', line)
            prefix = f'{prefix}/{inherited_len}'
        code = m.group('code').split()[0]
        route = {'prefix': str(ipaddress.ip_network(prefix, strict=False)), 'code': code,
                 'protocol': PROTO.get(code, 'unknown'), 'candidate_default': bool(m.groupdict().get('star')),
                 'ad': int(m.group('ad')) if m.groupdict().get('ad') else (0 if code in ('C', 'L') else 1 if code == 'S' else None),
                 'metric': int(m.group('metric')) if m.groupdict().get('metric') else 0,
                 'next_hops': []}
        iface = m.groupdict().get('iface')
        nh = m.groupdict().get('nh')
        if code in ('C', 'L'):
            route['next_hops'].append({'ip': None, 'interface': iface})
        elif iface == 'Null0':
            route['next_hops'].append({'ip': None, 'interface': 'Null0'})
        elif nh or iface:
            route['next_hops'].append({'ip': nh, 'interface': iface})
        tables.setdefault(vrf, []).append(route)
        current = route
    if not tables and not seen_header:
        raise ParseError('route_output_unrecognized')
    tables.setdefault('default', [])
    return tables


def parse_interface_brief(text):
    rows = {}
    lines = [l for l in (text or '').splitlines() if l.strip()]
    if not lines or not any(l.startswith('Interface') for l in lines):
        raise ParseError('interface_brief_unrecognized')
    for line in lines:
        if line.startswith('Interface'):
            continue
        parts = line.split()
        if len(parts) < 6:
            raise ParseError('interface_brief_line', line)
        name, ip = parts[0], parts[1]
        protocol = parts[-1]
        status = ' '.join(parts[4:-1])
        rows[name] = {'ip': None if ip == 'unassigned' else ip, 'status': status, 'protocol': protocol,
                      'up': status == 'up' and protocol == 'up'}
    return rows


def _mask_len(mask):
    return ipaddress.IPv4Network(f'0.0.0.0/{mask}').prefixlen


def parse_config(text):
    """Interfaces, static routes, NAT statements and ACLs from a running-config section."""
    cfg = {'interfaces': {}, 'static_routes': [], 'nat': [], 'acls': {}, 'vrfs': set()}
    iface = None
    acl = None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(' '):
            iface = acl = None
        m = re.match(r'^interface (\S+)$', line)
        if m:
            iface = cfg['interfaces'].setdefault(m.group(1), {'addresses': [], 'vrf': None, 'nat': None,
                                                                'shutdown': False, 'acl_in': None, 'acl_out': None,
                                                                'dhcp': False, 'description': None})
            continue
        if iface is not None and line.startswith(' '):
            s = line.strip()
            m = re.match(r'^ip address (\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+)( secondary)?$', s)
            if m:
                iface['addresses'].append(str(ipaddress.ip_interface(f'{m.group(1)}/{_mask_len(m.group(2))}')))
            elif s == 'ip address dhcp':
                iface['dhcp'] = True
            elif s == 'shutdown':
                iface['shutdown'] = True
            elif s in ('ip nat inside', 'ip nat outside'):
                iface['nat'] = s.split()[-1]
            elif re.match(r'^(?:ip )?vrf forwarding (\S+)$', s):
                iface['vrf'] = s.split()[-1]; cfg['vrfs'].add(iface['vrf'])
            elif re.match(r'^ip access-group (\S+) (in|out)$', s):
                name, d = s.split()[2:4]
                iface['acl_in' if d == 'in' else 'acl_out'] = name
            elif s.startswith('description '):
                iface['description'] = s[len('description '):].strip('"')
            continue
        m = re.match(r'^ip route (?:vrf (\S+) )?(\d+\.\d+\.\d+\.\d+) (\d+\.\d+\.\d+\.\d+)(.*)$', line)
        if m:
            rest = m.group(4).split()
            nh_ip = next((t for t in rest if re.fullmatch(r'\d+\.\d+\.\d+\.\d+', t)), None)
            nh_if = next((t for t in rest if re.match(r'^[A-Za-z]', t) and t not in ('name', 'permanent', 'tag', 'track', 'global')), None)
            ad = next((int(t) for t in rest if t.isdigit() and int(t) <= 255), 1)
            cfg['static_routes'].append({'vrf': m.group(1) or 'default',
                                         'prefix': str(ipaddress.ip_network(f'{m.group(2)}/{_mask_len(m.group(3))}')),
                                         'next_hop': nh_ip, 'interface': nh_if, 'ad': ad, 'line': line})
            continue
        if line.startswith('ip nat '):
            cfg['nat'].append(line)
            continue
        m = re.match(r'^ip access-list (extended|standard) (\S+)$', line)
        if m:
            acl = cfg['acls'].setdefault(m.group(2), {'type': m.group(1), 'entries': []})
            continue
        if acl is not None and line.startswith(' '):
            acl['entries'].append(line.strip())
            continue
        m = re.match(r'^access-list (\d+) (.*)$', line)
        if m:
            cfg['acls'].setdefault(m.group(1), {'type': 'numbered', 'entries': []})['entries'].append(m.group(2))
    cfg['vrfs'] = sorted(cfg['vrfs'])
    return cfg


def parse_nat_translations(text):
    rows = []
    for line in (text or '').splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] in ('tcp', 'udp', 'icmp', '---', 'any'):
            rows.append({'protocol': parts[0], 'inside_global': parts[1], 'inside_local': parts[2],
                         'outside_local': parts[3], 'outside_global': parts[4] if len(parts) > 4 else None})
    return rows


def parse_version(text):
    m = re.search(r'Cisco IOS XE Software, Version (\S+)', text or '') or re.search(r'Version (\S+),', text or '')
    host = re.search(r'^(\S+) uptime is', text or '', re.M)
    return {'version': m.group(1) if m else None, 'hostname': host.group(1) if host else None,
            'platform': 'iosxe' if 'IOS XE' in (text or '') or 'IOS-XE' in (text or '') else 'ios'}

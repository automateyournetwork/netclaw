# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco IOS and IOS-XE parsers for the read-only evidence the engine uses.

Each parser returns plain data or raises ParseError. A parse failure becomes a
visibility limitation in the result; it is never treated as an empty table.
"""

from __future__ import annotations

import ipaddress
import re

from .platforms import observed

# The only commands the collector may run. All are read-only show commands.
COMMANDS = (
    'show version',
    'show ip interface brief',
    'show vrf',
    'show ip route vrf *',
    'show ipv6 route',
    'show running-config | section ^interface|^ip route|^ipv6 route|^ip nat|^ip access-list|^access-list|^vrf definition|^route-map|^router|^object-group|^crypto map|^crypto ipsec',
    'show ip nat translations',
    'show ip nat statistics',
    'show ip access-lists',
    'show crypto session brief',
    'show ip arp',
    'show ipv6 interface brief',
)
# Spec 265: IOS-XE has no `show ipv6 route vrf *`; per-VRF tables are read one VRF at a time, for VRF names that
# the device's own configuration declares. Nothing else is accepted.
_V6_VRF_CMD = re.compile(r'^show ipv6 route vrf [A-Za-z0-9_.:-]{1,32}$')
V6_COMMANDS = ('show ipv6 route', 'show ipv6 interface brief')


HA_COMMANDS = ('show standby brief', 'show vrrp brief')     # spec 268: only when the configuration uses HSRP or VRRP
ZONE_COMMANDS = ('show running-config | section ^zone|^class-map type inspect|^policy-map type inspect|^parameter-map type inspect',)
# spec 269: only when an interface is a zone member


ACL6_COMMANDS = ('show ipv6 access-list',)     # spec 273: collected only when an interface has an ipv6 traffic-filter


def allowed(command):
    return (command in COMMANDS or command in HA_COMMANDS or command in ZONE_COMMANDS or command in ACL6_COMMANDS
            or bool(_V6_VRF_CMD.match(command or '')))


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
    r'(?:\s+via\s+(?P<nh>\d+\.\d+\.\d+\.\d+)(?:\s+\((?P<nhvrf>[^()\s]+)\))?)?'
    r'(?:,\s+' + _AGE + r')?'
    r'(?:,\s+(?P<iface>[A-Za-z][\w./:-]*))?\s*$')
_V4_CONNECTED = re.compile(
    r'^(?P<code>[A-Za-z]{1,2})(?P<star>\*)?\s*(?P<flag>[+%&p]?)\s+(?P<prefix>\d+\.\d+\.\d+\.\d+(?:/\d+)?)'
    r'(?:\s+\[(?P<ad>\d+)/(?P<metric>\d+)\])?\s+is directly connected,\s+(?:' + _AGE + r',\s+)?(?P<iface>\S+)\s*$')
_V4_SUMMARY = re.compile(
    r'^(?P<code>[A-Za-z]{1,2})(?P<star>\*)?\s+(?P<prefix>\d+\.\d+\.\d+\.\d+/\d+)\s+is a summary,.*?(?P<iface>Null0)\s*$')
_CONT = re.compile(r'^\s+\[(?P<ad>\d+)/(?P<metric>\d+)\]\s+via\s+(?P<nh>\d+\.\d+\.\d+\.\d+)(?:\s+\((?P<nhvrf>[^()\s]+)\))?(?:,\s+' + _AGE + r')?(?:,\s+(?P<iface>[A-Za-z][\w./:-]*))?\s*$')
_SUBNETTED = re.compile(r'^\s+(?P<net>\d+\.\d+\.\d+\.\d+)/(?P<len>\d+) is (?:variably )?subnetted')
_VRF_HDR = re.compile(r'^Routing Table:\s+(?P<vrf>\S+)')


def _nh(ip, iface, nh_vrf, table_vrf):
    """A next hop. `via A (VRF-B)` in VRF A's table is a leaked route whose next hop lives in VRF B (spec 266)."""
    hop = {'ip': ip, 'interface': iface}
    if nh_vrf:
        other = 'default' if nh_vrf.lower() in ('default', 'global') else nh_vrf
        if other != table_vrf:
            hop['vrf'] = other
    return hop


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
            current['next_hops'].append(_nh(m.group('nh'), m.group('iface'), m.group('nhvrf'), vrf))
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
            route['next_hops'].append(_nh(nh, iface, m.groupdict().get('nhvrf'), vrf))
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


_V6_HDR = re.compile(r'^IPv6 Routing Table - (?P<vrf>\S+) - \d+ entr')
_V6_ROUTE = re.compile(r'^(?P<code>[A-Za-z]{1,3}\d?)\s+(?P<prefix>[0-9A-Fa-f:]+/\d+)\s+\[(?P<ad>\d+)/(?P<metric>\d+)\]\s*$')
_V6_VIA = re.compile(r'^\s+via\s+(?P<a>[^,\s]+)(?:,\s+(?P<b>[^,\s]+))?(?:,.*)?$')
PROTO6 = {'C': 'connected', 'L': 'local', 'S': 'static', 'U': 'static', 'B': 'bgp', 'R': 'rip', 'D': 'eigrp', 'EX': 'eigrp',
          'O': 'ospfv3', 'OI': 'ospfv3', 'OE1': 'ospfv3', 'OE2': 'ospfv3', 'ON1': 'ospfv3', 'ON2': 'ospfv3',
          'I1': 'isis', 'I2': 'isis', 'IA': 'isis', 'IS': 'isis', 'ND': 'nd', 'NDp': 'nd', 'NDr': 'nd', 'H': 'nhrp',
          'm': 'omp', 'a': 'application', 'l': 'lisp', 'lr': 'lisp', 'DCE': 'dce'}


def _is_iface(token):
    return bool(re.match(r'^[A-Za-z][\w./-]*$', token or '')) and ':' not in token


def parse_ipv6_routes(text, vrf_hint=None):
    """`show ipv6 route [vrf V]` (spec 265): {vrf: [route]}, same route shape as IPv4. Next hops are normalized
    (compressed, lower case); a link-local next hop keeps its interface, since it only means something on that link."""
    tables, vrf, current, seen = {}, vrf_hint or 'default', None, False
    for line in (text or '').splitlines():
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped.startswith('%') and 'does not exist' in stripped:
            raise ParseError('ipv6_table_missing', stripped)
        m = _V6_HDR.match(stripped)
        if m:
            vrf, seen = m.group('vrf'), True
            tables.setdefault(vrf, [])
            continue
        if line.startswith((' ', '\t')) and not line.lstrip().startswith('via'):
            continue                                           # the codes legend
        if stripped.startswith('Codes:'):
            continue
        m = _V6_ROUTE.match(stripped)
        if m:
            code = m.group('code')
            if code not in PROTO6:
                raise ParseError('ipv6_route_code_unrecognized', line)
            current = {'prefix': str(ipaddress.ip_network(m.group('prefix'), strict=False)), 'code': code,
                       'protocol': PROTO6[code], 'candidate_default': False,
                       'ad': int(m.group('ad')), 'metric': int(m.group('metric')), 'next_hops': []}
            tables.setdefault(vrf, []).append(current)
            continue
        m = _V6_VIA.match(line)
        if m and current is not None:
            a, b = m.group('a'), m.group('b')
            if _is_iface(a):
                current['next_hops'].append({'ip': None, 'interface': a})
            else:
                ip = str(ipaddress.ip_address(a))
                current['next_hops'].append({'ip': ip, 'interface': b if _is_iface(b) else None})
            continue
        raise ParseError('ipv6_route_line_unrecognized', line)
    if not seen and not tables:
        raise ParseError('ipv6_route_output_unrecognized')
    return tables


def parse_ipv6_interface_brief(text):
    """`show ipv6 interface brief`: {iface: {'status', 'up', 'addresses': [ip]}}; link-local addresses included."""
    rows, cur = {}, None
    for line in (text or '').splitlines():
        if not line.strip():
            continue
        m = re.match(r'^(\S+)\s+\[(?P<st>[^/\]]+)/(?P<pr>[^\]]+)\]\s*$', line)
        if m:
            cur = rows.setdefault(m.group(1), {'status': m.group('st'), 'up': m.group('st') == 'up' and m.group('pr') == 'up',
                                               'addresses': []})
            continue
        s = line.strip()
        if cur is not None and line.startswith(' '):
            if s == 'unassigned':
                continue
            try:
                cur['addresses'].append(str(ipaddress.IPv6Address(s.split(',')[0].split()[0])))
            except ValueError:
                raise ParseError('ipv6_interface_line', line) from None
            continue
        raise ParseError('ipv6_interface_brief_unrecognized', line)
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
            elif re.match(r'^ipv6 address [0-9A-Fa-f:]+/\d+$', s):
                iface.setdefault('addresses6', []).append(str(ipaddress.ip_interface(s.split()[2])))
            elif re.match(r'^ipv6 traffic-filter (\S+) (in|out)$', s):
                name, d = s.split()[2:4]
                iface['acl6_in' if d == 'in' else 'acl6_out'] = name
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
            words = [t for t in rest if t not in ('permanent',)]
            skip = {i + 1 for i, t in enumerate(words) if t in ('name', 'tag', 'track')}
            nh_if = next((t for i, t in enumerate(words) if i not in skip and re.match(r'^[A-Za-z]', t)
                          and t not in ('name', 'tag', 'track', 'global')), None)
            ad = next((int(t) for i, t in enumerate(words) if i not in skip and t.isdigit() and int(t) <= 255), 1)
            cfg['static_routes'].append({'vrf': m.group(1) or 'default',
                                         'prefix': str(ipaddress.ip_network(f'{m.group(2)}/{_mask_len(m.group(3))}')),
                                         'next_hop': nh_ip, 'interface': nh_if, 'ad': ad, 'line': line,
                                         'next_hop_vrf': 'default' if 'global' in rest and m.group(1) else None})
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
            'platform': observed(text)}


# ── Genie-parsed outputs (spec 261): what the protected pyATS path returns ──

_GENIE_PROTO = {'connected': 'connected', 'local': 'local', 'static': 'static', 'ospf': 'ospf', 'bgp': 'bgp',
                'eigrp': 'eigrp', 'isis': 'isis', 'rip': 'rip', 'odr': 'odr', 'nat': 'nat', 'lisp': 'lisp'}


def routes_from_genie(parsed):
    """Genie `show ip route` / `show ip route vrf *` -> the same {vrf: [route]} as parse_routes."""
    if not isinstance(parsed, dict) or not isinstance(parsed.get('vrf'), dict):
        raise ParseError('route_output_unrecognized')
    tables = {}
    for vrf, body in parsed['vrf'].items():
        routes = ((body.get('address_family') or {}).get('ipv4') or {}).get('routes') or {}
        table = tables.setdefault(vrf, [])
        for prefix, r in routes.items():
            if r.get('active') is False:
                continue
            code = (r.get('source_protocol_codes') or '').strip()
            proto = r.get('source_protocol') or PROTO.get(code.split()[0] if code else '', 'unknown')
            route = {'prefix': str(ipaddress.ip_network(r.get('route') or prefix, strict=False)), 'code': code,
                     'protocol': _GENIE_PROTO.get(proto, proto),
                     'ad': r.get('route_preference', 0 if code[:1] in ('C', 'L') else None), 'metric': r.get('metric', 0),
                     'next_hops': []}
            nh = r.get('next_hop') or {}
            for item in (nh.get('next_hop_list') or {}).values():
                if not isinstance(item, dict) or not (item.get('next_hop') or item.get('outgoing_interface')):
                    # A metric-only path cannot support a route decision, even
                    # when another member of this equal-cost set parsed well.
                    raise ParseError('route_without_next_hop', prefix)
                route['next_hops'].append({'ip': item.get('next_hop'), 'interface': item.get('outgoing_interface')})
            for iface in (nh.get('outgoing_interface') or {}):
                route['next_hops'].append({'ip': None, 'interface': 'Null0' if iface.lower().startswith('null') else iface})
            if not route['next_hops']:
                raise ParseError('route_without_next_hop', prefix)
            table.append(route)
    return tables


def interfaces_from_genie(parsed):
    """Genie `show ip interface brief` -> the same rows as parse_interface_brief."""
    if not isinstance(parsed, dict) or not isinstance(parsed.get('interface'), dict):
        raise ParseError('interface_brief_unrecognized')
    rows = {}
    for name, i in parsed['interface'].items():
        ip = i.get('ip_address')
        status, protocol = i.get('status', ''), i.get('protocol', '')
        rows[name] = {'ip': None if ip in (None, 'unassigned') else ip, 'status': status, 'protocol': protocol,
                      'up': status == 'up' and protocol == 'up'}
    return rows


def version_from_genie(parsed):
    v = (parsed or {}).get('version') or {}
    if not isinstance(v, dict):
        v = {}
    return {'version': v.get('version'), 'hostname': v.get('hostname'),
            'platform': observed(parsed)}

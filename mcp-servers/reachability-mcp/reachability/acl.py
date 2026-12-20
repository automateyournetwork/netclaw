"""Cisco IOS and IOS-XE IPv4 access lists: parsing and ordered evaluation (issue #481: AC24, AC25, AC31).

Evaluation is three-valued. Each field of an entry matches (True), does not match (False) or cannot be
decided from the request (None), for example a source-port condition when the client port is not known.
Entries are evaluated in order: the first entry that certainly matches decides, then the implicit deny.
If an earlier entry with a different action might match, the decision is 'unknown' and names that entry.
Nothing is assumed: an entry this module cannot parse is a possible match that makes the decision unknown
unless the packet certainly matched earlier.

Platform behavior encoded here (IOS and IOS-XE):
  * an access list ends in an implicit deny;
  * an access-group that names an undefined access list, or one with no entries, permits all traffic;
  * outbound access lists do not filter packets the router originates itself;
  * standard access lists match the source address only.
"""

from __future__ import annotations

import ipaddress
import re

PORTS = {
    'echo': 7, 'discard': 9, 'daytime': 13, 'chargen': 19, 'ftp-data': 20, 'ftp': 21, 'ssh': 22, 'telnet': 23,
    'smtp': 25, 'time': 37, 'nameserver': 42, 'whois': 43, 'tacacs': 49, 'domain': 53, 'bootps': 67, 'bootpc': 68,
    'tftp': 69, 'gopher': 70, 'finger': 79, 'www': 80, 'hostname': 101, 'pop2': 109, 'pop3': 110, 'sunrpc': 111,
    'ident': 113, 'nntp': 119, 'ntp': 123, 'netbios-ns': 137, 'netbios-dgm': 138, 'netbios-ss': 139, 'snmp': 161,
    'snmptrap': 162, 'xdmcp': 177, 'bgp': 179, 'irc': 194, 'dnsix': 195, 'mobile-ip': 434, 'pim-auto-rp': 496,
    'isakmp': 500, 'exec': 512, 'biff': 512, 'login': 513, 'who': 513, 'cmd': 514, 'syslog': 514, 'lpd': 515,
    'talk': 517, 'rip': 520, 'uucp': 540, 'klogin': 543, 'kshell': 544, 'drip': 3949, 'non500-isakmp': 4500,
}
PROTOCOLS = {'ip': None, 'tcp': 6, 'udp': 17, 'icmp': 1, 'igmp': 2, 'gre': 47, 'esp': 50, 'ahp': 51, 'eigrp': 88,
             'ospf': 89, 'pim': 103, 'ipinip': 4, 'nos': 94, 'pcp': 108, 'sctp': 132}
_OPTIONS = {'log', 'log-input', 'established', 'fragments', 'ack', 'syn', 'fin', 'psh', 'rst', 'urg', 'match-any',
            'match-all'}
_UNSUPPORTED = {'reflect', 'evaluate', 'dynamic', 'time-range', 'ttl', 'option', 'precedence', 'tos', 'dscp',
                'object-group-service'}


class AclParseError(ValueError):
    pass


def _ip(text):
    return int(ipaddress.IPv4Address(text))


def _address(tokens, i, groups, *, standard=False):
    """(matcher, next index). A matcher is ('any',) | ('wild', addr, wildcard) | ('group', name)."""
    t = tokens[i]
    if t == 'any':
        return ('any',), i + 1
    if t == 'host':
        return ('wild', _ip(tokens[i + 1]), 0), i + 2
    if t in ('object-group', 'addrgroup'):
        return ('group', tokens[i + 1]), i + 2
    if re.fullmatch(r'\d+\.\d+\.\d+\.\d+', t):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if nxt and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', nxt):
            return ('wild', _ip(t), _ip(nxt)), i + 2
        if standard:
            return ('wild', _ip(t), 0), i + 1
    raise AclParseError(f'address expected at {t!r}')


def _port(token):
    if token.isdigit():
        return int(token)
    if token in PORTS:
        return PORTS[token]
    raise AclParseError(f'unknown port name {token!r}')


def _ports(tokens, i):
    """Port condition after an address: ('eq', [ports]) | ('neq', [ports]) | ('lt', p) | ('gt', p) | ('range', a, b)."""
    if i >= len(tokens):
        return None, i
    op = tokens[i]
    if op in ('eq', 'neq'):
        ports, j = [], i + 1
        while j < len(tokens) and (tokens[j].isdigit() or tokens[j] in PORTS) and tokens[j] not in _OPTIONS:
            ports.append(_port(tokens[j])); j += 1
        if not ports:
            raise AclParseError(f'{op} without a port')
        return (op, ports), j
    if op in ('lt', 'gt'):
        return (op, _port(tokens[i + 1])), i + 2
    if op == 'range':
        return ('range', _port(tokens[i + 1]), _port(tokens[i + 2])), i + 3
    return None, i


def parse_entry(text, kind='extended'):
    """One access-list entry. Returns None for remarks. Unparseable entries are kept as {'unsupported': reason}."""
    s = re.sub(r'\s*\(\d+ match(?:es)?\)\s*$', '', text.strip()).replace(', wildcard bits ', ' ')
    hits = re.search(r'\((\d+) match(?:es)?\)\s*$', text.strip())
    tokens = s.split()
    seq = None
    if tokens and tokens[0].isdigit():
        seq = int(tokens[0]); tokens = tokens[1:]
    if not tokens or tokens[0] == 'remark':
        return None
    entry = {'seq': seq, 'text': s, 'hits': int(hits.group(1)) if hits else None}
    try:
        action = tokens[0]
        if action not in ('permit', 'deny'):
            raise AclParseError(f'unknown action {action!r}')
        entry['action'] = action
        bad = _UNSUPPORTED.intersection(tokens)
        if bad:
            raise AclParseError('unsupported keyword ' + ', '.join(sorted(bad)))
        if kind == 'standard':
            entry['protocol'] = ('name', 'ip')
            entry['src'], i = _address(tokens, 1, None, standard=True)
            entry['dst'], entry['src_ports'], entry['dst_ports'] = ('any',), None, None
            rest = tokens[i:]
        else:
            proto = tokens[1]
            if proto == 'object-group':
                entry['protocol'] = ('service', tokens[2]); i = 3
            elif proto in PROTOCOLS:
                entry['protocol'] = ('name', proto); i = 2
            elif proto.isdigit():
                entry['protocol'] = ('number', int(proto)); i = 2
            else:
                raise AclParseError(f'unknown protocol {proto!r}')
            entry['src'], i = _address(tokens, i, None)
            entry['src_ports'], i = _ports(tokens, i)
            entry['dst'], i = _address(tokens, i, None)
            entry['dst_ports'], i = _ports(tokens, i)
            rest = tokens[i:]
            if entry['protocol'] == ('name', 'icmp') and rest and rest[0] not in _OPTIONS:
                entry['icmp_type'] = rest[0]; rest = rest[1:]
                if rest and rest[0].isdigit():
                    rest = rest[1:]
        if any(t not in _OPTIONS for t in rest):
            raise AclParseError('unrecognized options ' + ' '.join(t for t in rest if t not in _OPTIONS))
        entry['established'] = 'established' in rest
        entry['flags'] = sorted(set(rest) & {'ack', 'syn', 'fin', 'psh', 'rst', 'urg'})
        entry['fragments'] = 'fragments' in rest
    except (AclParseError, IndexError, ValueError) as exc:
        entry['unsupported'] = str(exc) if isinstance(exc, AclParseError) else f'cannot parse: {exc}'
        entry.setdefault('action', tokens[0] if tokens[0] in ('permit', 'deny') else None)
    return entry


def parse_object_groups(text):
    """object-group network and service definitions from running configuration."""
    groups = {'network': {}, 'service': {}}
    cur = None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        m = re.match(r'^object-group (network|service) (\S+)', line)
        if m:
            cur = groups[m.group(1)].setdefault(m.group(2), [])
            kind = m.group(1)
            continue
        if not line.startswith(' '):
            cur = None
            continue
        if cur is None:
            continue
        t = line.split()
        if t[0] == 'description':
            continue
        if t[0] == 'group-object':
            cur.append(('group', t[1]))
        elif kind == 'network':
            if t[0] == 'host':
                cur.append(('net', _ip(t[1]), 0xFFFFFFFF))
            elif t[0] == 'range':
                cur.append(('range', _ip(t[1]), _ip(t[2])))
            elif t[0] == 'any':
                cur.append(('any',))
            elif re.fullmatch(r'\d+\.\d+\.\d+\.\d+', t[0]) and len(t) > 1:
                cur.append(('net', _ip(t[0]), _ip(t[1])))          # network and mask (not wildcard)
            elif '/' in t[0]:
                n = ipaddress.IPv4Network(t[0], strict=False)
                cur.append(('net', int(n.network_address), int(n.netmask)))
            else:
                cur.append(('unsupported', line.strip()))
        else:
            proto = t[0]
            if proto in ('tcp', 'udp', 'tcp-udp'):
                cond, _ = _ports(t, 2 if len(t) > 1 and t[1] == 'source' else 1)
                cur.append(('svc', proto, cond, t[1] == 'source' if len(t) > 1 else False))
            elif proto in PROTOCOLS or proto.isdigit():
                cur.append(('proto', proto))
            else:
                cur.append(('unsupported', line.strip()))
    return groups


def parse_show_access_lists(text):
    """`show ip access-lists`: effective entries with sequence numbers and hit counts (operational)."""
    acls, cur = {}, None
    for raw in (text or '').splitlines():
        m = re.match(r'^(Standard|Extended) IP access list (\S+)', raw)
        if m:
            cur = acls.setdefault(m.group(2), {'type': m.group(1).lower(), 'entries': []})
            continue
        if re.match(r'^\S', raw):
            cur = None                       # reflexive, role-based, IPv6 and others are not evaluated here
            continue
        if cur is not None and raw.strip():
            e = parse_entry(raw, cur['type'])
            if e is not None:
                cur['entries'].append(e)
    return acls


def from_config(cfg):
    """Access lists from parse_config() output, with each entry parsed."""
    acls = {}
    for name, a in (cfg or {}).get('acls', {}).items():
        kind = a['type']
        if kind == 'numbered':
            n = int(name) if name.isdigit() else 0
            kind = 'standard' if 1 <= n <= 99 or 1300 <= n <= 1999 else 'extended'
        entries = [e for e in (parse_entry(x, kind) for x in a['entries']) if e is not None]
        acls[name] = {'type': kind, 'entries': entries}
    return acls


# ── evaluation ──

def _and(*values):
    if any(v is False for v in values):
        return False
    if all(v is True for v in values):
        return True
    return None


def _span(lo, hi, base, mask):
    """Does the range lo..hi lie inside (True), outside (False) or across (None) the network base/mask?"""
    first, last = base & mask, (base & mask) | (~mask & 0xFFFFFFFF)
    if first <= lo and hi <= last:
        return True
    if hi < first or lo > last:
        return False
    return None


def _contiguous(wild):
    return (wild & (wild + 1)) == 0


def _addr_match(matcher, ip, groups, depth=0):
    """ip is an int (one host) or a (low, high) range (a network endpoint)."""
    if ip is None:
        return None
    lo, hi = ip if isinstance(ip, tuple) else (ip, ip)
    kind = matcher[0]
    if kind == 'any':
        return True
    if kind == 'wild':
        _, addr, wild = matcher
        if lo == hi:
            return (lo & ~wild & 0xFFFFFFFF) == (addr & ~wild & 0xFFFFFFFF)
        if not _contiguous(wild):
            return None
        return _span(lo, hi, addr, ~wild & 0xFFFFFFFF)
    if kind == 'group':
        members = groups.get('network', {}).get(matcher[1])
        if members is None or depth > 8:
            return None
        results = []
        for m in members:
            if m[0] == 'net':
                results.append(_span(lo, hi, m[1], m[2]))
            elif m[0] == 'range':
                results.append(True if m[1] <= lo and hi <= m[2] else False if hi < m[1] or lo > m[2] else None)
            elif m[0] == 'any':
                results.append(True)
            elif m[0] == 'group':
                results.append(_addr_match(('group', m[1]), ip, groups, depth + 1))
            else:
                results.append(None)
        if True in results:
            return True
        return None if None in results else False
    return None


def _port_match(cond, ports):
    """ports is (low, high) or None when unknown."""
    if cond is None:
        return True
    if ports is None:
        return None
    lo, hi = ports
    op = cond[0]

    def all_any(pred):
        vals = [pred(p) for p in range(lo, hi + 1)] if hi - lo <= 4096 else [pred(lo), pred(hi), None]
        if all(v is True for v in vals):
            return True
        if all(v is False for v in vals):
            return False
        return None
    if op == 'eq':
        return all_any(lambda p: p in cond[1])
    if op == 'neq':
        return all_any(lambda p: p not in cond[1])
    if op == 'lt':
        return all_any(lambda p: p < cond[1])
    if op == 'gt':
        return all_any(lambda p: p > cond[1])
    if op == 'range':
        return all_any(lambda p: cond[1] <= p <= cond[2])
    return None


def _proto_number(name):
    return PROTOCOLS.get(name) if not str(name).isdigit() else int(name)


def _proto_match(spec, packet, groups):
    proto = packet['protocol']
    kind = spec[0]
    if kind == 'name':
        if spec[1] == 'ip':
            return True
        return _proto_number(spec[1]) == _proto_number(proto) if proto not in (None, 'ip') else None
    if kind == 'number':
        return spec[1] == _proto_number(proto) if proto not in (None, 'ip') else None
    if kind == 'service':
        return _service_match(spec[1], packet, groups)
    return None


def _service_match(name, packet, groups, depth=0):
    members = groups.get('service', {}).get(name)
    if members is None or depth > 8:
        return None
    proto = packet['protocol']
    results = []
    for m in members:
        if m[0] == 'svc':
            _, p, cond, source = m
            protos = ('tcp', 'udp') if p == 'tcp-udp' else (p,)
            pm = proto in protos if proto not in (None, 'ip') else None
            results.append(_and(pm, _port_match(cond, packet['src_ports'] if source else packet['dst_ports'])))
        elif m[0] == 'proto':
            results.append(True if m[1] == 'ip' else (_proto_number(m[1]) == _proto_number(proto) if proto not in (None, 'ip') else None))
        elif m[0] == 'group':
            results.append(_service_match(m[1], packet, groups, depth + 1))
        else:
            results.append(None)
    if True in results:
        return True
    return None if None in results else False


def entry_matches(entry, packet, groups):
    if entry.get('unsupported'):
        return None
    tcp_udp = entry['protocol'] in (('name', 'tcp'), ('name', 'udp'))
    checks = [_proto_match(entry['protocol'], packet, groups),
              _addr_match(entry['src'], packet['src'], groups),
              _addr_match(entry['dst'], packet['dst'], groups)]
    if tcp_udp:
        checks += [_port_match(entry['src_ports'], packet['src_ports']), _port_match(entry['dst_ports'], packet['dst_ports'])]
    if entry.get('established'):
        checks.append(packet.get('established'))
    if entry.get('flags'):
        checks.append(None)              # individual TCP flags are not known from a request
    if entry.get('icmp_type'):
        checks.append(None if packet['protocol'] == 'icmp' else False)
    if entry.get('fragments'):
        checks.append(False)             # the request describes the first (or only) fragment
    if entry.get('time_range') or entry.get('conditional'):
        checks.append(None)              # a time range (spec 270) or conditions decided elsewhere, such as FTD L7 rules (spec 271)
    return _and(*checks)


def packet(src, dst, protocol, dst_ports=None, src_ports=None, *, established=None):
    """A packet identity. Ports are (low, high) tuples or None when unknown."""
    def ip4(a):
        try:
            net = ipaddress.ip_network(str(a), strict=False)
        except ValueError:
            return None
        if net.version != 4:
            return None
        lo, hi = int(net.network_address), int(net.broadcast_address)
        return lo if lo == hi else (lo, hi)
    return {'src': ip4(src), 'dst': ip4(dst), 'protocol': (protocol or 'ip').lower(),
            'dst_ports': dst_ports, 'src_ports': src_ports, 'established': established}


def evaluate(acl, pkt, groups=None):
    """Ordered evaluation. Returns {'decision': permit|deny|unknown, 'entry': matched entry or None,
    'implicit': bool, 'undecided': [entries that might match before the deciding one]}."""
    groups = groups or {}
    if acl is None:
        return {'decision': 'permit', 'entry': None, 'implicit': False, 'undecided': [], 'undefined': True}
    if not acl['entries']:
        return {'decision': 'permit', 'entry': None, 'implicit': False, 'undecided': [], 'empty': True}
    if pkt['src'] is None or pkt['dst'] is None:
        return {'decision': 'unknown', 'entry': None, 'implicit': False, 'undecided': [], 'reason': 'IPv6 or non-IPv4 identity'}
    maybe = []
    for e in acl['entries']:
        m = entry_matches(e, pkt, groups)
        if m is True:
            if any(x.get('action') != e['action'] for x in maybe):
                return {'decision': 'unknown', 'entry': e, 'implicit': False, 'undecided': maybe}
            return {'decision': e['action'], 'entry': e, 'implicit': False, 'undecided': maybe}
        if m is None:
            maybe.append(e)
    if any(x.get('action') != 'deny' for x in maybe):
        return {'decision': 'unknown', 'entry': None, 'implicit': True, 'undecided': maybe}
    return {'decision': 'deny', 'entry': None, 'implicit': True, 'undecided': maybe}

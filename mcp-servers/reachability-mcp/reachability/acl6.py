# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""IPv6 access lists: IOS/IOS-XE `ipv6 access-list` and ASA unified access lists (spec 273, AC24).

IOS IPv6 lists are read from `show ipv6 access-list` (or the IPv6 sections of `show access-lists`): entries with their
sequence numbers and match counts. Evaluation is ordered and three-valued, like the IPv4 evaluator in acl.py. IOS
behavior encoded here: every IPv6 list ends with the implicit entries `permit icmp any any nd-na`, `permit icmp any
any nd-ns` and `deny ipv6 any any`; an applied list that is not defined permits all traffic.

ASA access lists are unified: `any` matches IPv4 and IPv6, `any4` only IPv4 and `any6` only IPv6; IPv6 hosts and
prefixes may appear in the same list as IPv4 entries. An entry that names an object is evaluated when the object's
IPv6 members are known, and is otherwise undecided.
"""

from __future__ import annotations

import ipaddress
import re

from . import acl as _acl

ICMP6 = {'echo-request', 'echo-reply', 'nd-na', 'nd-ns', 'router-advertisement', 'router-solicitation', 'packet-too-big',
         'time-exceeded', 'unreachable', 'parameter-problem', 'mld-query', 'mld-report', 'mld-reduction'}
PROTOS = {'ipv6': None, 'ip': None, 'tcp': 'tcp', 'udp': 'udp', 'icmp': 'icmp', 'icmp6': 'icmp', 'esp': 'esp', 'ahp': 'ahp',
          'sctp': 'sctp', 'pcp': 'pcp', 'gre': 'gre', 'ospf': 'ospf', 'eigrp': 'eigrp', 'pim': 'pim'}
IMPLICIT = ('permit icmp any any nd-na', 'permit icmp any any nd-ns', 'deny ipv6 any any')
_OPTIONS = {'log', 'log-input', 'established', 'ack', 'syn', 'fin', 'psh', 'rst', 'urg', 'inactive'}


class Acl6ParseError(ValueError):
    pass


def _range(text):
    n = ipaddress.ip_network(text, strict=False)
    if n.version != 6:
        raise Acl6ParseError(f'not an IPv6 prefix: {text}')
    return ('range', int(n.network_address), int(n.broadcast_address))


def _addr(t, i, objects=None, asa=False):
    x = t[i]
    if x == 'any' or (asa and x == 'any6'):
        return ('any',), i + 1
    if asa and x == 'any4':
        return ('none',), i + 1
    if x == 'host':
        if ':' not in t[i + 1]:
            if asa:
                return ('none',), i + 2          # an IPv4 host never matches an IPv6 packet
            raise Acl6ParseError(f'host {t[i + 1]} is not IPv6')
        v = int(ipaddress.IPv6Address(t[i + 1]))
        return ('range', v, v), i + 2
    if asa and x in ('object', 'object-group'):
        members = (objects or {}).get(t[i + 1])
        return (('set', members) if members is not None else ('unresolved', t[i + 1])), i + 2
    if asa and x == 'interface':
        return ('unresolved', f'interface {t[i + 1]}'), i + 2
    if '/' in x and ':' in x:
        return _range(x), i + 1
    if asa and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', x):
        return ('none',), i + 2                  # an IPv4 address and mask
    raise Acl6ParseError(f'address expected at {x!r}')


def _ports(t, i, objects=None):
    if i + 1 < len(t) and t[i] == 'object-group':
        if t[i + 1] in (objects or {}):
            return None, i                       # a network group: the next address, not a port condition
        raise Acl6ParseError('port object-group not evaluated in IPv6 entries')
    names = dict(_acl.PORTS, http=80, https=443, ldap=389, ldaps=636, sqlnet=1521, kerberos=88, rdp=3389, sip=5060,
                 radius=1812, **{'radius-acct': 1813, 'netbios-ssn': 139, 'ctiqbe': 2748, 'h323': 1720})
    return _acl._ports([str(names[x]) if x in names else x for x in t], i)


def parse_entry(text, asa=False, objects=None):
    """One IPv6 entry ('permit tcp any host 2001:db8::1 eq 443 (3 matches) sequence 20'). Unparseable entries are
    kept as {'unsupported': reason}."""
    s = text.strip()
    hits = re.search(r'\((\d+) match(?:es)?\)', s)
    seq = re.search(r'\bsequence (\d+)\s*$', s)
    s = re.sub(r'\s*\(\d+ match(?:es)?\)', '', s)
    s = re.sub(r'\s*\bsequence \d+\s*$', '', s).strip()
    t = s.split()
    if t and t[0] == 'sequence':
        seq = re.match(r'sequence (\d+)', s)
        t = t[2:]
    entry = {'seq': int(seq.group(1)) if seq else None, 'text': s, 'hits': int(hits.group(1)) if hits else None}
    if not t or t[0] == 'remark':
        return None
    try:
        if t[0] not in ('permit', 'deny'):
            raise Acl6ParseError(f'unknown action {t[0]!r}')
        entry['action'] = t[0]
        if 'inactive' in t:
            return None
        proto = t[1]
        if proto not in PROTOS and not proto.isdigit():
            raise Acl6ParseError(f'unknown protocol {proto!r}')
        entry['protocol'] = PROTOS.get(proto, proto)
        entry['src'], i = _addr(t, 2, objects, asa)
        entry['src_ports'], i = _ports(t, i, objects) if entry['protocol'] in ('tcp', 'udp') else (None, i)
        entry['dst'], i = _addr(t, i, objects, asa)
        entry['dst_ports'], i = _ports(t, i, objects) if entry['protocol'] in ('tcp', 'udp') else (None, i)
        rest = t[i:]
        if 'log' in rest:
            rest = rest[:rest.index('log')]          # log options (level, interval) follow `log`
        rest = [x for x in rest if x != 'log-input']
        if entry['protocol'] == 'icmp' and rest and rest[0] in ICMP6 | {'echo', 'nd-na', 'nd-ns'}:
            entry['icmp_type'] = rest[0]
            rest = rest[1:]
        if any(x not in _OPTIONS for x in rest):
            raise Acl6ParseError('unrecognized options ' + ' '.join(x for x in rest if x not in _OPTIONS))
        entry['established'] = 'established' in rest
        entry['flags'] = sorted(set(rest) & {'ack', 'syn', 'fin', 'psh', 'rst', 'urg'})
    except (Acl6ParseError, IndexError, ValueError) as exc:
        entry['unsupported'] = str(exc)
        entry.setdefault('action', t[0] if t[0] in ('permit', 'deny') else None)
    return entry


def asa_prepare(body):
    """ASA/FTD bookkeeping removed from an access-list body: (body, {'rule_id', 'ifc', 'time_range', 'trust'})."""
    w = body.split()
    meta = {}
    for key, name in (('rule-id', 'rule_id'), ('event-log', None), ('ifc', 'ifc'), ('time-range', 'time_range')):
        while key in w:
            k = w.index(key)
            if name:
                meta[name] = w[k + 1]
            w = w[:k] + w[k + 2:]
    if w and w[0] == 'trust':
        w[0], meta['trust'] = 'permit', True
    return ' '.join(w), meta


def parse_show(text):
    """`show ipv6 access-list` or `show access-lists`: {name: {'type': 'ipv6', 'entries': [...]}} (IPv6 lists only)."""
    out, cur = {}, None
    for raw in (text or '').splitlines():
        m = re.match(r'^IPv6 access list (\S+)', raw)
        if m:
            cur = out.setdefault(m.group(1), {'type': 'ipv6', 'entries': []})
            continue
        if re.match(r'^\S', raw):
            cur = None
            continue
        if cur is not None and raw.strip():
            e = parse_entry(raw)
            if e is not None:
                cur['entries'].append(e)
    return out


def packet(state, established=None):
    """An IPv6 packet identity from an engine state. Ports are (low, high) or None."""
    def v6(a):
        try:
            n = ipaddress.ip_network(str(a).split('-')[0], strict=False)
        except ValueError:
            return None
        return (int(n.network_address), int(n.broadcast_address)) if n.version == 6 else None
    st = state or {}
    port = lambda p: (int(p[0]), int(p[1])) if isinstance(p, (tuple, list)) else ((int(p), int(p)) if p not in (None, '') else None)  # noqa: E731
    return {'src': v6(st.get('src')), 'dst': v6(st.get('dst')), 'protocol': (st.get('protocol') or 'ipv6').lower(),
            'src_ports': port(st.get('sport')), 'dst_ports': port(st.get('dport')), 'established': established}


def _addr_match(m, rng):
    if rng is None:
        return None
    lo, hi = rng
    kind = m[0]
    if kind == 'any':
        return True
    if kind == 'none':
        return False
    if kind == 'unresolved':
        return None
    if kind == 'range':
        if m[1] <= lo and hi <= m[2]:
            return True
        return False if hi < m[1] or lo > m[2] else None
    if kind == 'set':
        res = [_addr_match(('range', a, b), rng) for a, b in m[1]]
        return True if True in res else (None if None in res else False)   # an object with no IPv6 member never matches
    return None


def entry_matches(e, pkt):
    if e.get('unsupported'):
        return None
    checks = []
    proto = pkt['protocol']
    if e['protocol'] is not None:
        if proto in (None, 'ip', 'ipv6'):
            checks.append(None)
        else:
            checks.append(e['protocol'] == proto or (str(e['protocol']).isdigit() and _acl._proto_number(proto) == int(e['protocol'])))
    checks += [_addr_match(e['src'], pkt['src']), _addr_match(e['dst'], pkt['dst'])]
    if e['protocol'] in ('tcp', 'udp'):
        checks += [_acl._port_match(e['src_ports'], pkt['src_ports']), _acl._port_match(e['dst_ports'], pkt['dst_ports'])]
    if e.get('established'):
        checks.append(pkt.get('established'))
    if e.get('flags'):
        checks.append(None)
    if e.get('icmp_type'):
        # A request names a flow, not an ICMPv6 type; neighbor discovery is never the flow being asked about.
        checks.append(False if e['icmp_type'] in ('nd-na', 'nd-ns', 'router-advertisement', 'router-solicitation')
                      else None if proto == 'icmp' else False)
    if e.get('time_range'):
        checks.append(None)
    return _acl._and(*checks)


def evaluate(acl, pkt, *, implicit=True):
    """Ordered evaluation with the IOS implicit IPv6 entries (implicit=False for ASA, whose implicit deny is the
    caller's). Same result shape as acl.evaluate."""
    if acl is None:
        return {'decision': 'permit', 'entry': None, 'implicit': False, 'undecided': [], 'undefined': True}
    if pkt['src'] is None or pkt['dst'] is None:
        return {'decision': 'unknown', 'entry': None, 'implicit': False, 'undecided': [], 'reason': 'not an IPv6 identity'}
    entries = list(acl['entries']) + ([dict(parse_entry(x), implicit=True) for x in IMPLICIT] if implicit else [])
    maybe = []
    for e in entries:
        m = entry_matches(e, pkt)
        if m is True:
            if any(x.get('action') != e['action'] for x in maybe):
                return {'decision': 'unknown', 'entry': e, 'implicit': bool(e.get('implicit')), 'undecided': maybe}
            return {'decision': e['action'], 'entry': None if e.get('implicit') and e['action'] == 'deny' else e,
                    'implicit': bool(e.get('implicit')), 'undecided': maybe}
        if m is None:
            maybe.append(e)
    if any(x.get('action') != 'deny' for x in maybe):
        return {'decision': 'unknown', 'entry': None, 'implicit': True, 'undecided': maybe}
    return {'decision': 'deny', 'entry': None, 'implicit': True, 'undecided': maybe}


def asa_objects(cfg):
    """IPv6 members of ASA network objects and groups: {name: [(lo, hi)]}, or None for a name with members that are
    not resolvable. IPv4 members are left out (they never match an IPv6 packet)."""
    raw = cfg.get('objects6') or {}
    out = {}

    def resolve(name, depth=0):
        if name in out:
            return out[name]
        items = raw.get(name)
        if items is None or depth > 6:
            return None
        res = []
        for kind, v in items:
            if kind == 'net6':
                n = ipaddress.ip_network(v, strict=False)
                res.append((int(n.network_address), int(n.broadcast_address)))
            elif kind == 'host6':
                a = int(ipaddress.IPv6Address(v))
                res.append((a, a))
            elif kind == 'group':
                sub = resolve(v, depth + 1)
                if sub is None:
                    return None
                res += sub
        out[name] = res
        return res
    for n in raw:
        resolve(n)
    return out


__all__ = ['IMPLICIT', 'parse_entry', 'parse_show', 'packet', 'evaluate', 'asa_objects']

# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""IOS and IOS-XE zone-based policy firewall (spec 269, AC12).

Interfaces are members of security zones (`zone-member security Z`). Traffic between two interfaces is decided by
zone membership:
  neither interface in a zone          not filtered by zones
  one in a zone, the other not         dropped
  both in the same zone                passed, unless an intrazone zone-pair (source Z destination Z) has a policy
  different zones                      the zone-pair (source, destination) policy decides; no zone-pair drops
  to or from the router itself         the `self` zone: allowed unless a zone-pair names `self`
A zone-pair's `service-policy type inspect` is read class by class: the first class that matches decides with
`inspect` (stateful: replies of the session are allowed), `pass` (one direction only) or `drop`. `class-default`
drops unless it says otherwise. A match this release cannot decide makes the decision unknown.
"""

from __future__ import annotations

import re

from . import acl as _acl

COMMAND = 'show running-config | section ^zone|^class-map type inspect|^policy-map type inspect|^parameter-map type inspect'

# `match protocol` names and the traffic they cover (IOS inspect protocols, by well-known port).
PROTOCOLS = {'tcp': ('tcp', None), 'udp': ('udp', None), 'icmp': ('icmp', None), 'http': ('tcp', (80, 80)),
             'https': ('tcp', (443, 443)), 'ssh': ('tcp', (22, 22)), 'telnet': ('tcp', (23, 23)), 'ftp': ('tcp', (21, 21)),
             'smtp': ('tcp', (25, 25)), 'dns': (None, (53, 53)), 'ntp': ('udp', (123, 123)), 'snmp': ('udp', (161, 161)),
             'tftp': ('udp', (69, 69)), 'ldap': ('tcp', (389, 389)), 'ldaps': ('tcp', (636, 636)), 'imap': ('tcp', (143, 143)),
             'pop3': ('tcp', (110, 110)), 'syslog': ('udp', (514, 514)), 'rdp': ('tcp', (3389, 3389)),
             'sqlnet': ('tcp', (1521, 1521)), 'h323': ('tcp', (1720, 1720)), 'sip': (None, (5060, 5060))}


def parse(text):
    """{'zones': set, 'members': {interface: zone}, 'pairs': {(src, dst): {'name', 'policy'}}, 'classes': {name: {...}},
    'policies': {name: [(class, action)]}}."""
    zones, members, pairs, classes, policies = set(), {}, {}, {}, {}
    ctx = None
    cur = None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        s = line.strip()
        indent = len(line) - len(line.lstrip())
        if indent == 0:
            ctx = cur = None
            m = re.match(r'^zone security (\S+)', s)
            if m:
                zones.add(m.group(1)); continue
            m = re.match(r'^interface (\S+)$', s)
            if m:
                ctx, cur = 'iface', m.group(1); continue
            m = re.match(r'^class-map type inspect (?:(match-any|match-all) )?(\S+)$', s)
            if m:
                ctx, cur = 'class', m.group(2)
                classes[cur] = {'mode': m.group(1) or 'match-all', 'matches': []}
                continue
            m = re.match(r'^policy-map type inspect (\S+)$', s)
            if m:
                ctx, cur = 'policy', m.group(1)
                policies[cur] = []
                continue
            m = re.match(r'^zone-pair security (\S+) source (\S+) destination (\S+)$', s)
            if m:
                ctx, cur = 'pair', (m.group(2), m.group(3))
                pairs[cur] = {'name': m.group(1), 'policy': None}
            continue
        if ctx == 'iface':
            m = re.match(r'^zone-member security (\S+)$', s)
            if m:
                members[cur] = m.group(1)
        elif ctx == 'class':
            classes[cur]['matches'].append(s)
        elif ctx == 'policy':
            m = re.match(r'^class (?:type inspect )?(\S+)$', s)
            if m:
                policies[cur].append([m.group(1), None, []])
            elif policies[cur]:
                word = s.split()[0]
                if word in ('inspect', 'pass', 'drop') and policies[cur][-1][1] is None:
                    policies[cur][-1][1] = word
                else:
                    policies[cur][-1][2].append(s)
        elif ctx == 'pair':
            m = re.match(r'^service-policy type inspect (\S+)$', s)
            if m:
                pairs[cur]['policy'] = m.group(1)
    zones |= set(members.values())
    return {'zones': zones, 'members': members, 'pairs': pairs, 'classes': classes, 'policies': policies}


def _match_one(spec, pkt, zcfg, acls, groups, depth=0):
    parts = spec.split()
    if parts[:2] == ['match', 'access-group']:
        name = parts[3] if len(parts) > 3 and parts[2] == 'name' else parts[2] if len(parts) > 2 else None
        if name is None or name not in acls:
            return None
        d = _acl.evaluate(acls[name], pkt, groups)['decision']
        return {'permit': True, 'deny': False}.get(d)
    if parts[:2] == ['match', 'protocol'] and len(parts) >= 3:
        p = PROTOCOLS.get(parts[2])
        if p is None:
            return None
        proto, ports = p
        if proto and pkt['protocol'] not in (proto,):
            return False
        if proto is None and pkt['protocol'] not in ('tcp', 'udp'):
            return False
        if ports is None:
            return True
        want = pkt.get('dst_ports')
        if want is None:
            return None
        if ports[0] <= want[0] and want[1] <= ports[1]:
            return True
        return False if want[1] < ports[0] or want[0] > ports[1] else None
    if parts[:2] == ['match', 'class-map'] and len(parts) >= 3 and depth < 4:
        return class_matches(parts[2], pkt, zcfg, acls, groups, depth + 1)
    return None


def class_matches(name, pkt, zcfg, acls, groups, depth=0):
    if name == 'class-default':
        return True
    c = zcfg['classes'].get(name)
    if c is None:
        return None
    if not c['matches']:
        return True
    values = [_match_one(m, pkt, zcfg, acls, groups, depth) for m in c['matches']]
    if c['mode'] == 'match-any':
        return True if True in values else (None if None in values else False)
    return False if False in values else (None if None in values else True)


def decide(zcfg, zin, zout, pkt, acls, groups):
    """The zone decision for a packet from zone `zin` to `zout` (None means not in a zone; 'self' is the router).
    Returns {'decision': permit|deny|unknown|not_applied, 'action', 'pair', 'class', 'reason'}."""
    if zin is None and zout is None:
        return {'decision': 'not_applied', 'reason': 'neither interface is in a security zone'}
    if (zin is None) != (zout is None) and 'self' not in (zin, zout):
        z = zin or zout
        return {'decision': 'deny', 'action': 'drop', 'pair': None,
                'reason': f'one interface is in zone {z} and the other is in no zone; IOS drops traffic between them'}
    pair = zcfg['pairs'].get((zin, zout))
    if pair is None:
        if zin == zout:
            return {'decision': 'permit', 'action': 'intrazone', 'pair': None, 'reason': f'both interfaces are in zone {zin}'}
        if 'self' in (zin, zout):
            return {'decision': 'permit', 'action': 'self', 'pair': None,
                    'reason': 'traffic to or from the router itself is allowed when no zone-pair names the self zone'}
        return {'decision': 'deny', 'action': 'drop', 'pair': None,
                'reason': f'no zone-pair from {zin} to {zout}; IOS drops traffic between zones without one'}
    pol = zcfg['policies'].get(pair['policy']) if pair['policy'] else None
    if pol is None:
        return {'decision': 'deny', 'action': 'drop', 'pair': pair['name'],
                'reason': f"zone-pair {pair['name']} has no inspect policy" + (f" ({pair['policy']} is not defined)" if pair['policy'] else '')}
    undecided = []
    entries = pol if any(c == 'class-default' for c, _, _ in pol) else pol + [['class-default', 'drop', []]]
    for cls, action, extra in entries:
        m = class_matches(cls, pkt, zcfg, acls, groups)
        if m is None:
            undecided.append(cls)
            continue
        if m is False:
            continue
        action = action or 'drop'
        if undecided:
            return {'decision': 'unknown', 'action': action, 'pair': pair['name'], 'class': cls, 'undecided': undecided,
                    'reason': f"class {', '.join(undecided)} of {pair['policy']} may match first and is not decided"}
        return {'decision': 'deny' if action == 'drop' else 'permit', 'action': action, 'pair': pair['name'],
                'policy': pair['policy'], 'class': cls,
                'reason': f"zone-pair {pair['name']} policy {pair['policy']} class {cls}: {action}"}
    return {'decision': 'unknown', 'pair': pair['name'], 'undecided': undecided, 'reason': 'no class decided'}


__all__ = ['COMMAND', 'parse', 'decide', 'class_matches']

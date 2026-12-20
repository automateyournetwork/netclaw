# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco Secure Firewall Management Center (FMC): configured access policy, and its deployment to FTD (spec 271,
AC28).

The FTD data plane (LINA) runs ASA code. The policy it enforces, the DEPLOYED policy, is read from the FTD itself
(`show running-config`: `access-list CSM_FW_ACL_ advanced ... rule-id N`, see asa.py). The CONFIGURED policy is read
from the FMC REST API: access rules, objects, the interfaces' security zones and which devices have changes not yet
deployed. Both are evaluated for the flow; the deployed decision is what the device does, and a difference is reported
with the deployment state that explains it.

Evaluation of a configured rule: zones, networks and ports are matched; a rule with application, URL, user, SGT or
VLAN conditions is decided by Snort, so it is undecided here; disabled rules are skipped; MONITOR rules log and do not
decide; the policy's default action applies last.
"""

from __future__ import annotations

import ipaddress
import re

UUID = r'[0-9A-Fa-f-]{36}'
OBJECT_KINDS = ('networks', 'hosts', 'ranges', 'networkgroups', 'protocolportobjects', 'portobjectgroups', 'icmpv4objects')
INTERFACE_KINDS = ('physicalinterfaces', 'subinterfaces', 'etherchannelinterfaces', 'vlaninterfaces')
_PATHS = (re.compile(r'^fmc_platform/v1/info/serverversion$'),
          re.compile(rf'^fmc_config/v1/domain/{UUID}/devices/devicerecords$'),
          re.compile(rf'^fmc_config/v1/domain/{UUID}/devices/devicerecords/{UUID}/(?:{"|".join(INTERFACE_KINDS)})$'),
          re.compile(rf'^fmc_config/v1/domain/{UUID}/policy/accesspolicies/{UUID}(?:/accessrules)?$'),
          re.compile(rf'^fmc_config/v1/domain/{UUID}/object/(?:{"|".join(OBJECT_KINDS)})$'),
          re.compile(rf'^fmc_config/v1/domain/{UUID}/deployment/deployabledevices$'))
QUERY = {'expanded', 'offset', 'limit'}
PERMIT = {'ALLOW', 'TRUST'}
DENY = {'BLOCK', 'BLOCK_RESET', 'BLOCK_INTERACTIVE', 'BLOCK_RESET_INTERACTIVE'}
PROTO = {'6': 'tcp', '17': 'udp', '1': 'icmp', 'TCP': 'tcp', 'UDP': 'udp', 'ICMP': 'icmp'}


def allowed(path, query=None):
    """GET paths the collector may read, with only the paging and expansion parameters."""
    return any(rx.match(path or '') for rx in _PATHS) and set(query or {}) <= QUERY


# ── normalizing FMC REST answers ──

def items(answer):
    return list((answer or {}).get('items') or [])


def device_records(answer):
    """{device name: {'id', 'model', 'version', 'access_policy': {'id', 'name'} | None}}"""
    out = {}
    for d in items(answer):
        ap = d.get('accessPolicy') or {}
        out[d.get('name')] = {'id': d.get('id'), 'model': d.get('model'), 'version': d.get('sw_version'),
                              'access_policy': {'id': ap.get('id'), 'name': ap.get('name')} if ap.get('id') else None}
    return out


def interface_zones(answers):
    """{nameif: security zone name or None} from the device's interface lists."""
    out = {}
    for a in answers:
        for i in items(a):
            if i.get('ifname'):
                out[i['ifname']] = (i.get('securityZone') or {}).get('name')
    return out


def pending_devices(answer):
    """Names of devices with configuration changes not yet deployed. FMC lists only devices that can be deployed;
    an entry that says it is up to date is not pending."""
    out = set()
    for d in items(answer):
        name = (d.get('device') or {}).get('name') or d.get('name')
        if name and not d.get('upToDate', False):
            out.add(name)
    return sorted(out)


def objects(answers):
    """{object id: object} from the object lists."""
    out = {}
    for a in answers:
        for o in items(a):
            if o.get('id'):
                out[o['id']] = o
    return out


def access_policy(policy, rules):
    """The configured policy: its default action and its rules, in order."""
    out = []
    for n, r in enumerate(items(rules)):
        out.append({'name': r.get('name'), 'action': (r.get('action') or '').upper(), 'enabled': r.get('enabled', True),
                    'index': (r.get('metadata') or {}).get('ruleIndex', n + 1), 'section': (r.get('metadata') or {}).get('section'),
                    'src_zones': [z.get('name') for z in (r.get('sourceZones') or {}).get('objects', [])],
                    'dst_zones': [z.get('name') for z in (r.get('destinationZones') or {}).get('objects', [])],
                    'src_nets': r.get('sourceNetworks') or {}, 'dst_nets': r.get('destinationNetworks') or {},
                    'src_ports': r.get('sourcePorts') or {}, 'dst_ports': r.get('destinationPorts') or {},
                    'l7': sorted(k for k in ('applications', 'urls', 'users', 'sourceSecurityGroupTags', 'destinationSecurityGroupTags',
                                             'vlanTags', 'sourceDynamicObjects', 'destinationDynamicObjects') if r.get(k))})
    out.sort(key=lambda r: r['index'])
    default = ((policy or {}).get('defaultAction') or {}).get('action')
    return {'name': (policy or {}).get('name'), 'id': (policy or {}).get('id'), 'default_action': default, 'rules': out}


# ── evaluating the configured policy ──

def _ranges(value):
    v = str(value).strip()
    if '-' in v and '/' not in v:
        a, b = v.split('-', 1)
        return [(int(ipaddress.IPv4Address(a.strip())), int(ipaddress.IPv4Address(b.strip())))]
    n = ipaddress.ip_network(v, strict=False)
    if n.version != 4:
        return []
    return [(int(n.network_address), int(n.broadcast_address))]


def _net_ranges(spec, objs, depth=0):
    """Ranges of a rule's network condition (literals and objects); None when an object cannot be resolved."""
    out = []
    for lit in spec.get('literals') or []:
        out += _ranges(lit.get('value'))
    for ref in spec.get('objects') or []:
        o = objs.get(ref.get('id'))
        if o is None or depth > 6:
            return None
        if o.get('type') in ('Network', 'Host', 'Range'):
            out += _ranges(o.get('value'))
        elif o.get('type') == 'NetworkGroup':
            sub = _net_ranges(o, objs, depth + 1)
            if sub is None:
                return None
            out += sub
        else:
            return None
    return out


def _port_entries(spec, objs, depth=0):
    """[(protocol name or None, low, high)] for a rule's port condition; None when not resolvable."""
    out = []
    lits = list(spec.get('literals') or [])
    for ref in spec.get('objects') or []:
        o = objs.get(ref.get('id'))
        if o is None or depth > 6:
            return None
        if o.get('type') == 'PortObjectGroup':
            sub = _port_entries(o, objs, depth + 1)
            if sub is None:
                return None
            out += sub
        else:
            lits.append(o)
    for p in lits:
        proto = PROTO.get(str(p.get('protocol', '')).upper()) or PROTO.get(str(p.get('protocol', '')))
        if p.get('type') in ('ICMPV4Object', 'ICMPv4PortLiteral'):
            out.append(('icmp', None, None))
            continue
        if proto is None:
            return None
        port = str(p.get('port') or '')
        if not port:
            out.append((proto, 0, 65535))
        elif '-' in port:
            a, b = port.split('-', 1)
            out.append((proto, int(a), int(b)))
        else:
            out.append((proto, int(port), int(port)))
    return out


def _addr(ranges, value):
    if not ranges:
        return True
    if value is None:
        return None
    lo, hi = (value, value) if isinstance(value, int) else value
    if any(a <= lo and hi <= b for a, b in ranges):
        return True
    if all(hi < a or lo > b for a, b in ranges):
        return False
    return None


def _ports(entries, proto, ports):
    if not entries:
        return True
    results = []
    for p, lo, hi in entries:
        if proto in (None, 'ip'):
            results.append(None)
        elif p != proto:
            results.append(False)
        elif p == 'icmp' or lo is None:
            results.append(True)
        elif ports is None:
            results.append(None)
        else:
            plo, phi = ports
            results.append(True if lo <= plo and phi <= hi else False if phi < lo or plo > hi else None)
    if True in results:
        return True
    return None if None in results else False


def _and(*vals):
    if False in vals:
        return False
    return True if all(v is True for v in vals) else None


def evaluate(policy, objs, pkt, zone_in, zone_out):
    """First matching configured rule for a packet (acl.packet shape). Returns {'decision': permit|deny|unknown,
    'rule', 'index', 'action', 'default', 'undecided': [rule names that might match first]}."""
    maybe = []
    for r in policy['rules']:
        if not r['enabled'] or r['action'] == 'MONITOR':
            continue
        zin = True if not r['src_zones'] else (None if zone_in is None else zone_in in r['src_zones'])
        zout = True if not r['dst_zones'] else (None if zone_out is None else zone_out in r['dst_zones'])
        src, dst = _net_ranges(r['src_nets'], objs), _net_ranges(r['dst_nets'], objs)
        dports, sports = _port_entries(r['dst_ports'], objs), _port_entries(r['src_ports'], objs)
        m = _and(zin, zout,
                 None if src is None else _addr(src, pkt.get('src')),
                 None if dst is None else _addr(dst, pkt.get('dst')),
                 None if dports is None else _ports(dports, pkt.get('protocol'), pkt.get('dst_ports')),
                 None if sports is None else _ports(sports, pkt.get('protocol'), pkt.get('src_ports')),
                 None if r['l7'] else True)
        if m is False:
            continue
        decision = 'permit' if r['action'] in PERMIT else 'deny' if r['action'] in DENY else 'unknown'
        if m is None or decision == 'unknown':
            maybe.append(r['name'] + (f" ({', '.join(r['l7'])} conditions are decided by Snort)" if r['l7'] else ''))
            continue
        if maybe:
            return {'decision': 'unknown', 'rule': r['name'], 'index': r['index'], 'action': r['action'], 'default': False, 'undecided': maybe}
        return {'decision': decision, 'rule': r['name'], 'index': r['index'], 'action': r['action'], 'default': False, 'undecided': []}
    d = (policy.get('default_action') or '').upper()
    decision = 'deny' if d == 'BLOCK' else 'permit' if d in ('TRUST', 'PERMIT', 'NETWORK_DISCOVERY', 'INTRUSION_PREVENTION') else 'unknown'
    return {'decision': 'unknown' if maybe else decision, 'rule': f"default action {d or '?'}", 'index': None, 'action': d,
            'default': True, 'undecided': maybe}


__all__ = ['allowed', 'device_records', 'interface_zones', 'pending_devices', 'objects', 'access_policy', 'evaluate']

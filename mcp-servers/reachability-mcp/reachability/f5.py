# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""F5 BIG-IP LTM evidence (iControl REST, read-only GETs).

A load-balanced flow is two legs (issue #481 section 27, AC33): client to the
virtual address, and virtual server to each backend pool member. A reachable
virtual address never hides a failed backend leg.
"""

from __future__ import annotations

import ipaddress
import re

from .routing import Device, Route

# The only REST paths the collector may GET.
PATHS = ('sys/version', 'net/self-allow', 'ltm/virtual', 'ltm/pool?expandSubcollections=true', 'ltm/node', 'ltm/snatpool',
         'net/self', 'net/route', 'net/route-domain', 'net/vlan', 'cm/failover-status')


def _strip_partition(name):
    return name.rsplit('/', 1)[-1] if name else name


def parse_destination(dest):
    """'/Common/10.0.0.5%2:443' or '/Common/2001:db8::5.443' -> (address, route_domain, port)."""
    d = _strip_partition(dest or '')
    m = re.fullmatch(r'(?P<a>\d+\.\d+\.\d+\.\d+)(?:%(?P<rd>\d+))?:(?P<p>\d+|any)', d) or \
        re.fullmatch(r'(?P<a>[0-9A-Fa-f:]+)(?:%(?P<rd>\d+))?\.(?P<p>\d+|any)', d)
    if not m:
        raise ValueError(f'f5_destination_unrecognized: {dest!r}')
    port = 0 if m.group('p') == 'any' else int(m.group('p'))
    return str(ipaddress.ip_address(m.group('a'))), int(m.group('rd') or 0), port


def _addr(a):
    a = a.split('%')[0]
    return a


def device_from_rest(name, data, tenant=None):
    """A routing Device from net/self and net/route. Route domain n is VRF 'rd<n>' (0 is 'default')."""
    def vrf(rd):
        return 'default' if not rd else f'rd{rd}'
    interfaces, ribs = {}, {}
    for s in (data.get('net/self') or {}).get('items', []):
        raw = s.get('address', '')
        rd = int(raw.split('%')[1].split('/')[0]) if '%' in raw else 0
        iface = ipaddress.ip_interface(_addr(raw.split('/')[0]) + '/' + raw.split('/')[1])
        vlan = _strip_partition(s.get('vlan'))
        interfaces[f'self:{s["name"]}'] = {'addresses': [str(iface)], 'vrf': vrf(rd), 'up': True, 'vlan': vlan,
                                           'allow_service': s.get('allowService', 'none')}
        ribs.setdefault(vrf(rd), []).append(Route(iface.network, 'connected', 'C', 0, 0, [{'ip': None, 'interface': f'self:{s["name"]}'}]))
        ribs[vrf(rd)].append(Route(ipaddress.ip_network(f'{iface.ip}/{iface.max_prefixlen}'), 'local', 'L', 0, 0,
                                   [{'ip': None, 'interface': f'self:{s["name"]}'}]))
    for r in (data.get('net/route') or {}).get('items', []):
        net = r.get('network', '')
        rd = int(net.split('%')[1].split('/')[0]) if '%' in net else 0
        base = net.split('%')[0]
        net = '0.0.0.0/0' if base in ('default', '0.0.0.0/0') else '::/0' if base in ('default-inet6', '::/0') else base   # spec 265
        if '/' not in net and '%' in r.get('network', ''):
            net = net + '/' + r['network'].split('/')[-1]
        gw = r.get('gw')
        if r.get('blackhole'):
            nhs = [{'ip': None, 'interface': 'Null0'}]
        else:
            nhs = [{'ip': _addr(gw) if gw else None, 'interface': _strip_partition(r.get('interface')) if r.get('interface') else None}]
        ribs.setdefault(vrf(rd), []).append(Route(ipaddress.ip_network(net, strict=False), 'static', 'S', 1, 0, nhs))
    return Device(name, 'bigip', tenant, ribs, interfaces)


def self_allows(allow_service, defaults, protocol, port):
    """Port lockdown on a self IP. Returns (allowed: bool|None, why). None means the evidence cannot decide."""
    entries = allow_service if isinstance(allow_service, list) else [allow_service]
    if entries in (['all'],):
        return True, 'port lockdown allows all'
    if entries in (['none'], [None], []):
        return False, 'port lockdown allows none'
    allowed = set()
    for e in entries:
        if e == 'default':
            if defaults is None:
                return None, "port lockdown uses the 'default' list, which was not collected"
            allowed |= set(defaults)
        else:
            allowed.add(e)
    want = f'{protocol}:{port}' if port is not None else f'{protocol}:0'
    if want in allowed or f'{protocol}:0' in allowed:
        return True, f'port lockdown allows {want}'
    return False, f'port lockdown does not allow {want} (allowed: {", ".join(sorted(allowed))})'


def member_port(name):
    """'web1:80' or '10.0.0.1:80' -> 80; IPv6 '2001:db8::1.80' -> 80; 'any' -> 0."""
    name = _strip_partition(name)
    sep = ':' if name.count(':') == 1 else '.'
    port = name.rsplit(sep, 1)[-1]
    return int(port) if port.isdigit() else 0


def virtuals(data):
    out = []
    pools = {p['fullPath'] if 'fullPath' in p else '/Common/' + p['name']: p
             for p in (data.get('ltm/pool?expandSubcollections=true') or {}).get('items', [])}
    for v in (data.get('ltm/virtual') or {}).get('items', []):
        addr, rd, port = parse_destination(v.get('destination'))
        sat = (v.get('sourceAddressTranslation') or {})
        pool = pools.get(v.get('pool')) if v.get('pool') else None
        members = []
        for m in ((pool or {}).get('membersReference') or {}).get('items', []):
            mport = member_port(m['name'])
            members.append({'name': m['name'], 'address': _addr(m.get('address', '')), 'port': mport,
                            'state': m.get('state'), 'session': m.get('session'), 'monitor': m.get('monitor')})
        out.append({'name': v['name'], 'address': addr, 'route_domain': rd, 'port': port,
                    'protocol': v.get('ipProtocol', 'any'), 'enabled': not v.get('disabled', False) and v.get('enabled', True) is not False,
                    'pool': _strip_partition(v.get('pool')) if v.get('pool') else None, 'pool_monitor': (pool or {}).get('monitor'),
                    'snat': sat.get('type', 'none'), 'snat_pool': _strip_partition(sat.get('pool')) if sat.get('pool') else None,
                    'translate_address': v.get('translateAddress', 'enabled') == 'enabled',
                    'translate_port': v.get('translatePort', 'enabled') == 'enabled', 'members': members})
    return out


def pools(data):
    out = {}
    for p in (data.get('ltm/pool?expandSubcollections=true') or {}).get('items', []):
        out[p['name']] = {'monitor': p.get('monitor'), 'members': [
            {'name': m['name'], 'address': _addr(m.get('address', '')), 'state': m.get('state'), 'session': m.get('session')}
            for m in (p.get('membersReference') or {}).get('items', [])]}
    return out


def member_health(member, pool_monitor):
    """'up' | 'down' | 'disabled' | 'unmonitored'. 'unchecked' means no monitor result exists."""
    if member.get('session') in ('user-disabled', 'monitor-disabled') or member.get('state') == 'user-down':
        return 'disabled'
    state = member.get('state')
    if state == 'up':
        return 'up'
    if state in ('down', 'offline'):
        return 'down'
    return 'unmonitored'


def match_virtual(vs_list, address, protocol, port):
    hits = []
    for v in vs_list:
        if v['address'] != address:
            continue
        if v['protocol'] not in ('any', protocol):
            continue
        if v['port'] not in (0, port):
            continue
        hits.append(v)
    hits.sort(key=lambda v: v['port'] == 0)   # an exact port wins over 'any'
    return hits

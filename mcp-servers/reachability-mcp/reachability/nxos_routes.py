# NetClaw communication analysis (issue #481), Apache-2.0.
"""NX-OS unicast RIBs. Normalize only selected paths, retaining their VRF and family."""
from __future__ import annotations

import ipaddress
import re

from .routing import Route

LABEL = r'[a-zA-Z0-9_.:-]{1,96}'
_IFACE = re.compile(r'([a-zA-Z-]+)(\d+(?:/\d+){0,3}(?:\.\d+)?)')
_LONG = {'eth': 'Ethernet', 'ethernet': 'Ethernet', 'po': 'port-channel', 'port-channel': 'port-channel',
         'portchannel': 'port-channel', 'vl': 'Vlan', 'vlan': 'Vlan', 'lo': 'loopback', 'loopback': 'loopback',
         'mgmt': 'mgmt', 'null': 'Null', 'tun': 'Tunnel', 'tunnel': 'Tunnel', 'nve': 'nve'}
_HEADER = re.compile(r'(IP|IPv4|IPv6) Rout(?:e|ing) Table for VRF\s+["\x27]?(' + LABEL + r')["\x27]?(?:\(\d+\))?', re.I)
_PREFIX = re.compile(r'([0-9a-fA-F.:]+/\d+),\s*ubest/mbest:\s*(\d+)/\d+\b(.*)', re.I)
_HOP = re.compile(r'\*{1,2}\s*via\s+([^,]+),\s*(?:([^,]+),\s*)?\[(\d+)/(\d+)\],\s*[^,]+,\s*([^\s,]+)(.*)', re.I)
_UNMODELED = re.compile(r'\b(?:pending|pervasive|encap|vxlan|segid|evpn|tunnelid|mpls|srv6)\b', re.I)


class Incomplete(ValueError):
    """Safe reason without any raw device output."""


def interface(value):
    match = _IFACE.fullmatch(value or '')
    if not match or match[1].lower() not in _LONG:
        raise Incomplete('unknown NX-OS interface')
    return _LONG[match[1].lower()] + match[2]


def _path(prefix, address, iface, ad, metric, proto, flags='', via_vrf=None):
    if address and _IFACE.fullmatch(address):
        if iface and interface(iface) != interface(address):
            raise Incomplete('conflicting NX-OS egress')
        address, iface = None, address
    if address:
        raw, _, scope = address.partition('%')
        if scope:
            if via_vrf and via_vrf != scope:
                raise Incomplete('conflicting next-hop VRF')
            via_vrf = scope
        ip = ipaddress.ip_address(raw)
        if ip.version != prefix.version:
            raise Incomplete('cross-family next hop')
        address = str(ip)
    if via_vrf and not re.fullmatch(LABEL, via_vrf):
        raise Incomplete('invalid next-hop VRF')
    iface = interface(iface) if iface else None
    if not re.fullmatch(LABEL, proto) or (not address and not iface):
        raise Incomplete('unusable next hop')
    kind = proto.lower().split('-')[0]
    kind = {'direct': 'connected'}.get(kind, kind)
    if kind in ('connected', 'local') and not iface:
        raise Incomplete('missing connected interface')
    hop = {'ip': address, 'interface': iface}
    if via_vrf:
        hop['vrf'] = via_vrf
    if _UNMODELED.search(flags) or (iface or '').startswith(('Tunnel', 'nve')):
        hop['unsupported'] = True
    return Route(prefix, kind, proto, int(ad), int(metric), [hop])


def _table(rows, vrf):
    if not re.fullmatch(LABEL, vrf) or vrf in rows:
        raise Incomplete('invalid or duplicate NX-OS VRF')
    rows[vrf] = []
    return rows[vrf]


def _complete(tables):
    if not any(tables.values()):
        raise Incomplete('missing unicast route evidence')
    return tables


def _genie(data, family):
    """Genie ShowIpRoute and ShowIpv6Route. A missing best flag cannot promote a backup."""
    tables = {}
    for vrf, row in data['vrf'].items():
        af = row['address_family'].get('ipv' + str(family))
        if not af:
            continue
        table = _table(tables, vrf)
        for name, route in af['routes'].items():
            prefix = ipaddress.ip_network(name)
            if prefix.version != family or route.get('route', name) != name:
                raise Incomplete('route identity mismatch')
            if route.get('active') is False or route.get('ubest') == 0:
                continue
            paths = route['next_hop']['next_hop_list'].values()
            best = [p for p in paths if p.get('best_ucast_nexthop') is True]
            if not best or len(best) != int(route.get('ubest', len(best))):
                raise Incomplete('missing best unicast next hop')
            for p in best:
                table.append(_path(prefix, p.get('next_hop'), p.get('outgoing_interface'),
                                   p.get('route_preference', route.get('route_preference')),
                                   p.get('metric', route.get('metric')), p.get('source_protocol') or route['source_protocol'],
                                   ' '.join(str(p.get(k, '')) for k in ('source_protocol_status', 'encap', 'route_type')),
                                   p.get('next_hop_vrf') or p.get('vrf')))
    return _complete(tables)


def parse(raw, family):
    if isinstance(raw, dict):
        return _genie(raw, family)
    if not isinstance(raw, str) or re.search(r'--\s*more\s*--|^\s*(?:%|ERROR:|Invalid command)', raw, re.I | re.M):
        raise Incomplete('unreadable NX-OS RIB')
    tables = {}
    table, prefix, remaining, flags = None, None, 0, ''
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith(("'", '"', 'Note:')):
            continue
        header = _HEADER.fullmatch(line)
        entry = _PREFIX.fullmatch(line)
        if header or entry:
            if remaining:
                raise Incomplete('missing best unicast next hop')
            if header:
                if ('6' in header[1]) != (family == 6):
                    raise Incomplete('wrong RIB family')
                table = _table(tables, header[2])
                prefix = None
            else:
                prefix = ipaddress.ip_network(entry[1])
                if table is None or prefix.version != family:
                    raise Incomplete('missing VRF or wrong route family')
                remaining, flags = int(entry[2]), entry[3]
            continue
        if line.lower().startswith(('via ', '+via ', '#via ')):
            continue  # unselected backups and multicast-only paths
        match = _HOP.fullmatch(line)
        if match:
            if prefix is None or not remaining:
                raise Incomplete('unexpected unicast next hop')
            table.append(_path(prefix, match[1], match[2], match[3], match[4], match[5], flags + match[6]))
            remaining -= 1
        elif not line.startswith(('IP Route Table legend', 'No routes', 'Flags:', 'show ')):
            raise Incomplete('unsupported NX-OS route row')
    if remaining:
        raise Incomplete('missing best unicast next hop')
    return _complete(tables)

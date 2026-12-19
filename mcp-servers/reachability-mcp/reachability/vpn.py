"""Cisco IOS and IOS-XE site-to-site IPsec VPN (issue #481: AC65, AC68-AC76).

Policy-based VPNs are crypto maps applied to interfaces: a packet leaving that interface is encrypted to the
entry's peer when it matches the entry's `match address` list (the selector). Route-based VPNs are tunnel
interfaces (`tunnel mode ipsec`, or GRE with `tunnel protection`): what routes to the tunnel is encrypted.

Remote prefixes are discovered without access to the remote network (AC68): the destination side of selector
permits, and routes whose egress is a tunnel. Every VPN is reported whatever its state (AC70), each fact with
its classification (AC73):
  * configured: from running configuration;
  * operational: from `show crypto session brief` and interface state;
  * inferred: remote prefixes derived from selectors or routes.
Nothing here is 'verified': an established tunnel shows only that the peers negotiated, not that the remote
network delivers the traffic (AC76).

IOS order (Cisco, NAT order of operations): inside-to-outside NAT happens before the crypto map check, so the
selector sees the translated packet. A flow whose untranslated packet matches a selector but whose
translated one does not is a NAT-related selector mismatch (AC65): the usual missing NAT exemption.

Only `crypto map` and `crypto ipsec` sections are collected. Keyrings, ISAKMP keys and certificates are never read.
"""

from __future__ import annotations

import ipaddress
import re

from . import acl as _acl

SESSION_STATES = {'UA': 'up-active', 'UIDL': 'up-idle', 'UN': 'up-negotiating', 'UNK': 'up-no-ike', 'UST': 'up-standby',
                  'DN': 'down', 'DA': 'down-active', 'DNEG': 'down-negotiating', 'DST': 'down-standby', 'DS': 'down'}


def parse_config(text):
    maps, tunnels, applied = {}, {}, {}
    cur = None
    iface = None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(' '):
            cur = iface = None
            m = re.match(r'^crypto map (\S+) (\d+) (ipsec-isakmp|ipsec-manual|gdoi)(?: dynamic (\S+))?', line)
            if m:
                cur = {'map': m.group(1), 'seq': int(m.group(2)), 'kind': m.group(3), 'peers': [], 'acl': None,
                       'dynamic': m.group(4), 'line': line}
                maps.setdefault(m.group(1), []).append(cur)
                continue
            m = re.match(r'^interface (\S+)$', line)
            if m:
                iface = m.group(1)
                if iface.lower().startswith('tunnel'):
                    tunnels[iface] = {'interface': iface, 'source': None, 'destination': None, 'mode': 'gre', 'protection': None,
                                      'vrf': None, 'tunnel_vrf': None, 'addresses': []}
            continue
        s = line.strip()
        if cur is not None:
            if s.startswith('set peer '):
                cur['peers'].append(s.split()[2])
            elif s.startswith('match address '):
                cur['acl'] = s.split()[2]
            continue
        if iface is not None:
            m = re.match(r'^crypto map (\S+)', s)
            if m:
                applied[iface] = m.group(1)
            t = tunnels.get(iface)
            if t is not None:
                if s.startswith('tunnel source '):
                    t['source'] = s.split()[2]
                elif s.startswith('tunnel destination '):
                    t['destination'] = s.split()[2]
                elif s.startswith('tunnel mode '):
                    t['mode'] = ' '.join(s.split()[2:])
                elif s.startswith('tunnel protection ipsec profile '):
                    t['protection'] = s.split()[4]
                elif s.startswith('tunnel vrf '):
                    t['tunnel_vrf'] = s.split()[2]
                elif re.match(r'^(?:ip )?vrf forwarding ', s):
                    t['vrf'] = s.split()[-1]
                elif s.startswith('ip address ') and len(s.split()) >= 4:
                    t['addresses'].append(s.split()[2])
    tunnels = {k: v for k, v in tunnels.items() if v['protection'] or 'ipsec' in v['mode']}
    return {'maps': maps, 'tunnels': tunnels, 'applied': applied}


def parse_sessions(text):
    """`show crypto session brief`: peer -> state, interface. None when the device refused the command (for example
    'Line has invalid autocommand' or '% Invalid input'): not collected is not the same as no sessions."""
    if re.search(r'invalid autocommand|^\s*% ?Invalid|^\s*% ?Incomplete|^\s*% ?Ambiguous', text or '', re.I | re.M):
        return None
    out = {}
    for line in (text or '').splitlines():
        parts = line.split()
        if len(parts) >= 3 and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', parts[0]):
            code = parts[-1]
            out[parts[0]] = {'interface': parts[1], 'code': code, 'state': SESSION_STATES.get(code, code)}
    return out


def _remote(entry):
    """Destination side of a selector permit as a network, or None."""
    d = entry.get('dst')
    if not d or d[0] != 'wild':
        return None if not d or d[0] != 'any' else '0.0.0.0/0'
    wild = d[2]
    if (wild & (wild + 1)) != 0:
        return None
    return str(ipaddress.IPv4Network((d[1], 32 - (wild.bit_length())), strict=False))


def _local(entry):
    s = entry.get('src')
    if not s or s[0] != 'wild' or (s[2] & (s[2] + 1)) != 0:
        return None if not s or s[0] != 'any' else '0.0.0.0/0'
    return str(ipaddress.IPv4Network((s[1], 32 - s[2].bit_length()), strict=False))


def inventory(name, device, cfg, sessions, routes_by_iface, evidence):
    """Every VPN on a device, configured or operational, with discovered remote prefixes (AC68-AC70, AC73)."""
    vpn = cfg.get('vpn') or {'maps': {}, 'tunnels': {}, 'applied': {}}
    acls = (cfg.get('acl_eval') or {}).get('acls', {})
    out = []
    for iface, map_name in vpn['applied'].items():
        for e in sorted(vpn['maps'].get(map_name, []), key=lambda x: x['seq']):
            lst = acls.get(e['acl']) if e['acl'] else None
            selectors = [x for x in (lst or {}).get('entries', []) if x.get('action') == 'permit' and not x.get('unsupported')]
            sess = [sessions[p] for p in e['peers'] if sessions and p in sessions]
            out.append({'device': name, 'kind': 'policy-based', 'interface': iface, 'map': map_name, 'seq': e['seq'],
                        'peers': e['peers'], 'selector_acl': e['acl'], 'dynamic': bool(e['dynamic']),
                        'vrf': device.vrf_of_interface(iface),
                        'selectors': [{'local': _local(x), 'remote': _remote(x), 'entry': x['text']} for x in selectors],
                        'remote_prefixes': sorted({r for r in (_remote(x) for x in selectors) if r}),
                        'state': sess[0]['state'] if sess else ('not-established' if sessions is not None else 'unknown'),
                        'classification': {'configuration': 'configured', 'remote_prefixes': 'inferred',
                                           'state': 'operational' if sessions is not None else 'not collected'},
                        'selector_defined': lst is not None, 'evidence': evidence})
    for iface, t in vpn['tunnels'].items():
        intf = device.interfaces.get(iface) or {}
        sess = sessions.get(t['destination']) if sessions and t['destination'] else None
        state = 'interface-down' if intf.get('up') is False else (sess['state'] if sess else ('not-established' if sessions is not None else 'unknown'))
        out.append({'device': name, 'kind': 'route-based', 'interface': iface, 'peers': [t['destination']] if t['destination'] else [],
                    'mode': t['mode'], 'profile': t['protection'], 'vrf': t['vrf'] or 'default', 'tunnel_vrf': t['tunnel_vrf'],
                    'remote_prefixes': sorted(routes_by_iface.get(iface, [])),
                    'state': state, 'interface_status': intf.get('status'),
                    'classification': {'configuration': 'configured', 'remote_prefixes': 'inferred',
                                       'state': 'operational'},
                    'evidence': evidence})
    return out


def selector_match(entry_list, groups, packet):
    """Does a packet match a crypto selector list? Returns the matching permit entry, False, or None (undecided)."""
    if entry_list is None:
        return None
    r = _acl.evaluate(entry_list, packet, groups)
    if r['decision'] == 'permit':
        return r['entry']
    if r['decision'] == 'deny':
        return False
    return None

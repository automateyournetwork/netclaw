# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""High-availability relationships (spec 268, AC21).

First-hop redundancy on IOS and IOS-XE (HSRP `standby`, VRRP `vrrp`): two or more routers share a virtual address
and one of them, the active (HSRP) or master (VRRP), forwards traffic sent to it. The operational state comes from
`show standby brief` and `show vrrp brief`. Without it the active router is inferred from the configured priorities
(the highest priority; ties go to the highest interface address) and the result says so.

BIG-IP failover state comes from `cm/failover-status`: a standby unit does not serve floating traffic-group addresses.
"""

from __future__ import annotations

import ipaddress
import re

COMMANDS = ('show standby brief', 'show vrrp brief')


def parse_config(text):
    """{interface: [{'kind', 'group', 'vip', 'priority', 'preempt'}]} from the running-config section."""
    out, iface, groups = {}, None, None
    for raw in (text or '').splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(' '):
            iface = None
            m = re.match(r'^interface (\S+)$', line)
            if m:
                iface, groups = m.group(1), {}
            continue
        if iface is None:
            continue
        s = line.strip()
        m = re.match(r'^(standby|vrrp)(?: (\d+))? (ip|priority|preempt)\b ?(.*)$', s)
        if not m:
            continue
        kind = 'hsrp' if m.group(1) == 'standby' else 'vrrp'
        grp = int(m.group(2) or 0)
        g = groups.setdefault((kind, grp), None)
        if g is None:
            g = groups[(kind, grp)] = {'kind': kind, 'group': grp, 'vip': None, 'priority': 100, 'preempt': kind == 'vrrp',
                                       'secondary': []}
            out.setdefault(iface, []).append(g)
        arg = m.group(4).split()
        if m.group(3) == 'ip' and arg and re.fullmatch(r'\d+\.\d+\.\d+\.\d+', arg[0]):
            if 'secondary' in arg:
                g['secondary'].append(arg[0])
            else:
                g['vip'] = arg[0]
        elif m.group(3) == 'priority' and arg and arg[0].isdigit():
            g['priority'] = int(arg[0])
        elif m.group(3) == 'preempt':
            g['preempt'] = True
    return out


_ABBR = {'Gi': 'GigabitEthernet', 'Te': 'TenGigabitEthernet', 'Fa': 'FastEthernet', 'Vl': 'Vlan', 'Po': 'Port-channel',
         'Lo': 'Loopback', 'Tu': 'Tunnel', 'Fo': 'FortyGigabitEthernet', 'Hu': 'HundredGigE', 'Twe': 'TwentyFiveGigE'}


def _full(name, known):
    if name in known:
        return name
    m = re.match(r'^([A-Za-z]+)(.*)$', name or '')
    if m and m.group(1) in _ABBR and _ABBR[m.group(1)] + m.group(2) in known:
        return _ABBR[m.group(1)] + m.group(2)
    for k in known:
        if m and k.lower().startswith(m.group(1).lower()) and k.endswith(m.group(2)) and re.sub(r'^[A-Za-z-]+', '', k) == m.group(2):
            return k
    return name


def parse_standby_brief(text, interfaces=()):
    """`show standby brief` -> {(interface, group): state}."""
    out = {}
    for line in (text or '').splitlines():
        p = line.split()
        if len(p) >= 5 and p[1].isdigit() and p[2].isdigit():
            state = p[4] if p[3] == 'P' else p[3]
            out[(_full(p[0], interfaces), int(p[1]))] = state.lower()
    return out


def parse_vrrp_brief(text, interfaces=()):
    """`show vrrp brief` -> {(interface, group): state}."""
    out = {}
    for line in (text or '').splitlines():
        p = line.split()
        if len(p) >= 6 and p[1].isdigit() and p[2].isdigit():
            state = next((x for x in p[3:] if x.lower() in ('master', 'backup', 'init')), None)
            if state:
                out[(_full(p[0], interfaces), int(p[1]))] = state.lower()
    return out


_ACTIVE = {'active', 'master'}


def groups(devices, configs):
    """HA groups across managed devices: one entry per (kind, group, virtual address, VRF), with members and the
    active member (operational when collected, else inferred from configuration)."""
    found = {}
    for name, cfg in configs.items():
        if not cfg or not cfg.get('fhrp'):
            continue
        dev = devices.get(name)
        if dev is None:
            continue
        ops = cfg.get('fhrp_state')          # None when the state was not collected
        for iface, gs in cfg['fhrp'].items():
            i = dev.interfaces.get(iface) or {}
            vrf = i.get('vrf') or 'default'
            own = next((a for a in i.get('addresses', []) if ipaddress.ip_interface(a).version == 4), None)
            for g in gs:
                if not g['vip']:
                    continue
                key = (g['kind'], g['group'], g['vip'], vrf)
                state = None if ops is None else ops.get((iface, g['group']), 'unknown')
                found.setdefault(key, []).append({'device': name, 'interface': iface, 'priority': g['priority'],
                                                  'preempt': g['preempt'], 'state': state,
                                                  'address': own.split('/')[0] if own else None,
                                                  'prefixlen': ipaddress.ip_interface(own).network.prefixlen if own else 32,
                                                  'up': i.get('up', True)})
    out = []
    for (kind, grp, vip, vrf), members in sorted(found.items()):
        actives = [m for m in members if m['state'] in _ACTIVE]
        entry = {'kind': kind, 'group': grp, 'vip': vip, 'vrf': vrf, 'members': members, 'conflict': None}
        if len(actives) == 1:
            entry.update(active=actives[0]['device'], classification='operational')
        elif len(actives) > 1:
            entry.update(active=None, classification='operational',
                         conflict=f"{len(actives)} members report {'active' if kind == 'hsrp' else 'master'} for {vip}: "
                                  + ', '.join(m['device'] for m in actives) + ' (split brain or a partition)')
        elif all(m['state'] is None for m in members):
            up = [m for m in members if m['up']] or members
            best = max(up, key=lambda m: (m['priority'], ipaddress.ip_address(m['address'] or '0.0.0.0')))
            entry.update(active=best['device'], classification='inferred',
                         basis=f"highest configured priority ({best['priority']})"
                               + ('' if sum(1 for m in up if m['priority'] == best['priority']) == 1 else ', then highest interface address'))
        else:
            entry.update(active=None, classification='operational', conflict='no member reports itself active')
        out.append(entry)
    return out


def parse_f5_failover(obj):
    """`cm/failover-status` -> 'active' | 'standby' | 'offline' | 'forced offline' | None."""
    try:
        for e in (obj or {}).get('entries', {}).values():
            st = e['nestedStats']['entries']['status']['description']
            return st.strip().lower()
    except (KeyError, TypeError, AttributeError):
        return None
    return None


__all__ = ['COMMANDS', 'parse_config', 'parse_standby_brief', 'parse_vrrp_brief', 'groups', 'parse_f5_failover']

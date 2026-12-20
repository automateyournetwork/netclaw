# NetClaw communication analysis (issue #481), Apache-2.0.
"""Passive NX-OS routed evidence. Never treat Nexus text as IOS configuration."""
from __future__ import annotations

import ipaddress
import re

from . import acl, acl6, nxos_routes
from .model import redact
from .nxos_routes import LABEL, Incomplete, interface
from .routing import Device

ROUTES = {4: 'show ip route vrf all', 6: 'show ipv6 route vrf all'}
BRIEF = {4: 'show ip interface brief vrf all', 6: 'show ipv6 interface brief vrf all'}
CONFIG = 'show running-config interface'
ACCESS = 'show access-lists'
VLAN = 'show vlan brief'
BUNDLE = 'show port-channel summary'
VPC = 'show vpc brief'
HSRP = 'show hsrp brief'
COMMANDS = ('show version', ROUTES[4], BRIEF[4], CONFIG, ACCESS, VLAN, BUNDLE, VPC, HSRP)
V6_COMMANDS = (ROUTES[6], BRIEF[6])
_BAD = re.compile(r'--\s*more\s*--|^\s*(?:%|ERROR:|Invalid command|Permission denied|Authorization failed)', re.I | re.M)
_BIND = re.compile(r'(ip|ipv6) (?:access-group|traffic-filter) (' + LABEL + r') (in|out)')
_ADDRESS = re.compile(r'(ip|ipv6) address ([a-fA-F0-9:.]+/\d+)(?: secondary)?')
_STATE = re.compile(r'(?:protocol-)?(up|down)/(?:link-)?(up|down)/(?:admin-)?(up|down)', re.I)
_EXTRA = re.compile(r'^(?:(?:ip|ipv6) (?:access|traffic-filter|policy|nat|verify|port access)|service-policy|mac access|unsupported policy)')


def allowed(command):
    return command in COMMANDS + V6_COMMANDS


def scoped_config(text):
    """Retain only interface identity, VRF, addresses, routed ACL bindings and state markers."""
    if not isinstance(text, str) or _BAD.search(text):
        return ''
    kept = []
    for raw in redact(text).splitlines():
        line = ' '.join(raw.split())
        if re.fullmatch(r'interface [A-Za-z-]+\d+(?:/\d+){0,3}(?:\.\d+)?', line):
            kept.append(line)
        elif (line in ('shutdown', 'no shutdown') or _ADDRESS.fullmatch(line) or _BIND.fullmatch(line)
              or re.fullmatch(r'vrf member ' + LABEL, line) or re.fullmatch(r'vpc \d+', line)):
            kept.append('  ' + line)
        elif _EXTRA.match(line) or line in ('ip <redacted>', 'ipv6 <redacted>'):
            kept.append('  unsupported policy')
        elif line.startswith('interface '):
            kept.append('interface unsupported')
    return '\n'.join(kept)


def _config(text, family):
    configured, current = {}, None
    for raw in scoped_config(text).splitlines():
        line = raw.strip()
        if line.startswith('interface '):
            if line == 'interface unsupported':
                current = None
                continue
            name = interface(line.split()[1])
            if name in configured:
                raise Incomplete('duplicate interface configuration')
            current = configured[name] = {'addresses': []}
            continue
        if current is None:
            continue
        address, binding = _ADDRESS.fullmatch(line), _BIND.fullmatch(line)
        if line.startswith('vrf member '):
            current['vrf'] = line.split()[2]
        elif address:
            ip = ipaddress.ip_interface(address[2])
            if ip.version == family:
                current['addresses'].append(str(ip))
        elif binding:
            key = ('acl6_' if binding[1] == 'ipv6' else 'acl_') + binding[3]
            if key in current:
                raise Incomplete('conflicting ACL bindings')
            current[key] = binding[2]
        elif line.startswith('vpc '):
            current['vpc'] = int(line.split()[1])
        elif line == 'unsupported policy':
            current['unsupported'] = True
        elif line.endswith('shutdown'):
            current['shutdown'] = line == 'shutdown'
    return configured


def _state(summary, name, vrf, status, addresses, family):
    match = _STATE.fullmatch(status)
    if not match or (vrf and not re.fullmatch(LABEL, vrf)):
        raise Incomplete('invalid interface state')
    iface = interface(name)
    up = 'down' not in status.lower()
    row = summary.setdefault(iface, {'vrf': vrf, 'up': up, 'status': status, 'ips': []})
    if row['vrf'] != vrf or row['up'] != up:
        raise Incomplete('conflicting interface state')
    for token in addresses:
        if token.lower() in ('unassigned', '--', 'none', 'unnumbered'):
            continue
        ip = ipaddress.ip_interface(token).ip
        if ip.version != family:
            raise Incomplete('wrong interface family')
        row['ips'].append(ip)


def brief(raw, family):
    summary = {}
    if isinstance(raw, dict):
        for name, row in raw.get('interface', raw.get('interfaces', {})).items():
            for item in row.get('vlan_id', {'main': row}).values():
                address = item.get('ip_address') or item.get('ipv6_address') or 'unassigned'
                _state(summary, name, item.get('vrf', row.get('vrf')), item['interface_status'],
                       address if isinstance(address, list) else [address], family)
        return summary
    if not isinstance(raw, str) or _BAD.search(raw):
        return summary
    vrf = previous = None
    for line in raw.splitlines():
        tokens = line.split()
        header = re.search(r'Interface Status for VRF\s+"(' + LABEL + r')"', line, re.I)
        if header:
            vrf, previous = header[1], None
        elif len(tokens) >= 3 and _STATE.fullmatch(tokens[-1]):
            _state(summary, tokens[0], vrf, tokens[-1], tokens[1:-1], family)
            previous = (tokens[0], tokens[-1])
        elif family == 6 and previous and len(tokens) == 1 and ':' in tokens[0]:
            _state(summary, previous[0], vrf, previous[1], tokens, family)
    return summary


def _ipv4_cidr(match):
    net = ipaddress.IPv4Network(match[0], strict=False)
    return f'{net.network_address} {net.hostmask}'


def access_lists(text):
    """Convert NX-OS prefixes, sequence numbers and match counters to shared ACE predicates."""
    lists = {4: {}, 6: {}}
    if not isinstance(text, str) or _BAD.search(text):
        return lists
    current = None
    for raw in redact(text).splitlines():
        line = raw.strip()
        header = re.fullmatch(r'(IP|IPv4|IPv6) access[ -]list (' + LABEL + r')', line, re.I)
        if header:
            family = 6 if '6' in header[1] else 4
            if header[2] in lists[family]:
                raise Incomplete('duplicate NX-OS access list')
            current = lists[family][header[2]] = {'entries': []}
            continue
        if re.match(r'^\S+ access[ -]list ', line, re.I):
            current = None
        if current is None or not line or line.startswith('statistics per-entry'):
            continue
        line = re.sub(r'\s*\[match=(\d+)\]\s*$', r' (\1 matches)', line)
        if family == 4:
            expanded = re.sub(r'(?<!\S)(?:\d+\.){3}\d+/\d+(?!\S)', _ipv4_cidr, line)
            item = acl.parse_entry(expanded)
        else:
            item = acl6.parse_entry(re.sub(r'^(\d+)\s+', r'sequence \1 ', line))
        if item:
            if current['entries'] and item['seq'] is not None and item['seq'] <= (current['entries'][-1]['seq'] or -1):
                raise Incomplete('conflicting ACL sequence order')
            item['text'] = line
            if item.get('unsupported'):
                item['action'] = None
            current['entries'].append(item)
    return lists


def layer2(outputs):
    vlans, bundles, peers = {}, {}, {}
    def lines(key):
        text = outputs.get(key, '')
        return text.splitlines() if isinstance(text, str) and not _BAD.search(text) else ()

    for line in lines(VLAN):
        m = re.match(r'^\s*(\d+)\s+\S+\s+(active|suspended|suspend|act/lshut|shutdown|inactive)\b', line, re.I)
        if m:
            vlans[int(m[1])] = m[2].lower()
    bundle = None
    for line in lines(BUNDLE):
        m = re.match(r'^\s*\d+\s+(Po\d+)\(([A-Za-z]+)\)', line, re.I)
        if m:
            bundle = bundles[interface(m[1])] = {'flags': m[2], 'members': {}}
        if bundle is not None:
            for port, state in re.findall(r'\b(Eth(?:ernet)?\d+(?:/\d+){1,2})\(([a-zA-Z]+)\)', line, re.I):
                bundle['members'][interface(port)] = state
    peer_up = None
    for line in lines(VPC):
        if re.match(r'\s*Peer status\s*:', line, re.I):
            peer_up = 'peer adjacency formed ok' in line.lower()
        m = re.match(r'^\s*(\d+)\s+(Po\d+)\s+(up|down)\s+(success|failed)\b', line, re.I)
        if m:
            peers[interface(m[2])] = {'id': int(m[1]), 'up': m[3].lower() == 'up',
                                       'consistent': m[4].lower() == 'success'}
    return vlans, bundles, peers, peer_up


def _hsrp(text):
    groups, states = {}, {}
    if not isinstance(text, str) or _BAD.search(text):
        return groups, states
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 7 or not parts[1].isdigit() or not parts[2].isdigit():
            continue
        state = next((x.lower() for x in parts[3:] if x.lower() in
                      ('active', 'standby', 'init', 'listen', 'speak', 'learn')), None)
        if state is None:
            continue
        try:
            vip = str(ipaddress.IPv4Address(parts[-1]))
            name, group = interface(parts[0]), int(parts[1])
        except ValueError:
            continue
        groups.setdefault(name, []).append({'kind': 'hsrp', 'group': group, 'priority': int(parts[2]),
                                            'preempt': 'P' in parts, 'vip': vip})
        states[(name, group)] = state
    return groups, states


def _interfaces(configured, summary, ribs, vlans, bundles, peers, peer_up):
    """Join interface evidence by canonical name. Never join two routing contexts by address alone."""
    attached = {}
    for vrf, routes in ribs.items():
        for route in routes:
            if route.attached:
                name = route.next_hops[0]['interface']
                attached.setdefault(name, {}).setdefault(vrf, []).append(route)
    interfaces = {}
    for name in sorted(set(configured) | set(summary) | set(attached) | set(bundles)):
        cfg = configured.get(name, {})
        state = summary.get(name, {})
        contexts = set(attached.get(name, {}))
        contexts.update(v for v in (cfg.get('vrf'), state.get('vrf')) if v)
        if len(contexts) > 1:
            raise Incomplete('conflicting interface VRFs')
        vrf = next(iter(contexts), 'default')
        routes = attached.get(name, {}).get(vrf, [])
        observed = list(state.get('ips', []))
        observed.extend(r.prefix.network_address for r in routes if r.protocol == 'local')
        addresses = list(cfg.get('addresses', []))
        have = {ipaddress.ip_interface(a).ip for a in addresses}
        for ip in observed:
            if ip in have:
                continue
            length = max((r.prefix.prefixlen for r in routes if r.protocol == 'connected' and ip in r.prefix),
                         default=64 if ip.version == 6 and ip.is_link_local else ip.max_prefixlen)
            addresses.append(f'{ip}/{length}')
            have.add(ip)
        gaps = []
        up = state.get('up')
        if not state:
            gaps.append('interface status unavailable')
        if not cfg:
            gaps.append('interface configuration unavailable')
        if cfg.get('unsupported'):
            gaps.append('unmodeled interface policy')
        if cfg.get('shutdown'):
            if up:
                gaps.append('configuration and status disagree')
            else:
                up = False
        if re.fullmatch('Vlan[0-9]+', name):
            vlan = int(name[4:])
            if vlan not in vlans:
                gaps.append('VLAN status unavailable')
            elif vlans[vlan] != 'active':
                up = False
        if name.startswith('port-channel'):
            bundle = bundles.get(name.split('.')[0])
            if not bundle:
                gaps.append('port-channel status unavailable')
            elif 'U' not in bundle['flags']:
                if 'D' in bundle['flags']:
                    up = False
                else:
                    gaps.append('port-channel forwarding state unknown')
            elif 'P' not in bundle['members'].values():
                gaps.append('no confirmed bundled member')
        if cfg.get('vpc') is not None or name in peers:
            peer = peers.get(name)
            if not peer or peer_up is not True or not peer['consistent'] or cfg.get('vpc', peer['id']) != peer['id']:
                gaps.append('vPC peer or consistency unverified')
            if peer and not peer['up']:
                up = False
        interfaces[name] = dict(cfg, vrf=vrf, addresses=addresses, up=up, gaps=gaps,
                                status='down' if up is False else state.get('status', 'unknown'))
    return interfaces


def normalize(name, tenant, outputs, family):
    """A single request has one address family. Never derive a missing family from the other RIB."""
    route_cmd = ROUTES[family]
    brief_cmd = BRIEF[family]
    if route_cmd not in outputs:
        raise Incomplete(f'missing IPv{family} RIB')
    ribs = nxos_routes.parse(outputs[route_cmd], family)
    summary = brief(outputs.get(brief_cmd), family)
    configured = _config(outputs.get(CONFIG), family)
    lists = access_lists(outputs.get(ACCESS))
    vlans, bundles, peers, peer_up = layer2(outputs)
    interfaces = _interfaces(configured, summary, ribs, vlans, bundles, peers, peer_up)
    groups, states = _hsrp(outputs.get(HSRP, '')) if family == 4 else ({}, {})
    cfg = {'platform': 'nxos', 'interfaces': configured, 'nat': [], 'static_routes': [],
           'acl_eval': {'acls': lists[4], 'groups': {}, 'source': ACCESS},
           'acl6': {'acls': lists[6], 'source': ACCESS}, 'fhrp': groups, 'fhrp_state': states,
           'vlans': vlans, 'bundles': bundles, 'peers': peers, 'peer_up': peer_up}
    facts = [('routes', route_cmd, f'IPv{family}, {sum(map(len, ribs.values()))} unicast paths in {len(ribs)} VRFs')]
    if summary:
        facts.append(('interfaces', brief_cmd, f'{len(summary)} IPv{family} interfaces'))
    if configured:
        facts.append(('config', CONFIG, f'{len(configured)} scoped interface sections'))
    if lists[family]:
        facts.append(('acl6' if family == 6 else 'acl', ACCESS, f'{len(lists[family])} IPv{family} access lists'))
    if vlans:
        facts.append(('vlans', VLAN, f'{len(vlans)} VLAN states'))
    if bundles:
        facts.append(('bundles', BUNDLE, f'{len(bundles)} port channels'))
    if peers or peer_up is not None:
        facts.append(('vpc', VPC, f'{len(peers)} vPC states, peer adjacency {peer_up}'))
    if groups:
        facts.append(('ha', HSRP, f'{len(states)} HSRP states'))
    return Device(name, 'nxos', tenant, ribs, interfaces), cfg, facts


def topology(dev, cfg, node, edge):
    """Physical membership is distinct from L3 forwarding and does not imply end-to-end L2 delivery."""
    n = dev.name
    for vlan, state in cfg['vlans'].items():
        iface = f'Vlan{vlan}'
        if iface not in dev.interfaces:
            continue
        vid = f'vlan:{n}:{vlan}'
        node(vid, 'vlan', device=n, vlan=vlan, state=state)
        edge(f'interface:{n}:{iface}', vid, 'svi_for', 'operational', [dev.evidence_ids.get('vlans')])
    for name, bundle in cfg['bundles'].items():
        iid = f'interface:{n}:{name}'
        bid = f'port-channel:{n}:{name}'
        node(bid, 'port-channel', device=n, name=name, flags=bundle['flags'], members=bundle['members'])
        ev = [dev.evidence_ids.get('bundles')]
        edge(iid, bid, 'uses_bundle', 'operational', ev)
        for member, flags in bundle['members'].items():
            child = f'interface:{n}:{member}'
            node(child, 'interface', device=n, name=member, up=None, addresses=[])
            edge(child, bid, 'bundled' if flags == 'P' else 'not_bundled', 'operational', ev)
        if name in cfg['peers']:
            peer = cfg['peers'][name]
            pid = f"vpc:{n}:{peer['id']}"
            node(pid, 'vpc', device=n, vpc=peer['id'], up=peer['up'], consistent=peer['consistent'],
                 peer_up=cfg['peer_up'])
            edge(bid, pid, 'participates_in_vpc', 'operational', [dev.evidence_ids.get('vpc')])

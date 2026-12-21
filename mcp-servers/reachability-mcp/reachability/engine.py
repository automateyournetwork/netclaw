# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Analyze one communication request against collected evidence.

Milestone 1 (spec 248) evaluates routing and forwarding on IOS/IOS-XE and
F5 BIG-IP, and load-balancer legs. Dimensions it does not evaluate yet (interface
ACLs, NAT rules, VPN, firewalls) are never assumed permissive: if they are
configured on the path the verdict is CONDITIONAL and says what is unevaluated.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time

from . import aci as _aci
from . import acl as _acl
from . import acl6 as _acl6
from . import netscaler as _ns
from . import asa as _asa
from . import f5 as _f5
from . import fmc as _fmc
from . import iosxe, nxos
from . import ha as _ha
from . import ise as _ise
from . import nat as _nat
from . import pbr as _pbr
from . import zones as _zones
from . import remediation as _remediation
from . import vpn as _vpn
from . import platforms, route_evidence
from .model import (AnalysisResult, Clarification, Evidence, EvidenceClass, Hop, Path, Scope, Verdict, instruction_like, redact)
from .routing import Device, Route, walk

STALE_DEFAULT_MS = 15 * 60 * 1000
_ROUTE_CMDS = ('show ip route vrf *', 'show ip route')
_CONFIG_PREFIX = 'show running-config'


def _ev(result, counter, cls, device, source, observation, summary, observed, collected, **kw):
    counter[0] += 1
    return result.add_evidence(Evidence(f'ev{counter[0]}', cls, device, source, observation, redact(summary),
                                        observed, collected, **kw))


def _ipv6_evidence(name, out, ribs, result):
    """Merge IPv6 routing tables into `ribs` (spec 265). An unreadable IPv6 table is a limitation for this device's
    IPv6 view only; its IPv4 evidence stays."""
    cmds = sorted(c for c in out if c == 'show ipv6 route' or c.startswith('show ipv6 route vrf '))
    for c in cmds:
        try:
            raw = out[c]
            hint = c.split()[-1] if c.startswith('show ipv6 route vrf ') else 'default'
            tables = iosxe.parse_ipv6_routes(raw, hint)
        except iosxe.ParseError as exc:
            result.limitations.append(f'{name}: IPv6 routing table from {c!r} could not be read ({exc.what}); '
                                      'IPv6 forwarding on this device is unknown')
            continue
        for vrf, routes in tables.items():
            ribs.setdefault(vrf, []).extend(Route(ipaddress.ip_network(r['prefix']), r['protocol'], r['code'], r['ad'], r['metric'],
                                                  r['next_hops']) for r in routes)
    brief = None
    if 'show ipv6 interface brief' in out:
        try:
            brief = iosxe.parse_ipv6_interface_brief(out['show ipv6 interface brief'])
        except iosxe.ParseError as exc:
            result.limitations.append(f'{name}: IPv6 interfaces could not be read ({exc.what})')
    return brief, cmds


def _ipv6_interfaces(interfaces, brief, cfg, ribs):
    """IPv6 addresses with their lengths: configured `ipv6 address`, else the connected IPv6 route on the interface;
    link-local addresses get /64 and are only ever matched on their own link (routing.walk)."""
    for iname, c in ((cfg or {}).get('interfaces') or {}).items():
        if c.get('addresses6') and iname in interfaces:
            interfaces[iname]['addresses'] = list(interfaces[iname]['addresses']) + [a for a in c['addresses6'] if a not in interfaces[iname]['addresses']]
    for iname, b in (brief or {}).items():
        i = interfaces.setdefault(iname, {'addresses': [], 'vrf': None, 'up': b['up'], 'status': b['status']})
        have = {str(ipaddress.ip_interface(a).ip) for a in i['addresses']}
        for addr in b['addresses']:
            if addr in have:
                continue
            ip = ipaddress.IPv6Address(addr)
            if ip.is_link_local:
                plen = 64
            else:
                plen = next((r.prefix.prefixlen for rs in ribs.values() for r in rs if r.prefix.version == 6 and r.protocol == 'connected'
                             and ip in r.prefix and r.next_hops and r.next_hops[0].get('interface') == iname), 128)
            i['addresses'].append(f'{addr}/{plen}')


def build(snapshot, result, counter, tenant):
    """Parse evidence into Devices. Parse failures and other tenants' devices never enter the model."""
    devices, configs, failures, vips = {}, {}, [], {}
    for name, d in (snapshot.get('devices') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        out = d.get('outputs') or {}
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        result.fingerprints[name] = {'sha256': _fingerprint(out), 'collected_ms': collected}
        if d['platform'] == 'nxos':
            try:
                dev, cfg, facts = nxos.normalize(name, d.get('tenant'), out, result.request.source.family)
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
                reason = str(exc) if isinstance(exc, nxos.Incomplete) else 'unrecognized format'
                failures.append(f'{name}: NX-OS evidence excluded ({reason})')
                continue
            for kind, command, summary in facts:
                cls = EvidenceClass.CONFIGURATION if kind == 'config' else EvidenceClass.OPERATIONAL
                dev.evidence_ids[kind] = _ev(result, counter, cls, name, d.get('source', 'nxos-ssh'), command,
                                             summary, collected, collected, platform='nxos', tenant=d.get('tenant'))
            devices[name], configs[name] = dev, cfg
            continue
        src = d.get('source', 'iosxe-ssh')
        sv = out.get('show version') or ''
        ver = iosxe.version_from_genie(sv) if isinstance(sv, dict) else iosxe.parse_version(sv)
        try:
            route_cmd = next((c for c in _ROUTE_CMDS if c in out), None)
            if route_cmd is None:
                raise iosxe.ParseError('route_output_missing')
            # Spec 261: the protected pyATS path returns Genie-parsed dictionaries.
            raw_routes, raw_brief = out[route_cmd], out.get('show ip interface brief')
            tables = iosxe.routes_from_genie(raw_routes) if isinstance(raw_routes, dict) else iosxe.parse_routes(raw_routes)
            brief = iosxe.interfaces_from_genie(raw_brief) if isinstance(raw_brief, dict) else iosxe.parse_interface_brief(raw_brief)
            cfg_cmd = next((c for c in out if c.startswith(_CONFIG_PREFIX) and c not in iosxe.ZONE_COMMANDS), None)
            cfg = iosxe.parse_config(out[cfg_cmd]) if cfg_cmd else None
        except iosxe.ParseError as exc:
            failures.append(f'{name}: evidence could not be parsed ({exc.what}); the device is excluded, not assumed empty')
            continue
        ribs = {vrf: [Route(ipaddress.ip_network(r['prefix']), r['protocol'], r['code'], r['ad'], r['metric'], r['next_hops'])
                      for r in routes] for vrf, routes in tables.items()}
        _leaked_statics(ribs, cfg)
        v6_brief, v6_cmds = _ipv6_evidence(name, out, ribs, result)
        interfaces = {}
        for iname, b in brief.items():
            c = (cfg or {}).get('interfaces', {}).get(iname, {})
            addrs = list(c.get('addresses') or [])
            if b['ip'] and not any(a.startswith(b['ip'] + '/') for a in addrs):
                # Address learned (for example DHCP): take its length from the connected route.
                plen = next((r.prefix.prefixlen for rs in ribs.values() for r in rs
                             if r.protocol == 'connected' and r.next_hops[0]['interface'] == iname), 32)
                addrs.append(f"{b['ip']}/{plen}")
            interfaces[iname] = dict(c, addresses=addrs, up=b['up'], status=b['status'])
        _ipv6_interfaces(interfaces, v6_brief, cfg, ribs)
        dev = Device(name, d['platform'], d.get('tenant'), ribs, interfaces)
        dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, route_cmd,
            f'{sum(len(v) for v in ribs.values())} routes in {len(ribs)} routing table(s)', collected, collected,
            platform=dev.platform, version=ver['version'], tenant=d.get('tenant'))
        if v6_cmds:
            dev.evidence_ids['routes6'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, ', '.join(v6_cmds),
                f"{sum(1 for v in ribs.values() for r in v if r.prefix.version == 6)} IPv6 routes", collected, collected,
                platform=dev.platform, version=ver['version'], tenant=d.get('tenant'))
        dev.evidence_ids['interfaces'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, 'show ip interface brief',
            ', '.join(f"{k} {v['status']}" for k, v in brief.items()), collected, collected, platform=dev.platform, version=ver['version'])
        if cfg is not None:
            groups = _acl.parse_object_groups(out[cfg_cmd])
            if 'show ip access-lists' in out:
                acls, acl_src, acl_cls = _acl.parse_show_access_lists(out['show ip access-lists']), 'show ip access-lists', EvidenceClass.OPERATIONAL
                missing = sorted(set(cfg['acls']) - set(acls))
                if missing:
                    result.conflicts.append({'kind': 'acl_config_vs_operational', 'device': name, 'acls': missing,
                                             'explanation': 'configured access lists are absent from show ip access-lists; the operational list is used'})
            else:
                acls, acl_src, acl_cls = _acl.from_config(cfg), cfg_cmd, EvidenceClass.CONFIGURATION
            cfg['acl_eval'] = {'acls': acls, 'groups': groups, 'source': acl_src}
            # Spec 273: IPv6 access lists, from `show ipv6 access-list` or the IPv6 sections of `show access-lists`.
            src6 = next((c for c in ('show ipv6 access-list', 'show access-lists') if isinstance(out.get(c), str)), None)
            cfg['acl6'] = {'acls': _acl6.parse_show(out[src6]), 'source': src6} if src6 else None
            if cfg['acl6'] and cfg['acl6']['acls']:
                dev.evidence_ids['acl6'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, src6,
                    f"{len(cfg['acl6']['acls'])} IPv6 access list(s), {sum(len(a['entries']) for a in cfg['acl6']['acls'].values())} entries",
                    collected, collected, platform=dev.platform, version=ver['version'])
            if acls:
                dev.evidence_ids['acl'] = _ev(result, counter, acl_cls, name, src, acl_src,
                    f"{len(acls)} IPv4 access list(s), {sum(len(a['entries']) for a in acls.values())} entries; "
                    f"{sum(len(v) for v in groups['network'].values()) + sum(len(v) for v in groups['service'].values())} object-group member(s)",
                    collected, collected, platform=dev.platform, version=ver['version'])
            dev.evidence_ids['config'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, src, cfg_cmd,
                f"{len(cfg['interfaces'])} interfaces, {len(cfg['static_routes'])} static routes, {len(cfg['nat'])} NAT statements, {len(cfg['acls'])} ACLs",
                collected, collected, platform=dev.platform, version=ver['version'])
        devices[name] = dev
        configs[name] = cfg
        if cfg is not None:
            cfg['nat_table'] = iosxe.parse_nat_translations(out.get('show ip nat translations', ''))
            cfg['pbr'] = _pbr.parse(out[cfg_cmd]) if cfg_cmd else None
            zone_text = (out[cfg_cmd] if cfg_cmd else '') + '\n' + (out.get(_zones.COMMAND) or '')
            cfg['zones'] = _zones.parse(zone_text)
            if cfg['zones']['members']:
                if _zones.COMMAND not in out and not cfg['zones']['pairs']:
                    result.limitations.append(f'{name}: interfaces are in security zones but the zone-pair and inspect policy '
                                              'configuration was not collected; zone decisions are unknown')
                    cfg['zones']['unread'] = True
                dev.evidence_ids['zones'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, src, _zones.COMMAND if _zones.COMMAND in out else cfg_cmd,
                    f"{len(cfg['zones']['zones'])} zone(s), {len(cfg['zones']['members'])} member interface(s), "
                    f"{len(cfg['zones']['pairs'])} zone-pair(s)", collected, collected, platform=dev.platform, version=ver['version'])
                for iname, zname in cfg['zones']['members'].items():
                    if iname in dev.interfaces:
                        dev.interfaces[iname]['zone'] = zname
            cfg['fhrp'] = _ha.parse_config(out[cfg_cmd]) if cfg_cmd else {}
            if cfg['fhrp']:
                known = list(dev.interfaces)
                hs = [c for c in _ha.COMMANDS if c in out]
                cfg['fhrp_state'] = None if not hs else {**_ha.parse_standby_brief(out.get('show standby brief'), known),
                                                         **_ha.parse_vrrp_brief(out.get('show vrrp brief'), known)}
                if hs:
                    dev.evidence_ids['ha'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, ', '.join(hs),
                        f"{len(cfg['fhrp_state'])} first-hop redundancy group state(s)", collected, collected,
                        platform=dev.platform, version=ver['version'])
            cfg['vpn'] = _vpn.parse_config(out[cfg_cmd]) if cfg_cmd else None
            cfg['vpn_sessions'] = _vpn.parse_sessions(out['show crypto session brief']) if 'show crypto session brief' in out else None
            if cfg['vpn'] and (cfg['vpn']['applied'] or cfg['vpn']['tunnels']):
                dev.evidence_ids['vpn'] = _ev(result, counter, EvidenceClass.OPERATIONAL if cfg['vpn_sessions'] is not None else EvidenceClass.CONFIGURATION,
                    name, src, 'show crypto session brief' if cfg['vpn_sessions'] is not None else cfg_cmd,
                    f"{sum(len(v) for v in cfg['vpn']['maps'].values())} crypto map entr(ies) on {len(cfg['vpn']['applied'])} interface(s), "
                    f"{len(cfg['vpn']['tunnels'])} protected tunnel(s), {len(cfg['vpn_sessions'] or {})} session(s)",
                    collected, collected, platform=dev.platform, version=ver['version'])
            if cfg['nat'] or any(i.get('nat') for i in cfg['interfaces'].values()):
                dev.evidence_ids['nat'] = _ev(result, counter, EvidenceClass.OPERATIONAL if 'show ip nat translations' in out else EvidenceClass.CONFIGURATION,
                    name, src, 'show ip nat translations' if 'show ip nat translations' in out else cfg_cmd,
                    f"{len(cfg['nat'])} NAT statement(s); {len(cfg['nat_table'])} active translation(s); roles: "
                    + ', '.join(f"{k} {v['nat']}" for k, v in cfg['interfaces'].items() if v.get('nat')),
                    collected, collected, platform=dev.platform, version=ver['version'])
    for name, d in (snapshot.get('bigip') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        rest = d.get('rest') or {}
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        result.fingerprints[name] = {'sha256': _fingerprint(rest), 'collected_ms': collected}
        try:
            dev = _f5.device_from_rest(name, rest, d.get('tenant'))
            vs = _f5.virtuals(rest)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f'{name}: BIG-IP evidence could not be parsed ({exc}); excluded')
            continue
        version = d.get('version')
        dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, 'f5-icontrol', 'GET net/self, net/route, net/self-allow',
            f'{len(dev.interfaces)} self IPs, {sum(len(v) for v in dev.ribs.values())} routes', collected, collected, platform='bigip', version=version)
        dev.evidence_ids['ltm'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'f5-icontrol', 'GET ltm/virtual, ltm/pool (members, monitor state)',
            f'{len(vs)} virtual servers, {len(_f5.pools(rest))} pools', collected, collected, platform='bigip', version=version)
        dev.self_allow_defaults = (rest.get('net/self-allow') or {}).get('defaults')
        dev.failover = _ha.parse_f5_failover(rest.get('cm/failover-status')) if 'cm/failover-status' in rest else None
        if dev.failover:
            dev.evidence_ids['ha'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'f5-icontrol', 'GET cm/failover-status',
                                         f'failover status {dev.failover.upper()}', collected, collected, platform='bigip', version=version)
        for v in vs:
            vips[(v['address'], _ctx(v))] = (name, v)
            vrf = 'default' if not v['route_domain'] else f"rd{v['route_domain']}"
            dev.interfaces[f"vip:{v['name']}"] = {'addresses': [f"{v['address']}/{32 if ':' not in v['address'] else 128}"], 'vrf': vrf, 'up': True}
        devices[name] = dev
        configs[name] = None
    _build_netscaler(snapshot, result, counter, tenant, devices, configs, failures, vips)
    _trust(snapshot, result, tenant)
    _build_asa(snapshot, result, counter, tenant, devices, configs, failures)
    return devices, configs, failures, vips


def _trust(snapshot, result, tenant):
    """Spec 277 (AC53): device text (descriptions, banners, names, remarks, API fields) is data. Text that reads like
    instructions to a model is reported by device and source, never echoed, and never acted on."""
    flagged = []
    for kind in ('devices', 'asa', 'bigip', 'netscaler'):
        for name, d in (snapshot.get(kind) or {}).items():
            if tenant is not None and d.get('tenant') not in (None, tenant):
                continue
            for cmd, text in ((d.get('outputs') or {}).items() if kind in ('devices', 'asa') else
                              [(k, json.dumps(v, default=str)) for k, v in (d.get('rest') or d.get('nitro') or {}).items()]):
                if isinstance(text, str) and instruction_like(text):
                    flagged.append({'device': name, 'source': cmd})
    for key in ('aci', 'fmc', 'ise'):
        if snapshot.get(key) and instruction_like(json.dumps(snapshot[key], default=str)):
            flagged.append({'device': key.upper(), 'source': key})
    result.content_trust = {'device_text': 'untrusted data: quoted, never followed', 'instruction_like': flagged}
    if flagged:
        result.limitations.append(f"device text in {len(flagged)} source(s) reads like instructions to a model "
                                  f"({', '.join(sorted({f['device'] for f in flagged}))}); it is treated as data only")


def _pick_vip(entry, request):
    """A NetScaler address may carry several virtual servers: the one for the protocol and port (an exact port before
    a wildcard). BIG-IP entries are a single (device, virtual) pair, unchanged."""
    if not isinstance(entry, list):
        return entry
    port = request.destination_ports.low if request.destination_ports else None
    hits = [(n, v) for n, v in entry if v['protocol'] in ('any', request.protocol) and v['port'] in (0, port)]
    hits.sort(key=lambda x: x[1]['port'] == 0)
    return hits[0] if hits else None


def _ctx(v):
    """The routing context of a virtual server: BIG-IP route domain rd<n>, NetScaler traffic domain td<n>."""
    if not v['route_domain']:
        return 'default'
    return f"td{v['route_domain']}" if v.get('platform') == 'netscaler' else f"rd{v['route_domain']}"


def _build_netscaler(snapshot, result, counter, tenant, devices, configs, failures, vips):
    """NetScaler appliances (spec 274, AC34): addresses, routes, virtual servers, members, ACLs and HA state."""
    for name, d in (snapshot.get('netscaler') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        nitro = d.get('nitro') or {}
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        result.fingerprints[name] = {'sha256': _fingerprint(nitro), 'collected_ms': collected}
        try:
            dev = _ns.device_from_nitro(name, nitro, d.get('tenant'))
            vs = _ns.virtuals(nitro)
            dev.ns_acls = _ns.acls(nitro)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(f'{name}: NetScaler evidence could not be parsed ({exc}); excluded')
            continue
        version = d.get('version') or _ns.version(nitro)
        missing = sorted(k for k, v in nitro.items() if isinstance(v, dict) and v.get('error'))
        for k in missing:
            failures.append(f"{name}: NITRO {k.split('?')[0]} was not readable ({nitro[k]['error']}); what it holds is not evaluated")
        dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, 'netscaler-nitro', 'GET nsip, nsip6, route, route6',
            f'{len(dev.interfaces)} NetScaler-owned addresses, {sum(len(v) for v in dev.ribs.values())} routes', collected, collected,
            platform='netscaler', version=version)
        dev.evidence_ids['ltm'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'netscaler-nitro',
            'GET lbvserver, csvserver, service, servicegroup and their bindings (with member state)',
            f"{len(vs)} virtual servers, {sum(len(v['members']) for v in vs)} bound members", collected, collected, platform='netscaler', version=version)
        if dev.ns_acls:
            dev.evidence_ids['acl'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'netscaler-nitro', 'GET nsacl',
                f"{len(dev.ns_acls)} extended ACL(s), {sum(1 for e in dev.ns_acls if not e['applied'])} not applied", collected, collected,
                platform='netscaler', version=version)
        dev.failover = _ns.failover(nitro)
        if dev.failover:
            dev.evidence_ids['ha'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, 'netscaler-nitro', 'GET hanode',
                                         f'HA state {dev.failover.upper()}', collected, collected, platform='netscaler', version=version)
        for v in vs:
            if not v['address']:
                continue
            vrf = _ctx(v)
            prev = vips.get((v['address'], vrf))
            vips[(v['address'], vrf)] = (prev if isinstance(prev, list) else []) + [(name, v)]   # several ports per address
            dev.interfaces[f"vip:{v['name']}"] = {'addresses': [f"{v['address']}/{32 if ':' not in v['address'] else 128}"], 'vrf': vrf, 'up': True}
            dev.interfaces.pop(f"self:vip-{v['address']}", None)      # the virtual servers on a VIP decide what it answers
        devices[name] = dev
        configs[name] = None


def _asa_version(text):
    m = re.search(r'Adaptive Security Appliance Software Version (\S+)', text or '')
    return m.group(1) if m else None


def _asa_state(fo):
    if not fo or not fo['enabled'] or not fo['this']:
        return None
    st = fo['this']['state']
    return 'active' if st.startswith('active') else 'standby' if 'standby' in st else st


def _build_asa(snapshot, result, counter, tenant, devices, configs, failures):
    """Cisco ASA units (spec 270). A multi-context unit becomes one device per security context (`UNIT/context`);
    failover state comes from the unit (system context)."""
    for unit, d in (snapshot.get('asa') or {}).items():
        if tenant is not None and d.get('tenant') not in (None, tenant):
            continue
        collected = d.get('collected_ms') or snapshot.get('collected_ms')
        src = d.get('source', 'asa-ssh')
        sysout = d.get('outputs') or {}
        fo = _asa.parse_failover(sysout.get('show failover'))
        ver = _asa_version(sysout.get('show version'))
        active_active = 'Group 1' in (sysout.get('show failover') or '')
        ctxs = d.get('contexts')
        if ctxs:
            listing = {c['name']: c for c in _asa.parse_contexts(sysout.get('show context'))}
            items = [(f'{unit}/{c}', (o or {}).get('outputs') or {}, c) for c, o in sorted(ctxs.items())]
        else:
            listing, items = {}, [(unit, sysout, None)]
        for name, out, ctx in items:
            result.fingerprints[name] = {'sha256': _fingerprint(out), 'collected_ms': collected}
            try:
                if 'show running-config' not in out:
                    raise _asa.AsaParseError('configuration_missing')
                cfg = _asa.parse_config(out['show running-config'])
                if cfg['mode'] == 'transparent' or (listing.get(ctx) or {}).get('mode') == 'transparent':
                    failures.append(f'{name}: transparent (layer-2) firewall mode is not analyzed in this release; excluded')
                    continue
                if 'show route' not in out:
                    raise _asa.AsaParseError('route_output_missing')
                tables = _asa.parse_routes(out['show route'])
                brief = iosxe.parse_interface_brief(out['show interface ip brief']) if out.get('show interface ip brief') else {}
            except (_asa.AsaParseError, iosxe.ParseError, IndexError, ValueError) as exc:
                failures.append(f'{name}: ASA evidence could not be parsed ({getattr(exc, "what", exc)}); the device is excluded, not assumed empty')
                continue
            ribs = {vrf: [Route(ipaddress.ip_network(r['prefix']), r['protocol'], r['code'], r['ad'], r['metric'], r['next_hops'])
                          for r in routes] for vrf, routes in tables.items()}
            interfaces = {}
            for nameif, c in cfg['interfaces'].items():
                b = brief.get(c['hw']) or brief.get(nameif)
                up = b['up'] if b else not c['shutdown']
                addrs = list(c['addresses'])
                if b and b.get('ip') and not any(x.startswith(b['ip'] + '/') for x in addrs):
                    # An address learned by DHCP: its length comes from the connected route on this nameif.
                    plen = next((r.prefix.prefixlen for rs in ribs.values() for r in rs
                                 if r.protocol == 'connected' and r.next_hops[0]['interface'] == nameif), 32)
                    addrs.append(f"{b['ip']}/{plen}")
                interfaces[nameif] = dict(c, addresses=addrs, up=up,
                                          status=(b or {}).get('status') or ('administratively down' if c['shutdown'] else 'up'))
            dev = Device(name, 'asa', d.get('tenant'), ribs, interfaces)
            dev.failover = None if active_active else _asa_state(fo)
            dev.context = ctx
            dev.unit = unit
            v = ver or _asa_version(out.get('show version'))
            dev.evidence_ids['routes'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, 'show route',
                f'{sum(len(x) for x in ribs.values())} routes', collected, collected, platform='asa', version=v, tenant=d.get('tenant'))
            dev.evidence_ids['interfaces'] = _ev(result, counter, EvidenceClass.OPERATIONAL if brief else EvidenceClass.CONFIGURATION, name, src,
                'show interface ip brief' if brief else 'show running-config',
                ', '.join(f"{k} ({c['hw']}, security-level {c['security_level']}) {interfaces[k]['status']}" for k, c in cfg['interfaces'].items()),
                collected, collected, platform='asa', version=v)
            acls = _asa.access_lists(cfg)
            cfg['acl_eval'] = {'acls': acls, 'groups': cfg['groups'], 'source': 'show running-config'}
            dev.evidence_ids['config'] = _ev(result, counter, EvidenceClass.CONFIGURATION, name, src, 'show running-config',
                f"{len(cfg['interfaces'])} named interfaces, {len(cfg['static_routes'])} static routes, {len(acls)} access lists, "
                f"{len(cfg['twice_nat']) + sum(len(o['nat']) for o in cfg['objects'].values())} NAT rules"
                + (f", access-group global {cfg['access_groups']['global']}" if cfg['access_groups']['global'] else ''),
                collected, collected, platform='asa', version=v)
            dev.evidence_ids['acl'] = dev.evidence_ids['config']
            if ctx:
                dev.evidence_ids['context'] = _ev(result, counter, EvidenceClass.OPERATIONAL, unit, src, 'show context',
                    f"security context {ctx} on {unit} ({(listing.get(ctx) or {}).get('mode', 'routed')} mode)", collected, collected,
                    platform='asa', version=v)
                if ctx not in listing:
                    result.limitations.append(f'{name}: context {ctx} is not in the unit\'s show context output')
            if fo and fo['enabled']:
                dev.evidence_ids['ha'] = _ev(result, counter, EvidenceClass.OPERATIONAL, unit, src, 'show failover',
                    f"failover on; this unit {fo['this']['unit'] if fo['this'] else '?'} {fo['this']['state'] if fo['this'] else '?'}"
                    + (f"; peer {fo['other']['unit']} {fo['other']['state']}" if fo['other'] else ''), collected, collected, platform='asa', version=v)
                if active_active:
                    result.limitations.append(f'{name}: active/active failover (failover groups) is not evaluated; which unit passes this context\'s traffic is unknown')
            elif cfg['failover_configured'] and not fo:
                result.limitations.append(f'{name}: failover is configured but its state (show failover) was not collected')
            cfg.update(nat_table=[], pbr=None, zones=None, fhrp={}, vpn=_asa.vpn_config(cfg), vpn_sessions=None,
                       tracer={c: t for c, t in out.items() if c.startswith('packet-tracer ')}, tracer_collected=collected, src=src, version=v)
            if cfg['vpn']['applied'] or cfg['vpn']['tunnels']:
                dev.evidence_ids['vpn'] = dev.evidence_ids['config']
            if cfg['twice_nat'] or any(o['nat'] for o in cfg['objects'].values()):
                dev.evidence_ids['nat'] = dev.evidence_ids['config']
            devices[name] = dev
            configs[name] = cfg


def _configured_not_effective(devices, configs, result, counter):
    """Configuration that the routing table does not reflect (AC20). Recorded as conflicts, never silently resolved."""
    findings = []
    for name, cfg in configs.items():
        if not cfg:
            continue
        dev = devices[name]
        for iname, i in cfg['interfaces'].items():
            vrf = i.get('vrf') or 'default'
            for a in i.get('addresses', []):
                net = ipaddress.ip_interface(a).network
                if not any(r.prefix == net and r.protocol == 'connected' for r in dev.ribs.get(vrf, [])):
                    why = 'administratively down' if i.get('shutdown') else (dev.interfaces.get(iname) or {}).get('status', 'not up')
                    findings.append({'device': name, 'vrf': vrf, 'prefix': str(net), 'interface': iname, 'route_kind': 'connected',
                                     'reason': f'{iname} is {why}', 'evidence': [dev.evidence_ids.get('config'), dev.evidence_ids.get('routes')]})
        for s in cfg['static_routes']:
            rib = dev.ribs.get(s['vrf'], [])
            if not any(str(r.prefix) == s['prefix'] and r.protocol == 'static' for r in rib):
                findings.append({'device': name, 'vrf': s['vrf'], 'prefix': s['prefix'], 'interface': s['interface'], 'route_kind': 'static',
                                 'reason': 'configured static route is not installed (next hop unresolved, interface down or a better route exists)',
                                 'evidence': [dev.evidence_ids.get('config'), dev.evidence_ids.get('routes')]})
    for f in findings:
        result.conflicts.append({'kind': 'configured_not_effective', **f,
                                 'explanation': f"configuration has {f['prefix']} ({f['route_kind']}) on {f['device']} but the routing table does not; the routing table is used for forwarding"})
    return findings


def locate(devices, endpoint, vrf):
    """Devices and VRFs where an endpoint is attached or owned. Never picks one of several silently."""
    hits = []
    for d in devices.values():
        for v, rib in d.ribs.items():
            if vrf is not None and v != vrf:
                continue
            if d.owns(endpoint.address, v):
                hits.append((d.name, v, 'owned'))
                continue
            for r in rib:
                if r.protocol == 'connected' and endpoint.host in r.prefix:
                    hits.append((d.name, v, 'attached'))
                    break
    return hits


def _ident(state):
    if not state:
        return None
    out = {k: state.get(k) for k in ('src', 'dst', 'protocol', 'sport', 'dport')}
    for k in ('sport', 'dport'):
        if out[k] is not None:
            out[k] = str(out[k][0]) if out[k][0] == out[k][1] else f'{out[k][0]}-{out[k][1]}'
    if state.get('src_unknown'):
        out['src'] = 'unknown (translated)'
    return out


def _fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def _evidence_times(result, ids):
    obs = [e.observed_at_ms for e in result.evidence if e.id in ids and e.observed_at_ms]
    col = [e.collected_at_ms for e in result.evidence if e.id in ids and e.collected_at_ms]
    return (min(obs) if obs else None), (min(col) if col else None)


def _topology(result, counter, devices, configs, steps_of):
    """Devices, interfaces, subnets, VRFs, zones and logical contexts on the analyzed paths, and the relationships
    between them, each with its evidence, classification and observation time (AC12, AC13)."""
    names = sorted({s.device for steps in steps_of.values() for s in steps if s.device in devices})
    nodes, edges = {}, []

    def node(nid, kind, **kw):
        nodes.setdefault(nid, dict(id=nid, kind=kind, **kw))

    def edge(a, b, rel, cls, ev):
        ev = [x for x in dict.fromkeys(ev) if x]
        obs, col = _evidence_times(result, ev)
        edges.append({'from': a, 'to': b, 'relation': rel, 'classification': cls, 'evidence': ev, 'observed_ms': obs, 'collected_ms': col})
    subnets = {}
    for n in names:
        dev = devices[n]
        cfg = configs.get(n) or {}
        node(f'device:{n}', 'device', name=n, platform=dev.platform, evidence=[dev.evidence_ids.get('routes')])
        if getattr(dev, 'context', None):
            cid = f'security-context:{dev.unit}:{dev.context}'
            node(cid, 'security-context', device=n, unit=dev.unit, name=dev.context)
            edge(f'device:{n}', cid, 'is_context_of', 'operational', [dev.evidence_ids.get('context')])
        for iname, i in dev.interfaces.items():
            if iname.startswith('vip:'):
                continue
            iid = f'interface:{n}:{iname}'
            node(iid, 'interface', device=n, name=iname, up=i.get('up', True), addresses=list(i.get('addresses', [])),
                 **({'security_level': i['security_level']} if i.get('security_level') is not None else {}))
            edge(f'device:{n}', iid, 'has_interface', 'operational', [dev.evidence_ids.get('interfaces'), dev.evidence_ids.get('routes')])
            vrf = i.get('vrf') or 'default'
            ctx_kind = 'route-domain' if dev.platform == 'bigip' else 'traffic-domain' if dev.platform == 'netscaler' else 'vrf'
            vid = f'{ctx_kind}:{n}:{vrf}'
            node(vid, ctx_kind, device=n, name=vrf)
            edge(iid, vid, 'in_routing_context', 'configuration' if (cfg.get('interfaces') or {}).get(iname, {}).get('vrf') else 'operational',
                 [dev.evidence_ids.get('config'), dev.evidence_ids.get('routes')])
            if i.get('zone'):
                zid = f'zone:{n}:{i["zone"]}'
                node(zid, 'zone', device=n, name=i['zone'])
                edge(iid, zid, 'member_of_zone', 'configuration', [dev.evidence_ids.get('zones')])
            for a in i.get('addresses', []):
                itf = ipaddress.ip_interface(a)
                if itf.ip.is_link_local or itf.network.prefixlen in (32, 128) or a.split('/')[0] in i.get('vips', []):
                    continue
                sid = f'subnet:{vrf}:{itf.network}'
                node(sid, 'subnet', prefix=str(itf.network), vrf=vrf)
                edge(iid, sid, 'attached_to', 'operational', [dev.evidence_ids.get('interfaces'), dev.evidence_ids.get('routes')])
                subnets.setdefault(sid, []).append((n, iname, dev))
        if dev.platform == 'nxos':
            nxos.topology(dev, cfg, node, edge)
    for sid, members in subnets.items():
        for (a, ai, ad), (b, bi, bd) in ((x, y) for k, x in enumerate(members) for y in members[k + 1:]):
            if a == b:
                continue
            src_ev = [ad.evidence_ids.get('interfaces'), bd.evidence_ids.get('interfaces')]
            obs, col = _evidence_times(result, src_ev)
            ev = _ev(result, counter, EvidenceClass.INFERRED, None, 'reachability-engine', f'shared subnet {sid.split(":", 2)[2]}',
                     f'{a} {ai} and {b} {bi} share {sid.split(":", 2)[2]}; a link between them is inferred', obs, col)
            edge(f'interface:{a}:{ai}', f'interface:{b}:{bi}', 'link', 'inferred',
                 [ev, ad.evidence_ids.get('interfaces'), bd.evidence_ids.get('interfaces')])
    for g in result.ha:
        if g.get('kind') in ('hsrp', 'vrrp'):
            gid = f"ha:{g['kind']}:{g['group']}:{g['vip']}"
            node(gid, 'ha-group', protocol=g['kind'], group=g['group'], vip=g['vip'], active=g.get('active'))
            for m in g['members']:
                if m['device'] in names:
                    edge(gid, f"interface:{m['device']}:{m['interface']}", 'ha_member', g['classification'], g.get('evidence', []))
    result.topology = {'nodes': list(nodes.values()), 'edges': edges}


def _identity(result, counter, ise, request, devices):
    """ISE sessions for the source and destination (spec 267, AC30). Returns {role: {...}} for roles with a session,
    and records every finding in result.identity."""
    out = {}
    if not ise:
        return out
    name = ise.get('name') or 'ISE'
    collected = ise.get('collected_ms')
    version = None
    if ise.get('version_raw'):
        try:
            version = _ise.parse_version(ise['version_raw'])
        except _ise.IseError:
            pass
    roles = [('source', request.source), ('destination', request.destination)]
    for role, ep in roles:
        if ep.is_network:
            continue
        raw = (ise.get('sessions_raw') or {}).get(ep.address)
        if raw is None:
            continue
        try:
            sess = _ise.parse_session(raw.get('body'))
        except _ise.IseError as exc:
            result.limitations.append(f'{name}: the session of the {role} {ep.address} could not be read ({exc}); identity is unknown, not absent')
            continue
        if sess is None:
            ev = _ev(result, counter, EvidenceClass.OPERATIONAL, name, ise.get('source', 'ise-mnt'),
                     f'{_ise.MNT_SESSION}{ep.address}', f'no active session for {ep.address}', collected, collected, version=version)
            result.identity.append({'role': role, 'address': ep.address, 'session': None, 'evidence': [ev],
                                    'statement': f'ISE has no active session for the {role} {ep.address}; no identity-based '
                                                 'authorization is known for it (it may not use network access control)'})
            continue
        nad = sess['network_device_name'] or sess['nas_ip_address'] or 'the access device'
        managed = next((d.name for d in devices.values() if sess['nas_ip_address'] and
                        any(a.split('/')[0] == sess['nas_ip_address'] for i in d.interfaces.values() for a in i.get('addresses', []))), None)
        ev = _ev(result, counter, EvidenceClass.OPERATIONAL, name, ise.get('source', 'ise-mnt'), f'{_ise.MNT_SESSION}{ep.address}',
                 f"user {sess['user_name'] or 'unknown'}, endpoint {sess['calling_station_id'] or 'unknown'}, on {nad} "
                 f"{sess['nas_port_id'] or ''}; authorization {', '.join(sess['profiles']) or 'none'}"
                 + (f"; security group {sess['cts_security_group']}" if sess['cts_security_group'] else '')
                 + (f"; downloadable ACL {sess['dacl']}" if sess['dacl'] else ''), collected, collected, version=version)
        entry = {'role': role, 'address': ep.address, 'evidence': [ev], 'session': {
                     'user': sess['user_name'], 'endpoint': sess['calling_station_id'], 'access_device': nad,
                     'access_device_ip': sess['nas_ip_address'], 'access_port': sess['nas_port_id'], 'managed_device': managed,
                     'authorization_profiles': sess['profiles'], 'security_group': sess['cts_security_group'],
                     'posture': sess['posture_status'], 'endpoint_profile': sess['endpoint_policy'],
                     'method': sess['authentication_method'], 'downloadable_acl': sess['dacl']}}
        if sess['failed']:
            result.contributing.append({'statement': f"ISE records the session of the {role} {ep.address} as failed authentication",
                                        'evidence': [ev]})
        acl_eval = None
        if sess['dacl']:
            d = (ise.get('dacls_raw') or {}).get(sess['dacl']) or {}
            if d.get('status') == 200 and d.get('body'):
                try:
                    acl_eval = _ise.parse_dacl(d['body'])
                    entry['dacl'] = {'name': sess['dacl'], 'lines': acl_eval['lines'], 'type': acl_eval['type']}
                    entry['evidence'].append(_ev(result, counter, EvidenceClass.CONFIGURATION, name, 'ise-ers',
                                                 f'{_ise.ERS_DACL} {sess["dacl"]}', f"{len(acl_eval['lines'])} line(s)", collected, collected, version=version))
                except _ise.IseError:
                    acl_eval = None
            if acl_eval is None:
                why = d.get('reason') or (f"the ERS API answered HTTP {d['status']}" if d.get('status') else 'it was not collected')
                entry['dacl'] = {'name': sess['dacl'], 'lines': None, 'unreadable': why}
        if sess['cts_security_group']:
            result.limitations.append(f"{ep.address} is in TrustSec security group {sess['cts_security_group']} (ISE); group-based "
                                      'policy (SGACL) is not evaluated in this release')
        result.identity.append(entry)
        out[role] = {'entry': entry, 'acl': acl_eval, 'nad': nad, 'port': sess['nas_port_id'] or 'endpoint port',
                     'family': ipaddress.ip_address(ep.address).version}
    return out


def _identity_checks(ident, steps, established):
    """The endpoint's downloadable ACL, applied by its access device to traffic the endpoint sends (spec 267)."""
    if not ident or not ident['entry']['session']['downloadable_acl'] or not steps:
        return []
    e = ident['entry']
    name = e['dacl']['name']
    check = {'step': 0, 'device': ident['nad'], 'interface': ident['port'], 'direction': 'in', 'acl': f'ISE downloadable ACL {name}',
             'source': 'ise', 'evidence': list(e['evidence']), 'identity_of': {'role': e['role'], 'address': e['address'],
             'user': e['session']['user'], 'endpoint': e['session']['endpoint']}}
    if ident['family'] == 6 or (ident['acl'] and ident['acl']['type'] != 'IPV4'):
        check.update(decision='not_applied', note='an IPv4 downloadable ACL does not filter this traffic' if ident['family'] == 6
                     else f"downloadable ACL type {ident['acl']['type']} is not evaluated")
        if ident['acl'] and ident['acl']['type'] != 'IPV4' and ident['family'] == 4:
            check['decision'] = 'unknown'
        return [check]
    if ident['acl'] is None:
        check.update(decision='unknown', note=f"the contents of {name} are not readable ({e['dacl'].get('unreadable')})",
                     undecided=[f'the entries of downloadable ACL {name} (ISE ERS API, read-only)'])
        return [check]
    state = steps[0].packet_in or {}
    pkt = _nat.acl_packet(state, established=established)
    r = _acl.evaluate({'type': 'extended', 'entries': ident['acl']['entries']}, pkt, {})
    check['identity'] = _ident(state)
    check['decision'] = r['decision']
    if r.get('empty'):
        check['note'] = f'downloadable ACL {name} has no entries'
    if r['entry'] is not None:
        check['entry'] = {k: r['entry'].get(k) for k in ('seq', 'text', 'hits')}
    if r['implicit']:
        check['entry'] = {'seq': None, 'text': 'implicit deny (end of downloadable ACL)', 'hits': None}
    if r['undecided']:
        check['undecided'] = [x['text'] for x in r['undecided']]
    return [check]


def _ha_groups(result, counter, devices, configs):
    """First-hop redundancy groups (spec 268). The virtual address becomes an address of the active member, so next
    hops and deliveries to it resolve to the router that forwards; every group is reported."""
    groups = _ha.groups(devices, configs)
    for g in groups:
        ev = list(filter(None, [devices[m['device']].evidence_ids.get(k) for m in g['members'] for k in ('ha', 'config')]))
        g['evidence'] = list(dict.fromkeys(ev))
        if g['classification'] == 'inferred':
            # AC09: the active router is a conclusion drawn from configuration, recorded as inferred evidence.
            obs, col = _evidence_times(result, g['evidence'])     # an inference is as old as what it was drawn from
            g['evidence'].append(_ev(result, counter, EvidenceClass.INFERRED, g['active'], 'reachability-engine',
                                     f"{g['kind']} {g['group']} active-router inference", f"{g['active']} inferred active for {g['vip']} from {g['basis']}",
                                     obs, col))
        if g.get('active'):
            m = next(x for x in g['members'] if x['device'] == g['active'])
            i = devices[m['device']].interfaces.setdefault(m['interface'], {'addresses': []})
            i.setdefault('addresses', []).append(f"{g['vip']}/{m['prefixlen']}")
            i.setdefault('vips', []).append(g['vip'])
        if g['conflict']:
            result.conflicts.append({'kind': 'ha_state', 'group': f"{g['kind']} {g['group']}", 'vip': g['vip'], 'explanation': g['conflict']})
        result.ha.append({'kind': g['kind'], 'group': g['group'], 'vip': g['vip'], 'vrf': g['vrf'], 'active': g.get('active'),
                          'classification': g['classification'], 'basis': g.get('basis'), 'conflict': g['conflict'],
                          'members': [{k: m[k] for k in ('device', 'interface', 'priority', 'preempt', 'state', 'up')} for m in g['members']],
                          'evidence': g['evidence'], 'roles': []})
    return groups


def _ha_entry(result, g):
    return next(x for x in result.ha if x.get('vip') == g['vip'] and x.get('group') == g['group'] and x.get('kind') == g['kind'])


def _ha_first_hop(result, groups, sources, request):
    """Several routers attached to the source's network that share one redundancy group: the source's gateway is the
    group's virtual address, so its active member is the first hop. None when no single group explains them."""
    devs = {s[0] for s in sources}
    vrfs = {s[1] for s in sources}
    for g in groups:
        members = {m['device'] for m in g['members']}
        if not devs <= members or g['vrf'] not in vrfs or not g.get('active'):
            continue
        m = next(x for x in g['members'] if x['device'] == g['active'])
        net = ipaddress.ip_network(f"{g['vip']}/{m['prefixlen']}", strict=False)
        if request.source.host not in net:
            continue
        e = _ha_entry(result, g)
        if 'first hop of the source' not in e['roles']:
            e['roles'].append('first hop of the source')
        if g['classification'] == 'inferred':
            result.limitations.append(f"{g['kind'].upper()} group {g['group']} ({g['vip']}): the active router {g['active']} is inferred from "
                                      f"{g['basis']}; its state was not collected")
        return [(g['active'], g['vrf'], 'attached')]
    return None


def _ha_on_paths(result, groups, steps_of):
    by_vip = {(g['vip'], g['vrf']): g for g in groups}
    for pid, steps in steps_of.items():
        for s in steps:
            g = by_vip.get((s.next_hop, s.vrf)) if s.next_hop else None
            if g is None:
                continue
            e = _ha_entry(result, g)
            role = f'next hop of {pid} at {s.device}'
            if role not in e['roles']:
                e['roles'].append(role)
                if g['classification'] == 'inferred':
                    result.limitations.append(f"{pid}: next hop {g['vip']} is a {g['kind'].upper()} address; the active router "
                                              f"{g['active']} is inferred from {g['basis']}")


def _ha_failover(result, counter, devices, configs, groups, request, nat, up, pol):
    """For the source's first-hop group: what the forward path would be if another member took over. Returns True
    when a member that could be active (state not known) gives a different outcome."""
    differs = False
    for g in groups:
        e = _ha_entry(result, g)
        if 'first hop of the source' not in e['roles']:
            continue
        current = [p.status.value for p in result.paths if p.direction == 'forward']
        e['failover'] = []
        for m in g['members']:
            if m['device'] == g['active'] or not m['up']:
                continue
            paths = walk(devices, m['device'], g['vrf'], request.destination.address, interface_up=up, nat=nat,
                         packet=_forward_state(request), first_ingress=m['interface'], pbr=pol)
            outcomes = []
            for steps in paths:
                st = _status(steps)
                checks = _path_policy(devices, configs, steps, False if request.protocol == 'tcp' else None, first_ingress=m['interface'])
                if any(c['decision'] == 'deny' for c in checks):
                    st = Verdict.BLOCKED
                outcomes.append(st.value)
            obs, col = _evidence_times(result, e['evidence'])
            sim = _ev(result, counter, EvidenceClass.SIMULATION, m['device'], 'reachability-engine', f"failover what-if: {g['kind']} {g['group']} on {m['device']}",
                      f"forward path computed as if {m['device']} were active: {'/'.join(outcomes) or 'no path'}", obs, col)
            e['failover'].append({'device': m['device'], 'outcomes': outcomes, 'via': [' -> '.join(s.device for s in p) for p in paths],
                                  'evidence': [sim], 'classification': 'simulation'})
            if sorted(set(outcomes)) != sorted(set(current)):
                stmt = (f"if {g['kind'].upper()} group {g['group']} fails over from {g['active']} to {m['device']}, the forward path becomes "
                        f"{'/'.join(sorted(set(outcomes)))} (now {'/'.join(sorted(set(current)))})")
                result.contributing.append({'statement': stmt, 'evidence': e['evidence']})
                if g['classification'] == 'inferred':
                    differs = True
    return differs


def _leaked_statics(ribs, cfg):
    """`ip route vrf A P M N global` (spec 266): the table shows `via N`, the configuration says N is in the global table."""
    for sr in (cfg or {}).get('static_routes', []):
        if not sr.get('next_hop_vrf') or not sr.get('next_hop'):
            continue
        for r in ribs.get(sr['vrf'], []):
            if str(r.prefix) == sr['prefix'] and r.protocol == 'static':
                for nh in r.next_hops:
                    if nh.get('ip') == sr['next_hop'] and not nh.get('vrf'):
                        nh['vrf'] = sr['next_hop_vrf']


def _record_routing_policy(result, devices, path, steps):
    """Policy-based routing decisions and VRF changes on a path (AC19), in hop order."""
    for idx, s in enumerate(steps):
        ev = list(filter(None, [devices[s.device].evidence_ids.get('config'), devices[s.device].evidence_ids.get('routes')])) \
            if s.device in devices else []
        if s.pbr:
            result.routing_policy.append(dict(s.pbr, kind='policy_routing', path=path.id, hop=idx, evidence=ev))
        if s.leak:
            result.routing_policy.append(dict(s.leak, kind='vrf_change', path=path.id, hop=idx, evidence=ev))


def _hops(steps):
    return [Hop(s.device, s.vrf, s.decision, s.detail, list(filter(None, s.evidence)), s.egress, s.next_hop,
                {'in': _ident(s.packet_in), 'out': _ident(s.packet_out), 'ingress': s.ingress} if s.packet_in else None)
            for s in steps]


def _status(steps):
    last = steps[-1].decision
    return {'deliver': Verdict.ALLOWED, 'drop': Verdict.BLOCKED, 'loop': Verdict.BLOCKED}.get(last, Verdict.INDETERMINATE)


def _path_features(devices, configs, steps):
    """NAT rules on traversed devices that the NAT model cannot evaluate (spec 257); access lists are in _path_policy."""
    unevaluated = []
    for s in steps:
        cfg = configs.get(s.device)
        if cfg and cfg.get('platform') == 'nxos':
            for iface in (s.ingress, s.egress):
                if iface:
                    unevaluated.extend(f'{s.device} {iface} {g}' for g in
                                       devices[s.device].interfaces.get(iface, {}).get('gaps', []))
        if not cfg or not s.egress:
            continue
        i = cfg['interfaces'].get(s.egress, {})
        if i.get('nat'):
            unevaluated += [f'NAT rule on {s.device}: {line}' for line in _nat.parse_rules(cfg['nat'])['unsupported']]
    for prev, nxt in zip(steps, steps[1:]):
        cfg = configs.get(nxt.device)
        if not cfg:
            continue
        for iname, i in cfg['interfaces'].items():
            if prev.next_hop and any(a.startswith(prev.next_hop + '/') for a in i.get('addresses', [])):
                if i.get('nat'):
                    unevaluated += [f'NAT rule on {nxt.device}: {line}' for line in _nat.parse_rules(cfg['nat'])['unsupported']]
    return unevaluated


def _ingress(devices, configs, prev, nxt):
    cfg = configs.get(nxt.device)
    if not cfg or not prev.next_hop:
        return None
    for iname, i in cfg['interfaces'].items():
        if any(a.startswith(prev.next_hop + '/') for a in i.get('addresses', [])):
            return iname
    # The next hop may hold an address learned by DHCP, known only from the operational interface list.
    dev = devices.get(nxt.device)
    for iname, i in (dev.interfaces if dev else {}).items():
        if any(a.startswith(prev.next_hop + '/') for a in i.get('addresses', [])):
            return iname
    return None


def attached_interface(dev, address, vrf):
    """The interface whose connected network holds address (the first-hop ingress for an attached host)."""
    host = ipaddress.ip_network(address, strict=False).network_address
    for r in dev.ribs.get(vrf or 'default', []):
        if r.protocol == 'connected' and host in r.prefix:
            return r.next_hops[0].get('interface')
    return None


def _family(state, step):
    dst = (state or {}).get('dst')
    try:
        return ipaddress.ip_address(str(dst).split('/')[0].split('-')[0]).version if dst else 4
    except ValueError:
        return 4


def _zone_check(devices, configs, steps, idx, established, first_ingress, originated, inspected):
    """The zone-based firewall decision at one hop (spec 269, AC12): from the ingress interface's zone (or self) to
    the egress interface's zone (or self)."""
    s = steps[idx]
    cfg = configs.get(s.device)
    z = (cfg or {}).get('zones')
    if not z or not z['members'] or s.decision not in ('forward', 'deliver'):
        return None
    dev = devices[s.device]
    ingress = first_ingress if idx == 0 else _ingress(devices, configs, steps[idx - 1], s)
    if idx == 0 and originated:
        zin = 'self'
    elif ingress is None:
        return {'step': idx, 'device': s.device, 'interface': '?', 'direction': 'zone', 'kind': 'zone', 'acl': 'zones',
                'source': 'configuration', 'decision': 'unknown', 'evidence': list(filter(None, [dev.evidence_ids.get('zones')])),
                'note': 'the interface the packet enters on is not known, so its security zone is not known',
                'undecided': ['the ingress interface']}
    else:
        zin = z['members'].get(ingress)
    state = s.packet_out or s.packet_in or {}
    to_self = s.decision == 'deliver' and (dev.owns(state.get('dst'), s.vrf) or (s.egress is None) or 'is local on' in s.detail)
    egress = None if to_self or not s.egress or s.egress.startswith(('self:', 'vip:', 'Null')) else s.egress
    zout = 'self' if to_self else z['members'].get(egress) if egress else None
    check = {'step': idx, 'device': s.device, 'interface': f"{ingress or 'self'} -> {egress or 'self'}", 'direction': 'zone',
             'kind': 'zone', 'zone_from': zin, 'zone_to': zout, 'source': 'configuration',
             'evidence': list(filter(None, [dev.evidence_ids.get('zones'), dev.evidence_ids.get('config')]))}
    if established and s.device in inspected:
        check.update(acl='zones', decision='permit', action='inspected-reply',
                     note='a reply of a session the zone-based firewall inspected on the forward path')
        return check
    if z.get('unread') and (zin or zout) and zin != zout:
        check.update(acl='zones', decision='unknown', note='zone-pair configuration not collected', undecided=['zone-pair and inspect policy'])
        return check
    pkt = _nat.acl_packet(s.packet_in or {}, established=established)
    ev = (cfg or {}).get('acl_eval') or {}
    d = _zones.decide(z, zin, zout, pkt, ev.get('acls') or {}, ev.get('groups') or {})
    if d['decision'] == 'not_applied':
        return None
    check.update(acl=f"zone-pair {d['pair']}" if d.get('pair') else 'zones', decision=d['decision'], action=d.get('action'),
                 note=d['reason'], entry={'seq': None, 'text': d['reason'], 'hits': None})
    if d.get('undecided'):
        check['undecided'] = [f'class-map {c}' for c in d['undecided']]
    return check


def _asa_check(devices, configs, steps, idx, established, first_ingress, originated, inspected):
    """The ASA decision at one hop (spec 270): stateful replies, then interface and global access lists or the
    security-level default, on REAL addresses (AC24, AC25, AC31)."""
    s = steps[idx]
    cfg = configs.get(s.device)
    if not cfg or cfg.get('platform') != 'asa' or s.decision not in ('forward', 'deliver'):
        return None
    dev = devices[s.device]
    ev = list(filter(None, [dev.evidence_ids.get('config'), dev.evidence_ids.get('interfaces')]))
    ingress = s.ingress or (first_ingress if idx == 0 else _ingress(devices, configs, steps[idx - 1], s))
    out_state = s.packet_out or s.packet_in or {}
    to_self = s.decision == 'deliver' and dev.owns(out_state.get('dst'), s.vrf) is not None
    egress = None if to_self else s.egress
    real = dict(s.packet_in or {}, dst=out_state.get('dst'), dport=out_state.get('dport'))
    check = {'step': idx, 'device': s.device, 'interface': f"{ingress or '?'} -> {egress or 'the ASA itself'}", 'direction': 'in',
             'kind': 'asa', 'ingress': ingress, 'egress': egress, 'source': 'show running-config', 'evidence': ev, 'identity': _ident(real)}
    if idx == 0 and originated:
        return None                                   # traffic the ASA originates is not subject to its access lists
    if getattr(dev, 'failover', None) == 'standby':
        check.update(acl='failover', decision='unknown', evidence=ev + [dev.evidence_ids.get('ha')],
                     note=f'{s.device} is the STANDBY failover unit: it does not pass traffic; its active peer does, with the same configuration',
                     undecided=['the active failover unit'])
        return check
    if s.device in inspected and (real.get('protocol') != 'icmp' or cfg.get('inspect_icmp')):
        check.update(acl='connection', decision='permit', action='stateful-reply',
                     note='a reply of a connection this ASA permitted on the forward path (stateful)')
        return check
    if to_self:
        check.update(acl='management', decision='unknown', note='traffic to the ASA itself is controlled by its management access '
                     '(ssh, http, icmp and telnet commands), not by access lists; that is not evaluated', undecided=['management access commands'])
        return check
    if ingress is None:
        check.update(acl='?', decision='unknown', note='the interface the packet enters the ASA on is not known', undecided=['the ingress interface'])
        return check
    if _family(real, s) == 6:
        d = _asa.decide6(cfg, ingress, egress, _acl6.packet(real, established=established))
        check.update(acl=d['acl'], decision=d['decision'], basis=d.get('basis'), note=d.get('note'), family=6)
        if d.get('entry'):
            check['entry'] = d['entry']
        if d.get('undecided'):
            check['undecided'] = d['undecided']
        return check
    pkt = _nat.acl_packet(real, established=established)
    d = _asa.decide(cfg, ingress, egress, pkt, acls=cfg['acl_eval']['acls'], groups=cfg['acl_eval']['groups'])
    if d['decision'] == 'permit' and egress:
        o = _asa.decide_out(cfg, egress, pkt, acls=cfg['acl_eval']['acls'], groups=cfg['acl_eval']['groups'])
        if o is not None and o['decision'] != 'permit':
            d = dict(o, out=True)
    check.update(acl=d['acl'], decision=d['decision'], basis=d.get('basis'), note=d.get('note'))
    if d.get('out'):
        check.update(direction='out', interface=egress)
    if d.get('entry'):
        check['entry'] = d['entry']
    if d.get('undecided'):
        check['undecided'] = d['undecided']
    return check


def _path_policy(devices, configs, steps, established, *, first_ingress=None, originated=False, inspected=frozenset()):
    """IOS access lists in the order a packet meets them: ingress then egress at each device (AC24, AC25, AC31), with
    the zone-based firewall between them (spec 269). Returns the checks made, stopping at the first certain deny."""
    positions = []
    for idx, s in enumerate(steps):
        if idx == 0 and first_ingress:
            positions.append((idx, s.device, first_ingress, 'in'))
        elif idx > 0:
            iface = s.ingress or _ingress(devices, configs, steps[idx - 1], s)
            if iface:
                positions.append((idx, s.device, iface, 'in'))
        positions.append((idx, s.device, None, 'zone'))
        positions.append((idx, s.device, None, 'asa'))
        if s.egress and not s.egress.startswith(('self:', 'vip:', 'Null')) and s.decision in ('forward', 'deliver'):
            positions.append((idx, s.device, s.egress, 'out'))
    checks = []
    for idx, device, iface, direction in positions:
        if direction == 'asa':
            ac = _asa_check(devices, configs, steps, idx, established, first_ingress, originated and idx == 0, inspected)
            if ac is not None:
                checks.append(ac)
                if ac['decision'] == 'deny':
                    break
            continue
        if direction == 'zone':
            zc = _zone_check(devices, configs, steps, idx, established, first_ingress, originated and idx == 0, inspected)
            if zc is not None:
                checks.append(zc)
                if zc['decision'] == 'deny':
                    break
            continue
        cfg = configs.get(device)
        if not cfg or 'acl_eval' not in cfg or cfg.get('platform') == 'asa':
            continue
        i = cfg['interfaces'].get(iface) or {}
        dev = devices[device]
        state = steps[idx].packet_in if direction == 'in' else steps[idx].packet_out
        if dev.platform == 'nxos':
            family = _family(state, steps[idx])
            key = 'acl6' if family == 6 else 'acl'
            binding = i.get(key + '_' + direction)
            rules = cfg['acl6' if family == 6 else 'acl_eval']['acls'].get(binding)
            local = direction == 'out' and idx == 0 and originated
            if binding and (local or not rules or not rules['entries']):
                checks.append({'step': idx, 'device': device, 'interface': iface, 'direction': direction,
                               'acl': binding, 'family': family, 'source': nxos.ACCESS, 'decision': 'unknown',
                               'note': 'NX-OS locally originated policy unverified' if local else 'NX-OS ACL entries unavailable',
                               'evidence': [dev.evidence_ids[k] for k in ('config', key) if k in dev.evidence_ids]})
                continue
        if _family(state, steps[idx]) == 6:
            # Spec 265: IPv4 access lists never filter IPv6; IPv6 traffic filters are named but not evaluated yet.
            name6 = i.get('acl6_in' if direction == 'in' else 'acl6_out')
            if name6 and cfg.get('acl6'):
                check = {'step': idx, 'device': device, 'interface': iface, 'direction': direction, 'acl': name6, 'family': 6,
                         'source': cfg['acl6']['source'], 'identity': _ident(state),
                         'evidence': list(filter(None, [dev.evidence_ids.get('acl6'), dev.evidence_ids.get('config')]))}
                if direction == 'out' and idx == 0 and originated:
                    check.update(decision='not_applied', note='IOS outbound traffic filters do not filter packets the router originates')
                    checks.append(check)
                    continue
                r = _acl6.evaluate(cfg['acl6']['acls'].get(name6), _acl6.packet(state, established=established),
                                   implicit=dev.platform != 'nxos')
                check['decision'] = r['decision']
                if r.get('undefined'):
                    check['note'] = f'IPv6 traffic filter {name6} is applied but not defined; IOS permits all traffic through it'
                if r['entry'] is not None:
                    check['entry'] = {k: r['entry'].get(k) for k in ('seq', 'text', 'hits')}
                elif r['implicit'] and r['decision'] == 'deny':
                    check['entry'] = {'seq': None, 'text': 'implicit deny ipv6 any any (end of list)', 'hits': None}
                if r['undecided']:
                    check['undecided'] = [x['text'] + (f" ({x['unsupported']})" if x.get('unsupported') else '') for x in r['undecided']]
                checks.append(check)
                if check['decision'] == 'deny':
                    break
                continue
            if name6:
                checks.append({'step': idx, 'device': device, 'interface': iface, 'direction': direction, 'acl': name6,
                               'source': cfg['acl_eval']['source'], 'decision': 'unknown', 'family': 6,
                               'evidence': list(filter(None, [dev.evidence_ids.get('config')])),
                               'note': f'IPv6 traffic filter {name6} is applied here and is not evaluated in this release',
                               'undecided': [f'ipv6 traffic-filter {name6} {direction}']})
            continue
        name = i.get('acl_in' if direction == 'in' else 'acl_out')
        if not name:
            continue
        check = {'step': idx, 'device': device, 'interface': iface, 'direction': direction, 'acl': name,
                 'source': cfg['acl_eval']['source'], 'evidence': list(filter(None, [dev.evidence_ids.get('acl'), dev.evidence_ids.get('config')]))}
        if direction == 'out' and idx == 0 and originated:
            check.update(decision='not_applied', note='IOS outbound access lists do not filter packets the router originates')
            checks.append(check)
            continue
        acl = cfg['acl_eval']['acls'].get(name)
        # AC31: an ingress list sees the packet as it arrives (before outside-to-inside NAT); an egress list sees it
        # as it leaves (after inside-to-outside NAT).
        state = steps[idx].packet_in if direction == 'in' else steps[idx].packet_out
        pkt = _nat.acl_packet(state or {}, established=established)
        check['identity'] = _ident(state)
        r = _acl.evaluate(acl, pkt, cfg['acl_eval']['groups'])
        check['decision'] = r['decision']
        if r.get('undefined'):
            check['note'] = f'access list {name} is applied but not defined; IOS permits all traffic through an undefined access list'
        if r.get('empty'):
            check['note'] = f'access list {name} is applied but has no entries; IOS permits all traffic through an empty access list (no implicit deny)'
        if r['entry'] is not None:
            check['entry'] = {k: r['entry'].get(k) for k in ('seq', 'text', 'hits')}
        if r['implicit']:
            check['entry'] = {'seq': None, 'text': 'implicit deny (end of list)', 'hits': None}
        if r['undecided']:
            check['undecided'] = [x['text'] + (f" ({x['unsupported']})" if x.get('unsupported') else '') for x in r['undecided']]
        if r.get('reason'):
            check['note'] = r['reason']
        if i.get('nat') and _nat.parse_rules(cfg['nat'])['unsupported'] and check['decision'] in ('permit', 'deny'):
            # A NAT rule the model cannot evaluate may change the identity this list sees.
            check['decision'] = 'unknown'
            check['note'] = f"interface is NAT {i['nat']} and a NAT rule here is not evaluated; the address this access list sees may differ"
        checks.append(check)
        if check['decision'] == 'deny':
            break
    return checks


def _apply_policy(result, path, checks, request, *, direction_label='forward'):
    path.policy = checks
    deny = next((c for c in checks if c['decision'] == 'deny'), None)
    if deny is not None:
        hop = path.hops[deny['step']]
        path.hops = path.hops[:deny['step'] + 1]
        where = (f"the ASA {deny['device']} ({deny['ingress']} to {deny['egress'] or 'itself'}, "
                 + (f"access list {deny['acl']}" + (' outbound' if deny['direction'] == 'out' else '') if deny.get('basis') == 'access-list' else 'security levels')
                 + ')' if deny.get('kind') == 'asa' else
                 f"the zone-based firewall on {deny['device']} ({deny.get('zone_from') or 'no zone'} to {deny.get('zone_to') or 'no zone'}"
                 f"{', ' + deny['acl'] if deny['acl'] != 'zones' else ''})" if deny.get('kind') == 'zone'
                 else f"{deny['direction']}bound access list {deny['acl']} on {deny['device']} {deny['interface']}")
        what = deny['entry']['text'] if deny.get('entry') else 'deny'
        hop.decision = 'drop'
        hop.detail = f'{where} denies the packet: {what}'
        hop.evidence = list(dict.fromkeys(hop.evidence + deny['evidence']))
        path.status = Verdict.BLOCKED
        path.reason = hop.detail
        seq = deny['entry'].get('seq') if deny.get('entry') else None
        hits = deny['entry'].get('hits') if deny.get('entry') else None
        if deny.get('kind') == 'asa':
            result.remediation.append({'kind': 'advisory', 'device': deny['device'], 'acl': deny['acl'], 'path': path.id,
                'action': (f"If this {direction_label} traffic is intended, " + (
                    f"access list {deny['acl']} on {deny['device']} needs a permit entry for the real (untranslated) addresses "
                    + (f"before the entry that denies it ({what})" if not what.startswith('implicit') else 'before the implicit deny')
                    if deny.get('basis') == 'access-list' else
                    f"an access list applied inbound on {deny['ingress']} must permit it (an access list replaces the security-level default)"
                    + (', or same-security-traffic permit inter-interface for equal security levels' if 'equal' in (deny.get('note') or '') else ''))
                    + '. Confirm the intent with the policy owner; this analysis changes nothing.'),
                'evidence': deny['evidence']})
            return
        if deny.get('kind') == 'zone':
            result.remediation.append({'kind': 'advisory', 'device': deny['device'], 'acl': deny['acl'], 'path': path.id,
                'action': (f"If this {direction_label} traffic is intended, the zone-based firewall on {deny['device']} needs "
                           + (f"a class in {deny['acl']}'s policy that inspects or passes it" if deny['acl'] != 'zones' and deny.get('zone_from') != deny.get('zone_to')
                              else f"a zone-pair from {deny.get('zone_from') or 'the unzoned interface'} to {deny.get('zone_to') or 'the unzoned interface'} with an inspect policy"
                              if deny.get('zone_from') and deny.get('zone_to') else 'both interfaces in security zones (one is in none)')
                           + '. Confirm the intent with the policy owner; this analysis changes nothing.'),
                'evidence': deny['evidence']})
            return
        result.remediation.append({'kind': 'advisory', 'device': deny['device'], 'acl': deny['acl'], 'path': path.id,
            'action': (f"If this {direction_label} traffic is intended, {deny['acl']} ({deny['direction']}bound on {deny['interface']}) needs a permit entry "
                       + (f'before sequence {seq}' if seq else 'before the entry that denies it' if not deny['entry']['text'].startswith('implicit') else 'before the end of the list')
                       + '. Confirm the intent with the policy owner; this analysis changes nothing.'
                       + (f' The denying entry has {hits} recorded matches.' if hits else '')),
            'evidence': deny['evidence']})
        return
    unknown = [c for c in checks if c['decision'] == 'unknown']
    if unknown:
        if path.status is Verdict.ALLOWED:
            path.status = Verdict.CONDITIONAL
        for c in unknown:
            what = (f"the ASA {c['device']} ({c['interface']})" if c.get('kind') == 'asa' else
                    f"the zone-based firewall on {c['device']} ({c['interface']})" if c.get('kind') == 'zone'
                    else f"{c['direction']}bound access list {c['acl']} on {c['device']} {c['interface']}")
            result.hypotheses.append({'statement': f"{what} may deny this traffic"
                                                   + (f": {c['note']}" if c.get('note') else ''),
                                      'needs': c.get('undecided') or 'the exact packet identity (source port, translated address)'})
    for c in checks:
        if c.get('note') and ('not defined' in c['note'] or 'no entries' in c['note']):
            result.contributing.append({'statement': f"{c['device']} {c['interface']}: {c['note']}", 'evidence': c['evidence']})


def _forward_state(request):
    p, s = request.destination_ports, request.source_ports
    return {'src': request.source.address, 'protocol': request.protocol,
            'dport': (p.low, p.high) if p else None, 'sport': (s.low, s.high) if s else None}


def _record_nat(result, devices, path, steps, request):
    """Translations on a path, in order (AC62, AC63), and a likely missing exemption (AC64)."""
    for idx, s in enumerate(steps):
        for rec in s.nat:
            ev = list(filter(None, [devices[s.device].evidence_ids.get('nat'), devices[s.device].evidence_ids.get('config')])) if s.device in devices else []
            entry = dict(rec, path=path.id, hop=idx, evidence=ev)
            entry['original'], entry['translated'] = _ident(rec['original']), _ident(rec['translated'])
            result.transformations.append(entry)
            if rec['kind'] == 'inside-dynamic' and path.direction == 'forward':
                src = ipaddress.ip_address(request.source.host)
                dst = ipaddress.ip_address(request.destination.host)
                if src.is_private and dst.is_private:
                    result.hypotheses.append({'statement': f"{s.device} translates {request.source.address} by `{rec['rule']}` although {request.destination.address} "
                                                           'is a private address; if this traffic should keep its address (an internal network or a VPN peer), '
                                                           'the NAT exemption (a deny for this destination in the rule\'s access list) is missing',
                                              'needs': 'the intended addressing between these networks', 'evidence': ev})
            if rec['kind'] == 'no-translation' and path.direction == 'forward':
                result.hypotheses.append({'statement': f"{s.device}: {rec.get('note')}", 'needs': 'a static rule or port forward for this destination, if inbound access is intended',
                                          'evidence': ev})


def _vpn_name(v):
    return f"crypto map {v['map']} {v['seq']} on {v['interface']}" if v['kind'] == 'policy-based' else f"{v['interface']} ({v['mode']})"


def _vpn_scope(result):
    """Spec 278 (AC74): a VPN in a VRF this flow never used, on a device it crossed, is another customer's. It is
    removed from the result (and so from memory facts and visuals); only its count is kept."""
    used = {(h.device, h.vrf or 'default') for p in result.paths for h in p.hops}
    on_path = {d for d, _ in used}
    keep, hidden = [], 0
    for v in result.vpn or []:
        if v['device'] in on_path and (v['device'], v.get('vrf') or 'default') not in used:
            hidden += 1
            continue
        keep.append(v)
    if hidden:
        result.vpn = keep
        result.limitations.append(f'{hidden} VPN(s) in other VRFs of the devices on this path are not shown (other customers or VRFs)')


def _vpn_inventory(result, devices, configs):
    """Every VPN in the evidence with its discovered remote prefixes and state (AC68-AC70, AC73, AC74)."""
    out = []
    for name, cfg in configs.items():
        if not cfg or not cfg.get('vpn'):
            continue
        dev = devices[name]
        by_iface = {}
        tunnel_nets = {t: [ipaddress.ip_interface(a).network for a in (dev.interfaces.get(t) or {}).get('addresses', [])]
                       for t in cfg['vpn']['tunnels']}
        for vrf, rib in dev.ribs.items():
            for r in rib:
                if r.protocol in ('connected', 'local'):
                    continue
                for nh in r.next_hops:
                    via = nh.get('interface') if nh.get('interface') in tunnel_nets else next(
                        (t for t, nets in tunnel_nets.items() if nh.get('ip') and any(ipaddress.ip_address(nh['ip']) in n for n in nets)), None)
                    if via:
                        by_iface.setdefault(via, set()).add(str(r.prefix))
        ev = list(filter(None, [dev.evidence_ids.get('vpn'), dev.evidence_ids.get('config')]))
        out += _vpn.inventory(name, dev, cfg, cfg.get('vpn_sessions'), by_iface, ev)
    result.vpn = [dict(v, id=f"{v['device']}:{_vpn_name(v)}") for v in out]
    return result.vpn


def _vpn_on_path(result, devices, configs, vpns, path, steps, request):
    """Correlate routing, selectors, NAT and tunnel state for a forward path (AC65, AC71, AC72, AC75, AC76)."""
    dst = ipaddress.ip_address(request.destination.host)
    for idx, s in enumerate(steps):
        cfg = configs.get(s.device)
        if not cfg or not cfg.get('vpn') or not s.egress:
            continue
        here = [v for v in vpns if v['device'] == s.device and v['interface'] == s.egress]
        if not here:
            continue
        nat_here = [n for n in s.nat if n.get('kind') not in ('no-translation',)]
        if here[0]['kind'] == 'route-based':
            v = here[0]
            rec = {'role': 'remote-destination', 'path': path.id, 'hop': idx, 'device': s.device, 'vpn': v['id'], 'kind': 'route-based',
                   'peers': v['peers'], 'route': s.route, 'state': v['state'], 'nat': [n['kind'] for n in nat_here],
                   'classification': {'route': 'operational', 'tunnel': 'configured', 'state': v['classification']['state']}}
            result.vpn_relations.append(rec)
            _vpn_tail(result, path, s, v)
            return
        lists = cfg['acl_eval']['acls']
        groups = cfg['acl_eval']['groups']
        after = _nat.acl_packet(s.packet_out or {})
        before = _nat.acl_packet(s.packet_in or {})
        matched, pre_only = None, None
        for v in here:
            lst = lists.get(v['selector_acl']) if v['selector_acl'] else None
            m = _vpn.selector_match(lst, groups, after)
            if m:
                matched = (v, m)
                break
            if m is None and lst is not None:
                result.hypotheses.append({'statement': f"{v['id']}: whether this flow matches selector {v['selector_acl']} is not decided",
                                          'needs': 'the exact packet identity'})
            if m is False and _vpn.selector_match(lst, groups, before):
                pre_only = v
        if matched:
            v, entry = matched
            result.vpn_relations.append({'role': 'remote-destination', 'path': path.id, 'hop': idx, 'device': s.device, 'vpn': v['id'],
                                         'kind': 'policy-based', 'peers': v['peers'], 'selector': entry['text'], 'route': s.route,
                                         'state': v['state'], 'nat': [n['kind'] for n in nat_here],
                                         'classification': {'route': 'operational', 'selector': 'configured', 'state': v['classification']['state']}})
            _vpn_tail(result, path, s, v)
            return
        remote = [v for v in here if any(dst in ipaddress.ip_network(p) for p in v['remote_prefixes'] if p != '0.0.0.0/0')]
        if pre_only is not None:
            nat_rule = next((n.get('rule') for n in nat_here if n['kind'] in ('inside-dynamic', 'inside-static', 'inside-static-network')), 'a NAT rule')
            stmt = (f"NAT-related VPN selector mismatch on {s.device}: {request.source.address} -> {request.destination.address} matches selector "
                    f"{pre_only['selector_acl']} of {pre_only['id']} before translation, but {nat_rule} translates the source to "
                    f"{(s.packet_out or {}).get('src')} first, so the packet leaves {s.egress} unencrypted")
            _vpn_block(result, path, idx, s, stmt, pre_only)
            result.remediation.append({'kind': 'advisory', 'device': s.device,
                'action': f"Exempt {request.source.address} -> {request.destination.address} from NAT on {s.device} ("
                          + ('an identity twice NAT rule, nat (real,mapped) source static LOCAL LOCAL destination static REMOTE REMOTE, '
                             'which ASA evaluates before object NAT' if devices[s.device].platform == 'asa'
                             else "a deny ahead of the permit in the NAT rule's access list")
                          + '), so the selector matches the original addresses. Confirm the intent; this analysis changes nothing.',
                'evidence': pre_only['evidence']})
        elif remote:
            v = remote[0]
            stmt = (f"{request.destination.address} is a remote network of {v['id']} on {s.device}, but this flow matches none of its selectors "
                    f"({v['selector_acl']}); it leaves {s.egress} unencrypted")
            _vpn_block(result, path, idx, s, stmt, v)


def _vpn_block(result, path, idx, step, statement, v):
    hop = path.hops[idx]
    path.hops = path.hops[:idx + 1]
    hop.decision = 'drop'
    hop.detail = statement
    hop.evidence = list(dict.fromkeys(hop.evidence + v['evidence']))
    path.status = Verdict.BLOCKED
    path.reason = statement
    result.vpn_relations.append({'role': 'selector-mismatch', 'path': path.id, 'hop': idx, 'device': step.device, 'vpn': v['id'],
                                 'statement': statement, 'classification': {'selector': 'configured', 'translation': 'derived'}})


def _vpn_tail(result, path, step, v):
    """The traffic is encrypted: past the peer nothing is managed (AC75), and a tunnel proves nothing end to end (AC76)."""
    peers = ', '.join(v['peers']) or 'a dynamic peer'
    last = path.hops[-1]
    tail = (f"encrypted by {v['id']} on {step.device} to VPN peer {peers}; the remote network is not managed, "
            f"so {step.device} is the last verified hop")
    if last.decision == 'unmanaged':
        last.detail = tail
        path.reason = tail
    elif last.decision == 'deliver' and last.device == step.device and last.egress == step.egress:
        # A route to the tunnel interface makes the remote host look attached; it is not.
        last.decision = 'vpn'
        last.detail = tail
        path.status = Verdict.INDETERMINATE
        path.reason = tail
    state = v['state']
    result.limitations.append(f"{v['id']} on {step.device} is {state}: an established IPsec tunnel shows that the peers negotiated; "
                              'it is not proof that the remote network delivers this traffic')
    if state not in ('up-active', 'up-idle'):
        result.hypotheses.append({'statement': f"the VPN to {peers} ({v['id']}) is {state}; the first packet starts negotiation, and traffic is dropped if it fails",
                                  'needs': 'IKE and IPsec state from the device (show crypto session detail), or the peer', 'evidence': v['evidence']})


def _check_reverse(result, fwd, rp, steps, request, verdict):
    """AC67: the reply must be translated back so the client sees the address it sent to."""
    if rp.status is not Verdict.ALLOWED or not steps or not steps[-1].packet_out:
        return verdict
    got = steps[-1].packet_out
    nat_devs = sorted({t['device'] for t in result.transformations if t.get('path') == fwd.id and t.get('kind') not in ('exempt', 'no-translation')})
    if not nat_devs:
        return verdict
    problems = []
    if got.get('src') != request.destination.address:
        problems.append(f"the reply reaches {request.source.address} from {got.get('src')}, not from {request.destination.address}, the address the client used")
    if got.get('dst') != request.source.address and not request.source.is_network:
        problems.append(f"the reply is addressed to {got.get('dst')}, not {request.source.address}")
    if problems:
        missing = [d for d in nat_devs if d not in [h.device for h in rp.hops]]
        result.root_causes.append({'device': (missing or nat_devs)[0], 'path': rp.id,
                                   'statement': 'return path: reverse translation not applied: ' + '; '.join(problems)
                                                + (f"; the reply does not pass through {', '.join(missing)}, which translated the forward packet" if missing else ''),
                                   'evidence': [e for t in result.transformations if t.get('path') == fwd.id for e in t.get('evidence', [])]})
        rp.status = Verdict.BLOCKED
        rp.reason = 'reverse translation not applied'
        return Verdict.BLOCKED
    return verdict


def _cite_lookups(result, items, now_ms, max_age_ms):
    """A targeted fact supplements an analysis but never enters the route walk."""
    request = result.request
    if not isinstance(items, list) or len(items) > 64 or request.destination.is_network:
        return
    observations, conflicts, gaps, invalid = {}, set(), set(), set()
    for item in items:
        entry, gap = route_evidence.validate_lookup(
            item, tenant=request.tenant, device=request.source.device, vrf=request.vrf or 'default',
            destination=request.destination.address, now_ms=now_ms, max_age_ms=max_age_ms)
        if gap:
            gaps.add(gap)
            operation = item['context'].get('invocation')
            if isinstance(operation, str):
                invalid.add(operation)
        if entry:
            key = entry['context']['invocation']
            if key in observations and observations[key] != entry:
                conflicts.add(key)
            observations[key] = entry
    conflicts.update(invalid.intersection(observations))
    if conflicts:
        gaps.add('conflicting')
    for gap in sorted(gaps):
        result.limitations.append(f'Targeted route observation excluded ({gap}).')
    counter = [len(result.evidence)]
    for key, entry in observations.items():
        if key in conflicts:
            continue
        if len(result.route_lookups) >= 16:  # Replay consumes no new device query budget.
            result.limitations.append('Targeted lookup display budget reached.')
            break
        ctx = entry['context']
        when = ctx['observed_ms']
        device = ctx['device']
        ev = _ev(result, counter, EvidenceClass.OPERATIONAL, device, 'pyats-route-lookup',
                 ctx['command'], f"{entry['prefix']} via {len(entry['paths'])} path(s), {entry['quality']}",
                 when, when, platform=ctx['platform'], vrf=ctx['vrf'], tenant=ctx['tenant'],
                 route=entry['prefix'], artifact=key)
        result.route_lookups.append(dict(entry, evidence_id=ev))
        result.fingerprints['lookup:' + key] = {'sha256': _fingerprint(entry), 'collected_ms': when}
    if not result.route_lookups:
        return
    result.integrations = sorted(set(result.integrations) | {'pyats-route-lookup'})
    result.limitations.extend(route_evidence.LIMITATIONS)
    result.hypotheses.append({'statement': 'A targeted route alone cannot establish a working path.',
                              'needs': 'Verify next-hop ownership, applicable policy, NAT and the return path.'})
    if result.explanation == 'No usable evidence for this request.':
        result.scope = Scope.OPERATIONAL
        result.explanation = 'A targeted route was observed. End-to-end communication remains indeterminate.'


def analyze(request, snapshot, *, max_age_ms=STALE_DEFAULT_MS, now_ms=None, mode='snapshot', budget=None):
    snapshot, gaps = platforms.prepare(snapshot, request.tenant)
    result = _analyze(request, snapshot, max_age_ms=max_age_ms, now_ms=now_ms, mode=mode, budget=budget)
    if 'route_lookups' in snapshot:
        _cite_lookups(result, snapshot['route_lookups'], now_ms if now_ms is not None else result.created_ms, max_age_ms)
    return platforms.report(result, gaps)


def _analyze(request, snapshot, *, max_age_ms, now_ms, mode, budget):
    now_ms = now_ms or int(time.time() * 1000)
    result = AnalysisResult(request, mode)
    if budget is not None:
        budget.charge_tool()
        result.budget = budget
    counter = [0]
    devices, configs, failures, vips = build(snapshot, result, counter, request.tenant)
    identity = _identity(result, counter, snapshot.get('ise'), request, devices)
    fmc = _fmc_load(result, counter, snapshot.get('fmc'), devices)
    fabric = _fabric(result, counter, snapshot.get('aci'), request)
    result.integrations = sorted({e.source for e in result.evidence})
    result.limitations.extend(failures)
    stale = [e for e in result.evidence if e.age_ms(now_ms) > max_age_ms]
    if stale:
        result.limitations.append(f'{len(stale)} evidence item(s) are older than {max_age_ms // 60000} minutes; refresh before acting')
    cne = _configured_not_effective(devices, configs, result, counter)
    vpns = _vpn_inventory(result, devices, configs)
    if not devices and fabric is not None:
        return _fabric_only(result, fabric, stale, now_ms, max_age_ms)
    if not devices:
        result.explanation = 'No usable evidence for this request.'
        result.limitations.append('no managed device evidence available')
        return result

    ha_groups = _ha_groups(result, counter, devices, configs)
    sources = locate(devices, request.source, request.vrf)
    if request.source.device:
        declared = [s for s in sources if s[0] == request.source.device]
        if not declared and request.source.device in devices:
            declared = [(request.source.device, request.vrf or 'default', 'declared')]
        sources = declared
    owned = [s for s in sources if s[2] in ('owned', 'declared')]
    if request.vrf is None and len({s[1] for s in owned or sources}) > 1:
        raise Clarification('vrf', f'{request.source.address} is attached in several routing domains. Which VRF applies?',
                            sorted({f'{s[0]}:{s[1]}' for s in owned or sources}))
    if owned:
        sources = owned[:1]
    elif len({s[0] for s in sources}) > 1 and _ha_first_hop(result, ha_groups, sources, request) is not None:
        sources = _ha_first_hop(result, ha_groups, sources, request)
    elif len({s[0] for s in sources}) > 1:
        raise Clarification('source_device', f'{request.source.address} is on a network attached to several devices. '
                            'Which one is its gateway (first hop)?', sorted({s[0] for s in sources}))
    if not sources:
        # AC71: a source behind a VPN enters at the device whose VPN reaches it.
        entry = [v for v in vpns if any(ipaddress.ip_network(request.source.address, strict=False).subnet_of(ipaddress.ip_network(p))
                                        for p in v['remote_prefixes'] if p != '0.0.0.0/0')]
        if len(entry) == 1:
            v = entry[0]
            sources = [(v['device'], v['vrf'], 'vpn')]
            result.vpn_relations.append({'role': 'remote-source', 'device': v['device'], 'vpn': _vpn_name(v), 'peers': v['peers'],
                                         'statement': f"{request.source.address} is a remote network of {_vpn_name(v)} on {v['device']}; "
                                                      f"traffic from it arrives decrypted from {', '.join(v['peers']) or 'a dynamic peer'}",
                                         'classification': 'inferred'})
            result.limitations.append(f"the source network is behind a VPN and is not managed; {v['device']} is the first verified hop")
        elif len(entry) > 1:
            raise Clarification('vpn', f'{request.source.address} is a remote network of several VPNs. Which one applies?',
                                sorted(f"{v['device']}:{_vpn_name(v)}" for v in entry))
    if not sources:
        result.explanation = f'The source {request.source.address} is not attached to any managed device in the evidence.'
        result.limitations.append('source network not found in authorized evidence; first-hop device unknown')
        result.hypotheses.append({'statement': 'the source is behind an unmanaged or undiscovered segment',
                                  'needs': 'the first-hop device or a discovery of the source network'})
        return result

    start, start_vrf, how = sources[0]
    first_ingress = None if how == 'owned' else (next(v['interface'] for v in vpns if v['device'] == start and how == 'vpn')
                                                  if how == 'vpn' else attached_interface(devices[start], request.source.address, start_vrf))
    # Load-balanced destination: two legs (AC32/AC33).
    vip = _pick_vip(vips.get((request.destination.address, start_vrf)) or vips.get((request.destination.address, 'default')), request)
    unevaluated = [f for f in failures if ': NX-OS evidence excluded' in f]
    nat = _asa.CombinedNat(_nat.IosNat(devices, configs, {n: (c or {}).get('nat_table', []) for n, c in configs.items() if (c or {}).get('platform') != 'asa'}),
                           _asa.AsaNat(devices, configs))
    up = lambda d, i: (d.interfaces.get(i) or {}).get('up', True) if not i.startswith(('self:', 'vip:')) else True  # noqa: E731
    pol = _pbr.IosPbr(devices, configs, up)
    forward_paths = walk(devices, start, start_vrf, request.destination.address, interface_up=up, nat=nat,
                         packet=_forward_state(request), first_ingress=first_ingress, pbr=pol)
    steps_of = {}
    for n, steps in enumerate(forward_paths, 1):
        path = Path(f'forward-{n}', 'forward', _hops(steps), _status(steps), steps[-1].detail)
        result.paths.append(path)
        steps_of[path.id] = steps
        unevaluated += _path_features(devices, configs, steps)
        _record_nat(result, devices, path, steps, request)
        _record_routing_policy(result, devices, path, steps)
        _vpn_on_path(result, devices, configs, vpns, path, steps, request)
        _apply_policy(result, path, _identity_checks(identity.get('source'), steps, False if request.protocol == 'tcp' else None)
                      + _path_policy(devices, configs, steps, False if request.protocol == 'tcp' else None,
                                     first_ingress=first_ingress, originated=how == 'owned'), request)

    tracer_differs = _asa_tracer(result, counter, devices, configs, steps_of, request)
    fmc_differs = _fmc_compare(result, fmc, devices, configs, steps_of, request)
    if vip is None:
        entry = vips.get((request.destination.address, start_vrf)) or vips.get((request.destination.address, 'default'))
        if isinstance(entry, list) and entry:
            devices[entry[0][0]].ns_vip_miss = ', '.join(f"{v['name']} {v['protocol']}/{v['port'] or '*'}" for _, v in entry)
    _self_ip_policy(result, devices, request)
    _ha_on_paths(result, ha_groups, steps_of)
    failover_differs = _ha_failover(result, counter, devices, configs, ha_groups, request, nat, up, pol)
    fwd = [p.status for p in result.paths if p.direction == 'forward']
    verdict = Verdict.INDETERMINATE
    if fwd and all(s is Verdict.ALLOWED for s in fwd):
        verdict = Verdict.ALLOWED
    elif fwd and all(s is Verdict.BLOCKED for s in fwd):
        verdict = Verdict.BLOCKED
    elif fwd and Verdict.BLOCKED not in fwd and all(s in (Verdict.ALLOWED, Verdict.CONDITIONAL) for s in fwd):
        verdict = Verdict.CONDITIONAL
    elif Verdict.ALLOWED in fwd and Verdict.BLOCKED in fwd:
        verdict = Verdict.CONDITIONAL
        result.contributing.append({'statement': 'equal-cost or alternative paths have different outcomes',
                                    'paths': [p.id for p in result.paths if p.direction == 'forward']})

    for p in result.paths:
        last = p.hops[-1]
        if p.status is Verdict.BLOCKED:
            cause = {'device': last.device, 'vrf': last.vrf, 'statement': last.detail, 'evidence': last.evidence, 'path': p.id}
            by_ise = next((c for c in p.policy if c['decision'] == 'deny' and c.get('source') == 'ise'), None)
            if by_ise is not None:
                # The downloadable ACL is enforced by the access device on the endpoint's port, not by the router.
                cause.update(device=by_ise['device'], vrf=None, identity=by_ise['identity_of'])
            hint = [f for f in cne if f['device'] == last.device and request.destination.host in ipaddress.ip_network(f['prefix'])]
            if hint:
                cause['related_configuration'] = hint
            result.root_causes.append(cause)
        elif last.decision == 'unmanaged':
            prev = p.hops[-2] if len(p.hops) > 1 else last
            result.limitations.append(f'{p.id}: forwarding leaves managed evidence at next hop {last.device}; last verified hop is {prev.device} ({prev.egress})')
    # Destination inside a configured-but-not-effective network: traffic follows another route.
    for f in cne:
        if request.destination.host in ipaddress.ip_network(f['prefix']) and f['route_kind'] == 'connected':
            result.contributing.append({'statement': f"{f['prefix']} is configured on {f['device']} {f['interface']} but {f['reason']}; "
                                                     'traffic to it follows the routing table instead', 'evidence': f['evidence']})
            result.remediation.append({'kind': 'advisory', 'device': f['device'],
                                       'action': f"If {f['prefix']} should be reachable through {f['interface']}, confirm the intent and bring the interface up; this analysis changes nothing",
                                       'evidence': f['evidence']})

    if failover_differs and verdict is Verdict.ALLOWED:
        verdict = Verdict.CONDITIONAL
    if (tracer_differs or fmc_differs) and verdict in (Verdict.ALLOWED, Verdict.BLOCKED):
        verdict = Verdict.CONDITIONAL
    for n in sorted({h.device for p in result.paths for h in p.hops if h.device in devices}):
        dev = devices[n]
        if dev.platform == 'asa' and getattr(dev, 'failover', None) == 'standby':
            result.ha.append({'kind': 'asa-failover', 'device': n, 'state': 'standby', 'evidence': [dev.evidence_ids.get('ha')],
                              'statement': f'{n} is the STANDBY failover unit; its active peer passes the traffic with the same '
                                           'configuration, and that peer is not in the evidence'})
    if vip is not None and getattr(devices.get(vip[0]), 'failover', None) not in (None, 'active'):
        state = devices[vip[0]].failover
        result.ha.append({'kind': f'{devices[vip[0]].platform}-failover', 'device': vip[0], 'state': state, 'virtual': vip[1]['name'],
                          'evidence': [devices[vip[0]].evidence_ids.get('ha')],
                          'statement': f"{vip[0]} is {state.upper()}: it does not serve virtual server {vip[1]['name']} now; "
                                       'its active peer does, and that peer is not in the evidence'})
        result.limitations.append(f"{vip[0]} is {state.upper()}; the virtual server is served by its active peer, which is not in the evidence")
        if verdict is Verdict.ALLOWED:
            verdict = Verdict.CONDITIONAL
    if vip is not None:
        _legs(result, devices, configs, request, vip, start, start_vrf, unevaluated)
        legs = [l['status'] for l in result.legs]
        if result.paths and verdict is Verdict.ALLOWED:
            if legs[0] == Verdict.BLOCKED.value:
                verdict = Verdict.BLOCKED                          # the virtual server itself refuses (disabled): spec 274
            elif all(s == Verdict.BLOCKED.value for s in legs[1:]) and len(legs) > 1:
                verdict = Verdict.BLOCKED
            elif any(s != Verdict.ALLOWED.value for s in legs[1:]) or len(legs) == 1:
                verdict = Verdict.CONDITIONAL

    # Return path from where the forward path ended.
    for p in [p for p in result.paths if p.direction == 'forward' and p.status is Verdict.ALLOWED][:4]:
        end = p.hops[-1].device
        if end not in devices:
            continue
        last = (steps_of.get(p.id) or [None])[-1]
        final = (last.packet_out if last is not None and last.packet_out else None) or {'src': request.source.address, 'dst': request.destination.address,
                                                                                         **_forward_state(request)}
        if final.get('src_unknown') or final.get('src_range'):
            result.limitations.append(f"{p.id}: the source is translated to {'an unknown address' if final.get('src_unknown') else 'one address of ' + final['src']}; "
                                      'the return path is computed to the first address only' if final.get('src_range') else
                                      f"{p.id}: the source after translation is not known; the return path is not computed")
            if final.get('src_unknown'):
                if verdict is Verdict.ALLOWED:
                    verdict = Verdict.CONDITIONAL
                continue
        reply_to = final['src'].split('-')[0]
        reply = {'src': final['dst'], 'protocol': final.get('protocol'), 'sport': final.get('dport'), 'dport': final.get('sport')}
        ret = walk(devices, end, p.hops[-1].vrf or 'default', reply_to, interface_up=up, nat=nat, packet=reply,
                   first_ingress=None, pbr=pol)
        dest_owned = devices[end].owns(final['dst'], p.hops[-1].vrf) is not None
        ret_ingress = None if dest_owned else (p.hops[-1].egress or attached_interface(devices[end], final['dst'], p.hops[-1].vrf))
        if ret_ingress:
            ret = walk(devices, end, p.hops[-1].vrf or 'default', reply_to, interface_up=up, nat=nat, packet=reply,
                       first_ingress=ret_ingress, pbr=pol)
        for n, steps in enumerate(ret, 1):
            rp = Path(f'return-{p.id.split("-")[1]}-{n}', 'return', _hops(steps), _status(steps), steps[-1].detail)
            result.paths.append(rp)
            steps_of[rp.id] = steps
            unevaluated += _path_features(devices, configs, steps)
            _record_nat(result, devices, rp, steps, request)
            _record_routing_policy(result, devices, rp, steps)
            _apply_policy(result, rp, (_identity_checks(identity.get('destination'), steps, True if request.protocol == 'tcp' else None)
                                       if not dest_owned else [])
                          + _path_policy(devices, configs, steps, True if request.protocol == 'tcp' else None,
                                         first_ingress=ret_ingress, originated=dest_owned,
                                         inspected={c['device'] for c in p.policy if (c.get('kind') == 'zone' and c.get('action') == 'inspect')
                                                    or (c.get('kind') == 'asa' and c['decision'] == 'permit')}),
                          request, direction_label='return')
            verdict = _check_reverse(result, p, rp, steps, request, verdict)
            if rp.status not in (Verdict.ALLOWED, Verdict.BLOCKED) and verdict is Verdict.ALLOWED:
                verdict = Verdict.CONDITIONAL
            fwd_devs = [h.device for h in p.hops if h.decision != 'unmanaged']
            ret_devs = [h.device for h in rp.hops if h.decision != 'unmanaged']
            if set(fwd_devs) != set(ret_devs) and rp.status is Verdict.ALLOWED:
                result.contributing.append({'statement': f'asymmetric routing: forward through {fwd_devs}, return through {ret_devs}; '
                                                         'a stateful device on one direction only would drop the return traffic', 'paths': [p.id, rp.id]})
                if verdict is Verdict.ALLOWED:
                    verdict = Verdict.CONDITIONAL
            if rp.status is Verdict.BLOCKED:
                by_ise = next((c for c in rp.policy if c['decision'] == 'deny' and c.get('source') == 'ise'), None)
                result.root_causes.append({'device': by_ise['device'] if by_ise else rp.hops[-1].device,
                                           'statement': 'return path: ' + rp.hops[-1].detail,
                                           'evidence': rp.hops[-1].evidence, 'path': rp.id,
                                           **({'identity': by_ise['identity_of']} if by_ise else {})})
                verdict = Verdict.BLOCKED
        if devices[end].owns(request.destination.address, p.hops[-1].vrf) is None and vip is None:
            result.limitations.append(f'the destination host is not managed; its own default gateway is assumed to be {end} for the return path')

    if fabric is not None:
        verdict = _fabric_merge(result, fabric, verdict)
    unevaluated = sorted(set(unevaluated))
    if unevaluated:
        result.limitations.extend(f'not evaluated in this release: {u}' for u in unevaluated)
        if verdict is Verdict.ALLOWED:
            verdict = Verdict.CONDITIONAL
            result.hypotheses.append({'statement': 'security policy or address translation on the path may change the outcome',
                                      'needs': unevaluated})
    if stale and verdict in (Verdict.ALLOWED, Verdict.BLOCKED):
        # AC81: stale evidence never yields a confirmed root cause or verdict.
        result.hypotheses.extend({'statement': c['statement'], 'needs': 'fresh evidence'} for c in result.root_causes)
        result.root_causes = []
        verdict = Verdict.INDETERMINATE
    if any(e.classification is EvidenceClass.OPERATIONAL for e in result.evidence):
        result.scope = Scope.OPERATIONAL
    _topology(result, counter, devices, configs, steps_of)            # AC12/AC13
    _remediation.recommend(result, devices, request, steps_of)        # AC59/AC60: confirmed routing causes only
    _vpn_scope(result)                                                # AC74
    result.verdict = verdict
    if verdict is Verdict.ALLOWED:
        result.limitations.append('ALLOWED covers routing, forwarding and the policies evaluated here; it does not prove that a '
                                  'service is listening or that the application works')
    result.explanation = _explain(result)
    return result


def _fabric(result, counter, aci, request):
    """ACI policy between the endpoints (spec 272, AC29). Returns the fabric finding, or None when neither endpoint
    is in the fabric's evidence."""
    if not aci:
        return None
    fab = _aci.Fabric(aci.get('classes'))
    name, collected, src = aci.get('name', 'APIC'), aci.get('collected_ms'), aci.get('source', 'apic-rest')
    if request.source.is_network or request.destination.is_network:
        result.limitations.append('ACI policy is evaluated between host addresses; a network endpoint is not classified into EPGs')
        return None
    vrfs = lambda epgs: {fab.epgs[e]['vrf'] for e in epgs} or None   # noqa: E731
    s_how, s_epgs = fab.classify(request.source.address)
    d_how, d_epgs = fab.classify(request.destination.address, vrfs(s_epgs) if s_how == 'endpoint' else None)
    if s_how != 'endpoint' and d_epgs:
        # An external or subnet classification is made in the VRF of the other endpoint.
        s_how, s_epgs = fab.classify(request.source.address, vrfs(d_epgs))
        if d_how != 'endpoint' and s_epgs:
            d_how, d_epgs = fab.classify(request.destination.address, vrfs(s_epgs))
    if s_how == 'unknown' and d_how == 'unknown':
        return None
    ev = [_ev(result, counter, EvidenceClass.CONFIGURATION, name, src, 'GET class fvTenant, fvCtx, fvBD, fvAEPg, l3extInstP, vzBrCP, vzSubj, vzFilter, vzEntry ...',
              f"{len(fab.epgs)} EPGs (including external), {len(fab.contracts)} contracts, {len(fab.vrfs)} VRFs", collected, collected,
              platform='aci', version=aci.get('version')),
          _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, 'GET class fvCEp, fvIp',
              f"{len(fab.endpoints)} learned endpoint address(es)", collected, collected, platform='aci', version=aci.get('version'))]
    if fab.missing:
        result.limitations.append('ACI classes not collected: ' + ', '.join(fab.missing) + '; fabric decisions that need them are undecided')
    if fab.esg:
        result.limitations.append('the fabric has endpoint security groups (ESGs); ESG selectors and contracts are not evaluated in this release')
    sp, dp = request.source_ports, request.destination_ports
    one = lambda p: p.low if p and p.low == p.high else None   # noqa: E731
    fam = request.source.family
    pkt = {'family': fam, 'protocol': request.protocol, 'sport': one(sp), 'dport': one(dp), 'established': False, 'client': 'src'}
    reply = {'family': fam, 'protocol': request.protocol, 'sport': one(dp), 'dport': one(sp), 'established': True, 'client': 'dst'}
    pairs = [(a, b) for a in s_epgs for b in d_epgs][:16]
    out = {'source': {'address': request.source.address, 'classified_by': s_how, 'epgs': s_epgs, 'path': fab.paths.get(request.source.address)},
           'destination': {'address': request.destination.address, 'classified_by': d_how, 'epgs': d_epgs, 'path': fab.paths.get(request.destination.address)},
           'evidence': [e for e in ev], 'pairs': [],
           'client_port_assumed': None if one(sp) is not None else f'{_aci.EPHEMERAL[0]}-{_aci.EPHEMERAL[1]}'}
    for a, b in pairs:
        d = fab.decide(a, b, pkt)
        r = fab.decide(b, a, reply) if d['decision'] == 'permit' else None
        out['pairs'].append({'source_epg': a, 'destination_epg': b, 'vrf': fab.epgs[a]['vrf'],
                             'enforcement': 'unenforced' if not (fab.vrfs.get(fab.epgs[a]['vrf']) or {}).get('enforced', True) else 'enforced',
                             **d, 'reply': r})
    decisions = {(p['decision'], (p['reply'] or {}).get('decision')) for p in out['pairs']}
    if not out['pairs']:
        out['decision'] = 'unknown'
        out['basis'] = (f"{'the source' if not s_epgs else 'the destination'} is not classified into an EPG "
                        '(not a learned endpoint, bridge-domain subnet or external EPG subnet in the evidence)')
    elif len(decisions) == 1:
        p0 = out['pairs'][0]
        out['decision'] = 'deny' if p0['decision'] == 'permit' and p0['reply'] and p0['reply']['decision'] == 'deny' else \
            p0['decision'] if p0['decision'] != 'permit' else ('permit' if p0['reply']['decision'] == 'permit' else 'unknown')
        out['basis'] = p0['basis'] if out['decision'] == p0['decision'] else ('the reply ' + p0['reply']['basis'])
        out['reply_blocked'] = p0['decision'] == 'permit' and (p0['reply'] or {}).get('decision') == 'deny'
    else:
        out['decision'] = 'unknown'
        out['basis'] = 'the candidate EPGs for these addresses have different outcomes'
    result.fabric.append(out)
    return out


def _fabric_text(f):
    p = f['pairs'][0] if f['pairs'] else {}
    epg = lambda dn: dn.replace('uni/', '') if dn else '?'   # noqa: E731
    return (f"ACI fabric: {epg(p.get('source_epg'))} -> {epg(p.get('destination_epg'))}: " if p else 'ACI fabric: ') + f['basis']


def _fabric_only(result, f, stale, now_ms, max_age_ms):
    """An answer from the fabric's policy alone, when no device evidence covers the flow."""
    vrf = (f['pairs'][0]['vrf'] if f['pairs'] else None)
    decision = {'permit': 'forward', 'deny': 'drop'}.get(f['decision'], 'unknown')
    hops = [Hop(f"leaf {_leaf(f['source']['path'])}" if f['source']['path'] else 'ACI fabric', vrf, decision, _fabric_text(f), f['evidence'])]
    if f['decision'] == 'permit':
        hops.append(Hop(f"leaf {_leaf(f['destination']['path'])}" if f['destination']['path'] else 'ACI fabric', vrf, 'deliver',
                        f"{f['destination']['address']} ({f['destination']['classified_by']})", f['evidence']))
    status = {'permit': Verdict.ALLOWED, 'deny': Verdict.BLOCKED}.get(f['decision'], Verdict.CONDITIONAL)
    if status is Verdict.ALLOWED and 'external' not in (f['source']['classified_by'], f['destination']['classified_by']) \
            and (f['source']['classified_by'] != 'endpoint' or f['destination']['classified_by'] != 'endpoint'):
        status = Verdict.CONDITIONAL
        result.hypotheses.append({'statement': 'an endpoint is classified from a subnet, not from a learned endpoint; the EPG it is actually in may differ',
                                  'needs': 'the endpoint learned in the fabric (fvCEp)'})
    path = Path('fabric-1', 'forward', hops, status, _fabric_text(f))
    path.policy = [dict(kind='aci', decision=f['decision'], basis=f['basis'], evidence=f['evidence'])]
    result.paths.append(path)
    if f['decision'] == 'deny':
        result.root_causes.append({'device': 'ACI fabric', 'vrf': vrf, 'statement': _fabric_text(f), 'evidence': f['evidence'], 'path': 'fabric-1'})
        p = f['pairs'][0]
        result.remediation.append({'kind': 'advisory', 'device': 'ACI fabric', 'path': 'fabric-1', 'evidence': f['evidence'],
            'action': ('If replies are intended, the contract subject needs "reverse filter ports" (or a filter for the reply) so that the '
                       'provider\'s replies are permitted' if f.get('reply_blocked') else
                       f"If this traffic is intended, {p['destination_epg'].replace('uni/', '')} needs to provide (and "
                       f"{p['source_epg'].replace('uni/', '')} to consume) a contract whose filter permits it, within the contract's scope")
                      + '. Confirm the intent with the policy owner; this analysis changes nothing.'})
    elif f['decision'] == 'unknown':
        result.hypotheses.append({'statement': 'the ACI fabric may deny this traffic: ' + f['basis'],
                                  'needs': [u for p in f['pairs'] for u in p.get('undecided', [])] or 'the EPGs of the endpoints'})
    result.limitations.append('fabric forwarding (bridge-domain and L3Out routing, endpoint reachability) is inferred from the '
                              'policy model; the contracts are what is evaluated')
    if stale:
        result.hypotheses.extend({'statement': c['statement'], 'needs': 'fresh evidence'} for c in result.root_causes)
        result.root_causes = []
        status = Verdict.INDETERMINATE
    result.verdict = status
    result.integrations = sorted({e.source for e in result.evidence})
    result.scope = Scope.OPERATIONAL
    result.explanation = _explain(result)
    return result


def _leaf(path_dn):
    m = re.search(r'paths-(\d+)|protpaths-(\d+-\d+)', path_dn or '')
    return (m.group(1) or m.group(2)) if m else '?'


def _fabric_merge(result, f, verdict):
    """Fold the fabric decision into an analysis that also has device evidence."""
    if f['decision'] == 'deny':
        result.root_causes.append({'device': 'ACI fabric', 'vrf': None, 'statement': _fabric_text(f), 'evidence': f['evidence']})
        return Verdict.BLOCKED
    if f['decision'] == 'unknown' and verdict is Verdict.ALLOWED:
        result.hypotheses.append({'statement': 'the ACI fabric may deny this traffic: ' + f['basis'], 'needs': 'the EPGs and contracts'})
        return Verdict.CONDITIONAL
    result.contributing.append({'statement': _fabric_text(f), 'evidence': f['evidence']})
    return verdict


def _fmc_load(result, counter, fmc, devices):
    """FMC evidence (spec 271, AC28): the configured access policies and objects, and the deployment state."""
    if not fmc:
        return None
    name, collected, src = fmc.get('name', 'FMC'), fmc.get('collected_ms'), fmc.get('source', 'fmc-rest')
    pols = fmc.get('policies') or {}
    ev = {'policy': _ev(result, counter, EvidenceClass.CONFIGURATION, name, src, 'GET access policies, access rules, objects, device interfaces',
                        f"{len(pols)} access polic(ies), {sum(len(p['rules']) for p in pols.values())} rule(s), "
                        f"{len(fmc.get('objects') or {})} object(s) for {len(fmc.get('devices') or {})} device(s)",
                        collected, collected, platform='fmc', version=fmc.get('version'))}
    if fmc.get('pending') is not None:
        ev['deploy'] = _ev(result, counter, EvidenceClass.OPERATIONAL, name, src, 'GET deployment/deployabledevices',
                           (f"changes not deployed to: {', '.join(fmc['pending'])}" if fmc['pending'] else 'no device has changes waiting to be deployed'),
                           collected, collected, platform='fmc', version=fmc.get('version'))
    else:
        result.limitations.append('FMC deployment state was not collected; a configured-versus-deployed difference cannot be explained')
    for t in fmc.get('truncated') or []:
        result.limitations.append(f'FMC {t} was read only in part (page limit); configured decisions that need the rest are undecided')
    return dict(fmc, evidence=ev)


def _rule_label(name):
    m = re.search(r'\b(?:L4|L7) RULE:\s*(.+)$', name or '')
    return (m.group(1) if m else name or '').strip()


def _fmc_compare(result, fmc, devices, configs, steps_of, request):
    """For each FTD hop, the configured FMC decision beside the deployed (enforced) one (spec 271, AC28). Returns True
    when they differ although FMC reports nothing waiting to be deployed, or the deployment state is unknown."""
    if not fmc:
        return False
    inconsistent = False
    snort_noted = False
    for p in result.paths:
        steps = steps_of.get(p.id) or []
        for c in [c for c in p.policy if c.get('kind') == 'asa']:
            rec = (fmc.get('devices') or {}).get(c['device'])
            cfg = configs.get(c['device']) or {}
            if rec is None:
                if cfg.get('platform_variant') == 'ftd':
                    result.limitations.append(f"{c['device']} is an FTD that the FMC evidence does not list; its configured policy is not compared")
                continue
            pol = (fmc.get('policies') or {}).get((rec.get('access_policy') or {}).get('id'))
            ev = list(filter(None, [fmc['evidence'].get('policy'), fmc['evidence'].get('deploy')])) + c['evidence']
            entry = {'device': c['device'], 'path': p.id, 'access_policy': (rec.get('access_policy') or {}).get('name'), 'evidence': ev,
                     'deployment': 'unknown' if fmc.get('pending') is None else 'pending' if c['device'] in fmc['pending'] else 'deployed',
                     'deployed': {'decision': c['decision'], 'rule': _rule_label((c.get('entry') or {}).get('rule_name')) or (c.get('entry') or {}).get('text') or c.get('note'),
                                  'rule_id': (c.get('entry') or {}).get('rule_id')}}
            if pol is None:
                entry.update(status='undecided', configured=None, reason='the access policy assigned to the device was not collected')
                result.policy_deployment.append(entry)
                continue
            if c.get('action') == 'stateful-reply' or c.get('acl') in ('failover', 'management', '?'):
                continue
            st = steps[c['step']]
            out = st.packet_out or st.packet_in or {}
            real = dict(st.packet_in or {}, dst=out.get('dst'), dport=out.get('dport'))
            pkt = _nat.acl_packet(real, established=(True if p.direction == 'return' else False) if request.protocol == 'tcp' else None)
            zones = rec.get('zones') or {}
            conf = _fmc.evaluate(pol, fmc.get('objects') or {}, pkt, zones.get(c.get('ingress')), zones.get(c.get('egress')))
            entry['configured'] = conf
            if 'unknown' in (conf['decision'], c['decision']):
                entry['status'] = 'undecided'
            elif conf['decision'] == c['decision']:
                entry['status'] = 'same'
                entry['same_rule'] = _rule_label(entry['deployed']['rule']) == conf['rule'] or conf['default']
                result.contributing.append({'statement': f"{c['device']}: the configured FMC policy {entry['access_policy']} and the deployed policy agree "
                                                         f"({conf['decision']} by {conf['rule']})", 'evidence': ev})
            else:
                entry['status'] = 'differs'
                what = (f"{c['device']}: the configured FMC policy {entry['access_policy']} would {conf['decision']} this flow ({conf['rule']}), "
                        f"but the deployed policy enforces {c['decision']} ({entry['deployed']['rule']})")
                conflict = {'kind': 'fmc_configured_vs_deployed', 'device': c['device'], 'path': p.id, 'configured': conf['decision'],
                            'configured_rule': conf['rule'], 'deployed': c['decision'], 'deployed_rule': entry['deployed']['rule'],
                            'deployment': entry['deployment'], 'evidence': ev}
                if entry['deployment'] == 'pending':
                    conflict['explanation'] = 'FMC has changes for this device that are not deployed; the device enforces the deployed policy'
                    result.contributing.append({'statement': what + '; FMC has changes for this device that are not yet deployed', 'evidence': ev})
                    if conf['decision'] == 'permit':
                        result.remediation.append({'kind': 'advisory', 'device': c['device'], 'path': p.id, 'evidence': ev,
                            'action': f"The configured policy already allows this flow: review and deploy the pending FMC changes to {c['device']}. "
                                      'Confirm the intent with the policy owner; this analysis changes nothing.'})
                    else:
                        result.hypotheses.append({'statement': f"after the pending FMC deployment, {conf['rule']} on {c['device']} will deny this flow",
                                                  'needs': 'the deployment, or the policy owner\'s intent'})
                else:
                    inconsistent = True
                    conflict['explanation'] = ('FMC reports nothing waiting to be deployed, yet the deployed policy differs: an out-of-band change, '
                                               'a failed deployment or evidence from different times' if entry['deployment'] == 'deployed'
                                               else 'the deployment state was not collected, so the difference is not explained')
                    result.hypotheses.append({'statement': what, 'needs': 'the FMC deployment history and fresh evidence from the device'})
                result.conflicts.append(conflict)
            result.policy_deployment.append(entry)
            if c['decision'] == 'permit' and not (c.get('entry') or {}).get('trust') and not snort_noted:
                snort_noted = True
                result.limitations.append(f"{c['device']}: FTD allow rules pass traffic to Snort; intrusion, file and application inspection "
                                          'are not evaluated')
    return inconsistent


def _asa_tracer(result, counter, devices, configs, steps_of, request):
    """ASA packet-tracer as SIMULATION evidence for each ASA hop on the forward paths (spec 270, AC27). The command
    for each hop is recorded; when its output was collected it is compared with the analysis. Returns True when
    packet-tracer disagrees with the analysis."""
    differs = False
    seen = set()
    for pid, steps in steps_of.items():
        path = next(p for p in result.paths if p.id == pid)
        if path.direction != 'forward':
            continue
        for c in [c for c in path.policy if c.get('kind') == 'asa']:
            cfg = configs[c['device']]
            st = steps[c['step']]
            pin = st.packet_in or {}
            proto = request.protocol if request.protocol in ('tcp', 'udp', 'icmp') else None
            if proto is None or not c.get('ingress'):
                continue
            sp = pin.get('sport')
            dp = pin.get('dport')
            sport = sp[0] if sp and sp[0] == sp[1] else 1025
            dport = dp[0] if dp and dp[0] == dp[1] else None
            if proto != 'icmp' and dport is None:
                continue
            try:
                cmd = _asa.tracer_command(c['ingress'], proto, pin.get('src'), sport, pin.get('dst'), dport)
            except (_asa.AsaParseError, TypeError):
                continue
            if (c['device'], cmd) in seen:
                continue
            seen.add((c['device'], cmd))
            entry = {'device': c['device'], 'command': cmd, 'analysis': c['decision'], 'path': pid,
                     'source_port_assumed': None if sp and sp[0] == sp[1] else sport}
            text = cfg['tracer'].get(cmd)
            if text is None:
                entry['status'] = 'not_collected'
                result.device_simulations.append(entry)
                continue
            try:
                t = _asa.parse_packet_tracer(text)
            except _asa.AsaParseError as exc:
                entry.update(status='unreadable', reason=str(exc))
                result.device_simulations.append(entry)
                continue
            ev = _ev(result, counter, EvidenceClass.SIMULATION, c['device'], cfg['src'], cmd,
                     f"packet-tracer: {t['action'].upper()}" + (f" ({t['drop_reason']})" if t['drop_reason'] else '')
                     + (f", output interface {t['output']}" if t['output'] else ''), cfg['tracer_collected'], cfg['tracer_collected'],
                     platform='asa', version=cfg.get('version'))
            mine = {'permit': 'allow', 'deny': 'drop'}.get(c['decision'])
            entry.update(tracer=t['action'], drop_reason=t['drop_reason'], drop_phase=(t['drop_phase'] or {}).get('type'),
                         output_interface=t['output'], evidence=[ev])
            if mine is None:
                entry['status'] = 'analysis_undecided'
                result.hypotheses.append({'statement': f"packet-tracer on {c['device']} reports {t['action'].upper()} where the analysis is undecided",
                                          'needs': 'packet-tracer is a device simulation; confirm with the policy owner or a live test'})
            elif mine == t['action'] and (not t['output'] or not c.get('egress') or t['output'] == c['egress']):
                entry['status'] = 'agrees'
                result.contributing.append({'statement': f"packet-tracer on {c['device']} agrees: {t['action'].upper()}", 'evidence': [ev]})
            else:
                entry['status'] = 'disagrees'
                differs = True
                result.conflicts.append({'kind': 'packet_tracer_disagrees', 'device': c['device'], 'command': cmd,
                                         'analysis': c['decision'], 'tracer': t['action'], 'tracer_output_interface': t['output'],
                                         'analysis_egress': c.get('egress'), 'evidence': [ev] + c['evidence'],
                                         'explanation': 'the device simulation and the analysis differ; neither is assumed right'})
            result.device_simulations.append(entry)
    return differs


def _self_ip_policy(result, devices, request):
    """Traffic delivered to a BIG-IP self IP is subject to its port lockdown (a destination security policy)."""
    from . import f5 as f5mod
    for p in [p for p in result.paths if p.direction == 'forward' and p.status is Verdict.ALLOWED]:
        last = p.hops[-1]
        dev = devices.get(last.device)
        if dev is None or dev.platform not in ('bigip', 'netscaler'):
            continue
        if dev.platform == 'netscaler' and _ns_acl_on_arrival(result, p, dev, request):
            continue
        iface = dev.owns(request.destination.address, last.vrf)
        port = request.destination_ports.low if request.destination_ports else None
        if dev.platform == 'netscaler' and iface and iface.startswith('vip:') and getattr(dev, 'ns_vip_miss', None):
            last.decision, p.status = 'drop', Verdict.BLOCKED
            p.reason = (f"{last.device}: no virtual server on {request.destination.address} accepts {request.protocol}/{port} "
                        f"(configured there: {dev.ns_vip_miss})")
            last.detail = p.reason                                  # the blocked-path step makes it the root cause
            last.evidence = list(dict.fromkeys(last.evidence + [dev.evidence_ids.get('ltm')]))
            _adc_advice(result, dev.name, p.id, last.evidence,
                        f"no virtual server on {dev.name} accepts {request.protocol}/{port} at {request.destination.address}. If clients "
                        f"should reach a service on that port, define (or extend) a virtual server for it; otherwise use a port "
                        f"that is served ({dev.ns_vip_miss}). This analysis changes nothing.")
            continue
        if not iface or not iface.startswith('self:'):
            continue
        if dev.platform == 'netscaler':
            ok, why = _ns.ip_allows(dev.interfaces[iface], request.protocol, port)
            last.detail += f'; {why}'
            last.evidence = list(dict.fromkeys(last.evidence + [dev.evidence_ids.get('routes')]))
            if ok is False:
                last.decision, p.status, p.reason = 'drop', Verdict.BLOCKED, f'{last.device} {iface[5:]}: {why}'
                _adc_advice(result, dev.name, p.id, last.evidence,
                            f"{dev.name} {iface[5:]} does not accept {request.protocol}/{port} as management traffic. If this access "
                            "is intended, enable that service for the address (NetScaler IP settings) for the management stations "
                            "only; otherwise reach the service through a virtual server. This analysis changes nothing.")
            elif ok is None:
                result.limitations.append(f'{last.device}: {why}')
                p.status = Verdict.CONDITIONAL
            continue
        if request.destination_ports and request.destination_ports.low != request.destination_ports.high:
            result.limitations.append('port lockdown evaluated for the first port of the range only')
        ok, why = f5mod.self_allows(dev.interfaces[iface].get('allow_service'), getattr(dev, 'self_allow_defaults', None),
                                    request.protocol, port)
        ev = list(filter(None, [dev.evidence_ids.get('routes')]))
        last.evidence = list(dict.fromkeys(last.evidence + ev))
        last.detail += f'; {why}'
        if ok is False:
            last.decision = 'drop'
            p.status = Verdict.BLOCKED
            p.reason = f"{last.device} {iface[5:]}: {why}"
            _adc_advice(result, dev.name, p.id, last.evidence,
                        f"the self IP {iface[5:]} on {dev.name} refuses {request.protocol}/{port} by port lockdown. If this service must "
                        "be reached on the self IP, add it to the self IP's allowed services (Allow Custom) for that protocol and port "
                        "only; services for clients normally belong on a virtual server instead. This analysis changes nothing.")
        elif ok is None:
            result.limitations.append(f'{last.device}: {why}')
            result.hypotheses.append({'statement': f'{last.device} port lockdown may refuse {request.protocol}/{port}', 'needs': 'GET net/self-allow'})
            p.status = Verdict.CONDITIONAL


def _adc_advice(result, device, path_id, evidence, action):
    """Spec 279 (AC59/AC80): advisory remediation for a confirmed ADC drop; never applied."""
    if not any(x.get('device') == device and x.get('category') == 'adc' and x.get('action') == action for x in result.remediation):
        result.remediation.append({'kind': 'advisory', 'category': 'adc', 'device': device, 'path': path_id,
                                   'evidence': [e for e in evidence if e], 'action': action})


def _ns_acl_on_arrival(result, p, dev, request):
    """NetScaler extended ACLs filter every packet the appliance receives (spec 274). Returns True when they drop it."""
    if not getattr(dev, 'ns_acls', None):
        return False
    last = p.hops[-1]
    port = request.destination_ports.low if request.destination_ports else None
    sport = request.source_ports.low if request.source_ports and request.source_ports.low == request.source_ports.high else None
    r = _ns.acl_check(dev.ns_acls, {'src': request.source.address, 'dst': request.destination.address, 'protocol': request.protocol,
                                    'dport': port, 'sport': sport})
    ev = list(filter(None, [dev.evidence_ids.get('acl')]))
    check = {'kind': 'netscaler-acl', 'device': dev.name, 'decision': r['decision'], 'entry': r['entry'], 'evidence': ev,
             'undecided': r['undecided'], **({'configured': r['configured']} if r.get('configured') else {})}
    p.policy.append(check)
    last.evidence = list(dict.fromkeys(last.evidence + ev))
    if r.get('configured'):
        result.conflicts.append({'kind': 'netscaler_acl_not_applied', 'device': dev.name, 'applied': r['decision'],
                                 'configured': r['configured']['decision'], 'evidence': ev, 'explanation': r['configured']['note']})
        result.remediation.append({'kind': 'advisory', 'category': 'adc', 'device': dev.name, 'action': f"apply the configured ACLs on {dev.name} (`apply ns acls`) "
                                   f"after review; the configured entries would {r['configured']['decision']} this flow", 'needs': ['change approval']})
    if r['decision'] == 'deny':
        e = r['entry']
        last.decision, p.status = 'drop', Verdict.BLOCKED
        p.reason = f"{dev.name}: extended ACL {e['name']} (priority {e['priority']}) denies the flow"
        last.detail = p.reason                                      # the blocked-path step makes it the root cause
        result.remediation.append({'kind': 'advisory', 'category': 'adc', 'device': dev.name, 'action': f"review extended ACL {e['name']} on {dev.name}; add a higher-priority "
                                   f"ALLOW for {request.source.address} -> {request.destination.address} {request.protocol}/{port} if the flow is intended",
                                   'needs': ['change approval']})
        return True
    if r['decision'] == 'unknown':
        p.status = Verdict.CONDITIONAL if p.status is Verdict.ALLOWED else p.status
        result.hypotheses.append({'statement': f"{dev.name}: an extended ACL may match first and is not decided ({', '.join(x['name'] for x in r['undecided'])})",
                                  'needs': 'the ACL fields that are not evaluated (MAC, VLAN, interface, TTL, ICMP type, state)'})
    return False


def _legs(result, devices, configs, request, vip, start, start_vrf, unevaluated):
    bigip, v = vip
    vrf = _ctx(v)
    ev = list(filter(None, [devices[bigip].evidence_ids.get('ltm')]))
    front = [p for p in result.paths if p.direction == 'forward']
    fstatus = Verdict.ALLOWED if front and all(p.status is Verdict.ALLOWED for p in front) else \
              Verdict.BLOCKED if front and all(p.status is Verdict.BLOCKED for p in front) else Verdict.INDETERMINATE
    if not v['enabled']:
        fstatus = Verdict.BLOCKED
        result.root_causes.append({'device': bigip, 'statement': f"virtual server {v['name']} is disabled", 'evidence': ev})
    result.legs.append({'leg': 'client-to-vip', 'from': request.source.address, 'to': f"{v['address']}:{v['port'] or 'any'}",
                        'virtual': v['name'], 'status': fstatus.value, 'paths': [p.id for p in front]})
    if not v['pool']:
        result.limitations.append(f"virtual server {v['name']} has no default pool; backend selection is decided by an iRule or policy that is not evaluated")
        return
    snat = {'automap': 'source becomes a BIG-IP self IP (SNAT automap)', 'snat': f"source becomes an address of SNAT pool {v['snat_pool']}",
            'none': 'source address unchanged', 'snip': 'source becomes the NetScaler SNIP in the backend subnet (USIP off)',
            'netprofile': f"source becomes {v['snat_pool']} (net profile)",
            'mixed': 'source translation differs per member (USIP on some services)'}.get(v['snat'], f"source translation {v['snat']}")
    if v.get('content_switching'):
        cs = v['content_switching']
        result.limitations.append(f"content-switching virtual server {v['name']}: only its default target {cs['default_lbvserver'] or '(none)'} is followed; "
                                  f"policies {', '.join(cs['policies']) or '(none)'} are not evaluated")
        if cs['policies']:
            unevaluated.append(f"content-switching policies on {v['name']}")
    healthy = 0
    for m in v['members']:
        health = _f5.member_health(m, v['pool_monitor'])
        dst_port = m['port'] if v['translate_port'] else (request.destination_ports.low if request.destination_ports else 0)
        result.transformations.append({'device': bigip, 'rule': f"virtual {v['name']} -> pool {v['pool']}",
            'original': {'src': request.source.address, 'dst': v['address'], 'dst_port': str(request.destination_ports)},
            'translated': {'src': snat, 'dst': m['address'] if v['translate_address'] else v['address'], 'dst_port': dst_port},
            'evidence': ev})
        paths = walk(devices, bigip, vrf, m['address'])
        ids = []
        for n, steps in enumerate(paths, 1):
            pid = f"backend-{m['name']}-{n}"
            result.paths.append(Path(pid, f"leg:vip-to-backend:{m['name']}", _hops(steps), _status(steps), steps[-1].detail))
            ids.append(pid)
        route_ok = bool(paths) and all(_status(s) is Verdict.ALLOWED for s in paths)
        route_bad = bool(paths) and all(_status(s) is Verdict.BLOCKED for s in paths)
        if health in ('down', 'disabled') or route_bad:
            status = Verdict.BLOCKED
        elif health == 'up' and route_ok:
            status = Verdict.ALLOWED; healthy += 1
        else:
            status = Verdict.CONDITIONAL
        why = {'down': 'pool member is marked down by its health monitor', 'disabled': 'pool member is disabled',
               'unmonitored': 'pool member has no monitor result (unchecked); its availability is not known',
               'up': 'pool member is up'}[health]
        result.legs.append({'leg': 'vip-to-backend', 'member': m['name'], 'to': f"{m['address']}:{dst_port}", 'health': health,
                            'status': status.value, 'reason': why, 'paths': ids, 'evidence': ev})
    members = [l for l in result.legs if l['leg'] == 'vip-to-backend']
    if members and all(l['status'] == Verdict.BLOCKED.value for l in members):
        result.root_causes.append({'device': bigip, 'statement': f"no backend of pool {v['pool']} is available: " +
                                   '; '.join(f"{l['member']} {l['reason']}" for l in members), 'evidence': ev})
    if v['snat'] in ('none', 'mixed'):
        result.hypotheses.append({'statement': f"virtual {v['name']} does not translate the source; each backend must route return traffic for {request.source.address} back through {bigip}",
                                  'needs': 'backend routing evidence'})


def _explain(r):
    fw = [p for p in r.paths if p.direction == 'forward']
    lines = [f"Verdict {r.verdict.value} ({r.scope.value}) for {r.request.source.address} -> {r.request.destination.address} "
             f"{r.request.protocol}{'/' + str(r.request.destination_ports) if r.request.destination_ports else ''}."]
    for p in fw:
        lines.append(f"{p.id}: " + ' -> '.join(f"{h.device}[{h.decision}]" for h in p.hops) + f" ({p.reason})")
    for l in r.legs:
        lines.append(f"leg {l['leg']} {l.get('member', l.get('virtual', ''))}: {l['status']}" + (f" ({l['reason']})" if l.get('reason') else ''))
    for t in r.transformations:
        if t.get('kind') and t.get('order'):
            o, n = t['original'], t['translated']
            change = ', '.join(f"{k} {o.get(k)} -> {n.get(k)}" for k in ('src', 'dst', 'sport', 'dport') if o.get(k) != n.get(k)) or 'unchanged'
            lines.append(f"{t['path']} NAT on {t['device']} ({t['kind']}, {t['order']}): {change}" + (f" [{t['note']}]" if t.get('note') else ''))
    for x in r.identity:
        if x.get('session'):
            s = x['session']
            lines.append(f"identity ({x['role']} {x['address']}): user {s['user'] or 'unknown'} on {s['access_device']} {s['access_port'] or ''}, "
                         f"authorization {', '.join(s['authorization_profiles']) or 'none'}"
                         + (f", security group {s['security_group']}" if s['security_group'] else '')
                         + (f", downloadable ACL {s['downloadable_acl']}" if s['downloadable_acl'] else ''))
        else:
            lines.append(f"identity ({x['role']} {x['address']}): {x['statement']}")
    for x in r.ha:
        if x.get('roles'):
            lines.append(f"HA {x['kind'].upper()} group {x['group']} {x['vip']}: active {x['active'] or 'unknown'} ({x['classification']}); "
                         + '; '.join(x['roles']))
    for x in r.routing_policy:
        if x['kind'] == 'policy_routing':
            lines.append(f"{x['path']} policy routing on {x['device']} {x['interface']} (route-map {x['route_map']}"
                         + (f" {x['seq']}" if x.get('seq') is not None else '') + f"): {x['decision']}"
                         + (f" -> {x.get('next_hop') or x.get('egress') or x.get('lookup_vrf')}" if x['decision'] not in ('normal', 'unknown') else '')
                         + (f" [{x['note']}]" if x.get('note') else ''))
        else:
            lines.append(f"{x['path']} VRF change on {x['device']}: {x['from_vrf']} -> {x['to_vrf']} ({x['how']})")
    for c in r.root_causes:
        lines.append('root cause: ' + c['statement'])
    for c in r.contributing:
        lines.append('contributing: ' + c['statement'])
    for rec in r.remediation:
        if rec.get('category') == 'routing':
            lines.append('recommendation: ' + rec['action'] + (f" Needs: {'; '.join(rec['needs'])}." if rec['needs'] else ''))
    for l in r.limitations:
        lines.append('limitation: ' + l)
    return '\n'.join(lines)

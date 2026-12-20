# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""NetScaler (Citrix ADC) evidence: NITRO REST, read-only GETs of configuration resources (spec 274, AC34).

A NetScaler flow is two legs, like a BIG-IP one (AC32/AC33): client to the load-balancing virtual server, and the
NetScaler to each bound service or service-group member. NetScaler behavior encoded here:

* Traffic domain n is routing context 'td<n>' (0 is 'default').
* The NetScaler talks to backends from a SNIP in the backend's subnet (or the virtual server's net profile source
  IP), unless Use Source IP (USIP) is on globally or for the service, when the client address is kept and the
  backend must route replies back through the NetScaler.
* Redirection mode MAC (direct server return) does not translate the destination.
* Extended ACLs (nsacl) filter every packet the NetScaler receives, in priority order (lowest first); only entries
  the kernel has applied (`kernelstate APPLIED`) are in force; an unmatched packet is allowed (the NetScaler
  default). An entry that differs between configured and applied is reported, never assumed.
* SNIP and NSIP answer management protocols only when management access (and the protocol) is enabled.
* Content-switching virtual servers pick a load-balancing virtual server by policy; only the default target is
  followed, and the policies are a stated limitation.
"""

from __future__ import annotations

import ipaddress
import re

from .routing import Device, Route

# The only NITRO resources the collector may GET (under /nitro/v1/config/).
RESOURCES = ('nsversion', 'nsip', 'nsip6', 'route', 'route6', 'nsmode', 'netprofile', 'hanode', 'nsacl', 'lbvserver',
             'service', 'servicegroup', 'csvserver',
             'lbvserver_service_binding?bulkbindings=yes', 'lbvserver_servicegroup_binding?bulkbindings=yes',
             'servicegroup_servicegroupmember_binding?bulkbindings=yes', 'csvserver_lbvserver_binding?bulkbindings=yes',
             'csvserver_cspolicy_binding?bulkbindings=yes')
_SAFE = re.compile(r'^[a-z0-9_]+(\?bulkbindings=yes)?$')

TCP_TYPES = {'HTTP', 'SSL', 'TCP', 'SSL_BRIDGE', 'SSL_TCP', 'FTP', 'MYSQL', 'MSSQL', 'ORACLE', 'RDP', 'SMPP', 'LDAP',
             'SIP_SSL', 'SIP_TCP', 'DIAMETER', 'SSL_DIAMETER', 'MQTT', 'MQTT_TLS', 'HTTP_QUIC', 'PROXY', 'RTSP', 'DNS_TCP',
             'ADNS_TCP', 'SYSLOGTCP', 'SMPP', 'USER_TCP', 'USER_SSL_TCP', 'MONGO', 'MONGO_TLS'}
UDP_TYPES = {'UDP', 'DNS', 'RADIUS', 'SIP_UDP', 'SYSLOGUDP', 'RTSP', 'ADNS', 'DTLS', 'QUIC', 'QUIC_BRIDGE'}
MGMT = {('tcp', 22): 'ssh', ('tcp', 23): 'telnet', ('tcp', 80): 'gui', ('tcp', 443): 'gui', ('udp', 161): 'snmp',
        ('tcp', 3010): 'gui', ('tcp', 3008): 'gui'}


def allowed(resource):
    return resource in RESOURCES and bool(_SAFE.match(resource))


def _items(data, resource):
    v = (data.get(resource) or {})
    key = resource.split('?')[0]
    got = v.get(key, []) if isinstance(v, dict) else []
    return [got] if isinstance(got, dict) else list(got or [])


def _vrf(td):
    td = int(td or 0)
    return 'default' if not td else f'td{td}'


def _proto(servicetype):
    st = (servicetype or '').upper()
    return 'tcp' if st in TCP_TYPES else 'udp' if st in UDP_TYPES else 'any'


def _port(p, servicetype=None):
    if p in (None, '', '*'):
        return 0
    p = int(p)
    return 0 if p == 65535 and (servicetype or '').upper() == 'ANY' else p


def version(data):
    v = _items(data, 'nsversion')
    return v[0].get('version') if v else None


def device_from_nitro(name, data, tenant=None):
    """A routing Device from nsip/nsip6 and route/route6. Every NetScaler-owned address is a `self:` interface."""
    interfaces, ribs = {}, {}
    for rec in _items(data, 'nsip'):
        if (rec.get('state') or 'ENABLED').upper() != 'ENABLED':
            continue
        itf = ipaddress.ip_interface(f"{rec['ipaddress']}/{rec.get('netmask') or '255.255.255.255'}")
        _own(interfaces, ribs, rec, itf)
    for rec in _items(data, 'nsip6'):
        if (rec.get('state') or 'ENABLED').upper() != 'ENABLED' or str(rec.get('ipv6address', '')).lower().startswith('fe80'):
            continue
        _own(interfaces, ribs, rec, ipaddress.ip_interface(rec['ipv6address']))
    for r in _items(data, 'route') + _items(data, 'route6'):
        net = r.get('network')
        net = f"{net}/{r['netmask']}" if r.get('netmask') else net
        gw = r.get('gateway')
        if not net or (gw in (None, '', '0.0.0.0', '::') and str(r.get('routetype', '')).upper() not in ('STATIC', '')):
            continue
        if str(r.get('routetype', 'STATIC')).upper() in ('CONNECTED', 'DIRECT'):
            continue                                      # derived from the SNIPs, which are already connected routes
        nh = [{'ip': None, 'interface': 'Null0'}] if gw in ('NULLROUTE', 'null') else [{'ip': gw, 'interface': None}]
        ribs.setdefault(_vrf(r.get('td')), []).append(
            Route(ipaddress.ip_network(net, strict=False), 'static', 'S', int(r.get('distance') or 1), int(r.get('cost') or 0), nh))
    return Device(name, 'netscaler', tenant, ribs, interfaces)


def _own(interfaces, ribs, rec, itf):
    kind = (rec.get('type') or 'SNIP').upper()
    vrf = _vrf(rec.get('td'))
    iname = f"self:{kind.lower()}-{itf.ip}"
    interfaces[iname] = {'addresses': [str(itf)], 'vrf': vrf, 'up': True, 'ns_type': kind,
                         'mgmtaccess': (rec.get('mgmtaccess') or 'DISABLED').upper() == 'ENABLED',
                         'protocols': {p: (rec.get(p) or 'ENABLED').upper() == 'ENABLED' for p in ('ssh', 'telnet', 'gui', 'snmp')}}
    if kind in ('SNIP', 'NSIP', 'MIP'):
        ribs.setdefault(vrf, []).append(Route(itf.network, 'connected', 'C', 0, 0, [{'ip': None, 'interface': iname}]))
    ribs.setdefault(vrf, []).append(Route(ipaddress.ip_network(f'{itf.ip}/{itf.max_prefixlen}'), 'local', 'L', 0, 0,
                                          [{'ip': None, 'interface': iname}]))


def ip_allows(iface, protocol, port):
    """What an NSIP, SNIP or MIP answers. (allowed: bool|None, why)."""
    kind = iface.get('ns_type')
    svc = MGMT.get((protocol, port))
    if kind == 'VIP':
        return False, 'a VIP answers only the virtual servers configured on it, and none matches'
    if svc is None:
        return None, f'{kind} {protocol}/{port}: no management service on that port; another feature may listen'
    if kind == 'NSIP' or iface.get('mgmtaccess'):
        if iface.get('protocols', {}).get(svc, True):
            return True, f'{kind} management access allows {svc}'
        return False, f'{kind} has {svc} disabled'
    return False, f'{kind} management access is disabled, so {svc} is not answered'


def _health(svrstate, state='ENABLED'):
    st = (svrstate or '').upper()
    if (state or 'ENABLED').upper() == 'DISABLED' or st in ('OUT OF SERVICE', 'GOING OUT OF SERVICE'):
        return 'user-down'
    return {'UP': 'up', 'DOWN': 'down'}.get(st, 'unchecked')


def _usip_global(data):
    m = _items(data, 'nsmode')
    if not m:
        return None
    v = m[0].get('usip')
    if isinstance(v, bool):
        return v
    return str(v).upper() in ('TRUE', 'YES', 'ENABLED')


def virtuals(data):
    """Load-balancing virtual servers (and content-switching ones with a default target) in the BIG-IP virtual shape
    the engine analyzes. Each member carries its own source-translation mode."""
    usip_global = _usip_global(data)
    services = {s['name']: s for s in _items(data, 'service')}
    groups = {g['servicegroupname']: g for g in _items(data, 'servicegroup')}
    gmembers = {}
    for m in _items(data, 'servicegroup_servicegroupmember_binding?bulkbindings=yes'):
        gmembers.setdefault(m['servicegroupname'], []).append(m)
    profiles = {p['name']: p for p in _items(data, 'netprofile')}
    binds = {}
    for b in _items(data, 'lbvserver_service_binding?bulkbindings=yes'):
        binds.setdefault(b['name'], []).append(('service', b.get('servicename')))
    for b in _items(data, 'lbvserver_servicegroup_binding?bulkbindings=yes'):
        binds.setdefault(b['name'], []).append(('group', b.get('servicegroupname')))

    def usip_of(obj):
        u = (obj or {}).get('usip')
        if u in (None, ''):
            return usip_global
        return str(u).upper() == 'YES'

    lbs, out = {}, []
    for v in _items(data, 'lbvserver'):
        members = []
        for kind, ref in binds.get(v['name'], []):
            if kind == 'service' and ref in services:
                s = services[ref]
                members.append({'name': ref, 'address': s.get('ipaddress') or s.get('ip'), 'port': _port(s.get('port'), s.get('servicetype')),
                                'state': _health(s.get('svrstate')), 'session': None, 'monitor': None, 'usip': usip_of(s)})
            elif kind == 'group':
                g = groups.get(ref) or {}
                for m in gmembers.get(ref, []):
                    members.append({'name': f"{ref}:{m.get('ip')}:{m.get('port')}", 'address': m.get('ip'),
                                    'port': _port(m.get('port'), g.get('servicetype')), 'state': _health(m.get('svrstate'), m.get('state')),
                                    'session': None, 'monitor': None, 'usip': usip_of(g)})
        prof = profiles.get(v.get('netprofile')) if v.get('netprofile') else None
        rec = _vs(v, members, prof)
        lbs[v['name']] = rec
        if v.get('ipv46') and v.get('ipv46') not in ('0.0.0.0', '::'):
            out.append(rec)
    default = {b['name']: b.get('lbvserver') for b in _items(data, 'csvserver_lbvserver_binding?bulkbindings=yes')}
    policies = {}
    for b in _items(data, 'csvserver_cspolicy_binding?bulkbindings=yes'):
        policies.setdefault(b['name'], []).append(b.get('policyname'))
    for c in _items(data, 'csvserver'):
        target = lbs.get(default.get(c['name']))
        rec = _vs(c, (target or {}).get('members', []), profiles.get(c.get('netprofile')) if c.get('netprofile') else None)
        rec['pool'] = (target or {}).get('pool')
        rec['content_switching'] = {'default_lbvserver': default.get(c['name']), 'policies': policies.get(c['name'], [])}
        out.append(rec)
    return out


def _vs(v, members, prof):
    st = (v.get('curstate') or v.get('state') or 'UP').upper()
    usips = {m.get('usip') for m in members}
    snat = 'none' if usips == {True} else 'netprofile' if prof and prof.get('srcip') else 'snip' if usips <= {False} else 'mixed'
    return {'name': v['name'], 'address': v.get('ipv46'), 'route_domain': int(v.get('td') or 0), 'port': _port(v.get('port'), v.get('servicetype')),
            'protocol': _proto(v.get('servicetype')), 'servicetype': v.get('servicetype'),
            'enabled': st not in ('OUT OF SERVICE', 'DISABLED'), 'state': st,
            'pool': v['name'] if members else None, 'pool_monitor': None,
            'snat': snat, 'snat_pool': (prof or {}).get('srcip'),
            'translate_address': (v.get('m') or 'IP').upper() != 'MAC', 'translate_port': (v.get('m') or 'IP').upper() != 'MAC',
            'members': members, 'platform': 'netscaler'}


# ── extended ACLs ──

def _ip_match(val, op, addr):
    if not val:
        return True
    try:
        a = ipaddress.ip_address(addr)
        if '-' in val:
            lo, hi = (ipaddress.ip_address(x.strip()) for x in val.split('-', 1))
            hit = lo <= a <= hi
        else:
            hit = a in ipaddress.ip_network(val, strict=False)
    except ValueError:
        return None
    return hit if (op or '=') == '=' else (not hit) if op == '!=' else None


def _port_match(val, op, port):
    if not val:
        return True
    if port is None:
        return None
    lo, _, hi = str(val).partition('-')
    hit = int(lo) <= port <= int(hi or lo)
    return hit if (op or '=') == '=' else (not hit) if op == '!=' else None


def acls(data):
    """nsacl entries in priority order, each with whether the kernel applied it."""
    out = []
    for a in _items(data, 'nsacl'):
        out.append({'name': a.get('aclname'), 'action': (a.get('aclaction') or '').upper(), 'priority': int(a.get('priority') or 0),
                    'protocol': (a.get('protocol') or '').lower() or None, 'src': a.get('srcipval'), 'src_op': a.get('srcipop'),
                    'dst': a.get('destipval'), 'dst_op': a.get('destipop'), 'sport': a.get('srcportval'), 'sport_op': a.get('srcportop'),
                    'dport': a.get('destportval'), 'dport_op': a.get('destportop'),
                    'enabled': (a.get('state') or 'ENABLED').upper() == 'ENABLED',
                    'applied': (a.get('kernelstate') or 'APPLIED').upper() == 'APPLIED',
                    'unsupported': [k for k in ('srcmac', 'vlan', 'interface', 'ttl', 'icmptype', 'established', 'stateful')
                                    if a.get(k) not in (None, '', 'NO', 0, '0')]})
    return sorted(out, key=lambda e: e['priority'])


def _acl_decide(entries, pkt):
    maybe = []
    for e in entries:
        checks = [None if e['unsupported'] else True,
                  True if not e['protocol'] else (e['protocol'] == pkt['protocol']) if pkt['protocol'] else None,
                  _ip_match(e['src'], e['src_op'], pkt['src']), _ip_match(e['dst'], e['dst_op'], pkt['dst']),
                  _port_match(e['sport'], e['sport_op'], pkt.get('sport')), _port_match(e['dport'], e['dport_op'], pkt.get('dport'))]
        m = False if False in checks else None if None in checks else True
        if m is True:
            act = 'deny' if e['action'] == 'DENY' else 'permit'
            if any(x['action'] != e['action'] for x in maybe):
                return 'unknown', e, maybe
            return act, e, maybe
        if m is None:
            maybe.append(e)
    return ('unknown' if any(x['action'] == 'DENY' for x in maybe) else 'permit'), None, maybe


def acl_check(entries, pkt):
    """The ACL decision for a packet arriving at the NetScaler, on applied entries, and whether the configured
    (enabled) entries would decide differently."""
    applied = [e for e in entries if e['applied']]
    configured = [e for e in entries if e['enabled']]
    d, e, maybe = _acl_decide(applied, pkt)
    cd, ce, _ = _acl_decide(configured, pkt)
    res = {'decision': d, 'entry': _show(e), 'undecided': [_show(x) for x in maybe],
           'implicit': e is None and d == 'permit'}
    if (cd, (ce or {}).get('name')) != (d, (e or {}).get('name')):
        res['configured'] = {'decision': cd, 'entry': _show(ce),
                             'note': 'the configured ACLs decide differently from the applied ones: run `apply ns acls` to make them take effect'}
    return res


def _show(e):
    if e is None:
        return None
    return {'name': e['name'], 'action': e['action'], 'priority': e['priority'], 'applied': e['applied']}


def failover(data):
    """'active' | 'standby' | None, from the local HA node (id 0)."""
    for n in _items(data, 'hanode'):
        if str(n.get('id')) == '0':
            st = (n.get('state') or '').upper()
            if not any(str(x.get('id')) != '0' for x in _items(data, 'hanode')):
                return None                               # a standalone appliance
            return 'active' if st == 'PRIMARY' else 'standby' if st == 'SECONDARY' else None
    return None


__all__ = ['RESOURCES', 'allowed', 'version', 'device_from_nitro', 'ip_allows', 'virtuals', 'acls', 'acl_check', 'failover']

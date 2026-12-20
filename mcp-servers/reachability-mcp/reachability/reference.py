"""Reference flows (issue #481: AC55, AC56, AC57, AC58, AC66, AC78).

A failing communication is compared with a known-working one: supplied by the operator, or derived from
authorized evidence when none is supplied. A supplied reference is used as a baseline only if the evidence shows
it working; it is never trusted blindly. The two analyses are aligned hop by hop. The earliest divergence is
reported first, and every other difference in routing, security policy, NAT and packet identity becomes a
contributing factor. Remediation stays advisory and never copies the reference's configuration (AC61).
Deriving references is bounded by a separate budget of reference analyses (AC78).
"""

from __future__ import annotations

import ipaddress
from dataclasses import replace

from . import iosxe, platforms
from .engine import analyze
from .model import BudgetExhausted, Clarification, CommunicationRequest, PortRange, Verdict, normalize

MAX_REFERENCES = 4


def _as_request(reference, request):
    if isinstance(reference, CommunicationRequest):
        if reference.tenant != request.tenant:
            raise Clarification('tenant', 'The reference must be in the current tenant.')
        return reference
    data = dict(reference)
    data.setdefault('tenant', request.tenant)
    if data['tenant'] != request.tenant:
        raise Clarification('tenant', 'The reference must be in the current tenant.')
    data.setdefault('vrf', request.vrf)
    data.setdefault('protocol', request.protocol)
    return normalize(data)


def _allowed_ports(snapshot, request):
    """(protocol, port) pairs the evidence shows permitted toward the failing destination: access-list permit
    entries with exact ports and BIG-IP port lockdown lists. Only authorized evidence of the request's tenant."""
    from . import acl as _acl
    from . import iosxe
    seen = []
    for name, d in (snapshot.get('devices') or {}).items():
        if request.tenant is not None and d.get('tenant') not in (None, request.tenant):
            continue
        out = d.get('outputs') or {}
        lists = {}
        if 'show ip access-lists' in out:
            lists = _acl.parse_show_access_lists(out['show ip access-lists'])
        else:
            cfg_cmd = next((c for c in out if c.startswith('show running-config') and c not in iosxe.ZONE_COMMANDS), None)
            if cfg_cmd:
                lists = _acl.from_config(iosxe.parse_config(out[cfg_cmd]))
        for lst in lists.values():
            for e in lst['entries']:
                if e.get('action') != 'permit' or e.get('unsupported'):
                    continue
                proto = e['protocol'][1] if e['protocol'][0] == 'name' else None
                if proto in ('tcp', 'udp') and e.get('dst_ports') and e['dst_ports'][0] == 'eq':
                    if _acl._addr_match(e['dst'], int(ipaddress.ip_address(request.destination.host)), {}) is not False:
                        seen += [(proto, p) for p in e['dst_ports'][1]]
    for name, d in (snapshot.get('bigip') or {}).items():
        if request.tenant is not None and d.get('tenant') not in (None, request.tenant):
            continue
        rest = d.get('rest') or {}
        defaults = (rest.get('net/self-allow') or {}).get('defaults') or []
        for s in (rest.get('net/self') or {}).get('items', []):
            if str(s.get('address', '')).split('/')[0].split('%')[0] != request.destination.address:
                continue
            allow = s.get('allowService') or []
            allow = allow if isinstance(allow, list) else [allow]
            items = [x for a in allow for x in (defaults if a == 'default' else [a])]
            for item in items:
                proto, _, port = str(item).partition(':')
                if proto in ('tcp', 'udp') and port.isdigit() and int(port):
                    seen.append((proto, int(port)))
    out, keep = [], set()
    for pair in seen:
        if pair not in keep:
            keep.add(pair)
            out.append(pair)
    return out


def candidates(request, snapshot):
    """Reference candidates from authorized evidence (AC56): the same source and destination on a port the
    evidence shows permitted, nearest first. Each differs from the failing flow in one field only."""
    want = request.destination_ports.low if request.destination_ports else None
    pairs = [(p, port) for p, port in _allowed_ports(snapshot, request)
             if not (p == request.protocol and want is not None and port == want)]
    same_proto = sorted([x for x in pairs if x[0] == request.protocol], key=lambda x: abs(x[1] - (want or 0)))
    other = [x for x in pairs if x[0] != request.protocol]
    return [replace(request, protocol=p, destination_ports=PortRange(port, port), reference=None) for p, port in same_proto + other]


MIN_SHARED_BITS = 24          # another host is a reference only when it shares the address's /24 (IPv4) or /64 (IPv6)
MAX_OTHER_HOSTS = 3


def _shared(a, b):
    a, b = ipaddress.ip_address(a), ipaddress.ip_address(b)
    if a.version != b.version:
        return 0
    x, n = int(a) ^ int(b), a.max_prefixlen
    return n - x.bit_length()


def _lists(snapshot, request):
    from . import acl as _acl
    for name, d in (snapshot.get('devices') or {}).items():
        if request.tenant is not None and d.get('tenant') not in (None, request.tenant):
            continue
        out = d.get('outputs') or {}
        if 'show ip access-lists' in out:
            yield from _acl.parse_show_access_lists(out['show ip access-lists']).values()
        else:
            cfg_cmd = next((c for c in out if c.startswith('show running-config') and c not in iosxe.ZONE_COMMANDS), None)
            if cfg_cmd:
                yield from _acl.from_config(iosxe.parse_config(out[cfg_cmd])).values()


def other_host_candidates(request, snapshot):
    """Spec 278 (AC56): references with another host, from authorized evidence of the request's tenant. A host the
    evidence names as permitted on the same protocol and port, next to the failing destination (or source): access-list
    host entries, and the other members of a load-balancing pool the destination belongs to. Nearest first; each
    candidate differs from the failing flow in one address only."""
    from . import acl as _acl
    from . import f5 as _f5
    from . import netscaler as _ns
    want = request.destination_ports.low if request.destination_ports else None
    if request.source.is_network or request.destination.is_network:
        return []
    dst, src = request.destination.host, request.source.host
    pkt_ports = (want, want) if want is not None else None
    dsts, srcs = set(), set()
    for lst in _lists(snapshot, request):
        for e in lst['entries']:
            if e.get('action') != 'permit' or e.get('unsupported'):
                continue
            proto = e['protocol'][1] if e['protocol'][0] == 'name' else None
            if proto not in ('ip', request.protocol):
                continue
            if proto in ('tcp', 'udp') and _acl._port_match(e.get('dst_ports'), pkt_ports) is not True:
                continue
            for side, bucket, mine in (('dst', dsts, dst), ('src', srcs, src)):
                m = e[side]
                if m[0] == 'wild' and m[2] == 0:
                    host = str(ipaddress.ip_address(m[1]))
                    other = e['src' if side == 'dst' else 'dst']
                    peer = src if side == 'dst' else dst
                    if host != str(mine) and _acl._addr_match(other, int(ipaddress.ip_address(peer)), {}) is not False:
                        bucket.add(host)
    for name, d in list((snapshot.get('bigip') or {}).items()) + list((snapshot.get('netscaler') or {}).items()):
        if request.tenant is not None and d.get('tenant') not in (None, request.tenant):
            continue
        try:
            vs = _f5.virtuals(d['rest']) if 'rest' in d else _ns.virtuals(d.get('nitro') or {})
        except (KeyError, TypeError, ValueError):
            continue
        for v in vs:
            members = [m for m in v['members'] if m.get('address')]
            if any(m['address'] == str(dst) and m.get('port') in (0, want) for m in members):
                dsts |= {m['address'] for m in members if m['address'] != str(dst) and m.get('port') in (0, want)}
    out = []
    for field, hosts, mine in (('destination', dsts, dst), ('source', srcs, src)):
        near = sorted((h for h in hosts if _shared(h, mine) >= (MIN_SHARED_BITS if ipaddress.ip_address(h).version == 4 else 64)),
                      key=lambda h: (-_shared(h, mine), h))[:MAX_OTHER_HOSTS]
        for h in near:
            data = {'source': str(src) if field == 'destination' else h, 'destination': h if field == 'destination' else str(dst),
                    'protocol': request.protocol, 'tenant': request.tenant, 'vrf': request.vrf}
            if want is not None and request.protocol != 'icmp':
                data['port'] = want
            try:
                out.append(normalize(data))
            except Clarification:
                continue
    return out


def _vpn_diffs(failing, reference):
    """Spec 278 (AC57): VPN protection compared device by device on the forward paths."""
    def by(res):
        return {r['device']: r for r in res.vpn_relations if str(r.get('path', '')).startswith('forward') and r.get('vpn')}
    f, r = by(failing), by(reference)
    out = []
    for dev in sorted(set(f) | set(r)):
        a, b = f.get(dev), r.get(dev)
        if a is None or b is None:
            t = a or b
            out.append({'category': 'vpn', 'device': dev, 'hop': t.get('hop'), 'path': 'forward',
                        'statement': f"VPN on {dev}: {t['vpn']} protects the {'failing flow only' if b is None else 'reference flow only'}"
                                     + (f" (selector {t['selector']})" if t.get('selector') else ''),
                        'failing': a and a.get('vpn'), 'reference': b and b.get('vpn')})
        elif (a['vpn'], a.get('state'), a.get('selector')) != (b['vpn'], b.get('state'), b.get('selector')):
            out.append({'category': 'vpn', 'device': dev, 'hop': a.get('hop'), 'path': 'forward',
                        'statement': f"VPN on {dev}: failing uses {a['vpn']} ({a.get('state')}), reference uses {b['vpn']} ({b.get('state')})"})
    return out


def _identity_diffs(failing, reference):
    """Spec 278 (AC57): the ISE identity of each endpoint role compared: session, authorization profiles, security
    group, downloadable ACL and posture."""
    def by(res):
        return {x['role']: x for x in res.identity}
    f, r = by(failing), by(reference)
    out = []
    for role in sorted(set(f) & set(r)):
        a, b = f[role].get('session'), r[role].get('session')
        if (a is None) != (b is None):
            out.append({'category': 'identity', 'device': 'ISE', 'hop': None, 'path': 'identity',
                        'statement': f"the {role} has {'no ISE session' if a is None else 'an ISE session'} in the failing flow and "
                                     f"{'none' if b is None else 'one'} in the reference", 'evidence': f[role].get('evidence', [])})
            continue
        if a is None:
            continue
        for k, label in (('authorization_profiles', 'authorization'), ('security_group', 'security group'),
                         ('downloadable_acl', 'downloadable ACL'), ('posture', 'posture')):
            if (a.get(k) or None) != (b.get(k) or None):
                out.append({'category': 'identity', 'device': a.get('access_device') or 'ISE', 'hop': None, 'path': 'identity',
                            'statement': f"{role} {label}: failing {a.get(k) or 'none'}, reference {b.get(k) or 'none'}",
                            'evidence': f[role].get('evidence', []) + r[role].get('evidence', [])})
    return out


def _hop_key(h):
    return (h.device, h.vrf, h.egress)


def _diff_paths(fail, ref, label):
    """Differences between two aligned paths, earliest first."""
    out = []
    for i in range(max(len(fail.hops), len(ref.hops))):
        f = fail.hops[i] if i < len(fail.hops) else None
        r = ref.hops[i] if i < len(ref.hops) else None
        if f is None or r is None:
            out.append({'path': label, 'hop': i, 'category': 'routing', 'device': (f or r).device,
                        'statement': f"{label} hop {i}: the {'failing' if f is None else 'reference'} path ends earlier",
                        'failing': f and f.detail, 'reference': r and r.detail})
            break
        if _hop_key(f) != _hop_key(r):
            out.append({'path': label, 'hop': i, 'category': 'routing', 'device': f.device,
                        'statement': f"{label} hop {i}: failing goes {f.device} ({f.vrf}) via {f.egress}; reference goes {r.device} ({r.vrf}) via {r.egress}",
                        'failing': f.detail, 'reference': r.detail, 'evidence': f.evidence + r.evidence})
            break
        fin, rin = (f.packet or {}).get('in') or {}, (r.packet or {}).get('in') or {}
        fout, rout = (f.packet or {}).get('out') or {}, (r.packet or {}).get('out') or {}
        if f.decision != r.decision:
            security = any(k in f.detail for k in ('access list', 'port lockdown', 'denies'))
            out.append({'path': label, 'hop': i, 'category': 'security' if security else 'routing', 'device': f.device, 'kind': 'decision',
                        'statement': f"{label} hop {i} on {f.device}: failing {f.decision} ({f.detail}); reference {r.decision} ({r.detail})",
                        'failing': f.detail, 'reference': r.detail, 'evidence': f.evidence})
            break
        nat_f = {k: fout.get(k) for k in ('src', 'dst')} != {k: fin.get(k) for k in ('src', 'dst')}
        nat_r = {k: rout.get(k) for k in ('src', 'dst')} != {k: rin.get(k) for k in ('src', 'dst')}
        if nat_f != nat_r:
            out.append({'path': label, 'hop': i, 'category': 'nat', 'device': f.device,
                        'statement': f"{label} hop {i} on {f.device}: the failing flow is {'translated' if nat_f else 'not translated'} "
                                     f"({fin.get('src')}>{fin.get('dst')} becomes {fout.get('src')}>{fout.get('dst')}); the reference is "
                                     f"{'translated' if nat_r else 'not translated'}",
                        'evidence': f.evidence})
    return out


def _policy_diffs(fail, ref, label):
    out = []
    fp = {(c['device'], c['interface'], c['direction']): c for c in fail.policy}
    for c in ref.policy:
        f = fp.get((c['device'], c['interface'], c['direction']))
        if f and f['decision'] != c['decision']:
            out.append({'path': label, 'hop': f['step'], 'category': 'security', 'device': f['device'],
                        'statement': f"{f['direction']}bound access list {f['acl']} on {f['device']} {f['interface']}: failing {f['decision']}"
                                     f" by {(f.get('entry') or {}).get('text')}; reference {c['decision']} by {(c.get('entry') or {}).get('text')}",
                        'evidence': f['evidence']})
    return out


def _nat_diffs(failing, reference):
    """AC66: NAT behavior compared rule by rule, wherever it happens on the forward path."""
    def by(res):
        return {(t['device'], t['kind']): t for t in res.transformations if str(t.get('path', '')).startswith('forward') and t.get('kind')}
    f, r = by(failing), by(reference)
    out = []
    for key in sorted(set(f) | set(r)):
        a, b = f.get(key), r.get(key)
        if a is None or b is None:
            t = a or b
            out.append({'category': 'nat', 'device': key[0], 'hop': t.get('hop'), 'path': 'forward',
                        'statement': f"NAT on {key[0]}: {key[1]} applies to the {'failing flow only' if b is None else 'reference flow only'} ({t.get('rule')})",
                        'evidence': t.get('evidence', [])})
    return out


def canonical_key(req):
    d = req.as_dict()
    return (d['source']['original'], d['destination']['original'], d.get('protocol'), str(d.get('destination_ports')))


def compare(request, snapshot, reference=None, *, max_references=MAX_REFERENCES, remembered=(), **kw):
    """Analyze `request` and compare it with a working reference flow. Returns the failing analysis with
    `references` and `divergences` filled in. `remembered` (spec 263) are earlier working references from memory,
    tried before derived candidates and used only if they still work on the current evidence."""
    failing = analyze(request, snapshot, **kw)
    eligible, _ = platforms.prepare(snapshot, request.tenant)
    budget = {'max_reference_analyses': max_references, 'used': 0}
    if reference is not None:
        try:
            pool = [('supplied', _as_request(reference, request))]
        except Clarification as c:
            failing.limitations.append(f'the supplied reference flow is incomplete: {c}')
            pool = []
    else:
        pool = []
        for item in remembered:
            try:
                pool.append(('remembered', _as_request(item, request)))
            except Clarification:
                failing.limitations.append('a remembered reference flow is incomplete and was skipped')
        seen = {canonical_key(r) for _, r in pool}
        pool += [('derived', c) for c in candidates(request, eligible) if canonical_key(c) not in seen]
        seen |= {canonical_key(r) for _, r in pool}
        pool += [('derived-other-host', c) for c in other_host_candidates(request, eligible) if canonical_key(c) not in seen]
    baseline = None
    for origin, ref in pool:
        if budget['used'] >= max_references:
            failing.limitations.append(f'reference budget reached ({max_references} analyses); {len(pool) - budget["used"]} candidate(s) not evaluated')
            break
        try:
            res = analyze(ref, snapshot, **kw)
        except BudgetExhausted as exc:
            failing.limitations.append(f'{exc.which.replace("_", " ")} reached; {len(pool) - budget["used"]} reference candidate(s) not evaluated')
            break
        except Clarification as c:
            failing.references.append({'origin': origin, 'request': ref.as_dict(), 'usable': False, 'reason': f'needs clarification: {c}'})
            continue
        budget['used'] += 1
        working = res.verdict is Verdict.ALLOWED
        entry = {'origin': origin, 'request': ref.as_dict(), 'verdict': res.verdict.value, 'usable': working, 'analysis_id': res.id}
        if not working:
            entry['reason'] = ({'supplied': 'the supplied reference does not work on the current evidence; it is not used as a baseline',
                                'remembered': 'the remembered reference no longer works on the current evidence; memory is not trusted over evidence'}
                               .get(origin, 'not working on the current evidence'))
        failing.references.append(entry)
        if working:
            baseline = res
            break
    failing.reference_budget = budget
    if failing.verdict is Verdict.ALLOWED:
        failing.limitations.append('the requested flow is not failing on the current evidence; the comparison shows differences only')
    if baseline is None:
        if pool:
            failing.limitations.append('no working reference flow was found in the evidence; nothing to compare')
        return failing
    diffs = []
    fpaths = {p.id: p for p in failing.paths}
    for rp in baseline.paths:
        fp = fpaths.get(rp.id)
        if fp is None:
            continue
        policy = _policy_diffs(fp, rp, rp.id)
        # An access-list difference names both entries; it replaces the bare decision difference at that hop.
        hops = {d['hop'] for d in policy}
        diffs += [d for d in _diff_paths(fp, rp, rp.id) if not (d.get('kind') == 'decision' and d['hop'] in hops)] + policy
    diffs += [d for d in _nat_diffs(failing, baseline) if not any(x['category'] == 'nat' and x['device'] == d['device'] for x in diffs)]
    diffs += _vpn_diffs(failing, baseline) + _identity_diffs(failing, baseline)
    for leg_f, leg_r in zip(failing.legs, baseline.legs):
        if leg_f['status'] != leg_r['status']:
            diffs.append({'category': 'load-balancing', 'path': leg_f['leg'], 'hop': None, 'device': leg_f.get('virtual') or leg_f.get('member'),
                          'statement': f"leg {leg_f['leg']} {leg_f.get('member', leg_f.get('virtual', ''))}: failing {leg_f['status']}, reference {leg_r['status']}"})
    order = {'forward': 0, 'return': 1, 'identity': 3}
    diffs.sort(key=lambda d: (order.get(str(d.get('path', '')).split('-')[0], 2), d['hop'] if d.get('hop') is not None else 99))
    req_diff = [k for k in ('protocol', 'destination_ports', 'source', 'destination') if str(getattr(request, k)) != str(getattr(baseline.request, k))]
    stale = any('older than' in l for l in failing.limitations + baseline.limitations)
    for n, d in enumerate(diffs):
        d['earliest'] = n == 0
        d['confirmed'] = n == 0 and not stale and failing.verdict is Verdict.BLOCKED and any(
            c.get('device') == d['device'] for c in failing.root_causes)
    failing.divergences = diffs
    if diffs:
        first = diffs[0]
        failing.explanation += (f"\nreference: {baseline.request.protocol}/{baseline.request.destination_ports} works ({'differs in ' + ', '.join(req_diff) if req_diff else 'same request'})"
                                f"\nearliest divergence ({first['category']}{', confirmed' if first['confirmed'] else ''}): {first['statement']}")
        for d in diffs[1:]:
            failing.contributing.append({'statement': 'also differs from the working reference: ' + d['statement'], 'evidence': d.get('evidence', [])})
        failing.remediation.append({'kind': 'advisory', 'device': first['device'],
            'action': f"The working reference shows where the flows part: {first['statement']}. Decide whether the failing flow should be permitted "
                      'there on its own merits; do not copy the reference flow\'s configuration. This analysis changes nothing.'})
    else:
        failing.limitations.append('the working reference takes the same path with the same decisions; the difference lies outside the evaluated evidence')
    return failing

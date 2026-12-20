# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco ACI: tenant, VRF, bridge domain, EPG, L3Out external EPG and contract relationships (spec 272, AC29).

Evidence is the APIC's own object model, read with class queries (GET /api/class/<class>.json) after one login
(POST aaaLogin, the only non-GET request). Nothing is changed on the fabric.

Classification of an address (in this order):
  * a learned endpoint (fvCEp/fvIp) gives its EPG;
  * a bridge-domain subnet gives the EPGs bound to that bridge domain (candidates);
  * an L3Out external EPG subnet with `import-security` scope, longest prefix, in the VRF of the other endpoint.

Policy decision between two EPGs, as the fabric enforces it (APIC 4.x-6.x behavior):
  * the same EPG: allowed, unless intra-EPG isolation is enforced (then only an intra-EPG contract allows);
  * a VRF in unenforced mode: allowed;
  * both EPGs in the VRF's preferred group (vzAny preferred group enabled, both members included): allowed;
  * otherwise a contract the source consumes and the destination provides (directly, or through vzAny), whose scope
    covers the pair, with a subject whose filter entry matches the packet. Deny actions and taboo contracts take
    precedence over permits. Traffic from the provider to the consumer matches only the reversed filter (reply ports);
  * no matching contract: the implicit deny.
A client port the request does not give is assumed to be in the dynamic range 32768-65535 (the Linux and Windows
defaults); the result records the assumption.
A contract name resolves in the EPG's own tenant first, then in tenant `common`.
"""

from __future__ import annotations

import ipaddress
import re

CLASSES = ('fvTenant', 'fvCtx', 'fvBD', 'fvRsCtx', 'fvSubnet', 'fvAp', 'fvAEPg', 'fvRsBd', 'fvRsCons', 'fvRsProv',
           'fvRsProtBy', 'fvRsConsIf', 'fvRsIntraEpg', 'vzAny', 'vzRsAnyToCons', 'vzRsAnyToProv', 'vzBrCP', 'vzSubj',
           'vzRsSubjFiltAtt', 'vzInTerm', 'vzOutTerm', 'vzRsFiltAtt', 'vzFilter', 'vzEntry', 'vzTaboo', 'vzTSubj',
           'vzRsDenyRule', 'l3extOut', 'l3extInstP', 'l3extSubnet', 'l3extRsEctx', 'fvCEp', 'fvIp', 'fvESg')
_PATH = re.compile(r'^(?:class/(?:' + '|'.join(CLASSES) + r')\.json|node/class/topInfo\.json|class/firmwareCtrlrRunning\.json)$')
EPHEMERAL = (32768, 65535)       # assumed client (source) port range when the request does not give one
PORT_NAMES = {'ftpData': 20, 'smtp': 25, 'dns': 53, 'http': 80, 'pop3': 110, 'https': 443, 'rtsp': 554}
PROTOS = {'tcp': 6, 'udp': 17, 'icmp': 1, 'igmp': 2, 'egp': 8, 'igp': 9, 'eigrp': 88, 'ospfigp': 89, 'pim': 103, 'l2tp': 115,
          'icmpv6': 58}


def allowed(path):
    return bool(_PATH.match(path or ''))


def _attrs(imdata):
    for x in imdata or []:
        if isinstance(x, dict) and x:
            yield next(iter(x.values())).get('attributes', {})


def _parent(dn, rn_prefix):
    i = dn.rfind('/' + rn_prefix)
    return dn[:i] if i >= 0 else None


def _tenant(dn):
    m = re.match(r'^uni/tn-([^/]+)', dn or '')
    return m.group(1) if m else None


def _ap(dn):
    m = re.match(r'^uni/tn-[^/]+/ap-([^/]+)', dn or '')
    return m.group(1) if m else None


def _port(v):
    if v in (None, '', 'unspecified'):
        return None
    return PORT_NAMES[v] if v in PORT_NAMES else int(v)


class Fabric:
    """The policy model built from class-query answers ({class: imdata})."""

    def __init__(self, classes):
        c = {k: list(_attrs(v)) if isinstance(v, list) else [] for k, v in (classes or {}).items()}
        self.missing = [k for k in ('fvAEPg', 'fvRsBd', 'fvRsCtx', 'fvCtx', 'vzBrCP', 'vzSubj', 'vzRsSubjFiltAtt', 'vzEntry')
                        if not isinstance((classes or {}).get(k), list)]
        self.vrfs = {a['dn']: {'dn': a['dn'], 'enforced': a.get('pcEnfPref', 'enforced') != 'unenforced'} for a in c.get('fvCtx', [])}
        bd_vrf = {_parent(a['dn'], 'rsctx'): a.get('tDn') for a in c.get('fvRsCtx', [])}
        self.bds = {a['dn']: {'dn': a['dn'], 'vrf': bd_vrf.get(a['dn']), 'subnets': []} for a in c.get('fvBD', [])}
        for a in c.get('fvSubnet', []):
            bd = _parent(a['dn'], 'subnet-')
            if bd in self.bds:
                self.bds[bd]['subnets'].append(ipaddress.ip_interface(a['ip']).network)
        epg_bd = {_parent(a['dn'], 'rsbd'): a.get('tDn') for a in c.get('fvRsBd', [])}
        self.epgs = {}
        for a in c.get('fvAEPg', []):
            bd = epg_bd.get(a['dn'])
            self.epgs[a['dn']] = {'dn': a['dn'], 'kind': 'epg', 'tenant': _tenant(a['dn']), 'ap': _ap(a['dn']), 'bd': bd,
                                  'vrf': (self.bds.get(bd) or {}).get('vrf'), 'isolated': a.get('pcEnfPref') == 'enforced',
                                  'preferred': a.get('prefGrMemb') == 'include', 'cons': [], 'prov': [], 'intra': [], 'protby': [], 'consif': []}
        out_vrf = {_parent(a['dn'], 'rsectx'): a.get('tDn') for a in c.get('l3extRsEctx', [])}
        for a in c.get('l3extInstP', []):
            out = _parent(a['dn'], 'instP-')
            self.epgs[a['dn']] = {'dn': a['dn'], 'kind': 'external', 'tenant': _tenant(a['dn']), 'ap': None, 'bd': None,
                                  'vrf': out_vrf.get(out), 'isolated': False, 'preferred': a.get('prefGrMemb') == 'include',
                                  'cons': [], 'prov': [], 'intra': [], 'protby': [], 'consif': [], 'subnets': []}
        for a in c.get('l3extSubnet', []):
            inst = _parent(a['dn'], 'extsubnet-')
            if inst in self.epgs and 'import-security' in (a.get('scope') or ''):
                self.epgs[inst]['subnets'].append(ipaddress.ip_network(a['ip'], strict=False))
        for cls, key, rn in (('fvRsCons', 'cons', 'rscons-'), ('fvRsProv', 'prov', 'rsprov-'), ('fvRsIntraEpg', 'intra', 'rsintraEpg-'),
                             ('fvRsProtBy', 'protby', 'rsprotBy-'), ('fvRsConsIf', 'consif', 'rsconsIf-')):
            for a in c.get(cls, []):
                owner = _parent(a['dn'], rn)
                if owner in self.epgs:
                    self.epgs[owner][key].append(a.get('tnVzBrCPName') or a.get('tnVzTabooName') or a.get('tnVzCPIfName'))
        self.vzany = {}
        for a in c.get('vzAny', []):
            self.vzany[_parent(a['dn'], 'any')] = {'preferred': a.get('prefGrMemb') == 'enabled', 'cons': [], 'prov': []}
        for cls, key, rn in (('vzRsAnyToCons', 'cons', 'rsanyToCons-'), ('vzRsAnyToProv', 'prov', 'rsanyToProv-')):
            for a in c.get(cls, []):
                vrf = _parent(_parent(a['dn'], rn) or '', 'any')
                if vrf in self.vzany:
                    self.vzany[vrf][key].append(a.get('tnVzBrCPName'))
        self.contracts = {a['dn']: {'dn': a['dn'], 'scope': a.get('scope', 'context'), 'subjects': {}} for a in c.get('vzBrCP', [])}
        for a in c.get('vzSubj', []):
            k = _parent(a['dn'], 'subj-')
            if k in self.contracts:
                self.contracts[k]['subjects'][a['dn']] = {'dn': a['dn'], 'reverse_ports': a.get('revFltPorts', 'yes') == 'yes',
                                                          'filters': [], 'terms': False}
        for cls in ('vzInTerm', 'vzOutTerm'):
            for a in c.get(cls, []):
                s = self._subject(_parent(a['dn'], 'intmnl' if cls == 'vzInTerm' else 'outtmnl'))
                if s is not None:
                    s['terms'] = True     # filters per direction ("apply both directions" off): not evaluated
        for a in c.get('vzRsSubjFiltAtt', []):
            s = self._subject(_parent(a['dn'], 'rssubjFiltAtt-'))
            if s is not None:
                s['filters'].append({'filter': a.get('tDn'), 'action': a.get('action', 'permit'),
                                     'priority': a.get('priorityOverride', 'default')})
        self.filters = {}
        for a in c.get('vzEntry', []):
            self.filters.setdefault(_parent(a['dn'], 'e-'), []).append(a)
        self.taboos = {a['dn']: [] for a in c.get('vzTaboo', [])}
        for a in c.get('vzRsDenyRule', []):
            t = _parent(_parent(a['dn'], 'rsdenyRule-') or '', 'tsubj-')
            if t in self.taboos:
                self.taboos[t].append(a.get('tDn'))
        self.esg = bool(c.get('fvESg'))
        self.endpoints = {}
        for a in c.get('fvCEp', []):
            if a.get('ip') and a['ip'] != '0.0.0.0':
                self.endpoints.setdefault(a['ip'], set()).add(_parent(a['dn'], 'cep-'))
        for a in c.get('fvIp', []):
            cep = _parent(a['dn'], 'ip-[')
            if cep:
                self.endpoints.setdefault(a['addr'], set()).add(_parent(cep, 'cep-'))
        self.paths = {}
        for a in c.get('fvCEp', []):
            for ip in [a.get('ip')] + [x['addr'] for x in c.get('fvIp', []) if x['dn'].startswith(a['dn'] + '/')]:
                if ip:
                    self.paths.setdefault(ip, a.get('fabricPathDn'))

    def _subject(self, dn):
        for k in self.contracts.values():
            if dn in k['subjects']:
                return k['subjects'][dn]
        return None

    def contract(self, tenant, name):
        for t in (tenant, 'common'):
            k = self.contracts.get(f'uni/tn-{t}/brc-{name}')
            if k is not None:
                return k
        return None

    # ── classification ──

    def classify(self, address, vrf_hint=None):
        """(how, [EPG dn]) for an address: 'endpoint', 'bd-subnet', 'external' or 'unknown'."""
        ip = ipaddress.ip_address(address)
        eps = sorted(e for e in self.endpoints.get(str(ip), ()) if e in self.epgs)
        if eps:
            return 'endpoint', eps
        bds = [bd for bd, b in self.bds.items() if any(ip in n for n in b['subnets'])
               and (vrf_hint is None or b['vrf'] in vrf_hint)]
        if bds:
            return 'bd-subnet', sorted(e for e, x in self.epgs.items() if x['bd'] in bds)
        best, cands = -1, []
        for e, x in self.epgs.items():
            if x['kind'] != 'external' or (vrf_hint is not None and x['vrf'] not in vrf_hint):
                continue
            for n in x['subnets']:
                if n.version == ip.version and ip in n:
                    if n.prefixlen > best:
                        best, cands = n.prefixlen, [e]
                    elif n.prefixlen == best:
                        cands.append(e)
        if cands:
            return 'external', sorted(set(cands))
        return 'unknown', []

    # ── policy ──

    def _relations(self, epg, key):
        """Contracts an EPG consumes or provides, directly or through its VRF's vzAny: [(contract, via)]."""
        x = self.epgs[epg]
        out = [(n, 'epg') for n in x[key]]
        out += [(n, 'vzAny') for n in (self.vzany.get(x['vrf']) or {}).get(key, [])]
        return out

    def _scope_ok(self, k, a, b):
        s, x, y = k['scope'], self.epgs[a], self.epgs[b]
        if s == 'global':
            return True
        if s == 'tenant':
            return x['tenant'] == y['tenant']
        if s == 'application-profile':
            return x['ap'] is not None and x['ap'] == y['ap'] and x['tenant'] == y['tenant']
        return x['vrf'] == y['vrf']                                              # context

    def _entry(self, e, pkt, reverse):
        """True, False or None: does a filter entry match the packet (reverse: provider to consumer, ports swapped)?"""
        fam = pkt['family']
        et = e.get('etherT', 'unspecified')
        if et not in ('unspecified', 'ip') and et != f'ipv{fam}':
            return False
        if e.get('prot', 'unspecified') != 'unspecified':
            want = PROTOS.get(e['prot'], int(e['prot']) if str(e['prot']).isdigit() else None)
            if want != PROTOS.get(pkt['protocol']):
                return False
        if pkt['protocol'] not in ('tcp', 'udp'):
            return True if e.get('dFromPort', 'unspecified') == 'unspecified' and e.get('sFromPort', 'unspecified') == 'unspecified' \
                or e.get('prot', 'unspecified') not in ('tcp', 'udp') else False
        d = (_port(e.get('dFromPort')), _port(e.get('dToPort')))
        s = (_port(e.get('sFromPort')), _port(e.get('sToPort')))
        if reverse:
            d, s = s, d
        res = [self._in(d, pkt['dport'], ephemeral=pkt.get('client') == 'dst'), self._in(s, pkt['sport'], ephemeral=pkt.get('client', 'src') == 'src')]
        if 'est' in (e.get('tcpRules') or ''):
            res.append(pkt.get('established'))
        return False if False in res else True if all(r is True for r in res) else None

    @staticmethod
    def _in(rng, port, ephemeral=False):
        lo, hi = rng
        if lo is None:
            return True
        hi = lo if hi is None else hi
        if port is None:
            # An unknown client port is taken to be in the dynamic range (EPHEMERAL, the Linux and Windows defaults).
            if ephemeral:
                return False if hi < EPHEMERAL[0] else True if lo <= EPHEMERAL[0] and hi >= EPHEMERAL[1] else None
            return None
        return lo <= port <= hi

    def _contract_match(self, k, pkt, reverse):
        """Matching subject filters of one contract: (action or None, subject dn, filter dn, entry, undecided)."""
        best, undecided = None, []
        for s in k['subjects'].values():
            if s['terms']:
                undecided.append(f"{s['dn']} (per-direction filters)")
                continue
            if reverse and not s['reverse_ports']:
                rev = False
            else:
                rev = reverse
            for f in s['filters']:
                for e in self.filters.get(f['filter'], []):
                    m = self._entry(e, pkt, rev)
                    if m is False:
                        continue
                    if m is None:
                        undecided.append(e['dn'])
                        continue
                    hit = (f['action'], s['dn'], f['filter'], e['dn'])
                    if best is None or (hit[0] == 'deny' and best[0] != 'deny'):
                        best = hit
        return best, undecided

    def decide(self, src_epg, dst_epg, pkt):
        """The fabric decision for a packet from src_epg to dst_epg."""
        a, b = self.epgs[src_epg], self.epgs[dst_epg]
        vrf = self.vrfs.get(a['vrf']) or {}
        if src_epg == dst_epg:
            if not a['isolated']:
                return {'decision': 'permit', 'basis': 'same EPG (intra-EPG traffic is allowed without a contract)'}
            for n in a['intra']:
                k = self.contract(a['tenant'], n)
                if k:
                    hit, und = self._contract_match(k, pkt, False)
                    if hit and hit[0] == 'permit':
                        return {'decision': 'permit', 'basis': f'intra-EPG contract {n}', 'contract': k['dn'], 'subject': hit[1],
                                'filter': hit[2], 'entry': hit[3]}
            return {'decision': 'deny', 'basis': 'intra-EPG isolation is enforced on this EPG and no intra-EPG contract permits it'}
        if a['vrf'] == b['vrf'] and vrf and not vrf['enforced']:
            return {'decision': 'permit', 'basis': f"VRF {a['vrf']} is unenforced (no contracts are applied)"}
        if a['vrf'] == b['vrf'] and (self.vzany.get(a['vrf']) or {}).get('preferred') and a['preferred'] and b['preferred']:
            return {'decision': 'permit', 'basis': f"both EPGs are members of the preferred group of {a['vrf']}"}
        for epg, x in ((dst_epg, b), (src_epg, a)):
            for name in x['protby']:
                t = f"uni/tn-{x['tenant']}/taboo-{name}"
                if t not in self.taboos:
                    t = f'uni/tn-common/taboo-{name}'
                for f in self.taboos.get(t, []):
                    for e in self.filters.get(f, []):
                        m = self._entry(e, pkt, False)
                        if m is True:
                            return {'decision': 'deny', 'basis': f'taboo contract {t} protects {epg}', 'contract': t, 'filter': f, 'entry': e['dn']}
                        if m is None:
                            return {'decision': 'unknown', 'basis': f'taboo contract {t} may deny it', 'undecided': [e['dn']]}
        candidates = []
        for (cn, cvia) in self._relations(src_epg, 'cons'):
            for (pn, pvia) in self._relations(dst_epg, 'prov'):
                if cn == pn:
                    candidates.append((cn, cvia, pvia, False))
        for (cn, cvia) in self._relations(dst_epg, 'cons'):
            for (pn, pvia) in self._relations(src_epg, 'prov'):
                if cn == pn:
                    candidates.append((cn, pvia, cvia, True))       # the provider sends to the consumer: reply direction
        permit, deny, undecided, considered = None, None, [], []
        for name, via_a, via_b, reverse in candidates:
            k = self.contract(a['tenant'], name) or self.contract(b['tenant'], name)
            if k is None:
                undecided.append(f'contract {name} (not in the evidence)')
                continue
            if not self._scope_ok(k, src_epg, dst_epg):
                considered.append({'contract': k['dn'], 'outcome': f"scope {k['scope']} does not cover these EPGs"})
                continue
            hit, und = self._contract_match(k, pkt, reverse)
            undecided += und
            considered.append({'contract': k['dn'], 'direction': 'provider to consumer' if reverse else 'consumer to provider',
                               'via': [via_a, via_b], 'outcome': hit[0] if hit else 'no filter entry matches'})
            if hit and hit[0] == 'deny' and deny is None:
                deny = (k, hit, reverse)
            elif hit and hit[0] == 'permit' and permit is None:
                permit = (k, hit, reverse)
        if deny is not None:
            k, hit, rev = deny
            return {'decision': 'deny', 'basis': f"contract {k['dn']} subject {hit[1].rsplit('/', 1)[-1]} denies it",
                    'contract': k['dn'], 'subject': hit[1], 'filter': hit[2], 'entry': hit[3], 'considered': considered}
        if undecided:
            return {'decision': 'unknown', 'basis': 'a contract filter may match and is not decided', 'undecided': undecided,
                    'considered': considered}
        if permit is not None:
            k, hit, rev = permit
            return {'decision': 'permit', 'basis': f"contract {k['dn']} (" + ('provider to consumer, reverse filter' if rev else 'consumer to provider') + ')',
                    'contract': k['dn'], 'subject': hit[1], 'filter': hit[2], 'entry': hit[3], 'considered': considered}
        return {'decision': 'deny', 'considered': considered,
                'basis': 'no contract between these EPGs permits it (implicit deny)' if not candidates
                         else 'the contracts between these EPGs have no filter entry that matches (implicit deny)'}


__all__ = ['CLASSES', 'allowed', 'Fabric']

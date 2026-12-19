"""Issue #481 milestone 4, part 1 (spec 256): IOS and IOS-XE IPv4 access lists evaluated in order with the
implicit deny (AC24, AC25) at the positions IOS applies them (AC31)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import acl  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from test_reachability_core import NOW, req, two_routers  # noqa: E402

ROUTES = ('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')


def gi(name, addr, *lines):
    return f'interface {name}\n ip address {addr} 255.255.255.0\n' if not addr.startswith('10.12') else \
        f'interface {name}\n ip address {addr} 255.255.255.252\n' + ''.join(f' {l}\n' for l in lines)


def cfg(*blocks):
    return ''.join(blocks)


def snap(r1_cfg='', r2_cfg='', r1_show=None, r2_show=None):
    s = two_routers(*ROUTES, r1_cfg=r1_cfg, r2_cfg=r2_cfg)
    if r1_show is not None:
        s['devices']['R1']['outputs']['show ip access-lists'] = r1_show
    if r2_show is not None:
        s['devices']['R2']['outputs']['show ip access-lists'] = r2_show
    return s


def ext(name, *entries):
    return f'ip access-list extended {name}\n' + ''.join(f' {e}\n' for e in entries)


def pkt(src='10.1.1.10', dst='10.2.2.20', proto='tcp', dport=443, sport=None, est=False):
    return acl.packet(src, dst, proto, (dport, dport) if dport is not None else None,
                      (sport, sport) if sport is not None else None, established=est)


def one(*entries, kind='extended'):
    return {'type': kind, 'entries': [acl.parse_entry(e, kind) for e in entries]}


# ── parsing ──

def test_entries_parse_from_configuration_and_show_output():
    e = acl.parse_entry('    20 deny tcp any host 10.2.2.20 eq 443 log (17 matches)')
    assert (e['seq'], e['action'], e['protocol'], e['dst'], e['dst_ports'], e['hits']) == \
        (20, 'deny', ('name', 'tcp'), ('wild', acl._ip('10.2.2.20'), 0), ('eq', [443]), 17)
    s = acl.parse_entry('    10 permit 10.1.1.0, wildcard bits 0.0.0.255 (4 matches)', 'standard')
    assert s['src'] == ('wild', acl._ip('10.1.1.0'), 255) and s['dst'] == ('any',)
    assert acl.parse_entry(' remark allow web') is None
    assert acl.parse_entry('permit tcp any any eq www')['dst_ports'] == ('eq', [80])
    assert 'time-range' in acl.parse_entry('permit ip any any time-range WORK')['unsupported']
    shown = acl.parse_show_access_lists('Standard IP access list 10\n    10 permit 10.1.1.10\nExtended IP access list WEB\n'
                                        '    10 permit tcp any any range 8000 8080\nIPv6 access list V6\n    permit ipv6 any any sequence 10\n')
    assert sorted(shown) == ['10', 'WEB'] and shown['WEB']['entries'][0]['dst_ports'] == ('range', 8000, 8080)


# ── ordered evaluation (AC24, AC25) ──

def test_first_match_wins_and_the_list_ends_in_an_implicit_deny():
    a = one('deny tcp any host 10.2.2.20 eq 443', 'permit ip any any')
    assert acl.evaluate(a, pkt())['decision'] == 'deny'
    assert acl.evaluate(a, pkt(dport=22))['decision'] == 'permit'
    r = acl.evaluate(one('permit tcp any any eq 22'), pkt())
    assert r['decision'] == 'deny' and r['implicit']


def test_wildcards_ports_groups_and_ranges():
    assert acl.evaluate(one('permit ip 10.1.0.0 0.0.255.255 any'), pkt())['decision'] == 'permit'
    # Non-contiguous wildcard: every .10 host in 10.1.x.x
    assert acl.evaluate(one('permit ip 10.1.0.10 0.0.255.0 any'), pkt())['decision'] == 'permit'
    assert acl.evaluate(one('permit ip 10.1.0.11 0.0.255.0 any'), pkt())['decision'] == 'deny'
    for cond, port, want in (('gt 1023', 443, 'deny'), ('lt 1024', 443, 'permit'), ('neq 22', 443, 'permit'),
                             ('range 400 500', 443, 'permit'), ('eq 80 443', 443, 'permit')):
        assert acl.evaluate(one(f'permit tcp any any {cond}'), pkt(dport=port))['decision'] == want, cond
    # A requested port range partly covered by a permit is not decided.
    rng = acl.packet('10.1.1.10', '10.2.2.20', 'tcp', (440, 450))
    assert acl.evaluate(one('permit tcp any any eq 443'), rng)['decision'] == 'unknown'
    groups = acl.parse_object_groups('object-group network SERVERS\n host 10.2.2.20\n group-object MORE\n'
                                     'object-group network MORE\n 10.9.0.0 255.255.0.0\n'
                                     'object-group service WEB\n tcp eq 443\n tcp-udp eq 53\n')
    a = one('permit object-group WEB any object-group SERVERS')
    assert acl.evaluate(a, pkt(), groups)['decision'] == 'permit'
    assert acl.evaluate(a, pkt(dst='10.9.4.4'), groups)['decision'] == 'permit'
    assert acl.evaluate(a, pkt(dport=22), groups)['decision'] == 'deny'
    assert acl.evaluate(a, pkt(), {})['decision'] == 'unknown'          # an undefined group decides nothing


def test_unknown_fields_never_decide_silently():
    # The client port is unknown: an earlier source-port deny might match, so the permit is not certain.
    a = one('deny tcp any eq 1024 any', 'permit ip any any')
    r = acl.evaluate(a, pkt())
    assert r['decision'] == 'unknown' and r['undecided'][0]['text'] == 'deny tcp any eq 1024 any'
    assert acl.evaluate(a, pkt(sport=50000))['decision'] == 'permit'
    # An unparseable entry is a possible match.
    assert acl.evaluate(one('deny ip any any time-range NIGHT', 'permit ip any any'), pkt())['decision'] == 'unknown'
    # A possible match with the same action as the decision does not matter.
    assert acl.evaluate(one('permit tcp any eq 1024 any', 'permit ip any any'), pkt())['decision'] == 'permit'
    # established: an opening SYN does not match; return traffic does.
    est = one('permit tcp any any established')
    assert acl.evaluate(est, pkt(est=False))['decision'] == 'deny'
    assert acl.evaluate(est, pkt(est=True))['decision'] == 'permit'
    # An undefined access list permits (IOS).
    assert acl.evaluate(None, pkt())['decision'] == 'permit'


# ── the engine (AC24, AC25, AC31) ──

def test_an_outbound_deny_blocks_with_the_entry_as_root_cause():
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out'),
             ext('EDGE', '10 permit tcp any any eq 22', '20 deny tcp any host 10.2.2.20 eq 443', '30 permit ip any any'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    p = r.paths[0]
    assert [h.device for h in p.hops] == ['R1'] and p.hops[0].decision == 'drop'
    assert 'outbound access list EDGE on R1 Gi2 denies the packet: 20 deny tcp any host 10.2.2.20 eq 443' in p.reason
    assert r.root_causes[0]['device'] == 'R1' and 'EDGE' in r.root_causes[0]['statement']
    assert p.policy[0]['entry']['seq'] == 20 and p.policy[0]['decision'] == 'deny'
    assert 'before sequence 20' in r.remediation[0]['action'] and 'changes nothing' in r.remediation[0]['action']
    assert not any('not evaluated' in l and 'ACL' in l for l in r.limitations)
    # The same list lets tcp/22 through.
    ok = analyze(req(source='10.1.1.10', destination='10.2.2.20', port=22), snap(r1), now_ms=NOW)
    assert ok.verdict.value == 'ALLOWED' and ok.paths[0].policy[0]['decision'] == 'permit'


def test_an_inbound_implicit_deny_on_the_next_device_blocks():
    r2 = cfg(gi('Gi2', '10.12.0.2', 'ip access-group FROM-R1 in'), ext('FROM-R1', 'permit icmp any any'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r2_cfg=r2), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    p = r.paths[0]
    assert [h.device for h in p.hops] == ['R1', 'R2'] and 'implicit deny' in p.reason
    assert 'before the end of the list' in r.remediation[0]['action']


def test_the_first_hop_ingress_list_applies_to_the_source():
    r1 = cfg(gi('Gi1', '10.1.1.1', 'ip access-group USERS in').replace('255.255.255.0\n', '255.255.255.0\n ip access-group USERS in\n'),
             'ip access-list standard USERS\n deny 10.1.1.10\n permit any\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and r.paths[0].policy[0]['interface'] == 'Gi1'
    assert analyze(req(source='10.1.1.11', destination='10.2.2.20'), snap(r1), now_ms=NOW).verdict.value == 'ALLOWED'


def test_return_traffic_is_checked_as_return_traffic():
    # R1 Gi2 inbound sees only the return direction. An `established` permit lets the reply in.
    good = cfg(gi('Gi2', '10.12.0.1', 'ip access-group BACK in'), ext('BACK', 'permit tcp any 10.1.0.0 0.0.255.255 established'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(good), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    ret = next(p for p in r.paths if p.direction == 'return')
    assert ret.policy[0]['decision'] == 'permit' and ret.policy[0]['direction'] == 'in'
    bad = cfg(gi('Gi2', '10.12.0.1', 'ip access-group BACK in'), ext('BACK', 'permit icmp any any'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(bad), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and any(c['statement'].startswith('return path:') for c in r.root_causes)
    assert next(p for p in r.paths if p.direction == 'forward').status.value == 'ALLOWED'


def test_an_unknown_source_port_makes_the_verdict_conditional():
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out'), ext('EDGE', 'deny tcp any range 1 1023 any', 'permit ip any any'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    assert any('EDGE on R1 Gi2 may deny' in h['statement'] for h in r.hypotheses)


def test_a_nat_interface_with_an_unevaluated_rule_keeps_the_decision_open():
    # Spec 257 evaluates list, pool, interface and static NAT; a route-map rule is still not evaluated.
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out', 'ip nat outside'), ext('EDGE', 'permit ip any any'),
             'ip nat inside source route-map RM interface Gi2 overload\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL' and 'not evaluated' in r.paths[0].policy[0]['note']


def test_outbound_lists_do_not_filter_router_originated_traffic():
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out'), ext('EDGE', 'deny ip any any'))
    r = analyze(req(source='10.12.0.1', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.paths[0].policy[0]['decision'] == 'not_applied'
    assert r.paths[0].status.value == 'ALLOWED'


def test_operational_lists_are_preferred_and_hit_counts_reported():
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out'), ext('EDGE', 'permit ip any any'), ext('OLD', 'permit ip any any'))
    shown = 'Extended IP access list EDGE\n    10 permit tcp any any eq 22 (3 matches)\n    20 deny tcp any host 10.2.2.20 eq 443 (17 matches)\n'
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1, r1_show=shown), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and '17 recorded matches' in r.remediation[0]['action']
    ev = {e.id: e for e in r.evidence}
    acl_ev = [ev[i] for i in r.paths[0].policy[0]['evidence'] if ev[i].observation == 'show ip access-lists']
    assert acl_ev and acl_ev[0].classification.value == 'operational'
    assert any(c['kind'] == 'acl_config_vs_operational' and c['acls'] == ['OLD'] for c in r.conflicts)


@pytest.mark.parametrize('proto,port,want', [('udp', 53, 'ALLOWED'), ('tcp', 53, 'BLOCKED'), ('icmp', None, 'BLOCKED')])
def test_protocols_are_matched_exactly(proto, port, want):
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group EDGE out'), ext('EDGE', 'permit udp any any eq domain'))
    kw = {'protocol': proto, 'port': port} if port else {'protocol': proto, 'port': None}
    assert analyze(req(source='10.1.1.10', destination='10.2.2.20', **kw), snap(r1), now_ms=NOW).verdict.value == want


def test_an_applied_empty_list_permits_without_an_implicit_deny():
    # Real output from an IOS XE 17.15 device (DevNet always-on sandbox, 2026-12-19): lists with no entries.
    shown = 'Extended IP access list MGMT\nExtended IP access list meraki-fqdn-dns\n'
    lists = acl.parse_show_access_lists(shown)
    assert lists == {'MGMT': {'type': 'extended', 'entries': []}, 'meraki-fqdn-dns': {'type': 'extended', 'entries': []}}
    assert acl.evaluate(lists['MGMT'], pkt())['decision'] == 'permit'
    r1 = cfg(gi('Gi2', '10.12.0.1', 'ip access-group MGMT out'), 'ip access-list extended MGMT\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1, r1_show=shown), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    assert any('MGMT is applied but has no entries' in c['statement'] for c in r.contributing)

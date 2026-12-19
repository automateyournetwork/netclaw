"""Issue #481 milestone 5 (spec 257): IOS and IOS-XE NAT. Packet identity tracked hop by hop (AC62), rules and
the IOS order of operations (AC63), exemptions and unintended translation (AC64), and reverse translation and
NAT return-path problems (AC67)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import nat  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from test_reachability_acl_256 import ext, snap  # noqa: E402
from test_reachability_core import NOW, req  # noqa: E402

INSIDE = 'interface Gi1\n ip address 10.1.1.1 255.255.255.0\n ip nat inside\n'


def outside(*lines):
    return 'interface Gi2\n ip address 10.12.0.1 255.255.255.252\n ip nat outside\n' + ''.join(f' {l}\n' for l in lines)


def r1(*nat_lines, acls='', out_lines=()):
    return INSIDE + outside(*out_lines) + acls + ''.join(f'{l}\n' for l in nat_lines)


PAT = ('ip nat inside source list NATLIST interface Gi2 overload',)
NATLIST = ext('NATLIST', 'permit ip 10.1.0.0 0.0.255.255 any')


def hop(r, path_id, device):
    path = next(p for p in r.paths if p.id == path_id)
    return next(h for h in path.hops if h.device == device)


def test_rules_parse():
    p = nat.parse_rules(['ip nat pool OUT 203.0.113.1 203.0.113.6 netmask 255.255.255.248',
                         'ip nat inside source list 10 pool OUT overload',
                         'ip nat inside source static tcp 10.1.1.10 443 interface Gi2 8443',
                         'ip nat inside source static 10.1.1.20 203.0.113.20 extendable',
                         'ip nat inside source static network 10.5.0.0 192.0.2.0 /24',
                         'ip nat outside source static 198.51.100.7 10.9.9.7',
                         'ip nat inside source route-map RM interface Gi2 overload',
                         'ip nat inside destination list 5 pool SRV'])
    kinds = [r['kind'] for r in p['rules']]
    assert kinds == ['inside-dynamic', 'inside-static', 'inside-static', 'inside-static-network', 'outside-static']
    assert p['pools']['OUT']['end'] == '203.0.113.6' and p['rules'][1]['global_port'] == 8443
    assert len(p['unsupported']) == 2


def test_pat_translates_after_routing_and_the_reply_is_reversed():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*PAT, acls=NATLIST)), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    t = next(t for t in r.transformations if t['path'] == 'forward-1')
    assert (t['device'], t['kind'], t['translated']['src']) == ('R1', 'inside-dynamic', '10.12.0.1')
    assert t['order'] == 'routing then translation (inside to outside)'
    assert hop(r, 'forward-1', 'R2').packet['in']['src'] == '10.12.0.1'          # AC62: identity on the next device
    rev = next(t for t in r.transformations if t['path'].startswith('return') and t['kind'] == 'reverse')
    assert rev['translated']['dst'] == '10.1.1.10' and rev['order'].startswith('translation then routing')
    ret = next(p for p in r.paths if p.direction == 'return')
    assert ret.status.value == 'ALLOWED' and ret.hops[-1].packet['out']['src'] == '10.2.2.20'
    # Both networks are private, so a dynamic translation between them is flagged as a possible missing exemption.
    assert any('NAT exemption' in h['statement'] for h in r.hypotheses)


def test_access_lists_see_the_translated_identity():
    allow = ext('IN', 'permit tcp host 10.12.0.1 any eq 443')
    r2 = 'interface Gi2\n ip address 10.12.0.2 255.255.255.252\n ip access-group IN in\n' + allow
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*PAT, acls=NATLIST), r2), now_ms=NOW)
    check = next(p for p in r.paths if p.id == 'forward-1').policy[0]
    assert check['decision'] == 'permit' and check['identity']['src'] == '10.12.0.1'
    deny = ext('IN', 'permit tcp host 10.1.1.10 any eq 443')
    r2 = 'interface Gi2\n ip address 10.12.0.2 255.255.255.252\n ip access-group IN in\n' + deny
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*PAT, acls=NATLIST), r2), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'implicit deny' in r.paths[0].reason


def test_a_deny_in_the_nat_list_is_an_exemption():
    lst = ext('NATLIST', 'deny ip 10.1.0.0 0.0.255.255 10.2.0.0 0.0.255.255', 'permit ip 10.1.0.0 0.0.255.255 any')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*PAT, acls=lst)), now_ms=NOW)
    t = next(t for t in r.transformations if t['path'] == 'forward-1')
    assert t['kind'] == 'exempt' and 'NAT exemption' in t['note'] and 'deny ip 10.1.0.0' in t['note']
    assert hop(r, 'forward-1', 'R2').packet['in']['src'] == '10.1.1.10'
    assert r.verdict.value == 'ALLOWED' and not any('missing' in h['statement'] for h in r.hypotheses)


def test_static_port_forward_translates_before_routing_and_back():
    rule = 'ip nat inside source static tcp 10.1.1.10 443 interface Gi2 8443'
    r = analyze(req(source='10.2.2.20', destination='10.12.0.1', port=8443), snap(r1(rule)), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    t = next(t for t in r.transformations if t['path'] == 'forward-1')
    assert t['kind'] == 'inside-static' and t['translated']['dst'] == '10.1.1.10' and t['translated']['dport'] == '443'
    assert t['order'] == 'translation then routing (outside to inside)'
    fwd = next(p for p in r.paths if p.id == 'forward-1')
    assert fwd.hops[-1].device == 'R1' and 'not managed' in fwd.hops[-1].detail      # delivered to the inside host
    ret = next(p for p in r.paths if p.direction == 'return')
    assert ret.hops[-1].packet['out']['src'] == '10.12.0.1' and ret.hops[-1].packet['out']['sport'] == '8443'


def test_a_translation_nobody_routes_back_to_is_a_return_path_root_cause():
    pool = ('ip nat pool OUT 203.0.113.1 203.0.113.1 netmask 255.255.255.0', 'ip nat inside source list NATLIST pool OUT')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*pool, acls=NATLIST)), now_ms=NOW)
    assert hop(r, 'forward-1', 'R2').packet['in']['src'] == '203.0.113.1'
    assert r.verdict.value == 'BLOCKED'
    assert any(c['statement'].startswith('return path:') and '203.0.113.1' in c['statement'] for c in r.root_causes)


def test_an_existing_translation_admits_inbound_traffic_and_dynamic_rules_alone_do_not():
    shown = 'Pro Inside global      Inside local       Outside local      Outside global\ntcp 10.12.0.1:1024     10.1.1.10:1024     10.2.2.20:443      10.2.2.20:443\n'
    s = snap(r1(*PAT, acls=NATLIST))
    s['devices']['R1']['outputs']['show ip nat translations'] = shown
    r = analyze(req(source='10.2.2.20', destination='10.12.0.1', port=1024), s, now_ms=NOW)
    t = next(t for t in r.transformations if t['path'] == 'forward-1')
    assert t['kind'] == 'table' and t['translated']['dst'] == '10.1.1.10' and 'may expire' in t['note']
    s['devices']['R1']['outputs']['show ip nat translations'] = ''
    r = analyze(req(source='10.2.2.20', destination='10.1.1.10'), s, now_ms=NOW)
    assert any('dynamic rules translate only connections opened from inside' in h['statement'] for h in r.hypotheses)


def test_an_undefined_nat_list_leaves_the_source_unknown():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1(*PAT)), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    assert hop(r, 'forward-1', 'R2').packet['in']['src'] == 'unknown (translated)'
    assert any('return path is not computed' in l for l in r.limitations)


def test_traffic_that_does_not_cross_inside_to_outside_is_not_translated():
    r = analyze(req(source='10.12.0.1', destination='10.2.2.20'), snap(r1(*PAT, acls=NATLIST)), now_ms=NOW)
    assert not [t for t in r.transformations if t.get('path') == 'forward-1']

"""Spec 278 (issue #481: AC56, AC57): references with other hosts from authorized evidence (access-list host
entries, load-balancing pool members), and VPN and identity differences between the failing and reference flows."""

import copy
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability.reference import _identity_diffs, _vpn_diffs, compare, other_host_candidates  # noqa: E402
from test_reachability_acl_256 import ext, gi, snap  # noqa: E402
from test_reachability_core import NOW, req  # noqa: E402
from test_reachability_netscaler_274 import snap as ns_snap  # noqa: E402

EDGE = gi('Gi2', '10.12.0.1', 'ip access-group EDGE out') + ext(
    'EDGE', '10 permit tcp any host 10.2.2.21 eq 22', '20 permit tcp host 10.1.1.30 host 10.2.2.20 eq 22',
    '30 permit tcp any host 10.9.9.9 eq 22', '40 permit tcp any host 10.2.2.40 eq 443', '50 deny ip any any')


def test_other_hosts_come_from_permitted_host_entries_on_the_same_port_nearest_first():
    c = other_host_candidates(req(source='10.1.1.10', destination='10.2.2.20', port=22), snap(EDGE))
    pairs = [(str(x.source.address), str(x.destination.address), str(x.destination_ports)) for x in c]
    assert ('10.1.1.10', '10.2.2.21', '22') in pairs                       # another destination, same port
    assert ('10.1.1.30', '10.2.2.20', '22') in pairs                       # another source permitted to this destination
    assert not any('10.9.9.9' in p for p in pairs) and not any('10.2.2.40' in p for p in pairs)   # far away; other port


def test_a_failing_flow_is_explained_by_a_working_neighbour_host():
    r = compare(req(source='10.1.1.10', destination='10.2.2.20', port=22), snap(EDGE), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    ref = next(x for x in r.references if x['usable'])
    assert ref['origin'] == 'derived-other-host'
    first = r.divergences[0]
    assert first['category'] == 'security' and first['device'] == 'R1' and '50 deny ip any any' in first['statement']
    assert 'do not copy' in r.remediation[-1]['action']


def test_other_tenants_hosts_are_never_references():
    s = snap(EDGE)
    for d in s['devices'].values():
        d['tenant'] = 'blue'
    assert other_host_candidates(req(source='10.1.1.10', destination='10.2.2.20', port=22, tenant='red'), s) == []


def test_pool_members_are_references_for_each_other():
    c = other_host_candidates(req(source='10.1.1.10', destination='10.2.2.10', port=8080), ns_snap())
    assert [str(x.destination.address) for x in c] == ['10.2.2.11']


def res(vpn=(), identity=()):
    return SimpleNamespace(vpn_relations=list(vpn), identity=list(identity))


def test_vpn_protection_differences_are_reported():
    v = {'path': 'forward-1', 'hop': 0, 'device': 'R1', 'vpn': 'R1:MAP:10', 'state': 'UP-ACTIVE', 'selector': 'permit ip 10.1.0.0 0.0.255.255 10.2.0.0 0.0.255.255'}
    only_ref = _vpn_diffs(res(), res([v]))
    assert only_ref[0]['category'] == 'vpn' and 'reference flow only' in only_ref[0]['statement']
    other = _vpn_diffs(res([dict(v, vpn='R1:MAP:20', state='DOWN')]), res([v]))
    assert 'failing uses R1:MAP:20 (DOWN), reference uses R1:MAP:10 (UP-ACTIVE)' in other[0]['statement']
    assert _vpn_diffs(res([v]), res([copy.deepcopy(v)])) == []


def test_identity_differences_are_reported_by_role_and_attribute():
    s = {'authorization_profiles': ['Employee'], 'security_group': 'Employees', 'downloadable_acl': 'PERMIT_ALL', 'posture': 'Compliant',
         'access_device': 'SW1'}
    a = res(identity=[{'role': 'source', 'session': dict(s, authorization_profiles=['Guest'], downloadable_acl='GUEST_ONLY'), 'evidence': ['ev9']}])
    b = res(identity=[{'role': 'source', 'session': s, 'evidence': ['ev8']}])
    d = _identity_diffs(a, b)
    assert {x['statement'].split(':')[0] for x in d} == {'source authorization', 'source downloadable ACL'}
    assert all(x['category'] == 'identity' and x['device'] == 'SW1' for x in d)
    none = _identity_diffs(res(identity=[{'role': 'source', 'session': None}]), b)
    assert 'no ISE session' in none[0]['statement']


def test_identity_is_compared_end_to_end_against_a_working_colleague():
    from test_reachability_ise_267 import dacl_body, session, with_ise
    s = with_ise(session('10.1.1.10', user='guest1', dacl='GUEST', sgt='Guests'),
                 {'GUEST': {'status': 200, 'body': dacl_body(['permit udp any any eq 53', 'deny ip any any'], name='GUEST')},
                  'EMPLOYEE': {'status': 200, 'body': dacl_body(['permit ip any any'])}})
    s['ise']['sessions_raw']['10.1.1.30'] = {'status': 200, 'body': session('10.1.1.30')}
    r = compare(req(source='10.1.1.10', destination='10.2.2.10', port=443), s,
                reference={'source': '10.1.1.30', 'destination': '10.2.2.10', 'port': 443}, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and r.references[0]['usable']
    ident = [d for d in r.divergences if d['category'] == 'identity']
    assert any('downloadable ACL: failing GUEST, reference EMPLOYEE' in d['statement'] for d in ident)
    assert any('security group: failing Guests, reference Employees' in d['statement'] for d in ident)


# ── AC74: overlapping customer VPNs ──

def overlapping_customers(b_tunnel='up'):
    from test_reachability_core import brief, ios
    routes = ('Routing Table: CUST-A\n'
              'C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
              'C        169.254.1.0/30 is directly connected, Tunnel1\nL        169.254.1.1/32 is directly connected, Tunnel1\n'
              'S        172.20.0.0/16 is directly connected, Tunnel1\n'
              'Routing Table: CUST-B\n'
              'C        10.1.1.0/24 is directly connected, Gi3\nL        10.1.1.1/32 is directly connected, Gi3\n'
              'C        169.254.2.0/30 is directly connected, Tunnel2\nL        169.254.2.1/32 is directly connected, Tunnel2\n'
              'S        172.20.0.0/16 is directly connected, Tunnel2\n'
              'C        198.51.100.0/30 is directly connected, Gi2\nL        198.51.100.1/32 is directly connected, Gi2\n')
    cfg = ('vrf definition CUST-A\nvrf definition CUST-B\n'
           'interface Gi1\n vrf forwarding CUST-A\n ip address 10.1.1.1 255.255.255.0\n'
           'interface Gi3\n vrf forwarding CUST-B\n ip address 10.1.1.1 255.255.255.0\n'
           'interface Gi2\n ip address 198.51.100.1 255.255.255.252\n'
           'interface Tunnel1\n vrf forwarding CUST-A\n ip address 169.254.1.1 255.255.255.252\n tunnel source Gi2\n'
           ' tunnel destination 203.0.113.9\n tunnel mode ipsec ipv4\n tunnel protection ipsec profile P\n'
           'interface Tunnel2\n vrf forwarding CUST-B\n ip address 169.254.2.1 255.255.255.252\n tunnel source Gi2\n'
           ' tunnel destination 203.0.113.10\n tunnel mode ipsec ipv4\n tunnel protection ipsec profile P\n')
    rows = (('Gi1', '10.1.1.1', 'up', 'up'), ('Gi3', '10.1.1.1', 'up', 'up'), ('Gi2', '198.51.100.1', 'up', 'up'),
            ('Tunnel1', '169.254.1.1', 'up', 'up'), ('Tunnel2', '169.254.2.1', b_tunnel, b_tunnel))
    d = ios(routes, brief(*rows), cfg)
    d['outputs']['show crypto session brief'] = (' Peer            I/F          Username        Group/Phone/Pool    Status\n'
                                                 '203.0.113.9     Tu1                                              UA\n'
                                                 '203.0.113.10    Tu2                                              UA\n')
    return {'devices': {'PE': d}, 'collected_ms': NOW}


def test_overlapping_customer_vpns_stay_in_their_own_vrf():
    import pytest
    from reachability.engine import analyze
    from reachability.model import Clarification
    with pytest.raises(Clarification) as exc:
        analyze(req(source='10.1.1.10', destination='172.20.1.1'), overlapping_customers(), now_ms=NOW)
    assert exc.value.field == 'vrf'                                      # the same address in two customers is never guessed
    a = analyze(req(source='10.1.1.10', destination='172.20.1.1', vrf='CUST-A'), overlapping_customers(), now_ms=NOW)
    b = analyze(req(source='10.1.1.10', destination='172.20.1.1', vrf='CUST-B'), overlapping_customers(), now_ms=NOW)
    ra, rb = a.vpn_relations[0], b.vpn_relations[0]
    assert (ra['peers'], rb['peers']) == (['203.0.113.9'], ['203.0.113.10'])
    assert all(h.vrf == 'CUST-A' for p in a.paths for h in p.hops if h.device == 'PE')
    assert all(h.vrf == 'CUST-B' for p in b.paths for h in p.hops if h.device == 'PE')
    # one customer's tunnel failing never changes the other's answer
    a2 = analyze(req(source='10.1.1.10', destination='172.20.1.1', vrf='CUST-A'), overlapping_customers(b_tunnel='down'), now_ms=NOW)
    b2 = analyze(req(source='10.1.1.10', destination='172.20.1.1', vrf='CUST-B'), overlapping_customers(b_tunnel='down'), now_ms=NOW)
    assert a2.verdict.value == a.verdict.value and b2.verdict.value == 'BLOCKED'
    assert '203.0.113.10' not in str(a2.as_dict()['vpn_relations']) and '203.0.113.9' not in str(b2.as_dict()['vpn_relations'])
    # nor does one customer's answer (or its memory facts) list the other customer's tunnel
    from reachability import memory
    assert [v['peers'] for v in a.vpn] == [['203.0.113.9']] and [v['peers'] for v in b.vpn] == [['203.0.113.10']]
    assert '203.0.113.10' not in str(memory.facts(a)) and any('other VRFs' in l for l in a.limitations)

"""Spec 266 (issue #481, AC19): policy-based routing and route leaking between VRFs, evaluated from collected
evidence. A policy the release cannot evaluate makes the hop unknown; it is never treated as absent."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import iosxe, pbr  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.routing import Device  # noqa: E402
from test_reachability_core import NOW, brief, ios, req  # noqa: E402

ACL = ('ip access-list extended FROM-LOW\n permit ip 10.1.1.0 0.0.0.127 any\n'
       'ip access-list extended WEB\n permit tcp any any eq 443\n')


def triangle(route_map, r1_routes_extra='', acl=ACL):
    """10.1.1.0/24 - R1 =Gi2= R2 - 10.9.0.0/24 ; R1 =Gi3= R3 =Gi3= R2. R1's table sends 10.9.0.0/24 to R2."""
    r1_cfg = acl + 'interface Gi1\n ip address 10.1.1.1 255.255.255.0\n ip policy route-map PBR\n' + route_map
    r1 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
             'C        10.12.0.0/30 is directly connected, Gi2\nL        10.12.0.1/32 is directly connected, Gi2\n'
             'C        10.13.0.0/30 is directly connected, Gi3\nL        10.13.0.1/32 is directly connected, Gi3\n'
             + (r1_routes_extra or 'S        10.9.0.0/24 [1/0] via 10.12.0.2\n'),
             brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '10.12.0.1', 'up', 'up'), ('Gi3', '10.13.0.1', 'up', 'up')), r1_cfg)
    r2 = ios('C        10.9.0.0/24 is directly connected, Gi1\nL        10.9.0.1/32 is directly connected, Gi1\n'
             'C        10.12.0.0/30 is directly connected, Gi2\nL        10.12.0.2/32 is directly connected, Gi2\n'
             'C        10.23.0.0/30 is directly connected, Gi3\nL        10.23.0.1/32 is directly connected, Gi3\n'
             'S        10.1.1.0/24 [1/0] via 10.12.0.1\n',
             brief(('Gi1', '10.9.0.1', 'up', 'up'), ('Gi2', '10.12.0.2', 'up', 'up'), ('Gi3', '10.23.0.1', 'up', 'up')))
    r3 = ios('C        10.13.0.0/30 is directly connected, Gi2\nL        10.13.0.2/32 is directly connected, Gi2\n'
             'C        10.23.0.0/30 is directly connected, Gi3\nL        10.23.0.2/32 is directly connected, Gi3\n'
             'S        10.9.0.0/24 [1/0] via 10.23.0.1\nS        10.1.1.0/24 [1/0] via 10.13.0.1\n',
             brief(('Gi2', '10.13.0.2', 'up', 'up'), ('Gi3', '10.23.0.2', 'up', 'up')))
    return {'devices': {'R1': r1, 'R2': r2, 'R3': r3}}


TO_R3 = 'route-map PBR permit 10\n match ip address FROM-LOW\n set ip next-hop 10.13.0.2\n'


def fwd(r):
    return [p for p in r.paths if p.direction == 'forward']


def policy(r, kind='policy_routing'):
    return [x for x in r.routing_policy if x['kind'] == kind and x['path'].startswith('forward')]


def test_parse_reads_route_maps_in_sequence_and_the_policed_interfaces():
    cfg = ('route-map PBR permit 20\n match ip address B\n set ip vrf RED next-hop 10.0.0.1\n'
           'route-map PBR deny 5\n match ip address A C\n match ip address D\n'
           'route-map PBR permit 30\n set ip next-hop verify-availability 10.0.0.9 1 track 7\n'
           'interface Gi1\n ip policy route-map PBR\ninterface Gi2\n ipv6 policy route-map V6\n')
    p = pbr.parse(cfg)
    assert [e['seq'] for e in p['maps']['PBR']] == [5, 20, 30]
    assert p['maps']['PBR'][0]['match'] == [['A', 'C'], ['D']] and p['maps']['PBR'][0]['action'] == 'deny'
    assert p['maps']['PBR'][1]['set'] == {'vrf_next_hop': {'vrf': 'RED', 'next_hops': ['10.0.0.1']}}
    assert p['maps']['PBR'][2]['unsupported'] == ['set ip next-hop verify-availability 10.0.0.9 1 track 7']
    assert p['applied'] == {'Gi1': 'PBR'} and p['applied6'] == {'Gi2': 'V6'}


def test_a_matching_policy_overrides_the_routing_table_and_cites_the_route_map():
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(TO_R3), now_ms=NOW)
    path, = fwd(r)
    assert [h.device for h in path.hops] == ['R1', 'R3', 'R2']
    first = path.hops[0]
    assert first.next_hop == '10.13.0.2' and first.egress == 'Gi3'
    assert 'route-map PBR 10 on Gi1' in first.detail and 'next hop 10.13.0.2' in first.detail
    rec, = policy(r)
    assert (rec['device'], rec['interface'], rec['seq'], rec['decision'], rec['next_hop']) == ('R1', 'Gi1', 10, 'next_hop', '10.13.0.2')
    assert rec['evidence'] and 'policy routing on R1 Gi1 (route-map PBR 10): next_hop -> 10.13.0.2' in r.explanation
    # The return path follows R2's table, so the asymmetry is reported.
    assert any('asymmetric routing' in c['statement'] for c in r.contributing) and r.verdict.value == 'CONDITIONAL'


def test_a_packet_the_policy_does_not_match_follows_the_routing_table():
    r = analyze(req(source='10.1.1.200', destination='10.9.0.10'), triangle(TO_R3), now_ms=NOW)
    path, = fwd(r)
    assert [h.device for h in path.hops] == ['R1', 'R2'] and r.verdict.value == 'ALLOWED'
    rec, = policy(r)
    assert rec['decision'] == 'normal' and 'no entry of route-map PBR matches' in rec['note']


def test_a_deny_entry_and_an_unusable_next_hop_both_mean_normal_routing():
    deny = 'route-map PBR deny 5\n match ip address FROM-LOW\n' + TO_R3
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(deny), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R1', 'R2'] and 'deny entry' in policy(r)[0]['note']
    far = 'route-map PBR permit 10\n match ip address FROM-LOW\n set ip next-hop 10.77.0.1 10.13.0.2\n'
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(far), now_ms=NOW)
    rec, = policy(r)
    assert rec['next_hop'] == '10.13.0.2' and rec['skipped'] == ['10.77.0.1']     # first usable next hop wins
    gone = 'route-map PBR permit 10\n match ip address FROM-LOW\n set ip next-hop 10.77.0.1\n'
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(gone), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R1', 'R2'] and 'attached, up network' in policy(r)[0]['note']


def test_matches_are_anded_across_statements_and_ored_within_one():
    both = 'route-map PBR permit 10\n match ip address FROM-LOW\n match ip address WEB\n set ip next-hop 10.13.0.2\n'
    assert [h.device for h in fwd(analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(both), now_ms=NOW))[0].hops] == ['R1', 'R3', 'R2']
    assert [h.device for h in fwd(analyze(req(source='10.1.1.10', destination='10.9.0.10', port=22), triangle(both), now_ms=NOW))[0].hops] == ['R1', 'R2']
    either = 'route-map PBR permit 10\n match ip address WEB FROM-LOW\n set ip next-hop 10.13.0.2\n'
    assert [h.device for h in fwd(analyze(req(source='10.1.1.10', destination='10.9.0.10', port=22), triangle(either), now_ms=NOW))[0].hops] == ['R1', 'R3', 'R2']


def test_a_clause_that_is_not_evaluated_or_an_unknown_list_makes_the_hop_unknown():
    track = 'route-map PBR permit 10\n match ip address FROM-LOW\n set ip next-hop verify-availability 10.13.0.2 1 track 5\n'
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(track), now_ms=NOW)
    hop = fwd(r)[0].hops[-1]
    assert hop.decision == 'unknown' and 'verify-availability' in hop.detail and r.verdict.value == 'INDETERMINATE'
    missing = 'route-map PBR permit 10\n match ip address NOPE\n set ip next-hop 10.13.0.2\n'
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(missing), now_ms=NOW)
    assert fwd(r)[0].hops[-1].decision == 'unknown' and policy(r)[0]['decision'] == 'unknown'


def test_default_next_hop_only_applies_without_an_explicit_route():
    dflt = 'route-map PBR permit 10\n match ip address FROM-LOW\n set ip default next-hop 10.13.0.2\n'
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(dflt), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R1', 'R2'] and 'explicit route (10.9.0.0/24)' in policy(r)[0]['note']
    r = analyze(req(source='10.1.1.10', destination='10.9.0.10'), triangle(dflt, 'S*       0.0.0.0/0 [1/0] via 10.12.0.2\n'), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R1', 'R3', 'R2'] and policy(r)[0]['decision'] == 'default_next_hop'


def test_router_originated_traffic_is_not_policy_routed_by_an_interface_policy():
    r = analyze(req(source='10.1.1.1', destination='10.9.0.10'), triangle(TO_R3), now_ms=NOW)
    assert [h.device for h in fwd(r)[0].hops] == ['R1', 'R2'] and not policy(r)


LEAK_ROUTES = ('Routing Table: A\n'
               'C        10.40.0.0/24 is directly connected, Gi1\nL        10.40.0.1/32 is directly connected, Gi1\n'
               'B   +    10.60.0.0/24 is directly connected, 00:00:13, Gi3\n'
               'B   +    10.70.0.0/24 [20/0] via 10.50.0.2 (B), 00:01:11\n'
               'S        10.80.0.0/24 [1/0] via 10.30.0.2\n'
               'Routing Table: B\n'
               'C        10.50.0.0/24 is directly connected, Gi2\nL        10.50.0.1/32 is directly connected, Gi2\n'
               'C        10.60.0.0/24 is directly connected, Gi3\nL        10.60.0.1/32 is directly connected, Gi3\n'
               'C        10.30.0.0/30 is directly connected, Gi4\nL        10.30.0.1/32 is directly connected, Gi4\n')
LEAK_CFG = ('interface Gi1\n vrf forwarding A\n ip address 10.40.0.1 255.255.255.0\n'
            'interface Gi2\n vrf forwarding B\n ip address 10.50.0.1 255.255.255.0\n'
            'interface Gi3\n vrf forwarding B\n ip address 10.60.0.1 255.255.255.0\n'
            'interface Gi4\n ip address 10.30.0.1 255.255.255.252\n'
            'ip route vrf A 10.80.0.0 255.255.255.0 10.30.0.2 global\n')


def leaky():
    gi4 = 'C        10.30.0.0/30 is directly connected, Gi4\nL        10.30.0.1/32 is directly connected, Gi4\n'
    return {'devices': {'PE': ios(gi4 + LEAK_ROUTES.replace(gi4, ''),           # Gi4 is in the global table
                                  brief(('Gi1', '10.40.0.1', 'up', 'up'), ('Gi2', '10.50.0.1', 'up', 'up'),
                                        ('Gi3', '10.60.0.1', 'up', 'up'), ('Gi4', '10.30.0.1', 'up', 'up')), LEAK_CFG)}}


def test_route_parser_keeps_the_vrf_of_a_leaked_next_hop():
    tables = iosxe.parse_routes(LEAK_ROUTES)
    leaked = next(r for r in tables['A'] if r['prefix'] == '10.70.0.0/24')
    assert leaked['next_hops'] == [{'ip': '10.50.0.2', 'interface': None, 'vrf': 'B'}]
    same = iosxe.parse_routes('Routing Table: B\nB        10.71.0.0/24 [20/0] via 10.50.0.2 (B), 00:01:11\n')
    assert same['B'][0]['next_hops'] == [{'ip': '10.50.0.2', 'interface': None}]
    cfg = iosxe.parse_config(LEAK_CFG + 'ip route 10.81.0.0 255.255.255.0 10.30.0.2 tag 7 name core\n')
    assert cfg['static_routes'][0]['next_hop_vrf'] == 'default'
    assert cfg['static_routes'][1]['next_hop_vrf'] is None and cfg['static_routes'][1]['ad'] == 1


def test_leaked_routes_cross_vrfs_and_say_how():
    snap = leaky()
    by_nh = analyze(req(source='10.40.0.10', destination='10.70.0.9', vrf='A'), snap, now_ms=NOW)
    hop = fwd(by_nh)[0].hops[0]
    assert hop.next_hop == '10.50.0.2' and hop.egress == 'Gi2' and 'leaves VRF A for VRF B (route leaking)' in hop.detail
    leak, = policy(by_nh, 'vrf_change')
    assert (leak['from_vrf'], leak['to_vrf'], leak['how']) == ('A', 'B', 'next hop 10.50.0.2 in VRF B')
    by_if = analyze(req(source='10.40.0.10', destination='10.60.0.9', vrf='A'), snap, now_ms=NOW)
    assert fwd(by_if)[0].hops[0].decision == 'deliver' and policy(by_if, 'vrf_change')[0]['how'] == 'route 10.60.0.0/24 in VRF A points to Gi3 in VRF B'
    to_global = analyze(req(source='10.40.0.10', destination='10.80.0.9', vrf='A'), snap, now_ms=NOW)
    leak, = policy(to_global, 'vrf_change')
    assert (leak['to_vrf'], fwd(to_global)[0].hops[0].egress) == ('default', 'Gi4')
    assert 'VRF change on PE: A -> default' in to_global.explanation


def test_without_the_leak_the_vrfs_stay_separate():
    snap = leaky()
    out = snap['devices']['PE']['outputs']
    out['show ip route vrf *'] = out['show ip route vrf *'].replace('B   +    10.70.0.0/24 [20/0] via 10.50.0.2 (B), 00:01:11\n', '')
    r = analyze(req(source='10.40.0.10', destination='10.70.0.9', vrf='A'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'no route to 10.70.0.9 in VRF A' in r.root_causes[0]['statement']


def test_set_vrf_selects_another_table_and_ipv6_policy_is_named_not_assumed():
    snap = leaky()
    out = snap['devices']['PE']['outputs']
    out['show running-config | section x'] = LEAK_CFG.replace(
        'interface Gi1\n vrf forwarding A\n ip address 10.40.0.1 255.255.255.0\n',
        'interface Gi1\n vrf forwarding A\n ip address 10.40.0.1 255.255.255.0\n ip policy route-map SEL\n') + \
        'route-map SEL permit 10\n set vrf B\n'
    out['show ip route vrf *'] = out['show ip route vrf *'].replace('B   +    10.70.0.0/24 [20/0] via 10.50.0.2 (B), 00:01:11\n', '').replace(
        'C        10.50.0.0/24 is directly connected, Gi2\n', 'C        10.50.0.0/24 is directly connected, Gi2\nS        10.75.0.0/24 [1/0] via 10.50.0.2\n')
    r = analyze(req(source='10.40.0.10', destination='10.75.0.9', vrf='A'), snap, now_ms=NOW)
    hop = fwd(r)[0].hops[0]
    assert hop.egress == 'Gi2' and 'selected VRF B' in hop.detail
    rec, = policy(r)
    assert rec['decision'] == 'vrf' and rec['lookup_vrf'] == 'B'
    assert policy(r, 'vrf_change')[0]['how'] == 'policy-based routing'
    dev = Device('X', 'iosxe', None, {'default': []}, {'Gi1': {'addresses': ['10.0.0.1/24']}})
    hook = pbr.IosPbr({'X': dev}, {'X': {'interfaces': {}, 'static_routes': [], 'acls': {},
                                         'pbr': pbr.parse('interface Gi1\n ipv6 policy route-map V6\n')}})
    got = hook.route('X', 'Gi1', {'dst': '2001:db8::9', 'src': '2001:db8::1', 'protocol': 'tcp'}, 'default')
    assert 'not evaluated' in got['unknown'] and got['record']['family'] == 6
    assert hook.route('X', 'Gi1', {'dst': '10.9.9.9', 'src': '10.0.0.5', 'protocol': 'tcp'}, 'default') is None

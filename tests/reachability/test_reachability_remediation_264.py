"""Spec 264 (issue #481, AC59 and AC60): evidence-based recommendations for confirmed routing problems, naming
the prefix, VRF, next hop, routing mechanism and dependencies from collected evidence, and saying what is missing
rather than guessing."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability.engine import analyze  # noqa: E402
from test_reachability_core import NOW, brief, ios, req, two_routers  # noqa: E402

BACK = 'S        10.1.1.0/24 [1/0] via 10.12.0.1\n'


def routing(r):
    return [x for x in r.remediation if x.get('category') == 'routing']


def test_a_missing_route_names_prefix_vrf_next_hop_mechanism_and_dependencies():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(r2_extra=BACK), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    rec, = routing(r)
    assert (rec['device'], rec['vrf'], rec['problem']) == ('R1', 'default', 'no_route')
    assert (rec['prefix'], rec['prefix_source']) == ('10.2.2.0/24', 'connected on R2')
    assert (rec['next_hop'], rec['egress_interface'], rec['next_hop_device']) == ('10.12.0.2', 'Gi2', 'R2')
    assert rec['mechanism'] == 'static' and rec['kind'] == 'advisory'
    assert 'Add a route to 10.2.2.0/24 on R1 (VRF default) via 10.12.0.2' in rec['action'] and 'changes nothing' in rec['action']
    assert any('Gi2 on R1 up and 10.12.0.2 resolvable' in d for d in rec['dependencies'])
    assert not any('return route on R2' in d for d in rec['dependencies'])       # R2 already routes back
    assert any('re-run the analysis' in d for d in rec['dependencies']) and rec['needs'] == []
    assert 'recommendation: Add a route to 10.2.2.0/24' in r.explanation


def test_a_missing_return_route_is_a_dependency():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(), now_ms=NOW)
    rec, = routing(r)
    assert any('a return route on R2 (VRF default) to 10.1.1.10: none exists today' in d for d in rec['dependencies'])


def test_the_return_direction_gets_its_own_recommendation():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(r1_extra='S        10.2.2.0/24 [1/0] via 10.12.0.2\n'), now_ms=NOW)
    rec, = routing(r)
    assert (rec['direction'], rec['device'], rec['prefix'], rec['next_hop']) == ('return', 'R2', '10.1.1.0/24', '10.12.0.1')


def test_a_dynamic_protocol_both_sides_run_is_the_mechanism():
    ospf1 = 'O        10.9.9.0/24 [110/2] via 10.12.0.2, 00:01:00, Gi2\n'
    ospf2 = 'O        10.8.8.0/24 [110/2] via 10.12.0.1, 00:01:00, Gi2\n' + BACK
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(ospf1, ospf2), now_ms=NOW)
    rec, = routing(r)
    assert rec['mechanism'] == 'ospf' and 'Add 10.2.2.0/24 to ospf' in rec['action']
    assert any('ospf adjacency between R1 and R2' in d and 'R2 advertising 10.2.2.0/24' in d for d in rec['dependencies'])


def test_a_discard_route_needs_a_more_specific_route():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'),
                two_routers('S        10.0.0.0/8 is directly connected, Null0\n', BACK), now_ms=NOW)
    rec, = routing(r)
    assert (rec['problem'], rec['mechanism'], rec['prefix'], rec['next_hop']) == ('discard', 'more-specific route', '10.2.2.0/24', '10.12.0.2')
    assert any('summary or aggregate' in d for d in rec['dependencies'])


def test_a_down_egress_interface_is_restored_not_rerouted():
    snap = two_routers('S        10.2.2.0/24 [1/0] via 10.12.0.2\n', BACK)
    snap['devices']['R1']['outputs']['show ip interface brief'] = brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '10.12.0.1', 'down', 'down'))
    rec, = routing(analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW))
    assert (rec['problem'], rec['mechanism'], rec['next_hop'], rec['egress_interface']) == ('interface_down', 'interface', '10.12.0.2', 'Gi2')
    assert rec['action'].startswith('Restore Gi2 on R1')


def test_a_loop_never_recommends_a_device_already_in_the_loop():
    r = analyze(req(source='10.1.1.10', destination='10.3.3.3'),
                two_routers('S        10.3.3.0/24 [1/0] via 10.12.0.2\n', 'S        10.3.3.0/24 [1/0] via 10.12.0.1\n' + BACK), now_ms=NOW)
    rec, = routing(r)
    assert rec['problem'] == 'loop' and rec['next_hop'] is None and rec['prefix'] == '10.3.3.0/24'
    assert any('outside the collected evidence' in n for n in rec['needs']) and 'R1 -> R2 -> R1' in rec['action']


def test_an_unknown_destination_prefix_is_asked_for_not_invented():
    rec, = routing(analyze(req(source='10.1.1.10', destination='192.0.2.5'), two_routers(), now_ms=NOW))
    assert rec['prefix'] is None and any('the prefix that holds 192.0.2.5' in n for n in rec['needs'])


def test_a_prefix_only_in_another_vrf_is_route_leaking():
    r1 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
             'Routing Table: CUST\nC        10.5.5.0/24 is directly connected, Gi3\nL        10.5.5.1/32 is directly connected, Gi3\n',
             brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi3', '10.5.5.1', 'up', 'up')),
             'interface Gi3\n vrf forwarding CUST\n ip address 10.5.5.1 255.255.255.0\n')
    rec, = routing(analyze(req(source='10.1.1.10', destination='10.5.5.10'), {'devices': {'R1': r1}}, now_ms=NOW))
    assert rec['mechanism'] == 'route leaking' and rec['route_leak'] == {'from_vrf': 'CUST', 'to_vrf': 'default'}
    assert 'leak it into VRF default' in rec['action'] and any('not evaluated in this release' in d for d in rec['dependencies'])


def test_stale_evidence_and_non_routing_causes_get_no_routing_recommendation():
    snap = two_routers(r2_extra=BACK)
    for d in snap['devices'].values():
        d['collected_ms'] = NOW - 3 * 3600 * 1000
    assert routing(analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)) == []
    acl = two_routers('S        10.2.2.0/24 [1/0] via 10.12.0.2\n', BACK,
                      r1_cfg='interface Gi1\n ip access-group BLOCK in\nip access-list extended BLOCK\n deny ip any any\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), acl, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and routing(r) == []

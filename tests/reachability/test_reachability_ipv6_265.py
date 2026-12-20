"""Spec 265 (issue #481, AC02): IPv6 requests are analyzed on IPv6 evidence. IOS-XE IPv6 routing tables (default and
per VRF) and interfaces are parsed, link-local next hops resolve only on their own link, IPv4 access lists never
filter IPv6, IPv6 traffic filters are named but not evaluated, and IPv6 evidence is collected only for IPv6 questions."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import collect, iosxe  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, req, two_routers  # noqa: E402

HDR = ('IPv6 Routing Table - {vrf} - {n} entries\nCodes: C - Connected, L - Local, S - Static, U - Per-user Static route\n'
       '       B - BGP, R - RIP, H - NHRP, HG - NHRP registered\n')
R1_6 = HDR.format(vrf='default', n=5) + '''C   2001:DB8:1::/64 [0/0]
     via GigabitEthernet1, directly connected
L   2001:DB8:1::1/128 [0/0]
     via GigabitEthernet1, receive
C   2001:DB8:12::/64 [0/0]
     via Gi2, directly connected
L   2001:DB8:12::1/128 [0/0]
     via Gi2, receive
{extra}L   FF00::/8 [0/0]
     via Null0, receive
'''
R2_6 = HDR.format(vrf='default', n=5) + '''C   2001:DB8:2::/64 [0/0]
     via Gi1, directly connected
L   2001:DB8:2::1/128 [0/0]
     via Gi1, receive
C   2001:DB8:12::/64 [0/0]
     via Gi2, directly connected
L   2001:DB8:12::2/128 [0/0]
     via Gi2, receive
{extra}'''
BRIEF1 = 'GigabitEthernet1       [up/up]\n    FE80::1\n    2001:DB8:1::1\nGi2                    [up/up]\n    FE80::1:1\n    2001:DB8:12::1\n'
BRIEF2 = 'Gi1                    [up/up]\n    FE80::2\n    2001:DB8:2::1\nGi2                    [{st}]\n    FE80::2:2\n    2001:DB8:12::2\n'
TO_R2 = 'S   2001:DB8:2::/64 [1/0]\n     via FE80::2:2, Gi2\n'
BACK = 'S   2001:DB8:1::/64 [1/0]\n     via 2001:DB8:12::1\n'


def v6(r1_extra=TO_R2, r2_extra=BACK, r1_cfg='', st='up/up'):
    snap = two_routers(r1_cfg=r1_cfg)
    o1, o2 = snap['devices']['R1']['outputs'], snap['devices']['R2']['outputs']
    o1['show ipv6 route'], o1['show ipv6 interface brief'] = R1_6.format(extra=r1_extra), BRIEF1.replace('GigabitEthernet1', 'Gi1')
    o2['show ipv6 route'], o2['show ipv6 interface brief'] = R2_6.format(extra=r2_extra), BRIEF2.format(st=st)
    o1['show ipv6 route'] = o1['show ipv6 route'].replace('GigabitEthernet1', 'Gi1')
    return snap


def q(**kw):
    return req(source=kw.pop('source', '2001:db8:1::10'), destination=kw.pop('destination', '2001:db8:2::20'), **kw)


def test_ipv6_route_parser_reads_real_ios_xe_output_shapes():
    t = iosxe.parse_ipv6_routes(R1_6.format(extra=TO_R2))
    routes = {r['prefix']: r for r in t['default']}
    assert routes['2001:db8:1::/64']['protocol'] == 'connected' and routes['2001:db8:1::/64']['next_hops'] == [{'ip': None, 'interface': 'GigabitEthernet1'}]
    assert routes['2001:db8:2::/64']['next_hops'] == [{'ip': 'fe80::2:2', 'interface': 'Gi2'}] and routes['2001:db8:2::/64']['ad'] == 1
    assert routes['ff00::/8']['next_hops'] == [{'ip': None, 'interface': 'Null0'}]
    vrf = iosxe.parse_ipv6_routes(HDR.format(vrf='CUST', n=1) + 'O   2001:DB8:9::/48 [110/20]\n     via FE80::9, Gi3\n', 'CUST')
    assert vrf['CUST'][0]['protocol'] == 'ospfv3'
    with pytest.raises(iosxe.ParseError):
        iosxe.parse_ipv6_routes('% IPv6 routing table * does not exist')
    with pytest.raises(iosxe.ParseError):
        iosxe.parse_ipv6_routes(HDR.format(vrf='default', n=1) + 'ZZ  2001:DB8::/64 [0/0]\n')


def test_ipv6_interface_brief_includes_link_local_and_skips_unassigned():
    rows = iosxe.parse_ipv6_interface_brief('Gi1  [up/up]\n    FE80::1\n    2001:DB8:1::1\nGi2  [administratively down/down]\n    unassigned\n')
    assert rows['Gi1'] == {'status': 'up', 'up': True, 'addresses': ['fe80::1', '2001:db8:1::1']} and rows['Gi2']['addresses'] == []


def test_ipv6_flow_is_routed_across_a_link_local_next_hop_and_back():
    r = analyze(q(), v6(), now_ms=NOW)
    fwd = [p for p in r.paths if p.direction == 'forward'][0]
    assert [h.device for h in fwd.hops] == ['R1', 'R2'] and fwd.hops[0].next_hop == 'fe80::2:2'
    assert r.verdict.value == 'ALLOWED' and any(p.direction == 'return' and p.status.value == 'ALLOWED' for p in r.paths)


def test_a_missing_ipv6_route_is_blocked_with_an_ipv6_recommendation():
    r = analyze(q(), v6(r1_extra=''), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'no route to 2001:db8:2::20' in r.root_causes[0]['statement']
    rec = [x for x in r.remediation if x.get('category') == 'routing'][0]
    assert (rec['prefix'], rec['next_hop'], rec['egress_interface']) == ('2001:db8:2::/64', '2001:db8:12::2', 'Gi2')


def test_ipv4_access_lists_never_filter_ipv6_and_ipv6_filters_are_named():
    deny4 = 'interface Gi1\n ip access-group BLOCK in\nip access-list extended BLOCK\n deny ip any any\n'
    assert analyze(q(), v6(r1_cfg=deny4), now_ms=NOW).verdict.value == 'ALLOWED'
    f6 = 'interface Gi1\n ipv6 address 2001:DB8:1::1/64\n ipv6 traffic-filter V6IN in\n'
    r = analyze(q(), v6(r1_cfg=f6), now_ms=NOW)
    # Without the IPv6 list contents the filter is named and undecided (spec 273 evaluates it when collected).
    assert r.verdict.value == 'CONDITIONAL' and any('IPv6 traffic filter V6IN' in h['statement'] for h in r.hypotheses)


def test_an_ambiguous_link_local_next_hop_is_never_guessed():
    snap = v6()
    snap['devices']['R3'] = dict(snap['devices']['R2'], outputs=dict(snap['devices']['R2']['outputs']))
    snap['devices']['R3']['outputs']['show ipv6 interface brief'] = 'Gi9  [up/up]\n    FE80::2:2\n    2001:DB8:99::1\n'
    r = analyze(q(), snap, now_ms=NOW)
    fwd = [p for p in r.paths if p.direction == 'forward'][0]
    assert [h.device for h in fwd.hops] == ['R1', 'R2']           # R2 shares 2001:db8:12::/64 with R1 Gi2; R3 does not
    snap['devices']['R3']['outputs']['show ipv6 interface brief'] = 'Gi2  [up/up]\n    FE80::2:2\n    2001:DB8:12::3\n'
    r = analyze(q(), snap, now_ms=NOW)
    assert any('configured on more than one managed device' in h.detail for p in r.paths for h in p.hops)
    assert r.verdict.value == 'INDETERMINATE'


def test_an_unreadable_ipv6_table_is_a_limitation_and_keeps_ipv4():
    snap = v6()
    snap['devices']['R2']['outputs']['show ipv6 route'] = '% IPv6 routing table default does not exist'
    r = analyze(q(), snap, now_ms=NOW)
    assert any('R2: IPv6 routing table' in l for l in r.limitations) and r.verdict.value != 'ALLOWED'
    assert analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW).paths[0].hops[0].device == 'R1'


def test_ipv6_evidence_is_collected_only_for_ipv6_questions():
    ran = []
    cfg = 'interface Gi3\n vrf forwarding CUST\nvrf definition bad;name\n'

    def run(c):
        ran.append(c)
        return cfg if c.startswith('show running') else ''
    collect.collect_iosxe('R1', run, budget=Budget(max_device_queries=5, max_commands=40), now_ms=NOW)
    assert not any(c.startswith('show ipv6') for c in ran)
    ran.clear()
    collect.collect_iosxe('R1', run, budget=Budget(max_device_queries=5, max_commands=40), now_ms=NOW, ipv6=True)
    assert 'show ipv6 route' in ran and 'show ipv6 interface brief' in ran and 'show ipv6 route vrf CUST' in ran
    assert iosxe.allowed('show ipv6 route vrf CUST') and not iosxe.allowed('show ipv6 route vrf X; reload')
    assert not iosxe.allowed('show ipv6 route vrf *')


def test_a_cached_ipv4_collection_is_refreshed_for_an_ipv6_question(tmp_path):
    ran = []
    run = lambda c: ran.append(c) or ''  # noqa: E731
    collect.collect_iosxe('R1', run, budget=Budget(max_device_queries=5, max_commands=40), cache=str(tmp_path), now_ms=NOW)
    n = len(ran)
    collect.collect_iosxe('R1', run, budget=Budget(max_device_queries=5, max_commands=40), cache=str(tmp_path), now_ms=NOW)
    assert len(ran) == n                                            # IPv4 reuse unchanged
    collect.collect_iosxe('R1', run, budget=Budget(max_device_queries=5, max_commands=40), cache=str(tmp_path), now_ms=NOW, ipv6=True)
    assert 'show ipv6 route' in ran[n:]


def test_bigip_ipv6_self_ips_and_default_inet6_route():
    from reachability import f5
    dev = f5.device_from_rest('B1', {'net/self': {'items': [{'name': 's6', 'address': '2001:db8:5::10/64', 'vlan': '/Common/internal'}]},
                           'net/route': {'items': [{'name': 'd6', 'network': 'default-inet6', 'gw': '2001:db8:5::1'},
                                                   {'name': 'd4', 'network': 'default', 'gw': '10.0.0.1'}]}})
    prefixes = {str(r.prefix) for r in dev.ribs['default']}
    assert {'::/0', '0.0.0.0/0', '2001:db8:5::/64'} <= prefixes and dev.owns('2001:db8:5::10', 'default') == 'self:s6'

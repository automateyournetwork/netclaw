"""Original, synthetic NX-OS regression cases. No live network or customer evidence."""
import json
from types import SimpleNamespace

import pytest

from test_reachability_core import NOW, req
from reachability import collect, engine, iosxe, nxos, nxos_routes, routing
from reachability.model import Budget, BudgetExhausted, Clarification, Verdict
from reachability.targeted import Inventory, analyze_targeted

FLOW = req(source='192.0.2.4', destination='198.51.100.44', vrf='blue', tenant='test')
FLOW6 = req(source='2001:db8:1::4', destination='2001:db8:2::44', vrf='blue', tenant='test')
V4 = '''IP Route Table for VRF "blue"
'*' denotes best ucast next-hop
192.0.2.0/24, ubest/mbest: 1/0, attached
    *via 192.0.2.1, Vlan10, [0/0], 1d02h, direct
192.0.2.1/32, ubest/mbest: 1/0, attached
    *via 192.0.2.1, Vlan10, [0/0], 1d02h, local
198.51.100.0/24, ubest/mbest: 1/0, attached
    *via 198.51.100.1, Po20, [0/0], 1d02h, direct
'''
V6 = '''IPv6 Routing Table for VRF "blue"
2001:db8:1::/64, ubest/mbest: 1/0, attached
    *via 2001:db8:1::1, Vlan10, [0/0], 1d02h, direct
2001:db8:2::/64, ubest/mbest: 1/0, attached
    *via 2001:db8:2::1, Po20, [0/0], 1d02h, direct
'''


def evidence():
    return {'show version': 'Cisco Nexus Operating System (NX-OS) Software',
            nxos.ROUTES[4]: V4, nxos.ROUTES[6]: V6,
            nxos.BRIEF[4]: '''IP Interface Status for VRF "blue"(2)
Interface   IP Address   Interface Status
Vlan10     192.0.2.1    protocol-up/link-up/admin-up
Po20       198.51.100.1 protocol-up/link-up/admin-up''',
            nxos.BRIEF[6]: '''IPv6 Interface Status for VRF "blue"(2)
Vlan10     2001:db8:1::1   up/up/up
           fe80::1
Po20       2001:db8:2::1   up/up/up
           fe80::2''',
            nxos.CONFIG: '''interface Vlan10
  vrf member blue
  ip address 192.0.2.1/24
  ip access-group CLIENT in
  ipv6 address 2001:db8:1::1/64
  ipv6 traffic-filter CLIENT6 in
interface port-channel20
  vrf member blue
  ip address 198.51.100.1/24
  ipv6 address 2001:db8:2::1/64
  ip access-group REPLY in''',
            nxos.VLAN: '10 clients active Eth1/5, Eth1/6',
            nxos.BUNDLE: '20 Po20(RU) Eth LACP Eth1/1(P)\n                     Eth1/2(D)',
            nxos.VPC: '', nxos.HSRP: '',
            nxos.ACCESS: '''IP access list CLIENT
  10 permit tcp 192.0.2.0/24 198.51.100.44/32 eq 443 [match=7]
  20 deny ip any any
IP access list REPLY
  10 permit tcp any any established
IPv6 access list CLIENT6
  10 permit tcp 2001:db8:1::/64 2001:db8:2::44/128 eq 443
  20 deny ipv6 any any'''}


def snapshot(out, **devices):
    return {'devices': {'leaf': {'platform': 'nx-os', 'outputs': out, 'tenant': 'test', 'collected_ms': NOW},
                        **devices}}


def run(out, flow=FLOW, **devices):
    return engine.analyze(flow, snapshot(out, **devices), now_ms=NOW)


@pytest.mark.parametrize('flow,acl', [(FLOW, 'CLIENT'), (FLOW6, 'CLIENT6')])
def test_family_paths_and_topology(flow, acl, monkeypatch):
    monkeypatch.setattr(iosxe, 'parse_routes', lambda *_: pytest.fail('wrong parser'))
    r = run(evidence(), flow)
    assert r.verdict is Verdict.ALLOWED, r.as_dict()
    assert [p.direction for p in r.paths] == ['forward', 'return']
    assert [p.hops[0].egress for p in r.paths] == ['port-channel20', 'Vlan10']
    assert r.paths[0].policy[0]['acl'] == acl and r.paths[0].policy[0]['entry']['seq'] == 10
    assert all(e.platform == 'nxos' and e.tenant == 'test' for e in r.evidence)
    assert r.evidence[0].observation == nxos.ROUTES[flow.source.family]
    assert {e['relation'] for e in r.topology['edges']} >= {'svi_for', 'bundled', 'not_bundled'}
    if flow is FLOW:
        assert r.paths[0].policy[0]['entry']['hits'] == 7 and r.paths[1].policy[0]['decision'] == 'permit'
    else:
        assert any('fe80::2/64' in n.get('addresses', []) for n in r.topology['nodes'])
    json.dumps(r.as_dict())


def test_return_only_deny_and_implicit_deny():
    out = evidence()
    out[nxos.ACCESS] = out[nxos.ACCESS].replace('permit tcp any any established', 'deny tcp any any established')
    r = run(out)
    assert r.verdict is Verdict.BLOCKED and r.paths[0].status is Verdict.ALLOWED
    assert 'REPLY' in r.root_causes[0]['statement'] and r.paths[1].policy[0]['acl'] == 'REPLY'
    out[nxos.ACCESS] = 'IP access list CLIENT\n  10 permit udp any any'
    r = run(out)
    assert r.verdict is Verdict.BLOCKED and 'implicit' in r.paths[0].reason


@pytest.mark.parametrize('flow,direction', [(FLOW, 'in'), (FLOW, 'out'), (FLOW6, 'in'), (FLOW6, 'out')])
def test_ordered_deny_applies_in_either_direction(flow, direction):
    out = evidence()
    binding = 'ip access-group CLIENT' if flow is FLOW else 'ipv6 traffic-filter CLIENT6'
    if direction == 'out':
        out[nxos.CONFIG] = out[nxos.CONFIG].replace(binding + ' in', '') + '\n  ' + binding + ' out'
    out[nxos.ACCESS] = out[nxos.ACCESS].replace('10 permit tcp', '10 deny tcp')
    r = run(out, flow)
    assert r.verdict is Verdict.BLOCKED and r.paths[0].policy[0]['direction'] == direction
    assert r.paths[0].policy[0]['entry']['seq'] == 10 and r.root_causes[0]['evidence']


@pytest.mark.parametrize('flow', [FLOW, FLOW6])
@pytest.mark.parametrize('text', ['', '% invalid input', 'IP access list CLIENT\nIPv6 access list CLIENT6',
                                   'IP access list CLIENT\n 10 permit bogus any any\n 20 permit ip any any',
                                   'IP access list CLIENT\n 10 permit ip any any\n --More--'])
def test_unreadable_empty_unknown_or_truncated_policy_never_permits(flow, text):
    out = evidence()
    out[nxos.ACCESS] = text
    r = run(out, flow)
    assert r.verdict is Verdict.CONDITIONAL and r.paths[0].policy[0]['decision'] == 'unknown'


@pytest.mark.parametrize('key,replacement', [(nxos.VLAN, '10 clients suspended Eth1/5'),
                                              (nxos.BUNDLE, '20 Po20(RD) Eth LACP Eth1/1(D)'),
                                              (nxos.BRIEF[4], 'Po20 198.51.100.1 protocol-down/link-down/admin-up')])
def test_down_svi_or_bundle_blocks(key, replacement):
    out = evidence()
    out[key] = replacement
    r = run(out)
    assert r.verdict is Verdict.BLOCKED and 'down' in r.root_causes[0]['statement']


@pytest.mark.parametrize('key', [nxos.VLAN, nxos.BUNDLE, nxos.CONFIG, nxos.BRIEF[4]])
def test_incomplete_interface_evidence_is_explicit(key):
    out = evidence()
    del out[key]
    r = run(out)
    assert r.verdict is Verdict.CONDITIONAL and any('unavailable' in item for item in r.limitations)


def test_vpc_peer_health_and_hsrp_evidence():
    out = evidence()
    out[nxos.CONFIG] += '\n  vpc 2'
    out[nxos.VPC] = 'Peer status : peer adjacency formed ok\n2 Po20 up success success 10'
    out[nxos.HSRP] = 'Vlan10 11 110 P Active local 192.0.2.2 192.0.2.254'
    r = run(out)
    assert r.verdict is Verdict.ALLOWED
    assert any(n['kind'] == 'vpc' and n['peer_up'] for n in r.topology['nodes'])
    assert any(g.get('active') == 'leaf' for g in r.ha)
    out[nxos.VPC] = 'Peer status : down\n2 Po20 up failed inconsistent -'
    assert run(out).verdict is Verdict.CONDITIONAL


@pytest.mark.parametrize('bad', [None, '', 42, {}, {'vrf': None}, V4 + '\n--More--', V4 + '\n% Error',
                                 V4.replace('1/0', '2/0'), V4.replace('Po20', 'fakeInterface'),
                                 V4.split('198.51.100.1')[0], V4 + 'partially read device response',
                                 V4.replace('198.51.100.0/24', '999.51.100.0/24'), V6])
def test_bad_or_incomplete_rib_never_proves_missing_route(bad):
    out = evidence()
    out[nxos.ROUTES[4]] = bad
    r = run(out)
    assert r.verdict is Verdict.INDETERMINATE and not r.root_causes and not r.remediation
    assert any('NX-OS evidence excluded' in note for note in r.limitations)


def test_missing_family_cannot_fall_back_to_other_rib():
    out = evidence()
    del out[nxos.ROUTES[6]]
    assert run(out, FLOW6).verdict is Verdict.INDETERMINATE
    assert run(out).verdict is Verdict.ALLOWED


def test_discard_does_not_require_next_hop_and_backup_is_ignored():
    out = evidence()
    out[nxos.ROUTES[4]] += '''198.51.100.44/32, ubest/mbest: 1/0
 *via Null0, [1/0], 1d02h, static
 via 198.51.100.5, [120/10], 1d00h, rip
'''
    r = run(out)
    assert r.verdict is Verdict.BLOCKED and 'discard' in r.root_causes[0]['statement']


def test_selected_ecmp_and_recursive_leak():
    raw = V4 + '''203.0.113.0/24, ubest/mbest: 2/0
 *via 10.4.1.2%red, [20/0], 1d02h, bgp-64496, external
 *via 10.4.1.3%red, [20/0], 1d02h, bgp-64496, external
IP Route Table for VRF "red"
10.4.1.0/24, ubest/mbest: 1/0, attached
 *via 10.4.1.1, Eth1/3, [0/0], 1d02h, direct
'''
    ribs = nxos_routes.parse(raw, 4)
    entries, problem = routing.resolve(ribs['blue'], '203.0.113.1', ribs=ribs)
    assert problem is None
    assert {(e['interface'], e['via_vrf'], e['next_hop']) for e in entries} == {
        ('Ethernet1/3', 'red', '10.4.1.2'), ('Ethernet1/3', 'red', '10.4.1.3')}


def test_unresolved_vrf_and_overlay_do_not_create_route_recommendations():
    for path in ('10.9.1.2%other, [20/0], 1d02h, bgp-64496, external',
                 '10.9.1.2, [20/0], 1d02h, bgp-64496, encap: VXLAN'):
        out = evidence()
        out[nxos.ROUTES[4]] += '198.51.100.44/32, ubest/mbest: 1/0\n *via ' + path
        r = run(out)
        assert r.verdict is Verdict.INDETERMINATE and not r.remediation


def test_genie_structured_evidence_matches_text_and_incomplete_best_is_rejected():
    out = evidence()
    paths = {}
    for cidr, addr, iface, proto in [('192.0.2.0/24', '192.0.2.1', 'Vlan10', 'direct'),
                                     ('192.0.2.1/32', '192.0.2.1', 'Vlan10', 'local'),
                                     ('198.51.100.0/24', '198.51.100.1', 'port-channel20', 'direct')]:
        hop = {'next_hop': addr, 'outgoing_interface': iface, 'source_protocol': proto,
               'route_preference': 0, 'metric': 0, 'best_ucast_nexthop': True}
        paths[cidr] = {'active': True, 'ubest': 1, 'next_hop': {'next_hop_list': {'1': hop}}}
    data = {'vrf': {'blue': {'address_family': {'ipv4': {'routes': paths}}}}}
    out[nxos.ROUTES[4]] = data
    out[nxos.BRIEF[4]] = {'interface': {n: {'interface_status': 'protocol-up/link-up/admin-up',
                                            'ip_address': a, 'vrf': 'blue'}
                                        for n, a in [('Po20', '198.51.100.1'), ('Vlan10', '192.0.2.1')]}}
    assert nxos_routes.parse(data, 4) == nxos_routes.parse(V4, 4)
    assert run(out).paths == run(evidence()).paths
    hop['best_ucast_nexthop'] = False
    assert run(out).verdict is Verdict.INDETERMINATE


def test_mixed_nxos_and_ios_next_hop_and_reply_in_targeted_mode():
    out = evidence()
    out[nxos.ROUTES[4]] = V4.replace('198.51.100.', '203.0.113.') + '''198.51.100.0/24, ubest/mbest: 1/0
 *via 203.0.113.2, Po20, [110/20], 01:53:42, ospf-2, intra
'''
    for key in (nxos.CONFIG, nxos.BRIEF[4]):
        out[key] = out[key].replace('198.51.100.', '203.0.113.')
    edge = {'platform': 'iosxe', 'collected_ms': NOW, 'tenant': 'test', 'outputs': {
        'show ip route': '''Routing Table: blue
Codes: C - connected, S - static
C    203.0.113.0/24 is directly connected, GigabitEthernet1
C    198.51.100.0/24 is directly connected, GigabitEthernet2
S    192.0.2.0/24 [1/0] via 203.0.113.1, GigabitEthernet1''',
        'show ip interface brief': '''Interface IP-Address OK? Method Status Protocol
GigabitEthernet1 203.0.113.2 YES manual up up
GigabitEthernet2 198.51.100.1 YES manual up up''',
        'show running-config': '''interface GigabitEthernet1
 vrf forwarding blue
 ip address 203.0.113.2 255.255.255.0
!
interface GigabitEthernet2
 vrf forwarding blue
 ip address 198.51.100.1 255.255.255.0
!'''}}
    inventory = Inventory({'leaf': {'platform': 'NX-OS', 'addresses': ['192.0.2.1/24', '203.0.113.1/24']},
                           'edge': {'platform': 'iosxe', 'addresses': ['203.0.113.2/24', '198.51.100.1/24']},
                           'unrelated': {'platform': 'nxos', 'addresses': ['10.10.10.1/24']}})
    devices = snapshot(out, edge=edge)['devices']
    result, trace = analyze_targeted(FLOW, inventory, lambda n, _: devices[n], budget=Budget(), now_ms=NOW)
    assert trace['queried'] == ['leaf', 'edge'] and trace['rounds'] == 2, result.as_dict()
    assert result.verdict is Verdict.ALLOWED, result.as_dict()
    assert [[h.device for h in p.hops] for p in result.paths] == [['leaf', 'edge'], ['edge', 'leaf']]


def test_config_minimization_budget_and_cache(tmp_path):
    out = evidence()
    out[nxos.CONFIG] += '\n  description NEVER_RETAIN\n  ip ospf authentication-key NEVER_RETAIN'
    cache = tmp_path.resolve() / 'cache'
    calls = []

    def read(command):
        assert nxos.allowed(command)
        calls.append(command)
        return out[command]

    budget = Budget()
    args = dict(budget=budget, cache=cache, now_ms=NOW, tenant='test')
    data = collect.collect_nxos('leaf', read, **args)
    assert tuple(calls) == nxos.COMMANDS and budget.commands == len(calls) and budget.device_queries == 1
    file = cache / 'leaf.json'
    assert 'NEVER_RETAIN' not in json.dumps(data) + file.read_text() and file.stat().st_mode & 0o077 == 0
    assert collect.collect_nxos('leaf', read, **args)['reused']
    assert budget.device_queries == 1
    collect.collect_nxos('leaf', read, **args, ipv6=True)
    assert budget.device_queries == 2 and tuple(calls[-2:]) == nxos.V6_COMMANDS
    collect.collect_nxos('leaf', read, **dict(args, tenant='other'))
    collect.collect_nxos('leaf', read, **dict(args, tenant='other', now_ms=NOW + 999999))
    assert budget.device_queries == 4
    with pytest.raises(BudgetExhausted):
        collect.collect_nxos('other', read, cache=cache, budget=Budget(max_commands=1))
    assert not (cache / 'other.json').exists()


@pytest.mark.parametrize('bad', ['show run', 'show version\n', 'show running-config', 'show access-lists | redirect x',
                                 'show version ; show user', 'show ip route vrf red', 'ping 192.0.2.1', None])
def test_allowlist_is_exact(bad):
    assert not nxos.allowed(bad)


@pytest.mark.parametrize('targeted', [False, True])
def test_live_dispatch_uses_pinned_connection_without_active_commands(targeted, monkeypatch, tmp_path):
    import analyze
    path = tmp_path / 'devices.yaml'
    path.write_text('''devices:
  leaf:
    os: NX-OS
    custom: {tenant: test}
    connections: {cli: {ip: 192.0.2.1, protocol: ssh}}
    credentials: {default: {username: fixture, password: "%ENV{SYNTHETIC_LOGIN}"}}
''')
    monkeypatch.setenv('SYNTHETIC_LOGIN', 'synthetic')
    monkeypatch.setenv('REACHABILITY_KNOWN_HOSTS', str(path))
    calls = []

    def fake(host, user, value, *, allow, known_hosts, lab_allow_unknown, **kw):
        assert host == '192.0.2.1' and known_hosts == str(path) and not lab_allow_unknown
        assert allow is nxos.allowed and user == 'fixture'
        calls.append(host)
        return evidence().__getitem__

    monkeypatch.setattr(collect, 'ssh_runner', fake)
    args = SimpleNamespace(testbed=path, tenant='test', cache=None, bigip=None, ipv6=True)
    budget = Budget()
    if targeted:
        fetch = analyze.targeted_fetch(args, budget)
        with pytest.raises(analyze.platforms.UnsupportedTarget):
            fetch('leaf', {'platform': 'iosxe'})
        data = fetch('leaf', {'platform': 'nxos', 'tenant': 'test'})
    else:
        data = analyze.live_snapshot(args, budget)['devices']['leaf']
        assert not args.ios_runner_factory
    assert calls == ['192.0.2.1'] and data['platform'] == 'nxos'
    assert budget.device_queries == 1 and budget.commands == len(nxos.COMMANDS + nxos.V6_COMMANDS)
    assert run(data['outputs'], FLOW6).verdict is Verdict.ALLOWED


@pytest.mark.parametrize('source', ['192.0.2.1', '192.0.2.4'])
def test_overlapping_routing_contexts_require_disambiguation(source):
    out = evidence()
    out[nxos.ROUTES[4]] += V4.replace('blue', 'red').replace('Vlan10', 'Vlan11').replace('Po20', 'Po21')
    with pytest.raises(Clarification):
        run(out, req(source=source, destination='198.51.100.44'))
    assert run(out).verdict is Verdict.ALLOWED


@pytest.mark.parametrize('version', ['Cisco IOS XE software', 'unrecognized', ''])
def test_identity_checked_before_config_or_forwarding_reads(version):
    calls = []
    with pytest.raises(collect.CollectionRefused, match='nxos_identity_unconfirmed'):
        collect.collect_nxos('leaf', lambda cmd: calls.append(cmd) or version, budget=Budget())
    assert calls == ['show version']


def test_conflicting_interface_scope_and_acl_order_stop_analysis():
    out = evidence()
    out[nxos.CONFIG] = out[nxos.CONFIG].replace('vrf member blue', 'vrf member unrelated')
    assert run(out).verdict is Verdict.INDETERMINATE
    out = evidence()
    out[nxos.ACCESS] = out[nxos.ACCESS].replace('20 deny ip any any', '5 deny ip any any')
    assert run(out).verdict is Verdict.INDETERMINATE


def test_missing_reply_list_and_unmodeled_policy_do_not_allow():
    out = evidence()
    out[nxos.ACCESS] = out[nxos.ACCESS].replace('IP access list REPLY', 'IP access list OTHER')
    assert run(out).verdict is Verdict.CONDITIONAL
    out = evidence()
    out[nxos.CONFIG] += '\n  ip policy route-map hidden'
    r = run(out)
    assert r.verdict is Verdict.CONDITIONAL and any('unmodeled' in item for item in r.limitations)

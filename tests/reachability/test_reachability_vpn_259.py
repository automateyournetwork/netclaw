"""Issue #481 milestone 7 (spec 259): IOS and IOS-XE site-to-site IPsec. Remote prefixes discovered without the
remote network (AC68), policy- and route-based VPNs (AC69), inactive ones included (AC70), remote sources and
destinations (AC71), routing, selectors, NAT and state correlated (AC72), classifications (AC73), the last
verified hop (AC75), a tunnel is not end-to-end proof (AC76), and NAT-related selector mismatches (AC65)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import iosxe, vpn  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from test_reachability_core import NOW, brief, ios, req  # noqa: E402

ROUTES = ('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
          'C        10.1.2.0/24 is directly connected, Gi3\nL        10.1.2.1/32 is directly connected, Gi3\n'
          'C        198.51.100.0/30 is directly connected, Gi2\nL        198.51.100.1/32 is directly connected, Gi2\n'
          'S*       0.0.0.0/0 [1/0] via 198.51.100.2\n')
BASE = ('interface Gi1\n ip address 10.1.1.1 255.255.255.0\n{in1}'
        'interface Gi3\n ip address 10.1.2.1 255.255.255.0\n'
        'interface Gi2\n ip address 198.51.100.1 255.255.255.252\n crypto map SITES\n{out2}'
        'ip access-list extended TO-HQ\n permit ip 10.1.1.0 0.0.0.255 172.16.0.0 0.0.255.255\n'
        'crypto map SITES 10 ipsec-isakmp\n set peer 203.0.113.2\n set transform-set TS\n match address TO-HQ\n')
UP = ' Peer            I/F          Username        Group/Phone/Pool    Status\n203.0.113.2     Gi2                                              UA\n'


def branch(extra='', sessions=UP, in1='', out2='', routes=ROUTES, iface_rows=()):
    rows = [('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '198.51.100.1', 'up', 'up'), ('Gi3', '10.1.2.1', 'up', 'up'), *iface_rows]
    d = ios(routes, brief(*rows), BASE.format(in1=in1, out2=out2) + extra)
    if sessions is not None:
        d['outputs']['show crypto session brief'] = sessions
    return {'devices': {'BR1': d}}


def test_collection_reads_crypto_maps_but_never_keys():
    section = iosxe.COMMANDS[5]
    assert '^crypto map' in section and '^crypto ipsec' in section
    assert 'keyring' not in section and 'isakmp' not in section and 'pki' not in section
    assert 'show crypto session brief' in iosxe.COMMANDS


def test_policy_based_vpn_discovered_and_correlated():
    r = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    inv = r.vpn[0]
    assert (inv['kind'], inv['peers'], inv['remote_prefixes'], inv['state']) == ('policy-based', ['203.0.113.2'], ['172.16.0.0/16'], 'up-active')
    assert inv['classification'] == {'configuration': 'configured', 'remote_prefixes': 'inferred', 'state': 'operational'}
    rel = r.vpn_relations[0]
    assert rel['role'] == 'remote-destination' and rel['selector'].startswith('permit ip 10.1.1.0') and rel['route'] == '0.0.0.0/0'
    last = r.paths[0].hops[-1]
    assert 'VPN peer 203.0.113.2' in last.detail and 'BR1 is the last verified hop' in last.detail
    assert r.verdict.value == 'INDETERMINATE'                        # AC76: the tunnel does not prove delivery
    assert any('not proof that the remote network delivers' in l for l in r.limitations)


def test_an_inactive_vpn_is_still_reported():
    r = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(sessions=' Peer   I/F   Username   Group/Phone/Pool   Status\n'), now_ms=NOW)
    assert r.vpn[0]['state'] == 'not-established'
    assert any('starts negotiation' in h['statement'] for h in r.hypotheses)
    # Without session evidence the state is unknown, not assumed.
    assert analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(sessions=None), now_ms=NOW).vpn[0]['state'] == 'unknown'


NAT = ('interface Gi1\n ip nat inside\n', ' ip nat outside\n')


def test_nat_before_encryption_is_a_selector_mismatch():
    pat = 'ip access-list extended NATLIST\n permit ip 10.1.1.0 0.0.0.255 any\nip nat inside source list NATLIST interface Gi2 overload\n'
    r = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(pat, in1=' ip nat inside\n', out2=' ip nat outside\n'), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    cause = r.root_causes[0]['statement']
    assert 'NAT-related VPN selector mismatch' in cause and 'translates the source to 198.51.100.1' in cause
    assert any('Exempt 10.1.1.10 -> 172.16.5.5 from NAT' in m['action'] for m in r.remediation)
    exempt = ('ip access-list extended NATLIST\n deny ip 10.1.1.0 0.0.0.255 172.16.0.0 0.0.255.255\n permit ip 10.1.1.0 0.0.0.255 any\n'
              'ip nat inside source list NATLIST interface Gi2 overload\n')
    r = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(exempt, in1=' ip nat inside\n', out2=' ip nat outside\n'), now_ms=NOW)
    assert r.verdict.value == 'INDETERMINATE' and r.vpn_relations[0]['role'] == 'remote-destination'
    assert r.vpn_relations[0]['nat'] == ['exempt']


def test_a_remote_destination_outside_every_selector_is_sent_in_clear():
    r = analyze(req(source='10.1.2.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'matches none of its selectors' in r.root_causes[0]['statement']


TUNNEL = ('interface Tunnel1\n ip address 169.254.0.1 255.255.255.252\n tunnel source Gi2\n tunnel destination 203.0.113.9\n'
          ' tunnel mode ipsec ipv4\n tunnel protection ipsec profile P\n')
T_ROUTES = ROUTES + ('C        169.254.0.0/30 is directly connected, Tunnel1\nL        169.254.0.1/32 is directly connected, Tunnel1\n'
                     'S        172.20.0.0/16 is directly connected, Tunnel1\nS        172.21.0.0/16 [1/0] via 169.254.0.2\n')


def test_route_based_vpn_prefixes_come_from_routes():
    rows = (('Tunnel1', '169.254.0.1', 'up', 'up'),)
    s = branch(TUNNEL, routes=T_ROUTES, iface_rows=rows, sessions=UP + '203.0.113.9     Tu1                                              UA\n')
    r = analyze(req(source='10.1.1.10', destination='172.20.1.1'), s, now_ms=NOW)
    tun = next(v for v in r.vpn if v['kind'] == 'route-based')
    assert tun['remote_prefixes'] == ['172.20.0.0/16', '172.21.0.0/16'] and tun['peers'] == ['203.0.113.9'] and tun['state'] == 'up-active'
    assert r.vpn_relations[0]['kind'] == 'route-based'
    assert r.paths[0].hops[-1].decision == 'vpn' and r.verdict.value == 'INDETERMINATE'
    r = analyze(req(source='10.1.1.10', destination='172.21.1.1'), s, now_ms=NOW)
    assert 'last verified hop' in r.paths[0].hops[-1].detail
    down = branch(TUNNEL, routes=T_ROUTES, iface_rows=(('Tunnel1', '169.254.0.1', 'down', 'down'),))
    r = analyze(req(source='10.1.1.10', destination='172.20.1.1'), down, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and next(v for v in r.vpn if v['kind'] == 'route-based')['state'] == 'interface-down'


def test_a_remote_source_enters_at_its_vpn():
    r = analyze(req(source='172.16.5.5', destination='10.1.1.10'), branch(), now_ms=NOW)
    rel = r.vpn_relations[0]
    assert rel['role'] == 'remote-source' and rel['device'] == 'BR1' and rel['peers'] == ['203.0.113.2']
    assert r.paths[0].hops[0].device == 'BR1' and any('first verified hop' in l for l in r.limitations)


def test_session_parser():
    s = vpn.parse_sessions(UP + '198.51.100.9    Tu5                                              DN\n')
    assert s['203.0.113.2']['state'] == 'up-active' and s['198.51.100.9']['state'] == 'down'


def test_a_refused_session_command_is_not_collected_rather_than_empty():
    # Real output from the DevNet IOS XE 17.15 sandbox (2026-12-19).
    refused = '\n\n\nLine has invalid autocommand "show crypto session brief"'
    assert vpn.parse_sessions(refused) is None and vpn.parse_sessions('% Invalid input detected at \'^\' marker.') is None
    r = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(sessions=refused), now_ms=NOW)
    assert r.vpn[0]['state'] == 'unknown' and r.vpn[0]['classification']['state'] == 'not collected'

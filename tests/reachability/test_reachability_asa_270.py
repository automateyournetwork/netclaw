"""Spec 270 (issue #481: AC24-AC27, AC31, AC62-AC69, AC71): Cisco ASA. Interfaces by nameif and security level,
interface and global access lists on real addresses, object and twice NAT in ASA order, stateful replies, crypto
maps, failover, security contexts and packet-tracer as simulation evidence. Fixture-qualified: no ASA is available
in the lab, and these outputs follow the documented ASA 9.x formats."""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

from reachability import asa, collect  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget, EvidenceClass  # noqa: E402
from test_reachability_core import NOW, req  # noqa: E402

ROUTE = """Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area
       N1 - OSPF NSSA external type 1, N2 - OSPF NSSA external type 2
       E1 - OSPF external type 1, E2 - OSPF external type 2, V - VPN
       i - IS-IS, su - IS-IS summary, L1 - IS-IS level-1, L2 - IS-IS level-2
       ia - IS-IS inter area, * - candidate default, U - per-user static route
       o - ODR, P - periodic downloaded static route, + - replicated route
Gateway of last resort is 203.0.113.1 to network 0.0.0.0

S*       0.0.0.0 0.0.0.0 [1/0] via 203.0.113.1, outside
C        10.1.1.0 255.255.255.0 is directly connected, inside
L        10.1.1.1 255.255.255.255 is directly connected, inside
O        10.5.0.0 255.255.0.0 [110/20] via 10.1.1.254, 1d02h, inside
C        172.16.1.0 255.255.255.0 is directly connected, dmz
L        172.16.1.1 255.255.255.255 is directly connected, dmz
C        203.0.113.0 255.255.255.0 is directly connected, outside
L        203.0.113.2 255.255.255.255 is directly connected, outside
V        10.2.0.0 255.255.0.0 connected by VPN (advertised), outside
"""
BRIEF = """Interface                  IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0         203.0.113.2     YES CONFIG up                    up
GigabitEthernet0/1         10.1.1.1        YES CONFIG up                    up
GigabitEthernet0/2         172.16.1.1      YES CONFIG up                    up
Management0/0              unassigned      YES unset  administratively down down
"""
CONFIG = """: Saved
:
ASA Version 9.18(3)
!
hostname ASA1
interface GigabitEthernet0/0
 nameif outside
 security-level 0
 ip address 203.0.113.2 255.255.255.0 standby 203.0.113.3
!
interface GigabitEthernet0/1
 nameif inside
 security-level 100
 ip address 10.1.1.1 255.255.255.0
!
interface GigabitEthernet0/2
 nameif dmz
 security-level 50
 ip address 172.16.1.1 255.255.255.0
!
object network WEB
 host 172.16.1.80
 nat (dmz,outside) static 203.0.113.80
object network INSIDE-NET
 subnet 10.1.1.0 255.255.255.0
 nat (inside,outside) dynamic interface
object network BRANCH
 subnet 10.2.0.0 255.255.0.0
object-group service WEB-PORTS tcp
 port-object eq https
 port-object eq www
access-list OUTSIDE_IN extended permit tcp any object WEB object-group WEB-PORTS
access-list OUTSIDE_IN extended permit tcp any host 172.16.1.81 eq 8443 time-range WORKDAY
access-list OUTSIDE_IN extended deny ip any any log
access-list VPN-BRANCH extended permit ip 10.1.1.0 255.255.255.0 10.2.0.0 255.255.0.0
access-group OUTSIDE_IN in interface outside
{extra}nat (inside,outside) source static INSIDE-NET INSIDE-NET destination static BRANCH BRANCH no-proxy-arp route-lookup
route outside 0.0.0.0 0.0.0.0 203.0.113.1 1
crypto ipsec ikev1 transform-set TS esp-aes-256 esp-sha-hmac
crypto map OUTSIDE_MAP 10 match address VPN-BRANCH
crypto map OUTSIDE_MAP 10 set peer 198.51.100.9
crypto map OUTSIDE_MAP 10 set ikev1 transform-set TS
crypto map OUTSIDE_MAP interface outside
policy-map global_policy
 class inspection_default
  inspect ftp
{icmp}"""
FAILOVER = """Failover On
Failover unit Primary
Failover LAN Interface: folink GigabitEthernet0/3 (up)
Version: Ours 9.18(3), Mate 9.18(3)
Last Failover at: 10:00:01 UTC Dec 19 2026
        This host: Primary - {state}
                Active time: 86400 (sec)
        Other host: Secondary - {other}
"""
TRACER_ALLOW = """Phase: 1
Type: UN-NAT
Subtype: static
Result: ALLOW
Config:
object network WEB
 nat (dmz,outside) static 203.0.113.80
Additional Information:
NAT divert to egress interface dmz
Untranslate 203.0.113.80/443 to 172.16.1.80/443

Phase: 2
Type: ACCESS-LIST
Subtype: log
Result: ALLOW
Config:
access-group OUTSIDE_IN in interface outside
access-list OUTSIDE_IN extended permit tcp any object WEB object-group WEB-PORTS

Result:
input-interface: outside
input-status: up
input-line-status: up
output-interface: dmz
output-status: up
output-line-status: up
Action: allow
"""
TRACER_DROP = """Phase: 1
Type: ACCESS-LIST
Subtype:
Result: DROP
Config:
Implicit Rule
Additional Information:

Result:
input-interface: outside
input-status: up
input-line-status: up
Action: drop
Drop-reason: (acl-drop) Flow is denied by configured rule
"""


def unit(extra='', icmp='', failover=None, tracer=None):
    out = {'show version': 'Cisco Adaptive Security Appliance Software Version 9.18(3)\n',
           'show route': ROUTE, 'show interface ip brief': BRIEF,
           'show running-config': CONFIG.format(extra=extra, icmp=icmp)}
    if failover:
        out['show failover'] = FAILOVER.format(state=failover[0], other=failover[1])
    out.update(tracer or {})
    return {'collected_ms': NOW, 'source': 'asa-ssh', 'outputs': out}


def snap(**kw):
    return {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'asa': {'ASA1': unit(**kw)}}


def fwd(r):
    return [p for p in r.paths if p.direction == 'forward']


def asa_checks(p):
    return [c for c in p.policy if c.get('kind') == 'asa']


# ── parsing ──

def test_asa_route_interface_failover_and_context_parsers():
    t = asa.parse_routes(ROUTE)['default']
    assert {r['prefix'] for r in t} >= {'0.0.0.0/0', '10.1.1.0/24', '10.5.0.0/16', '10.2.0.0/16'}
    d = next(r for r in t if r['prefix'] == '0.0.0.0/0')
    assert d['candidate_default'] and d['next_hops'] == [{'ip': '203.0.113.1', 'interface': 'outside'}]
    assert next(r for r in t if r['prefix'] == '10.5.0.0/16')['ad'] == 110
    assert next(r for r in t if r['prefix'] == '10.2.0.0/16')['next_hops'][0]['interface'] == 'outside'
    with pytest.raises(asa.AsaParseError):
        asa.parse_routes('ERROR: % Invalid input detected')
    fo = asa.parse_failover(FAILOVER.format(state='Standby Ready', other='Active'))
    assert fo['enabled'] and fo['this'] == {'unit': 'primary', 'state': 'standby ready'} and fo['other']['state'] == 'active'
    ctx = asa.parse_contexts("""Context Name      Class      Interfaces           Mode         URL
*admin            default    Management0/0        Routed       disk0:/admin.cfg
 tenantA          default    GigabitEthernet0/1,  Routed       disk0:/a.cfg
                             GigabitEthernet0/2
 tenantB          default    GigabitEthernet0/3   Transparent  disk0:/b.cfg
""")
    assert [(c['name'], c['admin'], c['mode']) for c in ctx] == [('admin', True, 'routed'), ('tenantA', False, 'routed'),
                                                                   ('tenantB', False, 'transparent')]
    cfg = asa.parse_config(CONFIG.format(extra='', icmp=''))
    assert cfg['interfaces']['outside']['security_level'] == 0 and cfg['interfaces']['inside']['acl_in'] is None
    assert cfg['interfaces']['outside']['acl_in'] == 'OUTSIDE_IN' and cfg['interfaces']['outside']['standby'] == ['203.0.113.3']
    vpn = asa.vpn_config(cfg)
    assert vpn['applied'] == {'outside': 'OUTSIDE_MAP'} and vpn['maps']['OUTSIDE_MAP'][0]['peers'] == ['198.51.100.9']


def test_commands_are_allowlisted_and_packet_tracer_is_validated():
    assert asa.allowed('show route') and asa.allowed('show failover')
    assert not asa.allowed('configure terminal') and not asa.allowed('clear xlate')
    assert asa.allowed(asa.tracer_command('outside', 'tcp', '203.0.113.50', 1025, '203.0.113.80', 443))
    with pytest.raises(asa.AsaParseError):
        asa.tracer_command('outside; reload', 'tcp', '1.1.1.1', 1, '2.2.2.2', 2)


def test_access_list_entries_become_evaluable_entries():
    cfg = asa.parse_config(CONFIG.format(extra='', icmp=''))
    acls = asa.access_lists(cfg)
    e = acls['OUTSIDE_IN']['entries']
    assert not e[0].get('unsupported') and e[0]['text'].startswith('access-list OUTSIDE_IN extended permit tcp any object WEB')
    assert e[1]['time_range'] == 'WORKDAY' and not e[1].get('unsupported')
    assert e[2]['action'] == 'deny'


# ── security decisions (AC24, AC25, AC31) ──

def test_inside_to_outside_is_allowed_by_security_level_with_pat_and_stateful_reply():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), snap(), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED', r.explanation
    c = asa_checks(fwd(r)[0])[0]
    assert c['basis'] == 'security-level' and c['decision'] == 'permit' and '100 to 0' in c['note']
    pat = next(t for t in r.transformations if t['kind'] == 'object-dynamic')
    assert pat['translated']['src'] == '203.0.113.2' and 'dynamic interface' in pat['rule']
    assert any(t['kind'] == 'reverse' and t['translated']['dst'] == '10.1.1.10' for t in r.transformations)
    ret = [p for p in r.paths if p.direction == 'return'][0]
    assert asa_checks(ret)[0]['action'] == 'stateful-reply' and ret.status.value == 'ALLOWED'


def test_lower_to_higher_without_access_list_is_denied_with_advice():
    r = analyze(req(source='172.16.1.80', destination='10.1.1.10', port=22), snap(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    c = asa_checks(fwd(r)[0])[0]
    assert c['decision'] == 'deny' and c['basis'] == 'security-level' and '50 to 100' in c['entry']['text']
    assert r.root_causes[0]['device'] == 'ASA1' and 'security levels' in r.root_causes[0]['statement']
    assert any('replaces the security-level default' in x['action'] for x in r.remediation)


def test_outside_to_static_nat_server_uses_the_real_address_and_object_group_ports():
    r = analyze(req(source='203.0.113.50', destination='203.0.113.80', port=443), _from_outside(), now_ms=NOW)
    p = fwd(r)[0]
    c = asa_checks(p)[0]
    assert c['decision'] == 'permit' and c['acl'] == 'OUTSIDE_IN' and 'object WEB' in c['entry']['text']
    assert c['identity']['dst'] == '172.16.1.80'                      # AC31: the access list sees the real address
    assert p.hops[-1].device == 'ASA1' and r.verdict.value in ('ALLOWED', 'CONDITIONAL')
    r22 = analyze(req(source='203.0.113.50', destination='203.0.113.80', port=22), _from_outside(), now_ms=NOW)
    assert r22.verdict.value == 'BLOCKED' and 'deny ip any any' in asa_checks(fwd(r22)[0])[0]['entry']['text']


def test_an_entry_that_cannot_be_evaluated_makes_the_result_conditional():
    r = analyze(req(source='203.0.113.50', destination='172.16.1.81', port=8443), _from_outside(), now_ms=NOW)
    c = asa_checks(fwd(r)[0])[0]
    assert c['decision'] == 'unknown' and r.verdict.value == 'CONDITIONAL'
    assert any('may deny' in h['statement'] for h in r.hypotheses)


def test_global_access_list_follows_the_interface_list():
    extra = ('access-list DMZ_IN extended permit udp any any eq domain\naccess-list GLOBAL extended permit tcp 172.16.1.0 255.255.255.0 '
             'host 10.1.1.10 eq ssh\naccess-group DMZ_IN in interface dmz\naccess-group GLOBAL global\n')
    r = analyze(req(source='172.16.1.80', destination='10.1.1.10', port=22), snap(extra=extra), now_ms=NOW)
    c = asa_checks(fwd(r)[0])[0]
    assert c['decision'] == 'permit' and c['acl'] == 'GLOBAL'
    r2 = analyze(req(source='172.16.1.80', destination='10.1.1.10', port=23), snap(extra=extra), now_ms=NOW)
    c2 = asa_checks(fwd(r2)[0])[0]
    assert c2['decision'] == 'deny' and c2['acl'] == 'GLOBAL' and c2['entry']['text'].startswith('implicit deny')


def test_icmp_replies_need_inspect_icmp():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', protocol='icmp', port=None), snap(), now_ms=NOW)
    ret = [p for p in r.paths if p.direction == 'return'][0]
    assert ret.status.value == 'BLOCKED' and r.verdict.value == 'BLOCKED'
    r2 = analyze(req(source='10.1.1.10', destination='203.0.113.50', protocol='icmp', port=None), snap(icmp='  inspect icmp\n'), now_ms=NOW)
    assert r2.verdict.value == 'ALLOWED'


# ── NAT order and VPN (AC26, AC62-AC69, AC71) ──

def test_identity_twice_nat_exempts_vpn_traffic_and_the_crypto_map_protects_it():
    r = analyze(req(source='10.1.1.10', destination='10.2.3.4', port=443), snap(), now_ms=NOW)
    t = [x for x in r.transformations if x.get('device') == 'ASA1']
    assert t and t[0]['kind'] == 'exempt'                            # section 1 twice NAT before object NAT
    hop = fwd(r)[0].hops[0]
    assert hop.packet['out']['src'] == '10.1.1.10'
    assert r.vpn[0]['map'] == 'OUTSIDE_MAP' and r.vpn[0]['remote_prefixes'] == ['10.2.0.0/16']
    rel = r.vpn_relations[0]
    assert rel['role'] == 'remote-destination' and rel['peers'] == ['198.51.100.9'] and rel['nat'] == ['exempt']
    assert fwd(r)[0].hops[0].decision == 'vpn'


def test_nat_rule_order_puts_twice_nat_before_object_nat():
    cfg = asa.parse_config(CONFIG.format(extra='', icmp=''))
    rules, unsupported = asa.nat_rules(cfg)
    assert [r['kind'] for r in rules][:1] == ['twice'] and not unsupported
    obj = [r for r in rules if r['kind'] == 'object']
    assert obj[0]['type'] == 'static' and obj[-1]['type'] == 'dynamic'


# ── failover, contexts, packet-tracer, evidence ──

def test_a_standby_unit_makes_the_result_conditional():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), snap(failover=('Standby Ready', 'Active')), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    assert any(h['kind'] == 'asa-failover' and h['state'] == 'standby' for h in r.ha)
    act = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), snap(failover=('Active', 'Standby Ready')), now_ms=NOW)
    assert act.verdict.value == 'ALLOWED'


def test_security_contexts_are_separate_logical_devices_and_transparent_is_excluded():
    u = unit()
    s = {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'asa': {'FW': {
        'collected_ms': NOW, 'outputs': {'show context': """Context Name      Class      Interfaces           Mode         URL
*admin            default    Management0/0        Routed       disk0:/admin.cfg
 tenantA          default    GigabitEthernet0/0,  Routed       disk0:/a.cfg
 tenantB          default    GigabitEthernet0/5   Transparent  disk0:/b.cfg
"""}, 'contexts': {'tenantA': {'outputs': u['outputs']}, 'tenantB': {'outputs': {'show running-config': 'firewall transparent\n'}}}}}}
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), s, now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and fwd(r)[0].hops[0].device == 'FW/tenantA'
    assert any('FW/tenantB' in l and 'transparent' in l for l in r.limitations)
    assert any(n['kind'] == 'security-context' and n['name'] == 'tenantA' for n in r.topology['nodes'])
    assert any(n.get('security_level') == 100 for n in r.topology['nodes'] if n['kind'] == 'interface')


def test_packet_tracer_is_simulation_evidence_compared_with_the_analysis():
    cmd = asa.tracer_command('outside', 'tcp', '203.0.113.50', 1025, '203.0.113.80', 443)
    r = analyze(req(source='203.0.113.50', destination='203.0.113.80', port=443),
                _from_outside(tracer={cmd: TRACER_ALLOW}), now_ms=NOW)
    sim = r.device_simulations[0]
    assert sim['status'] == 'agrees' and sim['tracer'] == 'allow' and sim['source_port_assumed'] == 1025
    ev = next(e for e in r.evidence if e.id in sim['evidence'])
    assert ev.classification is EvidenceClass.SIMULATION
    bad = analyze(req(source='203.0.113.50', destination='203.0.113.80', port=443),
                  _from_outside(tracer={cmd: TRACER_DROP}), now_ms=NOW)
    assert bad.device_simulations[0]['status'] == 'disagrees' and bad.verdict.value == 'CONDITIONAL'
    assert any(c['kind'] == 'packet_tracer_disagrees' for c in bad.conflicts)
    none = analyze(req(source='203.0.113.50', destination='203.0.113.80', port=443), _from_outside(), now_ms=NOW)
    assert none.device_simulations[0]['status'] == 'not_collected' and none.device_simulations[0]['command'] == cmd
    assert 'device_simulations' in none.as_dict()


def test_collection_runs_only_allowlisted_commands_and_charges_the_budget():
    ran = []

    def run(c):
        ran.append(c)
        return unit()['outputs'].get(c, '')
    b = Budget(max_device_queries=2, max_commands=20)
    d = collect.collect_asa('ASA1', run, budget=b, traces=[asa.tracer_command('outside', 'tcp', '1.1.1.1', 1025, '2.2.2.2', 443)])
    assert ran[:len(asa.COMMANDS)] == list(asa.COMMANDS) and ran[-1].startswith('packet-tracer')
    assert d['platform'] == 'asa' and b.commands == len(ran)
    with pytest.raises(collect.CollectionRefused):
        collect.collect_asa('ASA1', run, budget=Budget(), traces=['clear conn all'])


def _from_outside(**kw):
    """The ASA with the request entering on outside (the source is an internet host)."""
    s = snap(**kw)
    return s


def test_an_ios_router_in_front_of_the_asa_is_checked_in_order():
    """A mixed path: the IOS router's access list, then the ASA's, each on the identity it sees (AC25)."""
    from test_reachability_core import brief, ios  # noqa: F401
    s = snap()
    s['asa']['ASA1']['outputs']['show route'] = ROUTE.replace(
        'O        10.5.0.0 255.255.0.0 [110/20] via 10.1.1.254, 1d02h, inside',
        'S        10.9.9.0 255.255.255.0 [1/0] via 10.1.1.254, inside')
    s['devices']['R9'] = {'collected_ms': NOW, 'outputs': {
        'show version': 'Cisco IOS XE Software, Version 17.9.4a\n',
        'show ip route vrf *': ('Codes: L - local, C - connected, S - static\n\nGateway of last resort is 10.1.1.1 to network 0.0.0.0\n\n'
                                'S*    0.0.0.0/0 [1/0] via 10.1.1.1\n'
                                '      10.0.0.0/8 is variably subnetted, 4 subnets, 2 masks\n'
                                'C        10.1.1.0/24 is directly connected, GigabitEthernet2\n'
                                'L        10.1.1.254/32 is directly connected, GigabitEthernet2\n'
                                'C        10.9.9.0/24 is directly connected, GigabitEthernet1\n'
                                'L        10.9.9.1/32 is directly connected, GigabitEthernet1\n'),
        'show ip interface brief': ('Interface              IP-Address      OK? Method Status                Protocol\n'
                                    'GigabitEthernet1       10.9.9.1        YES manual up                    up\n'
                                    'GigabitEthernet2       10.1.1.254      YES manual up                    up\n'),
        'show running-config | section ^interface|^ip route|^ip nat|^ip access-list|^access-list|^object-group|^vrf definition|^ip vrf|^route-map|^crypto|^track': (
            'interface GigabitEthernet1\n ip address 10.9.9.1 255.255.255.0\n ip access-group FROM-LAN in\n'
            'interface GigabitEthernet2\n ip address 10.1.1.254 255.255.255.0\n'
            'ip access-list extended FROM-LAN\n permit tcp 10.9.9.0 0.0.0.255 any eq 443\n deny ip any any\n')}}
    r = analyze(req(source='10.9.9.10', destination='203.0.113.50', port=443), s, now_ms=NOW)
    p = fwd(r)[0]
    assert [h.device for h in p.hops] == ['R9', 'ASA1'] and r.verdict.value == 'ALLOWED', r.explanation
    assert [c.get('kind', 'acl') for c in p.policy] == ['acl', 'asa'] and p.policy[1]['ingress'] == 'inside'
    r22 = analyze(req(source='10.9.9.10', destination='203.0.113.50', port=22), s, now_ms=NOW)
    assert r22.verdict.value == 'BLOCKED' and r22.root_causes[0]['device'] == 'R9'


def test_a_dhcp_outside_address_comes_from_the_interface_brief():
    s = snap()
    o = s['asa']['ASA1']['outputs']
    o['show running-config'] = o['show running-config'].replace(' ip address 203.0.113.2 255.255.255.0 standby 203.0.113.3', ' ip address dhcp setroute')
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), s, now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    assert next(t for t in r.transformations if t['kind'] == 'object-dynamic')['translated']['src'] == '203.0.113.2'


def test_a_missing_vpn_exemption_is_a_root_cause_with_asa_advice():
    s = snap()
    o = s['asa']['ASA1']['outputs']
    o['show running-config'] = o['show running-config'].replace(
        'nat (inside,outside) source static INSIDE-NET INSIDE-NET destination static BRANCH BRANCH no-proxy-arp route-lookup\n', '')
    r = analyze(req(source='10.1.1.10', destination='10.2.3.4', port=443), s, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'selector mismatch' in r.root_causes[0]['statement']
    assert any('identity twice NAT' in x['action'] for x in r.remediation)


def test_working_and_failing_flows_through_the_asa_are_compared():
    from reachability.reference import compare
    r = compare(req(source='203.0.113.50', destination='203.0.113.80', port=22), snap(),
                {'source': '203.0.113.50', 'destination': '203.0.113.80', 'port': 443}, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and any('OUTSIDE_IN' in d['statement'] for d in r.divergences)

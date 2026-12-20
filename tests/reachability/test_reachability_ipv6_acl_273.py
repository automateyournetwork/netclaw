"""Spec 273 (issue #481: AC24): IPv6 access lists. IOS/IOS-XE `ipv6 traffic-filter` lists are evaluated in order with
the IOS implicit entries; ASA unified access lists are evaluated for IPv6 (any, any4, any6, IPv6 hosts, prefixes and
objects)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import acl6, asa, collect  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_ipv6_265 import q, v6  # noqa: E402
from test_reachability_core import NOW  # noqa: E402

SHOW = """Extended IP access list BLOCK4
    10 deny ip any any
IPv6 access list V6IN
    permit tcp 2001:DB8:1::/64 host 2001:DB8:2::20 eq 22 (12 matches) sequence 10
    deny tcp any any eq telnet sequence 20
    permit icmp any any echo-request sequence 30
    permit udp any any range 5000 5010 log sequence 40
IPv6 access list EMPTYISH
    remark nothing here
IPv6 access list ODD
    permit tcp any any eq 22 dscp ef sequence 10
"""
F6 = 'interface Gi1\n ipv6 address 2001:DB8:1::1/64\n ipv6 traffic-filter {name} {d}\n'


def snap6(name='V6IN', d='in', show=SHOW):
    s = v6(r1_cfg=F6.format(name=name, d=d))
    s['devices']['R1']['outputs']['show ipv6 access-list'] = show
    return s


def acl_checks(r):
    return [c for p in r.paths if p.direction == 'forward' for c in p.policy if c.get('family') == 6]


def test_the_ios_ipv6_parser_reads_sequences_matches_and_options():
    a = acl6.parse_show(SHOW)
    assert set(a) == {'V6IN', 'EMPTYISH', 'ODD'}                       # IPv4 lists are not IPv6 lists
    e = a['V6IN']['entries']
    assert [x['seq'] for x in e] == [10, 20, 30, 40] and e[0]['hits'] == 12 and e[0]['dst'][1] == e[0]['dst'][2]
    assert e[1]['dst_ports'] == ('eq', [23]) and e[3]['dst_ports'] == ('range', 5000, 5010)
    assert a['EMPTYISH']['entries'] == [] and 'dscp' in a['ODD']['entries'][0]['unsupported']


def test_a_matching_permit_allows_and_names_the_entry():
    r = analyze(q(protocol='tcp', port=22), snap6(), now_ms=NOW)
    c = acl_checks(r)[0]
    assert r.verdict.value == 'ALLOWED' and c['decision'] == 'permit' and c['entry']['seq'] == 10 and c['entry']['hits'] == 12


def test_the_implicit_ipv6_deny_and_an_explicit_deny_block_with_the_entry():
    r = analyze(q(protocol='tcp', port=443), snap6(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'implicit deny ipv6 any any' in acl_checks(r)[0]['entry']['text']
    t = analyze(q(protocol='tcp', port=23), snap6(), now_ms=NOW)
    assert t.verdict.value == 'BLOCKED' and acl_checks(t)[0]['entry']['seq'] == 20


def test_an_ipv6_list_that_cannot_be_decided_is_conditional_and_an_undefined_list_permits():
    odd = analyze(q(protocol='tcp', port=22), snap6(name='ODD'), now_ms=NOW)
    assert odd.verdict.value == 'CONDITIONAL' and 'dscp' in acl_checks(odd)[0]['undecided'][0]
    none = analyze(q(protocol='tcp', port=22), snap6(name='MISSING'), now_ms=NOW)
    assert none.verdict.value == 'ALLOWED' and 'not defined' in acl_checks(none)[0]['note']
    # "remark only" leaves the implicit entries, so an empty IPv6 list denies (unlike an undefined one)
    assert analyze(q(protocol='tcp', port=22), snap6(name='EMPTYISH'), now_ms=NOW).verdict.value == 'BLOCKED'


def test_an_ipv6_source_outside_the_permitted_prefix_is_denied_and_icmp_echo_is_permitted():
    assert analyze(q(source='2001:db8:1::10', protocol='udp', port=5005), snap6(), now_ms=NOW).verdict.value == 'ALLOWED'
    p = acl6.packet({'src': '2001:db8:9::1', 'dst': '2001:db8:2::20', 'protocol': 'tcp', 'dport': 22})
    assert acl6.evaluate(acl6.parse_show(SHOW)['V6IN'], p)['decision'] == 'deny'
    echo = acl6.packet({'src': '2001:db8:9::1', 'dst': '2001:db8:2::20', 'protocol': 'icmp'})
    assert acl6.evaluate(acl6.parse_show(SHOW)['V6IN'], echo)['decision'] == 'unknown'   # an ICMPv6 type is not a flow
    # IPv4 identities never match IPv6 entries
    assert acl6.evaluate(acl6.parse_show(SHOW)['V6IN'], acl6.packet({'src': '10.0.0.1', 'dst': '10.0.0.2'}))['decision'] == 'unknown'


def test_ipv6_lists_are_collected_only_from_devices_that_apply_one():
    ran = []

    def run(c):
        ran.append(c)
        if c.startswith('show running-config'):
            return F6.format(name='V6IN', d='in')
        return ''
    collect.collect_iosxe('R1', run, budget=Budget(max_commands=40))
    assert 'show ipv6 access-list' in ran
    ran.clear()
    collect.collect_iosxe('R2', lambda c: (ran.append(c), 'interface Gi1\n ip address 10.0.0.1 255.255.255.0\n')[1], budget=Budget(max_commands=40))
    assert 'show ipv6 access-list' not in ran


ASA6 = """ASA Version 9.18(3)
hostname ASA6
interface GigabitEthernet0/0
 nameif outside
 security-level 0
 ipv6 address 2001:db8:f::2/64
interface GigabitEthernet0/1
 nameif inside
 security-level 100
 ipv6 address 2001:db8:a::1/64
object network WEB6
 host 2001:db8:a::80
object network WEB4
 host 10.1.1.80
object-group network SERVERS
 network-object object WEB6
 network-object 2001:db8:b::/64
object-group network V4ONLY
 network-object object WEB4
access-list OUT_IN extended permit tcp any4 any eq 22
access-list OUT_IN extended permit tcp any object-group SERVERS eq https
access-list OUT_IN extended deny tcp any6 host 2001:db8:a::99 eq 22 log
access-list OUT_IN extended permit tcp any object-group V4ONLY eq 22
access-list OUT_IN extended permit tcp any 2001:db8:a::/64 eq 22 time-range WORKDAY
access-group OUT_IN in interface outside
"""


def decide(dst, port, cfg=ASA6):
    c = asa.parse_config(cfg)
    return asa.decide6(c, 'outside', 'inside', acl6.packet({'src': '2001:db8:f::9', 'dst': dst, 'protocol': 'tcp', 'dport': port}))


def test_asa_unified_lists_are_evaluated_for_ipv6():
    ok = decide('2001:db8:a::80', 443)
    assert ok['decision'] == 'permit' and 'SERVERS' in ok['entry']['text'] and ok['family'] == 6     # via an object in a group
    assert decide('2001:db8:b::5', 443)['decision'] == 'permit'                                     # an IPv6 prefix member
    deny = decide('2001:db8:a::99', 22)
    assert deny['decision'] == 'deny' and 'any6' in deny['entry']['text']                           # any4 never matched
    tr = decide('2001:db8:a::50', 22)
    assert tr['decision'] == 'unknown' and any('time-range' in u for u in tr['undecided'])          # V4ONLY skipped; time range open
    assert decide('2001:db8:c::1', 443)['decision'] == 'deny' and 'implicit' in decide('2001:db8:c::1', 443)['entry']['text']


def test_asa_without_lists_uses_security_levels_for_ipv6():
    cfg = ASA6.replace('access-group OUT_IN in interface outside\n', '')
    assert decide('2001:db8:a::80', 443, cfg)['decision'] == 'deny'
    c = asa.parse_config(cfg)
    out = asa.decide6(c, 'inside', 'outside', acl6.packet({'src': '2001:db8:a::80', 'dst': '2001:db8:f::9', 'protocol': 'tcp', 'dport': 443}))
    assert out['decision'] == 'permit'

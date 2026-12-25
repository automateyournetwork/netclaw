"""Issue #481 milestone 1 (spec 248): request, evidence and result models; IOS-XE and
BIG-IP routing; load-balancer legs; collection safety. Fixture `workshop_snapshot.json`
is real read-only evidence from the workshop lab."""

import copy
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))

from reachability import collect, f5, iosxe  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import (Budget, BudgetExhausted, Clarification, normalize, parse_natural,  # noqa: E402
                                redact)

NOW = int(time.time() * 1000)
FIX = json.loads((Path(__file__).parent / 'fixtures' / 'workshop_snapshot.json').read_text())


def workshop(age_ms=0):
    snap = copy.deepcopy(FIX)
    for d in list(snap['devices'].values()) + list(snap['bigip'].values()):
        d['collected_ms'] = NOW - age_ms
    return snap


def req(**kw):
    base = {'protocol': 'tcp', 'port': 443}
    base.update(kw)
    return normalize(base)


# ── request normalization (AC01, AC02, section 4) ──

def test_structured_and_natural_language_requests_normalize_the_same():
    a = normalize(parse_natural('Can 10.0.12.85 reach 10.0.13.212 on tcp 443?'))
    b = req(source='10.0.12.85', destination='10.0.13.212')
    assert a.key() == b.key()


@pytest.mark.parametrize('phrase,protocol,port', [
    ('tcp 443-445', 'tcp', '443-445'),
    ('tcp 443 - 445?', 'tcp', '443-445'),
    ('“tcp 443” - 445', 'tcp', '443-445'),
    ('“tcp 443”-445', 'tcp', '443-445'),
    ('"udp port 53"-55[tenant ACME]', 'udp', '53-55'),
    ('UDP port 53- 55.', 'udp', '53-55'),
    ('sctp on port 0 -65535', 'sctp', '0-65535'),
    ('https port 8443 - 8445, in vrf BLUE', 'tcp', '8443-8445'),
])
def test_plain_language_preserves_the_entire_port_range(phrase, protocol, port):
    request = normalize(parse_natural(f'from 192.0.2.1 to 192.0.2.2 {phrase}'))
    assert (request.protocol, str(request.destination_ports)) == (protocol, port)


@pytest.mark.parametrize('phrase,port,vrf,tenant', [
    ('tcp 443,vrf BLUE', '443', 'BLUE', None),
    ('tcp 443-445;tenant ACME', '443-445', None, 'ACME'),
    ('https port 8443,Customer ACME', '8443', None, 'ACME'),
    ('udp 53.vrf BLUE', '53', 'BLUE', None),
    ('tcp 443(vrf BLUE)', '443', 'BLUE', None),
    ('udp port 53[tenant ACME]', '53', None, 'ACME'),
    ('tcp 443( vrf BLUE )', '443', 'BLUE', None),
    ('udp 53[ tenant ACME ]', '53', None, 'ACME'),
    ('tcp 443("vrf BLUE")', '443', 'BLUE', None),
    ('“tcp 443”[“tenant ACME”]', '443', None, 'ACME'),
    ('udp 53[`customer ACME`]', '53', None, 'ACME'),
    ('tcp "443"[tenant "ACME"]', '443', None, 'ACME'),
    ('udp "53"(vrf "BLUE")', '53', 'BLUE', None),
    ('tcp 443(in vrf BLUE)', '443', 'BLUE', None),
    ('tcp 443[for tenant ACME]', '443', None, 'ACME'),
    ('tcp 443(in vrf “BLUE-1”)[for customer "ACME West"]', '443', 'BLUE-1', 'ACME West'),
    ('tcp 443[tenant "ACME VRF 3"]', '443', None, 'ACME VRF 3'),
    ('udp 53 in vrf "BLUE".', '53', 'BLUE', None),
    ('tcp 443 - 445[ customer ACME ]', '443-445', None, 'ACME'),
    ('“tcp 443 - 445”[customer ACME]', '443-445', None, 'ACME'),
    ('"tcp 443 - 445",VRF BLUE;tenant ACME', '443-445', 'BLUE', 'ACME'),
])
def test_port_before_a_scope_selector(phrase, port, vrf, tenant):
    request = normalize(parse_natural(f'from 192.0.2.1 to 192.0.2.2 {phrase}'))
    assert (str(request.destination_ports), request.vrf, request.tenant) == (port, vrf, tenant)


@pytest.mark.parametrize('question', [
    '"from 192.0.2.1 to 192.0.2.2 tcp 443" (vrf BLUE)',
    'Check “from 192.0.2.1 to 192.0.2.2 ‘tcp 443’”[vrf BLUE]',
])
def test_scope_after_quoted_request(question):
    assert normalize(parse_natural(question)).key() == req(source='192.0.2.1', destination='192.0.2.2', vrf='BLUE').key()


@pytest.mark.parametrize('phrase,protocol,port', [
    ('on port 443/tcp?', 'tcp', '443'),
    ('on port 53/UDP', 'udp', '53'),
    ('on port 443 - 445/sctp', 'sctp', '443-445'),
    ('on port "53"/UDP', 'udp', '53'),
    ('port 443/"tcp"', 'tcp', '443'),
    ('port 53 - 55/“UDP”', 'udp', '53-55'),
    ('tcp "‘443’ - 445"', 'tcp', '443-445'),
    ('tcp port "443 - 445"', 'tcp', '443-445'),
    ('"tcp " 443 ""', 'tcp', '443'),
    ('tcp "443"-"445"', 'tcp', '443-445'),
    ('on "tcp 443"?', 'tcp', '443'),
    ("on 'UDP port 53'?", 'udp', '53'),
    ('on `tcp 443 - 445`?', 'tcp', '443-445'),
    ('on`tcp 8443`?', 'tcp', '8443'),
    ('tcp on "port 8443"?', 'tcp', '8443'),
    ('"tcp on port 443"', 'tcp', '443'),
    ('"https port 8443"', 'tcp', '8443'),
    ('on "tcp 443?"', 'tcp', '443'),
    ('on “tcp 443”', 'tcp', '443'),
    ('on ‘udp port 53’?', 'udp', '53'),
    ('on "port 8443" over TCP?', 'tcp', '8443'),
    ('on `port 53 - 55` over UDP?', 'udp', '53-55'),
    ('"https" on "port 8443"', 'tcp', '8443'),
    ('"https" on port "8443"', 'tcp', '8443'),
    ('“tcp on ‘port 443’”', 'tcp', '443'),
    ('"port 8443" over "tcp"', 'tcp', '8443'),
])
def test_formatted_port_expression(phrase, protocol, port):
    request = normalize(parse_natural(f'Can 192.0.2.1 reach 192.0.2.2 {phrase}'))
    assert (request.protocol, str(request.destination_ports)) == (protocol, port)


@pytest.mark.parametrize('question', [
    '"Can 192.0.2.1 reach 192.0.2.2 on tcp 443?"',
    '“Can 192.0.2.1 reach 192.0.2.2 on tcp 443?”',
    '“Can 192.0.2.1 reach 192.0.2.2 on ‘tcp 443’?”',
    '"Can 192.0.2.1 reach 192.0.2.2 on `tcp 443`?"',
    '`from 192.0.2.1 to 192.0.2.2 tcp 443`',
    '```\nfrom 192.0.2.1 to 192.0.2.2 tcp 443\n```',
    '``Can 192.0.2.1 reach 192.0.2.2 on `tcp 443`?``',
    '`from 192.0.2.1 to 192.0.2.2 `tcp 443``',
    '“Check” from 192.0.2.1 to 192.0.2.2 tcp 443',
])
def test_quoted_request_preserves_port(question):
    assert normalize(parse_natural(question)).key() == req(source='192.0.2.1', destination='192.0.2.2').key()


@pytest.mark.parametrize('question', [
    '“Can 192.0.2.1 reach 192.0.2.2 on ‘tcp 443’?',
    '“Can 192.0.2.1 reach 192.0.2.2 on ‘tcp 443?”',
    '“Can 192.0.2.1 reach 192.0.2.2 on ‘tcp 443abc’?”',
])
def test_nested_quotes_do_not_hide_invalid_ports(question):
    with pytest.raises(Clarification) as exc:
        normalize(parse_natural(question))
    assert exc.value.field == 'port'


@pytest.mark.parametrize('phrase', [
    'tcp 123456', 'tcp port 443-445000', 'udp on port 123456', 'https port 123456',
    'https port -1', 'tcp 445 - 443', 'tcp 443 - 65536', 'tcp 443-', 'tcp 443abc', 'tcp 443.5',
    'tcp 443,445', 'tcp 443,vrfX BLUE', 'tcp 443abc,vrf BLUE', 'https port 123456;tenant ACME',
    '"tcp 443.5"?', '`tcp 443 - 65536`,vrf BLUE', 'tcp 443"', '"tcp 443`', '"tcp 443"abc',
    'tcp 443(vrfX BLUE)', 'tcp 443[445]', 'tcp 443abc(vrf BLUE)', 'tcp 443-65536[tenant ACME]',
    '“tcp 123456”', '“tcp 443”abc', 'tcp 443”', '“tcp 443"', '“tcp 443', '"tcp" on port 443"',
    '"icmp 443', '“icmp port 53"', 'tcp 443( unknown BLUE )', 'udp 53[ tenantX ACME ]',
    '“port 8443abc” over TCP', '“tcp 443”over TCP',
    '“tcp 443”-65536', '“tcp 443”-445abc', '“tcp 443”-', '“tcp 4”43',
    '"https" on "port 8443', '“tcp on ‘port 443abc’”', '"https" on port "8443', 'icmp port “443',
    'tcp port "65 536"', 'tcp "44""3"', 'udp “5”“3”', 'https port `8443 extra`',
    '"tcp " 44 3 ""', 'tcp " 44 "" 3 "', 'tcp "443"-"44 5"', 'on port "65 536"/tcp',
    'tcp "443 - 44 5"', 'tcp 443("vrfX BLUE")', 'tcp 443abc[“tenant ACME”]',
    'port 443abc/tcp', 'port 443/tcp.foo', 'port 443/tcp/udp', 'port 65536/tcp', 'tcp 443/udp',
    'tcp "‘65’ 536"', 'tcp "‘443’ abc"', 'tcp 443 - "‘44’ 5"',
    'port "443/tcp" - "65536/tcp"', 'port "443/tcp" -', 'port 443/tcp - 445',
    'tcp 443/"udp"', 'port 443/"tcp".foo', 'port 443/"tcp 5"', 'tcp 443(in other BLUE)', '```tcp 443``',
    'tcp ``443` - 445`',
])
def test_plain_language_never_uses_a_partial_port(phrase):
    with pytest.raises(Clarification) as exc:
        normalize(parse_natural(f'from 192.0.2.1 to 192.0.2.2 {phrase}'))
    assert exc.value.field == 'port'


def test_quoted_icmp_without_a_port_still_works():
    request = normalize(parse_natural('from 192.0.2.1 to 192.0.2.2 "icmp"'))
    assert request.protocol == 'icmp' and request.destination_ports is None


def test_protocol_in_a_hostname_does_not_supply_a_signed_port():
    raw = parse_natural('from 192.0.2.1 to tcp-01.example.com on port 443')
    assert raw['destination'] == 'tcp-01.example.com'
    assert raw['destination_port'] == '443'


@pytest.mark.parametrize('field', ['port', 'destination_port', 'source_port'])
@pytest.mark.parametrize('value', [-1, 65536, 70000, True, False])
def test_invalid_structured_ports_ask_for_clarification(field, value):
    with pytest.raises(Clarification) as exc:
        req(source='192.0.2.1', destination='192.0.2.2', **{field: value})
    assert exc.value.field == 'port'


def test_structured_port_limits_are_inclusive():
    request = req(source='192.0.2.1', destination='192.0.2.2', source_port=0, port=65535)
    assert (str(request.source_ports), str(request.destination_ports)) == ('0', '65535')


@pytest.mark.parametrize('question', [
    'from db01.example.com to app.example.com tcp 443',
    'Can db01.example.com reach app.example.com?',
    'Can db01.example.com connect to app.example.com.',
])
def test_plain_language_preserves_complete_hostnames(question):
    raw = parse_natural(question)
    assert (raw['source'], raw['destination']) == ('db01.example.com', 'app.example.com')


@pytest.mark.parametrize('hostname,separator', [
    ('db01-east.example.com', ''),
    ('web.example.com', ':'),
    ('app.example.com', ':'),
])
def test_plain_language_uses_the_full_name_for_resolution_and_clarification(hostname, separator):
    raw = parse_natural(f'from 192.0.2.1 to {hostname}{separator} tcp 443')
    with pytest.raises(Clarification) as exc:
        normalize(raw)
    assert exc.value.field == 'destination' and hostname in exc.value.question
    addresses = {hostname: ['192.0.2.2']}
    assert normalize(raw, resolver=addresses.__getitem__).destination.address == '192.0.2.2'


@pytest.mark.parametrize('question,hostname,protocol,port', [
    ('from 192.0.2.1 to web.example.com:tcp 443', 'web.example.com', 'tcp', 443),
    ('from 192.0.2.1 to web.example.com:https', 'web.example.com', 'tcp', 443),
    ('Can 192.0.2.1 reach app.example.com:DNS?', 'app.example.com', 'udp', 53),
])
def test_plain_language_accepts_adjacent_protocol_or_service(question, hostname, protocol, port):
    raw = parse_natural(question)
    request = normalize(raw, resolver={hostname: ['192.0.2.2']}.__getitem__)
    assert request.key() == req(source='192.0.2.1', destination='192.0.2.2', protocol=protocol, port=port).key()


@pytest.mark.parametrize('suffix', ['unknown', 'https-extra', 'tcp.example', 'https/24'])
def test_plain_language_requires_a_complete_protocol_or_service(suffix):
    raw = parse_natural(f'from 192.0.2.1 to web.example.com:{suffix}')
    assert 'destination' not in raw


@pytest.mark.parametrize('source,destination', [
    ('192.0.2.1', '198.51.100.0/24'),
    ('2001:db8::1', '2001:db8:1::/64'),
    ('2001:db8::1', '2001:db8:1::'),
])
def test_plain_language_preserves_addresses_and_prefixes(source, destination):
    expected = req(source=source, destination=destination)
    for question in (f'Can {source} reach {destination} on tcp 443?',
                     f'Check tcp 443 from {source} to {destination}.'):
        assert normalize(parse_natural(question)).key() == expected.key()


@pytest.mark.parametrize('suffix', ['.example', 'extra', '/25'])
def test_plain_language_never_accepts_a_partial_prefix(suffix):
    raw = parse_natural(f'Check tcp 443 from 192.0.2.1 to 198.51.100.0/24{suffix}')
    with pytest.raises(Clarification):
        normalize(raw)


def test_service_name_supplies_protocol_and_port_and_vrf_is_kept():
    r = normalize(parse_natural('from 10.1.1.1 to 10.2.2.2 https in vrf CUST_A for customer acme'))
    assert (r.protocol, str(r.destination_ports), r.vrf, r.tenant) == ('tcp', '443', 'CUST_A', 'acme')


def test_ipv6_request_and_icmpv6_mapping():
    r = normalize({'source': '2001:db8::1', 'destination': '2001:db8:1::/64', 'protocol': 'icmp'})
    assert r.source.family == 6 and r.destination.is_network and r.protocol == 'icmpv6'


@pytest.mark.parametrize('raw,field', [
    ({'source': '10.0.0.1', 'destination': '10.0.0.2', 'protocol': 'tcp'}, 'port'),      # no port is not every port
    ({'source': '10.0.0.1', 'destination': '10.0.0.2'}, 'protocol'),
    ({'source': '10.0.0.1', 'destination': '2001:db8::1', 'protocol': 'icmp'}, 'destination'),
    ({'source': '10.0.0.1', 'destination': '10.0.0.2', 'protocol': 'icmp', 'port': 5}, 'port'),
    ({'source': 'not a host!', 'destination': '10.0.0.2', 'protocol': 'icmp'}, 'source'),
    ({'source': '10.0.0.1', 'destination': '10.0.0.2', 'protocol': 'tcp', 'port': '70000'}, 'port'),
])
def test_unclear_requests_ask_instead_of_guessing(raw, field):
    with pytest.raises(Clarification) as exc:
        normalize(raw)
    assert exc.value.field == field


def test_hostname_with_several_addresses_is_never_chosen_silently():
    with pytest.raises(Clarification) as exc:
        normalize({'source': '10.0.0.1', 'destination': 'app.example', 'protocol': 'tcp', 'port': 443},
                  resolver=lambda n: ['10.9.0.2', '10.9.0.1'])
    assert exc.value.candidates == ['10.9.0.1', '10.9.0.2']
    one = normalize({'source': '10.0.0.1', 'destination': 'app.example', 'protocol': 'tcp', 'port': 443},
                    resolver=lambda n: ['10.9.0.1'])
    assert one.destination.address == '10.9.0.1' and one.destination.original == 'app.example'


def test_several_known_vrfs_or_tenants_require_a_choice():
    with pytest.raises(Clarification) as exc:
        normalize({'source': '10.0.0.1', 'destination': '10.0.0.2', 'protocol': 'udp', 'port': 53}, known_vrfs=['A', 'B'])
    assert exc.value.field == 'vrf' and exc.value.candidates == ['A', 'B']


# ── parsers ──

ROUTES = '''Routing Table: CUST_A
Gateway of last resort is not set

      10.0.0.0/8 is variably subnetted, 4 subnets, 2 masks
S        10.1.0.0/16 [1/0] via 10.9.9.2
O        10.2.0.0/16 [110/20] via 10.9.9.2, 00:01:02, GigabitEthernet2
                     [110/20] via 10.9.8.2, 00:01:02, GigabitEthernet3
C        10.9.9.0/30 is directly connected, GigabitEthernet2
B        10.3.0.0/16 [20/0] via 192.0.2.1, 1d02h
      172.16.0.0/24 is subnetted, 1 subnets
S        172.16.5.0 is directly connected, Null0
'''


def test_route_parser_handles_vrf_ecmp_inherited_length_and_discard():
    t = iosxe.parse_routes(ROUTES)['CUST_A']
    by = {r['prefix']: r for r in t}
    assert len(by['10.2.0.0/16']['next_hops']) == 2
    assert by['172.16.5.0/24']['next_hops'] == [{'ip': None, 'interface': 'Null0'}]
    assert by['10.3.0.0/16']['next_hops'] == [{'ip': '192.0.2.1', 'interface': None}]


def test_live_route_parse_keeps_the_static_route_interface():
    out = FIX['devices']['CSR1KV_01']['outputs']['show ip route vrf *']
    default = iosxe.parse_routes(out)['default'][0]
    assert default['prefix'] == '0.0.0.0/0' and default['candidate_default']
    assert default['next_hops'] == [{'ip': '10.0.0.1', 'interface': 'GigabitEthernet1'}]


def test_unrecognized_route_output_is_a_parse_error_not_an_empty_table():
    with pytest.raises(iosxe.ParseError):
        iosxe.parse_routes('Codes: L - local\nZZ 10.0.0.0 garbage line here\n')
    with pytest.raises(iosxe.ParseError):
        iosxe.parse_routes('% Invalid input detected at marker.\n')


def test_redaction_removes_credential_lines():
    text = 'username admin privilege 15 secret 9 $abc\nenable secret 5 $x\n crypto isakmp key cisco123 address 0.0.0.0\nip route 0.0.0.0 0.0.0.0 10.0.0.1\n snmp-server community public RO\n'
    out = redact(text)
    for secret in ('$abc', '$x', 'cisco123', 'public RO'):
        assert secret not in out
    assert 'ip route 0.0.0.0 0.0.0.0 10.0.0.1' in out


# ── live workshop evidence (Scenario B, AC17, AC20) ──

def test_live_port_lockdown_blocks_https_to_the_bigip_self_ip():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.212'), workshop(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    assert 'port lockdown does not allow tcp:443' in r.root_causes[0]['statement']
    assert [h.device for h in r.paths[0].hops] == ['CSR1KV_01', 'BIGIP_01']


def test_live_allowed_port_is_scoped_and_not_application_proof():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.212', port=22), workshop(), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and r.scope.value == 'operationally-supported'
    assert any('does not prove that a service is listening' in l for l in r.limitations)
    ret = [p for p in r.paths if p.direction == 'return']
    assert ret and ret[0].status.value == 'ALLOWED'


def test_live_shutdown_subinterface_is_configured_but_not_effective():
    r = analyze(req(source='10.0.12.85', destination='192.168.10.50', port=22), workshop(), now_ms=NOW)
    assert r.verdict.value == 'INDETERMINATE'                      # leaves at an unmanaged next hop
    assert r.paths[0].hops[-1].decision == 'unmanaged'
    assert any('GigabitEthernet1.800 is administratively down' in c['statement'] for c in r.contributing)
    assert any(c['kind'] == 'configured_not_effective' and c['prefix'] == '192.168.10.0/24' for c in r.conflicts)
    assert any('last verified hop is CSR1KV_01' in l for l in r.limitations)
    assert r.remediation and r.remediation[0]['kind'] == 'advisory'


def test_stale_evidence_never_confirms_a_root_cause():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.212'), workshop(age_ms=3_600_000), now_ms=NOW,
                max_age_ms=900_000)
    assert r.verdict.value == 'INDETERMINATE' and not r.root_causes
    assert r.hypotheses and any('older than' in l for l in r.limitations)
    assert all(e['freshness']['stale'] for e in r.as_dict(max_age_ms=900_000)['evidence'])


def test_every_conclusion_cites_classified_evidence():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.212'), workshop(), now_ms=NOW)
    ids = {e.id for e in r.evidence}
    assert r.paths[0].hops[0].evidence and set(r.paths[0].hops[0].evidence) <= ids
    classes = {e.classification.value for e in r.evidence}
    assert {'operational', 'configuration'} <= classes
    d = r.as_dict()
    for key in ('id', 'request', 'mode', 'verdict', 'verdict_scope', 'paths', 'legs', 'evidence', 'root_causes',
                'contributing', 'hypotheses', 'remediation', 'limitations', 'budget', 'transformations', 'vpn'):
        assert key in d


# ── synthetic topologies ──

def ios(routes, brief, config='', tenant=None):
    return {'platform': 'iosxe', 'tenant': tenant, 'collected_ms': NOW,
            'outputs': {'show version': 'Cisco IOS XE Software, Version 17.9.4\nR uptime is 1 day',
                        'show ip route vrf *': routes, 'show ip interface brief': brief,
                        'show running-config | section x': config}}


BRIEF_HDR = 'Interface              IP-Address      OK? Method Status                Protocol\n'


def brief(*rows):
    return BRIEF_HDR + ''.join(f'{n:<22} {ip:<15} YES manual {st:<21} {pr}\n' for n, ip, st, pr in rows)


def two_routers(r1_extra='', r2_extra='', r1_cfg='', r2_cfg=''):
    """10.1.1.0/24 - R1 (10.12.0.1) == (10.12.0.2) R2 - 10.2.2.0/24"""
    r1 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
             'C        10.12.0.0/30 is directly connected, Gi2\nL        10.12.0.1/32 is directly connected, Gi2\n' + r1_extra,
             brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '10.12.0.1', 'up', 'up')), r1_cfg)
    r2 = ios('C        10.2.2.0/24 is directly connected, Gi1\nL        10.2.2.1/32 is directly connected, Gi1\n'
             'C        10.12.0.0/30 is directly connected, Gi2\nL        10.12.0.2/32 is directly connected, Gi2\n' + r2_extra,
             brief(('Gi1', '10.2.2.1', 'up', 'up'), ('Gi2', '10.12.0.2', 'up', 'up')), r2_cfg)
    return {'devices': {'R1': r1, 'R2': r2}}


def test_multi_device_forward_and_return_with_recursive_next_hop():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    assert [h.device for h in r.paths[0].hops] == ['R1', 'R2']
    assert r.paths[0].hops[0].next_hop == '10.12.0.2' and r.paths[0].hops[0].egress == 'Gi2'
    assert any(p.direction == 'return' and p.status.value == 'ALLOWED' for p in r.paths)
    assert any('destination host is not managed' in l for l in r.limitations)


def test_missing_route_is_a_confirmed_block_at_the_right_device():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', '')
    snap['devices']['R2']['outputs']['show ip route vrf *'] = snap['devices']['R2']['outputs']['show ip route vrf *'].replace(
        'C        10.2.2.0/24 is directly connected, Gi1\nL        10.2.2.1/32 is directly connected, Gi1\n', '')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    assert r.root_causes[0]['device'] == 'R2' and 'no route to 10.2.2.20' in r.root_causes[0]['statement']


def test_return_path_missing_blocks_even_when_forward_works():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', '')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    assert any(c['statement'].startswith('return path: no route to 10.1.1.10') for c in r.root_causes)


def test_discard_route_and_routing_loop_are_blocks():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\nS        10.9.0.0/16 is directly connected, Null0\n',
                       'S        10.1.0.0/16 [1/0] via 10.12.0.1\nS        10.8.0.0/16 [1/0] via 10.12.0.1\n')
    snap['devices']['R1']['outputs']['show ip route vrf *'] += 'S        10.8.0.0/16 [1/0] via 10.12.0.2\n'
    discard = analyze(req(source='10.1.1.10', destination='10.9.1.1'), snap, now_ms=NOW)
    assert discard.verdict.value == 'BLOCKED' and 'Null0' in discard.root_causes[0]['statement']
    loop = analyze(req(source='10.1.1.10', destination='10.8.1.1'), snap, now_ms=NOW)
    assert loop.verdict.value == 'BLOCKED' and 'loop' in loop.root_causes[0]['statement']


def test_ecmp_with_different_outcomes_is_conditional():
    snap = two_routers('O        10.2.0.0/16 [110/2] via 10.12.0.2, 00:00:10, Gi2\n                     [110/2] via 10.1.1.254, 00:00:10, Gi1\n',
                       'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    fwd = [p for p in r.paths if p.direction == 'forward']
    assert len(fwd) == 2
    assert {p.hops[-1].decision for p in fwd} == {'deliver', 'unmanaged'}
    assert r.verdict.value in ('CONDITIONAL', 'INDETERMINATE')
    assert r.verdict.value != 'ALLOWED'


def test_down_egress_interface_drops():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2, Gi2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    snap['devices']['R1']['outputs']['show ip interface brief'] = brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '10.12.0.1', 'down', 'down'))
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'Gi2 is down' in r.root_causes[0]['statement']


def test_an_applied_but_undefined_acl_permits_and_is_reported():
    # Spec 256: IOS permits all traffic through an access-group whose list is not defined; that is reported,
    # never assumed silently. (Milestone 1 reported the list as not evaluated.)
    cfg = 'interface Gi2\n ip address 10.12.0.1 255.255.255.252\n ip access-group EDGE out\n'
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n', r1_cfg=cfg)
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    assert any('EDGE is applied but not defined' in c['statement'] for c in r.contributing)


def test_vrfs_keep_overlapping_networks_separate():
    routes = ('Routing Table: A\nC        10.5.0.0/24 is directly connected, Gi1\nL        10.5.0.1/32 is directly connected, Gi1\n'
              'Routing Table: B\nC        10.5.0.0/24 is directly connected, Gi2\nL        10.5.0.1/32 is directly connected, Gi2\n'
              'S        10.6.0.0/16 is directly connected, Null0\n')
    cfg = 'interface Gi1\n vrf forwarding A\n ip address 10.5.0.1 255.255.255.0\ninterface Gi2\n vrf forwarding B\n ip address 10.5.0.1 255.255.255.0\n'
    snap = {'devices': {'PE': ios(routes, brief(('Gi1', '10.5.0.1', 'up', 'up'), ('Gi2', '10.5.0.1', 'up', 'up')), cfg)}}
    with pytest.raises(Clarification) as exc:
        analyze(req(source='10.5.0.9', destination='10.6.0.1'), snap, now_ms=NOW)
    assert exc.value.field == 'vrf'
    a = analyze(req(source='10.5.0.9', destination='10.6.0.1', vrf='A'), snap, now_ms=NOW)
    b = analyze(req(source='10.5.0.9', destination='10.6.0.1', vrf='B'), snap, now_ms=NOW)
    assert a.verdict.value == 'BLOCKED' and 'no route' in a.root_causes[0]['statement']
    assert b.verdict.value == 'BLOCKED' and 'Null0' in b.root_causes[0]['statement']


def test_other_tenants_evidence_is_never_used():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', 'S        10.1.0.0/16 [1/0] via 10.12.0.1\n')
    snap['devices']['R1']['tenant'] = 'acme'
    snap['devices']['R2']['tenant'] = 'globex'
    with pytest.raises(Clarification):
        analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20', tenant='acme'), snap, now_ms=NOW)
    assert {e.device for e in r.evidence} == {'R1'}
    assert r.paths[0].hops[-1].decision == 'unmanaged'      # R2 belongs to another tenant


def test_unparseable_device_is_excluded_and_reported():
    snap = two_routers('S        10.2.0.0/16 [1/0] via 10.12.0.2\n', '')
    snap['devices']['R2']['outputs']['show ip route vrf *'] = '% Invalid input detected\n'
    r = analyze(req(source='10.1.1.10', destination='10.2.2.20'), snap, now_ms=NOW)
    assert any('R2: evidence could not be parsed' in l for l in r.limitations)
    assert r.verdict.value == 'INDETERMINATE'


def test_unknown_source_is_indeterminate_with_a_hypothesis():
    r = analyze(req(source='203.0.113.9', destination='10.0.13.212'), workshop(), now_ms=NOW)
    assert r.verdict.value == 'INDETERMINATE' and r.hypotheses and not r.paths


def test_source_on_a_shared_segment_asks_which_gateway():
    snap = two_routers()
    with pytest.raises(Clarification) as exc:
        analyze(req(source='10.12.0.3', destination='10.2.2.20'), snap, now_ms=NOW)
    assert exc.value.field == 'source_device' and exc.value.candidates == ['R1', 'R2']


# ── load-balancer legs (AC32, AC33, Scenario F) ──

def with_vip(member_state='up', snat='automap', enabled=True):
    snap = workshop()
    rest = snap['bigip']['BIGIP_01']['rest']
    pool = copy.deepcopy(rest['ltm/pool?expandSubcollections=true']['items'][0])
    pool.update(name='web', fullPath='/Common/web')
    pool['membersReference']['items'] = [
        {'name': 'web1:8080', 'address': '10.0.14.10', 'state': member_state, 'session': 'monitor-enabled', 'monitor': 'default'},
        {'name': 'web2:8080', 'address': '10.0.14.11', 'state': member_state, 'session': 'monitor-enabled', 'monitor': 'default'}]
    rest['ltm/pool?expandSubcollections=true']['items'].append(pool)
    rest['ltm/virtual'] = {'items': [{'name': 'vs_web', 'destination': '/Common/10.0.13.50:443', 'ipProtocol': 'tcp',
                                      'pool': '/Common/web', 'sourceAddressTranslation': {'type': snat},
                                      **({} if enabled else {'disabled': True})}]}
    return snap


def test_vip_and_backend_are_separate_legs_with_translation():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), with_vip(), now_ms=NOW)
    legs = {l['leg'] for l in r.legs}
    assert legs == {'client-to-vip', 'vip-to-backend'}
    assert r.verdict.value == 'ALLOWED'
    t = r.transformations[0]
    assert t['translated']['dst'] == '10.0.14.10' and t['translated']['dst_port'] == 8080 and 'automap' in t['translated']['src']


def test_reachable_vip_with_failed_backends_is_blocked_not_hidden():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), with_vip(member_state='down'), now_ms=NOW)
    assert r.legs[0]['status'] == 'ALLOWED'                         # the frontend leg works
    assert r.verdict.value == 'BLOCKED'
    assert 'no backend of pool web is available' in r.root_causes[-1]['statement']


def test_unmonitored_members_are_conditional_and_snat_none_needs_return_routing():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), with_vip(member_state='unchecked', snat='none'), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    assert any('back through BIGIP_01' in h['statement'] for h in r.hypotheses)


def test_disabled_virtual_server_is_a_root_cause():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), with_vip(enabled=False), now_ms=NOW)
    assert any('vs_web is disabled' in c['statement'] for c in r.root_causes)
    assert r.verdict.value == 'BLOCKED'                          # fixed in 2.1.51: it was ALLOWED


def test_live_pools_parse_with_real_member_state():
    pools = f5.pools(FIX['bigip']['BIGIP_01']['rest'])
    assert pools['mpm-test-1']['members'][0]['state'] == 'down'
    assert f5.member_health(pools['mpm-test-1']['members'][0], None) == 'down'
    assert f5.member_health(pools['test_pool3']['members'][0], None) == 'unmonitored'


# ── collection: allowlists, budget, reuse (AC11, section 42/43) ──

def test_collector_refuses_commands_and_paths_outside_the_allowlist():
    with pytest.raises(collect.CollectionRefused):
        collect.collect_iosxe('R', lambda c: '', budget=Budget(), commands=['configure terminal'])
    get = collect.rest_getter('192.0.2.1', 'u', 'p')
    with pytest.raises(collect.CollectionRefused):
        get('ltm/virtual/~Common~vs/stats?options=delete')


def test_budget_exhaustion_stops_collection():
    b = Budget(max_device_queries=1, max_commands=3)
    with pytest.raises(BudgetExhausted) as exc:
        collect.collect_iosxe('R', lambda c: 'x', budget=b)
    assert exc.value.which == 'command_budget' and b.commands == 3


def test_fresh_evidence_is_reused_and_cache_is_private_and_redacted(tmp_path):
    calls = []

    def run(c):
        calls.append(c)
        return 'username admin secret 9 $hash\n' if c == 'show version' else 'ok'
    b1 = Budget()
    collect.collect_iosxe('R', run, budget=b1, cache=tmp_path)
    b2 = Budget()
    again = collect.collect_iosxe('R', run, budget=b2, cache=tmp_path)
    assert again['reused'] and b2.commands == 0 and len(calls) == 7   # specs 256, 259 add show ip access-lists, show crypto session brief
    f = tmp_path / 'R.json'
    assert oct(f.stat().st_mode & 0o777) == '0o600'
    assert '$hash' not in f.read_text()
    stale = collect.collect_iosxe('R', run, budget=Budget(), cache=tmp_path, max_age_ms=-1)
    assert 'reused' not in stale and len(calls) == 14


def test_evidence_without_a_timestamp_is_stale_not_a_crash():
    r = analyze(req(source='10.0.12.85', destination='10.0.13.212'), copy.deepcopy(FIX), now_ms=NOW)
    assert r.verdict.value == 'INDETERMINATE' and not r.root_causes
    assert r.as_dict()['evidence'][0]['freshness'] == {'age_ms': None, 'stale': True}


def test_cli_answers_from_a_snapshot_and_asks_when_unclear(tmp_path, capsys):
    sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
    import analyze as cli
    snap = tmp_path / 's.json'
    snap.write_text(json.dumps(workshop()))
    assert cli.main(['--snapshot', str(snap), 'can 10.0.12.85 reach 10.0.13.212 on tcp 443']) == 0
    assert 'Verdict BLOCKED' in capsys.readouterr().out
    assert cli.main(['--snapshot', str(snap), 'can 10.0.12.85 reach 10.0.13.212 over tcp']) == 3
    assert '"field": "port"' in capsys.readouterr().out

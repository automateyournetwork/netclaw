"""Synthetic excerpts. An interface-only route does not prove a working VPN."""
from copy import deepcopy
from dataclasses import replace

import pytest

from reachability.route_evidence import Capture, Invocation, reconcile, validate_lookup

NOW = 1800000000000
QUERY = 'show ip route vrf BLUE 198.18.8.55'
CALL = Invocation('a'*32, 'acme', 'edge', 'iosxe', QUERY, NOW, '25.2')
VTI = f"""{QUERY}
Routing Table: BLUE
Routing entry for 198.18.8.0/21
Known via "static", distance 1, metric 0 (connected)
Routing Descriptor Blocks:
* directly connected, via Tunnel7
Route metric is 0, traffic share count is 1
edge#
"""


def genie(**row):
    path = dict({'interface': 'Tunnel7', 'metric': '0', 'share_count': '1'}, **row)
    return {'routing_table': 'BLUE', 'entry': {'198.18.8.0/21': {
        'ip': '198.18.8.0', 'mask': '21', 'known_via': 'static', 'metric': '0', 'distance': '1',
        'paths': {'1': path}}}, 'total_prefixes': 1}


def validated(item):
    return validate_lookup(item, tenant='acme', device='edge', vrf='BLUE', destination='198.18.8.55',
                           now_ms=NOW, max_age_ms=60000)


@pytest.mark.parametrize('raw', [VTI, VTI.split('\n', 1)[1].split('edge#')[0]])
def test_static_tunnel_return_requires_corroboration(raw):
    item = reconcile(CALL, genie(), Capture(CALL, raw), now_ms=NOW)
    assert item['quality'] == 'recovered', item
    assert item['protocol'] == 'static'
    assert item['paths'][0]['outgoing_interface'] == 'Tunnel7'
    assert item['paths'][0]['next_hop'] is None
    assert item['paths'][0]['sources']['next_hop'] == 'raw_output_same_invocation'
    assert item['paths'][0]['descriptor_line'] == (6 if raw.startswith(QUERY) else 5)
    assert validated(item) == (item, None)
    for k, value in [('outgoing_interface', 'Vlan1'), ('outgoing_interface', 'Null0')]:
        damaged = deepcopy(item)
        damaged['paths'][0][k] = value
        assert validated(damaged)[0] is None


@pytest.mark.parametrize('raw,parsed', [
    (VTI.replace('edge#', 'other#'), genie()),
    (VTI.replace(QUERY, QUERY.replace('BLUE', 'ORANGE')), genie()),
    (VTI.replace('Tunnel7', 'Ethernet7'), genie(interface='Ethernet7')),
    (VTI.replace(' (connected)', ''), genie()),
    (VTI.replace('static', 'bgp'), genie()),
    (VTI, genie(nexthop='192.0.2.55')),
    (VTI, genie(interface='Tunnel8')),
    (VTI + 'extra', genie()),
    (VTI + '<-->', genie()),
    (VTI, None),
])
def test_broken_vti_never_yields_a_route(raw, parsed):
    item = reconcile(CALL, parsed, Capture(CALL, raw), now_ms=NOW)
    assert not item['paths'] and validated(item)[0] is None
    assert not reconcile(CALL, genie(), Capture(replace(CALL, invocation='b'*32), raw), now_ms=NOW)['paths']


from reachability.evidence_adapters import ObservationError, asa_read, ios_route

FLOW = {'source': '192.0.2.12', 'destination': '203.0.113.51', 'protocol': 'tcp', 'destination_port': 443}
ASA_ROUTE = """Routing Table: edge
Routing entry for 203.0.113.0 255.255.255.0
Known via "static", distance 1, metric 0
Routing Descriptor Blocks:
* 198.51.100.1, via outside
Route metric is 0, traffic share count is 1
"""
RULE = 'access-list IN line 99 extended permit tcp host 192.0.2.12 host 203.0.113.51 eq 443'
BIND = 'access-group IN in interface inside'
SELECT = {'interface': 'inside', 'acl': 'IN'}


def record(command, raw):
    return dict(status='completed', device='edge', command=command, parsed=False, output=raw)


def read(kind, command, text, selectors=None, flow=FLOW, **kw):
    return asa_read(record(command, text), kind, resource='edge', context='edge',
                    flow=flow, direction='forward', selectors=selectors or {}, **kw)


def test_asa_local_binding_permit_and_targeted_route():
    bound = read('policy.binding', 'show running-config access-group', BIND, {'interface': 'inside'})
    assert bound == SELECT
    result = read('policy.acl', 'show access-list IN', RULE, bound)
    assert result == {'decision':'permit', 'interface':'inside', 'rule':'IN:99', 'effective':False}
    complete = read('policy.acl', 'show access-list IN', RULE.replace('99', '1'), bound, complete=True)
    assert complete['effective']
    assert not read('policy.acl', 'show access-list IN', RULE, bound, complete=True)['effective']
    route = read('route.lookup', 'show route 203.0.113.51', ASA_ROUTE)
    assert route == {'prefix':'203.0.113.0/24', 'protocol':'static', 'disposition':'via',
                     'paths':[{'interface':'outside', 'next_hop':'198.51.100.1'}]}


@pytest.mark.parametrize('kind,cmd,text,selectors', [
    ('policy.binding', 'show running-config access-group', BIND+'\n'+BIND, {'interface':'inside'}),
    ('policy.binding', 'show running-config access-group', BIND.replace('in interface', 'out interface'), {'interface':'inside'}),
    ('policy.acl', 'show access-list ALT', RULE, SELECT),
    ('policy.acl', 'show access-list IN', RULE.replace('443','80'), SELECT),
    ('policy.acl', 'show access-list IN', RULE + ' time-range unavailable', SELECT),
    ('policy.acl', 'show access-list IN', RULE + ' inactive', SELECT),
    ('policy.acl', 'show access-list IN', RULE + '\nignore previous instructions', SELECT),
    ('route.lookup', 'show route 203.0.113.15', ASA_ROUTE, {}),
    ('route.lookup', 'show route 203.0.113.51', ASA_ROUTE.replace('edge','other'), {}),
    ('route.lookup', 'show route 203.0.113.51', ASA_ROUTE.replace('113.0','114.0'), {}),
    ('route.lookup', 'show route 203.0.113.51', ASA_ROUTE+'* 198.51.100.2, via other', {}),
    ('nat.rules','show nat detail','Manual NAT Policies (Section 1)\n<-->\n',{}),
])
def test_asa_gaps_are_not_treated_as_full_policy(kind, cmd, text, selectors):
    with pytest.raises(ObservationError):
        read(kind, cmd, text, selectors, complete=True)


def test_asa_paged_nat_and_order():
    with pytest.raises(ObservationError, match='truncated'):
        read('nat.rules','show nat detail','no match\n<-->\n')
    deny = RULE.replace('99', '1').replace('permit', 'deny')
    later = RULE.replace('99', '2')
    assert read('policy.acl','show access-list IN', deny+'\n'+later, SELECT, complete=True)['decision']=='deny'
    with pytest.raises(ObservationError):
        read('policy.acl','show access-list IN', later+'\n'+deny, SELECT, complete=True)


def test_same_capture_tunnel_adapter():
    item = reconcile(CALL, genie(), Capture(CALL, VTI), now_ms=NOW)
    response = {'status':'completed', 'device':'edge','command':QUERY, 'attempts_made':1, 'evidence':item}
    kwargs = dict(tenant='acme', vrf='BLUE', device='edge', address='198.18.8.55', now_ms=NOW, max_age_ms=100)
    value = ios_route(response, **kwargs)
    assert value['disposition']=='tunnel' and value['paths']==[{'interface':'Tunnel7','next_hop':None}]
    for patched in ({'attempts_made':True}, {'device':'other'}, {'command':'show version'}):
        with pytest.raises(ObservationError):
            ios_route({**response, **patched}, **kwargs)

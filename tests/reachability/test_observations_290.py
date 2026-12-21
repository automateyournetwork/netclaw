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

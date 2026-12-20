"""Spec 274 (issue #481: AC34): NetScaler (Citrix ADC) evidence over NITRO. Virtual servers, services, service-group
members, SNIPs, traffic domains, USIP and net profiles, redirection mode, content switching, extended ACLs
(configured versus applied), management access and HA state. The fixture is synthetic NITRO answers in the documented
resource shapes; no NetScaler was available for a live run."""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

from reachability import collect, netscaler  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, brief, ios, req  # noqa: E402

NITRO = {
    'nsversion': {'nsversion': {'version': 'NetScaler NS14.1: Build 25.53.nc'}},
    'nsip': {'nsip': [
        {'ipaddress': '10.12.0.5', 'netmask': '255.255.255.0', 'type': 'NSIP', 'mgmtaccess': 'ENABLED', 'td': '0'},
        {'ipaddress': '10.12.0.2', 'netmask': '255.255.255.0', 'type': 'SNIP', 'mgmtaccess': 'DISABLED', 'td': '0'},
        {'ipaddress': '10.2.2.1', 'netmask': '255.255.255.0', 'type': 'SNIP', 'mgmtaccess': 'ENABLED', 'ssh': 'DISABLED', 'td': '0'},
        {'ipaddress': '10.50.0.10', 'netmask': '255.255.255.255', 'type': 'VIP', 'td': '0'}]},
    'nsip6': {'nsip6': []},
    'route': {'route': [{'network': '0.0.0.0', 'netmask': '0.0.0.0', 'gateway': '10.12.0.1', 'td': '0', 'routetype': 'STATIC'},
                        {'network': '10.2.2.0', 'netmask': '255.255.255.0', 'gateway': '0.0.0.0', 'routetype': 'CONNECTED'}]},
    'route6': {'route6': []},
    'nsmode': {'nsmode': {'usip': False}},
    'netprofile': {'netprofile': [{'name': 'np-web', 'srcip': '10.2.2.5'}]},
    'hanode': {'hanode': [{'id': '0', 'ipaddress': '10.12.0.5', 'state': 'Primary'}]},
    'nsacl': {'nsacl': []},
    'lbvserver': {'lbvserver': [
        {'name': 'vs-web', 'ipv46': '10.50.0.10', 'port': 443, 'servicetype': 'SSL', 'curstate': 'UP', 'td': '0'},
        {'name': 'vs-dns', 'ipv46': '10.50.0.10', 'port': 53, 'servicetype': 'DNS', 'curstate': 'UP', 'td': '0'},
        {'name': 'vs-app', 'ipv46': '0.0.0.0', 'port': 0, 'servicetype': 'HTTP', 'curstate': 'UP', 'td': '0'}]},
    'service': {'service': [{'name': 'dns1', 'ipaddress': '10.2.2.53', 'port': 53, 'servicetype': 'DNS', 'svrstate': 'UP', 'usip': 'NO'}]},
    'servicegroup': {'servicegroup': [{'servicegroupname': 'sg-web', 'servicetype': 'HTTP', 'usip': 'NO'},
                                      {'servicegroupname': 'sg-app', 'servicetype': 'HTTP', 'usip': 'YES'}]},
    'csvserver': {'csvserver': [{'name': 'cs-portal', 'ipv46': '10.50.0.20', 'port': 80, 'servicetype': 'HTTP', 'curstate': 'UP'}]},
    'lbvserver_service_binding?bulkbindings=yes': {'lbvserver_service_binding': [{'name': 'vs-dns', 'servicename': 'dns1'}]},
    'lbvserver_servicegroup_binding?bulkbindings=yes': {'lbvserver_servicegroup_binding': [
        {'name': 'vs-web', 'servicegroupname': 'sg-web'}, {'name': 'vs-app', 'servicegroupname': 'sg-app'}]},
    'servicegroup_servicegroupmember_binding?bulkbindings=yes': {'servicegroup_servicegroupmember_binding': [
        {'servicegroupname': 'sg-web', 'ip': '10.2.2.10', 'port': 8080, 'svrstate': 'UP', 'state': 'ENABLED'},
        {'servicegroupname': 'sg-web', 'ip': '10.2.2.11', 'port': 8080, 'svrstate': 'UP', 'state': 'ENABLED'},
        {'servicegroupname': 'sg-app', 'ip': '10.2.2.20', 'port': 80, 'svrstate': 'UP', 'state': 'ENABLED'}]},
    'csvserver_lbvserver_binding?bulkbindings=yes': {'csvserver_lbvserver_binding': [{'name': 'cs-portal', 'lbvserver': 'vs-app'}]},
    'csvserver_cspolicy_binding?bulkbindings=yes': {'csvserver_cspolicy_binding': [{'name': 'cs-portal', 'policyname': 'pol-api'}]},
}


def snap(**changes):
    n = copy.deepcopy(NITRO)
    for k, fn in changes.items():
        fn(n)
    r1 = ios('C        10.1.1.0/24 is directly connected, Gi1\nL        10.1.1.1/32 is directly connected, Gi1\n'
             'C        10.12.0.0/24 is directly connected, Gi2\nL        10.12.0.1/32 is directly connected, Gi2\n'
             'S        10.50.0.0/24 [1/0] via 10.12.0.2\nS        10.2.2.0/24 [1/0] via 10.12.0.2\n',
             brief(('Gi1', '10.1.1.1', 'up', 'up'), ('Gi2', '10.12.0.1', 'up', 'up')))
    return {'collected_ms': NOW, 'devices': {'R1': r1}, 'bigip': {},
            'netscaler': {'NS1': {'collected_ms': NOW, 'source': 'netscaler-nitro', 'nitro': n}}}


def members(n, state='UP', enabled='ENABLED'):
    for m in n['servicegroup_servicegroupmember_binding?bulkbindings=yes']['servicegroup_servicegroupmember_binding']:
        if m['servicegroupname'] == 'sg-web':
            m.update(svrstate=state, state=enabled)


def test_virtual_servers_members_and_addresses_are_read_from_nitro():
    vs = {v['name']: v for v in netscaler.virtuals(NITRO)}
    assert set(vs) == {'vs-web', 'vs-dns', 'cs-portal'}                       # an addressless vserver only serves content switching
    assert vs['vs-web']['protocol'] == 'tcp' and vs['vs-dns']['protocol'] == 'udp' and vs['vs-web']['snat'] == 'snip'
    assert [m['address'] for m in vs['vs-web']['members']] == ['10.2.2.10', '10.2.2.11'] and vs['vs-web']['members'][0]['port'] == 8080
    assert vs['cs-portal']['members'][0]['address'] == '10.2.2.20' and vs['cs-portal']['snat'] == 'none'
    dev = netscaler.device_from_nitro('NS1', NITRO)
    assert {i['ns_type'] for i in dev.interfaces.values()} == {'NSIP', 'SNIP', 'VIP'} and netscaler.failover(NITRO) is None


def test_client_to_vip_and_vip_to_members_are_two_legs_with_snip_source():
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED', r.explanation
    assert {l['leg'] for l in r.legs} == {'client-to-vip', 'vip-to-backend'}
    t = r.transformations[0]
    assert t['translated']['dst'] == '10.2.2.10' and t['translated']['dst_port'] == 8080 and 'SNIP' in t['translated']['src']
    assert r.evidence and any(e.source == 'netscaler-nitro' for e in r.evidence)


def test_the_virtual_server_is_chosen_by_port_and_an_unserved_port_is_dropped():
    d = analyze(req(source='10.1.1.10', destination='10.50.0.10', protocol='udp', port=53), snap(), now_ms=NOW)
    assert d.verdict.value == 'ALLOWED' and any(l.get('member') == 'dns1' for l in d.legs)
    x = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=8443), snap(), now_ms=NOW)
    assert x.verdict.value == 'BLOCKED' and 'no virtual server on 10.50.0.10 accepts tcp/8443' in x.root_causes[0]['statement']


def test_member_state_down_and_out_of_service_block_the_backend_leg():
    down = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(m=lambda n: members(n, 'DOWN')), now_ms=NOW)
    assert down.verdict.value == 'BLOCKED' and 'no backend of pool vs-web is available' in down.root_causes[-1]['statement']
    oos = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(m=lambda n: members(n, 'UP', 'DISABLED')), now_ms=NOW)
    assert oos.verdict.value == 'BLOCKED' and 'disabled' in oos.root_causes[-1]['statement']
    unk = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(m=lambda n: members(n, 'UNKNOWN')), now_ms=NOW)
    assert unk.verdict.value == 'CONDITIONAL'


def test_a_disabled_virtual_server_is_a_root_cause():
    def off(n):
        n['lbvserver']['lbvserver'][0]['curstate'] = 'OUT OF SERVICE'
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(v=off), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and any('vs-web is disabled' in c['statement'] for c in r.root_causes)


def test_usip_keeps_the_client_address_and_needs_return_routing_and_mac_mode_keeps_the_destination():
    def usip(n):
        n['nsmode']['nsmode']['usip'] = True
        n['servicegroup']['servicegroup'][0].pop('usip')
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(u=usip), now_ms=NOW)
    assert 'unchanged' in r.transformations[0]['translated']['src'] and any('back through NS1' in h['statement'] for h in r.hypotheses)

    def dsr(n):
        n['lbvserver']['lbvserver'][0]['m'] = 'MAC'
    d = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(d=dsr), now_ms=NOW)
    assert d.transformations[0]['translated']['dst'] == '10.50.0.10'

    def prof(n):
        n['lbvserver']['lbvserver'][0]['netprofile'] = 'np-web'
    p = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(p=prof), now_ms=NOW)
    assert '10.2.2.5 (net profile)' in p.transformations[0]['translated']['src']


def test_content_switching_follows_the_default_target_and_names_the_policies():
    r = analyze(req(source='10.1.1.10', destination='10.50.0.20', port=80), snap(), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL' and any('pol-api' in l for l in r.limitations)
    assert any(l.get('member', '').startswith('sg-app') for l in r.legs)


ACL = [{'aclname': 'deny-clients', 'aclaction': 'DENY', 'priority': 10, 'srcipval': '10.1.1.0-10.1.1.255', 'destipval': '10.50.0.10',
        'protocol': 'TCP', 'destportval': '443', 'state': 'ENABLED', 'kernelstate': 'APPLIED'},
       {'aclname': 'allow-all', 'aclaction': 'ALLOW', 'priority': 100, 'state': 'ENABLED', 'kernelstate': 'APPLIED'}]


def test_an_applied_extended_acl_denies_with_a_root_cause_and_advice():
    def acl(n):
        n['nsacl']['nsacl'] = copy.deepcopy(ACL)
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(a=acl), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'extended ACL deny-clients (priority 10)' in r.root_causes[0]['statement']
    assert any(x.get('category') == 'adc' and 'deny-clients' in x['action'] for x in r.remediation)
    ok = analyze(req(source='10.1.1.10', destination='10.50.0.10', protocol='udp', port=53), snap(a=acl), now_ms=NOW)
    assert ok.verdict.value == 'ALLOWED'


def test_configured_but_not_applied_acls_are_a_conflict_not_the_decision():
    def acl(n):
        n['nsacl']['nsacl'] = copy.deepcopy(ACL)
        n['nsacl']['nsacl'][0]['kernelstate'] = 'NOTAPPLIED'
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(a=acl), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'                                  # the applied entries allow it today
    c = [x for x in r.conflicts if x['kind'] == 'netscaler_acl_not_applied'][0]
    assert (c['applied'], c['configured']) == ('permit', 'deny') and any('apply ns acls' in x['action'] for x in r.remediation)


def test_management_access_on_snip_and_nsip():
    snip = analyze(req(source='10.1.1.10', destination='10.12.0.2', port=22), snap(), now_ms=NOW)
    assert snip.verdict.value == 'BLOCKED' and 'management access is disabled' in snip.paths[0].reason
    nsip = analyze(req(source='10.1.1.10', destination='10.12.0.5', port=22), snap(), now_ms=NOW)
    assert nsip.verdict.value == 'ALLOWED'


def test_a_secondary_node_does_not_serve_the_virtual_server():
    def ha(n):
        n['hanode']['hanode'] = [{'id': '0', 'ipaddress': '10.12.0.5', 'state': 'Secondary'}, {'id': '1', 'ipaddress': '10.12.0.6', 'state': 'Primary'}]
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(h=ha), now_ms=NOW)
    assert any(x['kind'] == 'netscaler-failover' and x['state'] == 'standby' for x in r.ha) and r.verdict.value != 'ALLOWED'


def test_traffic_domains_are_separate_routing_contexts():
    def td(n):
        n['lbvserver']['lbvserver'][0]['td'] = '5'
    vs = {v['name']: v for v in netscaler.virtuals(copy.deepcopy(NITRO) | {'lbvserver': {'lbvserver': [dict(NITRO['lbvserver']['lbvserver'][0], td='5')]}})}
    assert vs['vs-web']['route_domain'] == 5
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), snap(t=td), now_ms=NOW)
    assert not any(l['leg'] == 'client-to-vip' and l.get('virtual') == 'vs-web' for l in r.legs)   # not the default context


def test_collection_is_allowlisted_gets_and_refused_resources_are_reported():
    asked = []

    def get(res):
        assert netscaler.allowed(res), res
        asked.append(res)
        if res == 'nsacl':
            import urllib.error
            raise urllib.error.HTTPError('u', 403, 'forbidden', {}, None)
        return copy.deepcopy(NITRO).get(res, {})
    b = Budget(max_commands=40)
    d = collect.collect_netscaler('NS1', get, budget=b)
    assert asked == list(netscaler.RESOURCES) and b.commands == len(asked) and d['version'].startswith('NetScaler NS14.1')
    assert not netscaler.allowed('nsconfig') and not netscaler.allowed('lbvserver?action=enable') and not netscaler.allowed('../stat/ns')
    s = snap()
    s['netscaler']['NS1']['nitro'] = d['nitro']
    r = analyze(req(source='10.1.1.10', destination='10.50.0.10', port=443), s, now_ms=NOW)
    assert any('nsacl was not readable (403)' in l for l in r.limitations)
    with pytest.raises(collect.CollectionRefused):
        collect.nitro_getter('h', 'u', 'p')('nsconfig')

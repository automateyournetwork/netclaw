"""Spec 271 (issue #481: AC28, AC24): Cisco FTD managed by FMC. The deployed policy is the FTD's LINA access list
(`CSM_FW_ACL_ advanced ... rule-id N`, with rule names from its remarks); the configured policy comes from the FMC
REST API. Both are evaluated for the flow and the deployment state explains a difference. Fixture-qualified: the
DevNet FMC sandbox did not answer and no FTD is available; outputs follow the documented formats."""

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402

from reachability import asa, collect, fmc  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, req  # noqa: E402

ROUTE = """Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area
Gateway of last resort is 203.0.113.1 to network 0.0.0.0

S*       0.0.0.0 0.0.0.0 [1/0] via 203.0.113.1, outside
C        10.1.1.0 255.255.255.0 is directly connected, inside
L        10.1.1.1 255.255.255.255 is directly connected, inside
C        203.0.113.0 255.255.255.0 is directly connected, outside
L        203.0.113.2 255.255.255.255 is directly connected, outside
"""
BRIEF = """Interface                  IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0         203.0.113.2     YES CONFIG up                    up
GigabitEthernet0/1         10.1.1.1        YES CONFIG up                    up
"""
LINA = """: Serial Number: 9A1B2C3D4E5
: Hardware:   NGFWv, 8192 MB RAM, CPU Xeon 4100/6100/8100 series 2200 MHz, 1 CPU (4 cores)
NGFW Version 7.4.1
!
hostname FTD1
interface GigabitEthernet0/0
 nameif outside
 security-level 0
 ip address 203.0.113.2 255.255.255.0
!
interface GigabitEthernet0/1
 nameif inside
 security-level 0
 ip address 10.1.1.1 255.255.255.0
!
object network LAN
 subnet 10.1.1.0 255.255.255.0
object-group service HTTPS-PORTS tcp
 port-object eq https
access-list CSM_FW_ACL_ remark rule-id 9998: PREFILTER POLICY: Default Tunnel and Priority Policy
access-list CSM_FW_ACL_ remark rule-id 9998: RULE: DEFAULT TUNNEL ACTION RULE
access-list CSM_FW_ACL_ advanced permit ipinip any any rule-id 9998
access-list CSM_FW_ACL_ remark rule-id 268435457: ACCESS POLICY: Branch-Policy - Mandatory
access-list CSM_FW_ACL_ remark rule-id 268435457: L4 RULE: Allow-Web
access-list CSM_FW_ACL_ advanced permit tcp ifc inside object LAN any object-group HTTPS-PORTS rule-id 268435457 event-log both
access-list CSM_FW_ACL_ remark rule-id 268435459: ACCESS POLICY: Branch-Policy - Mandatory
access-list CSM_FW_ACL_ remark rule-id 268435459: L4 RULE: Trust-Backup
access-list CSM_FW_ACL_ advanced trust tcp ifc inside object LAN any eq 873 rule-id 268435459 event-log flow-end
access-list CSM_FW_ACL_ remark rule-id 268435458: ACCESS POLICY: Branch-Policy - Mandatory
access-list CSM_FW_ACL_ remark rule-id 268435458: L7 RULE: Block-Social
access-list CSM_FW_ACL_ advanced permit ip ifc inside any any rule-id 268435458
access-list CSM_FW_ACL_ remark rule-id 268434432: ACCESS POLICY: Branch-Policy - Default
access-list CSM_FW_ACL_ remark rule-id 268434432: L4 RULE: DEFAULT ACTION RULE
access-list CSM_FW_ACL_ advanced deny ip any any rule-id 268434432 event-log flow-start
access-group CSM_FW_ACL_ global
route outside 0.0.0.0 0.0.0.0 203.0.113.1 1
"""
D = '0050568a-1b2c-0ed3-0000-000000000001'
DEV = '6b1c7a3e-0000-11ee-8000-000000000001'
POL = '0050568a-1b2c-0ed3-0000-000000000101'
LAN, HTTPS, PARTNER = ('0050568a-1b2c-0ed3-0000-00000000a001', '0050568a-1b2c-0ed3-0000-00000000a002',
                       '0050568a-1b2c-0ed3-0000-00000000a003')
RULES = {'items': [
    {'name': 'Allow-Partner-SSH', 'action': 'ALLOW', 'enabled': True, 'metadata': {'ruleIndex': 1, 'section': 'Mandatory'},
     'sourceZones': {'objects': [{'name': 'OUTSIDE', 'type': 'SecurityZone'}]},
     'destinationNetworks': {'objects': [{'id': PARTNER, 'type': 'Host', 'name': 'JUMP'}]},
     'destinationPorts': {'literals': [{'type': 'PortLiteral', 'protocol': '6', 'port': '22'}]}},
    {'name': 'Allow-Web', 'action': 'ALLOW', 'enabled': True, 'metadata': {'ruleIndex': 2, 'section': 'Mandatory'},
     'sourceZones': {'objects': [{'name': 'INSIDE', 'type': 'SecurityZone'}]},
     'sourceNetworks': {'objects': [{'id': LAN, 'type': 'Network', 'name': 'LAN'}]},
     'destinationPorts': {'objects': [{'id': HTTPS, 'type': 'ProtocolPortObject', 'name': 'HTTPS'}]}},
    {'name': 'Trust-Backup', 'action': 'TRUST', 'enabled': True, 'metadata': {'ruleIndex': 3},
     'sourceZones': {'objects': [{'name': 'INSIDE', 'type': 'SecurityZone'}]},
     'sourceNetworks': {'objects': [{'id': LAN, 'type': 'Network', 'name': 'LAN'}]},
     'destinationPorts': {'literals': [{'type': 'PortLiteral', 'protocol': '6', 'port': '873'}]}},
    {'name': 'Old-Telnet', 'action': 'ALLOW', 'enabled': False, 'metadata': {'ruleIndex': 4}},
    {'name': 'Block-Social', 'action': 'BLOCK', 'enabled': True, 'metadata': {'ruleIndex': 5},
     'sourceZones': {'objects': [{'name': 'INSIDE', 'type': 'SecurityZone'}]},
     'applications': {'applications': [{'name': 'Facebook', 'id': '629'}]}}]}
OBJECTS = [{'items': [{'id': LAN, 'type': 'Network', 'name': 'LAN', 'value': '10.1.1.0/24'}]},
           {'items': [{'id': PARTNER, 'type': 'Host', 'name': 'JUMP', 'value': '10.1.1.20'}]},
           {'items': [{'id': HTTPS, 'type': 'ProtocolPortObject', 'name': 'HTTPS', 'protocol': 'TCP', 'port': '443'}]}]
INTERFACES = [{'items': [{'ifname': 'outside', 'name': 'GigabitEthernet0/0', 'securityZone': {'name': 'OUTSIDE'}},
                         {'ifname': 'inside', 'name': 'GigabitEthernet0/1', 'securityZone': {'name': 'INSIDE'}}]}]
DEPLOYABLE_PENDING = {'items': [{'type': 'DeployableDevice', 'name': 'FTD1', 'canBeDeployed': True, 'upToDate': False,
                                 'device': {'id': DEV, 'name': 'FTD1', 'type': 'Device'}}]}


def fmc_snapshot(pending=True, rules=RULES):
    recs = fmc.device_records({'items': [{'id': DEV, 'name': 'FTD1', 'model': 'Cisco Secure Firewall Threat Defense for VMware',
                                          'sw_version': '7.4.1', 'accessPolicy': {'id': POL, 'name': 'Branch-Policy', 'type': 'AccessPolicy'}}]})
    recs['FTD1']['zones'] = fmc.interface_zones(INTERFACES)
    return {'name': 'FMC', 'source': 'fmc-rest', 'collected_ms': NOW, 'version': '7.4.1', 'devices': recs,
            'policies': {POL: fmc.access_policy({'id': POL, 'name': 'Branch-Policy', 'defaultAction': {'action': 'BLOCK'}}, rules)},
            'objects': fmc.objects(OBJECTS),
            'pending': None if pending is None else fmc.pending_devices(DEPLOYABLE_PENDING if pending else {'items': []}), 'truncated': []}


def snap(pending=True, with_fmc=True):
    s = {'collected_ms': NOW, 'devices': {}, 'bigip': {}, 'asa': {'FTD1': {'collected_ms': NOW, 'source': 'ftd-ssh', 'outputs': {
        'show version': 'Cisco Firepower Threat Defense for VMware v7.4.1\n', 'show route': ROUTE, 'show interface ip brief': BRIEF,
        'show running-config': LINA}}}}
    if with_fmc:
        s['fmc'] = fmc_snapshot(pending)
    return s


def check(r, direction='forward'):
    p = next(p for p in r.paths if p.direction == direction)
    return next(c for c in p.policy if c.get('kind') == 'asa')


# ── the deployed policy (LINA) ──

def test_lina_access_list_carries_rule_ids_names_interfaces_and_trust():
    cfg = asa.parse_config(LINA)
    assert cfg['platform_variant'] == 'ftd' and cfg['access_groups']['global'] == 'CSM_FW_ACL_'
    e = {x.get('rule_id'): x for x in asa.access_lists(cfg)['CSM_FW_ACL_']['entries']}
    assert e['268435457']['rule_name'] == 'L4 RULE: Allow-Web' and e['268435457']['ifc'] == 'inside' and not e['268435457'].get('unsupported')
    assert e['268435459'].get('trust') and e['268435459']['action'] == 'permit'
    assert e['268435458'].get('conditional') and 'Snort' in e['268435458']['conditional']
    assert e['268434432']['action'] == 'deny'


def test_ifc_limits_an_entry_to_its_ingress_interface_and_the_default_rule_denies():
    r = analyze(req(source='203.0.113.50', destination='10.1.1.10', port=443), snap(with_fmc=False), now_ms=NOW)
    c = check(r)
    assert r.verdict.value == 'BLOCKED' and c['entry']['rule_name'] == 'L4 RULE: DEFAULT ACTION RULE'
    assert 'ifc inside' not in c['entry']['text']


def test_an_l7_rule_is_decided_by_snort_so_the_result_is_conditional():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=8080), snap(), now_ms=NOW)
    c = check(r)
    assert c['decision'] == 'unknown' and any('Snort' in u for u in c['undecided'])
    assert r.verdict.value == 'CONDITIONAL'
    pd = r.policy_deployment[0]
    assert pd['status'] == 'undecided' and any('Block-Social' in u for u in pd['configured']['undecided'])


# ── configured versus deployed (AC28) ──

def test_configured_and_deployed_agree():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=443), snap(pending=False), now_ms=NOW)
    pd = r.policy_deployment[0]
    assert r.verdict.value == 'ALLOWED', r.explanation
    assert pd['status'] == 'same' and pd['same_rule'] and pd['configured']['rule'] == 'Allow-Web' and pd['deployment'] == 'deployed'
    assert any('Snort' in l for l in r.limitations)


def test_a_trust_rule_bypasses_snort():
    r = analyze(req(source='10.1.1.10', destination='203.0.113.50', port=873), snap(pending=False), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED' and check(r)['entry'].get('trust')
    assert r.policy_deployment[0]['configured']['rule'] == 'Trust-Backup'
    assert not any('Snort' in l for l in r.limitations)


def test_a_rule_not_yet_deployed_is_explained_by_the_pending_deployment():
    r = analyze(req(source='203.0.113.50', destination='10.1.1.20', port=22), snap(pending=True), now_ms=NOW)
    pd = r.policy_deployment[0]
    assert r.verdict.value == 'BLOCKED'                                     # the device enforces the deployed policy
    assert pd['status'] == 'differs' and pd['deployment'] == 'pending'
    assert pd['configured']['rule'] == 'Allow-Partner-SSH' and pd['deployed']['rule'] == 'DEFAULT ACTION RULE'
    assert any(c['kind'] == 'fmc_configured_vs_deployed' and c['deployment'] == 'pending' for c in r.conflicts)
    assert any('deploy the pending FMC changes' in x['action'] for x in r.remediation)
    assert r.root_causes and r.root_causes[0]['device'] == 'FTD1'


def test_a_difference_with_nothing_pending_is_inconsistent_evidence():
    r = analyze(req(source='203.0.113.50', destination='10.1.1.20', port=22), snap(pending=False), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    c = next(c for c in r.conflicts if c['kind'] == 'fmc_configured_vs_deployed')
    assert c['deployment'] == 'deployed' and 'out-of-band' in c['explanation']
    u = analyze(req(source='203.0.113.50', destination='10.1.1.20', port=22), snap(pending=None), now_ms=NOW)
    assert u.verdict.value == 'CONDITIONAL' and any('deployment state was not collected' in l for l in u.limitations)


def test_configured_rule_evaluation_handles_zones_objects_disabled_and_default():
    pol = fmc_snapshot()['policies'][POL]
    objs = fmc.objects(OBJECTS)
    from reachability.acl import packet
    p = packet('10.1.1.10', '8.8.8.8', 'tcp', (443, 443))
    assert fmc.evaluate(pol, objs, p, 'INSIDE', 'OUTSIDE')['rule'] == 'Allow-Web'
    assert fmc.evaluate(pol, objs, p, None, 'OUTSIDE')['decision'] == 'unknown'          # zone of the ingress unknown
    out = fmc.evaluate(pol, objs, packet('8.8.8.8', '10.1.1.30', 'tcp', (23, 23)), 'OUTSIDE', 'INSIDE')
    assert out['default'] and out['decision'] == 'deny'                                  # Old-Telnet is disabled
    assert fmc.evaluate(pol, {}, p, 'INSIDE', 'OUTSIDE')['decision'] == 'unknown'        # objects not collected


# ── collection ──

class FakeApi:
    domain = D

    def __init__(self):
        self.calls = []

    def get(self, path, query=None):
        assert fmc.allowed(path, query), path
        self.calls.append(path)
        if path.endswith('serverversion'):
            return {'items': [{'serverVersion': '7.4.1 (build 172)'}]}
        if path.endswith('/devicerecords'):
            return {'items': [{'id': DEV, 'name': 'FTD1', 'accessPolicy': {'id': POL, 'name': 'Branch-Policy'}},
                              {'id': '6b1c7a3e-0000-11ee-8000-000000000002', 'name': 'FTD2'}]}
        if path.endswith('physicalinterfaces'):
            return INTERFACES[0]
        if path.endswith('/accessrules'):
            return RULES if (query or {}).get('offset', 0) == 0 else {'items': []}
        if path.endswith(POL):
            return {'id': POL, 'name': 'Branch-Policy', 'defaultAction': {'action': 'BLOCK'}}
        if path.endswith('/networks'):
            return dict(OBJECTS[0], paging={'next': ['more']})                       # always more: the page cap applies
        if path.endswith('deployabledevices'):
            return DEPLOYABLE_PENDING
        return {'items': []}


def test_collection_reads_allowlisted_paths_only_for_the_named_devices():
    api = FakeApi()
    b = Budget(max_commands=60)
    d = collect.collect_fmc('FMC', api, budget=b, devices=['FTD1'], max_pages=2)
    assert set(d['devices']) == {'FTD1'} and d['devices']['FTD1']['zones'] == {'outside': 'OUTSIDE', 'inside': 'INSIDE'}
    assert d['pending'] == ['FTD1'] and d['policies'][POL]['rules'][0]['name'] == 'Allow-Partner-SSH'
    assert 'networks objects' in d['truncated'] and b.commands == len(api.calls)
    assert not any('FTD2' in c or '000000000002' in c for c in api.calls)
    assert not fmc.allowed(f'fmc_config/v1/domain/{D}/policy/accesspolicies/{POL}/accessrules', {'filter': 'x'})
    assert not fmc.allowed(f'fmc_config/v1/domain/{D}/deployment/deploymentrequests')
    with pytest.raises(collect.CollectionRefused):
        collect.FmcApi.get(type('A', (), {'_token': 't', 'host': 'h', 'timeout': 1, 'ctx': None})(), 'fmc_config/v1/domain/x/audit/auditrecords')

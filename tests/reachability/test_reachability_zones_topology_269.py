"""Spec 269 (issue #481, AC09, AC12, AC13, AC16): zone-based firewall and logical contexts, topology relationships
with provenance, persisted conclusions that are invalidated when their evidence changes, and every evidence class."""

import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability import collect, iosxe, zones  # noqa: E402
from reachability.conclusions import Store  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Budget  # noqa: E402
from test_reachability_core import NOW, brief, ios, req, two_routers  # noqa: E402
from test_reachability_ha_budgets_268 import hsrp_pair  # noqa: E402

FWD = 'S        10.2.2.0/24 [1/0] via 10.12.0.2\n'
BACK = 'S        10.1.1.0/24 [1/0] via 10.12.0.1\n'
ZBF = ('zone security INSIDE\nzone security OUTSIDE\n'
       'class-map type inspect match-any WEB\n match protocol https\n match access-group name SSH-MGMT\n'
       'ip access-list extended SSH-MGMT\n permit tcp 10.1.1.0 0.0.0.255 any eq 22\n'
       'policy-map type inspect IN-OUT\n class type inspect WEB\n  {action}\n class class-default\n  drop log\n'
       'zone-pair security IN-OUT source INSIDE destination OUTSIDE\n service-policy type inspect IN-OUT\n')


def zoned(action='inspect', r1_zones=('INSIDE', 'OUTSIDE'), extra='', collected=True):
    ifaces = (f'interface Gi1\n ip address 10.1.1.1 255.255.255.0\n' + (f' zone-member security {r1_zones[0]}\n' if r1_zones[0] else '')
              + f'interface Gi2\n ip address 10.12.0.1 255.255.255.252\n' + (f' zone-member security {r1_zones[1]}\n' if r1_zones[1] else ''))
    acl = 'ip access-list extended SSH-MGMT\n permit tcp 10.1.1.0 0.0.0.255 any eq 22\n'
    snap = two_routers(FWD, BACK, r1_cfg=ifaces + acl)
    if collected:
        snap['devices']['R1']['outputs'][iosxe.ZONE_COMMANDS[0]] = ZBF.format(action=action) + extra
    return snap


def fwd(r):
    return [p for p in r.paths if p.direction == 'forward']


def test_zbf_parser_reads_zones_members_pairs_classes_and_policies():
    z = zones.parse(ZBF.format(action='inspect') + 'interface Gi1\n zone-member security INSIDE\n')
    assert z['zones'] == {'INSIDE', 'OUTSIDE'} and z['members'] == {'Gi1': 'INSIDE'}
    assert z['pairs'][('INSIDE', 'OUTSIDE')] == {'name': 'IN-OUT', 'policy': 'IN-OUT'}
    assert z['classes']['WEB'] == {'mode': 'match-any', 'matches': ['match protocol https', 'match access-group name SSH-MGMT']}
    assert [c[:2] for c in z['policies']['IN-OUT']] == [['WEB', 'inspect'], ['class-default', 'drop']]


def test_an_inspected_flow_is_allowed_and_its_reply_follows_the_session():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned('inspect'), now_ms=NOW)
    assert r.verdict.value == 'ALLOWED'
    z = next(c for c in fwd(r)[0].policy if c.get('kind') == 'zone')
    assert (z['zone_from'], z['zone_to'], z['action'], z['acl']) == ('INSIDE', 'OUTSIDE', 'inspect', 'zone-pair IN-OUT')
    ret = next(p for p in r.paths if p.direction == 'return')
    rz = next(c for c in ret.policy if c.get('kind') == 'zone')
    assert rz['action'] == 'inspected-reply' and rz['decision'] == 'permit'


def test_pass_is_one_way_so_the_reply_needs_its_own_zone_pair():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned('pass'), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    ret = next(p for p in r.paths if p.direction == 'return')
    assert ret.status.value == 'BLOCKED' and 'no zone-pair from OUTSIDE to INSIDE' in ret.reason


def test_class_default_drops_and_the_access_group_match_counts():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10', port=8080), zoned(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and 'class class-default: drop' in r.root_causes[0]['statement']
    assert 'zone-based firewall on R1 (INSIDE to OUTSIDE, zone-pair IN-OUT)' in r.root_causes[0]['statement']
    assert any('zone-based firewall on R1' in x['action'] for x in r.remediation)
    ssh = analyze(req(source='10.1.1.10', destination='10.2.2.10', port=22), zoned(), now_ms=NOW)
    assert ssh.verdict.value == 'ALLOWED'


def test_unzoned_interfaces_missing_pairs_intrazone_and_self():
    one = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned(r1_zones=('INSIDE', None)), now_ms=NOW)
    assert one.verdict.value == 'BLOCKED' and 'in no zone' in one.root_causes[0]['statement']
    same = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned(r1_zones=('INSIDE', 'INSIDE')), now_ms=NOW)
    assert same.verdict.value == 'ALLOWED'
    nopair = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned(r1_zones=('INSIDE', 'DMZ')), now_ms=NOW)
    assert nopair.verdict.value == 'BLOCKED' and 'no zone-pair from INSIDE to DMZ' in nopair.root_causes[0]['statement']
    to_self = analyze(req(source='10.1.1.10', destination='10.12.0.1'), zoned(), now_ms=NOW)
    assert to_self.verdict.value == 'ALLOWED'
    assert next(c for c in fwd(to_self)[0].policy if c.get('kind') == 'zone')['zone_to'] == 'self'


def test_zone_members_without_the_policy_section_are_unknown_not_allowed():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned(collected=False), now_ms=NOW)
    assert r.verdict.value == 'CONDITIONAL'
    assert any('zone-pair and inspect policy configuration was not collected' in l for l in r.limitations)


def test_the_zone_section_is_collected_only_from_zoned_devices():
    ran = []

    def run(c):
        ran.append(c)
        return 'interface Gi1\n zone-member security INSIDE\n' if c == iosxe.COMMANDS[5] else ''
    collect.collect_iosxe('R1', run, budget=Budget())
    assert iosxe.ZONE_COMMANDS[0] in ran and iosxe.allowed(iosxe.ZONE_COMMANDS[0])
    ran.clear()
    collect.collect_iosxe('R2', lambda c: ran.append(c) or '', budget=Budget())
    assert iosxe.ZONE_COMMANDS[0] not in ran


def test_topology_relationships_carry_evidence_classification_and_time():
    r = analyze(req(source='10.1.1.10', destination='10.2.2.10'), zoned(), now_ms=NOW)
    t = r.topology
    kinds = {n['kind'] for n in t['nodes']}
    assert {'device', 'interface', 'subnet', 'vrf', 'zone'} <= kinds
    rels = {e['relation'] for e in t['edges']}
    assert {'has_interface', 'in_routing_context', 'member_of_zone', 'attached_to', 'link'} <= rels
    for e in t['edges']:
        assert e['evidence'] and e['collected_ms'], e
    link = next(e for e in t['edges'] if e['relation'] == 'link')
    assert link['classification'] == 'inferred' and {link['from'], link['to']} == {'interface:R1:Gi2', 'interface:R2:Gi2'}
    ev = {x.id: x for x in r.evidence}
    assert ev[link['evidence'][0]].classification.value == 'inferred'
    zone_edge = next(e for e in t['edges'] if e['relation'] == 'member_of_zone')
    assert zone_edge['classification'] == 'configuration' and zone_edge['from'] == 'interface:R1:Gi1'


def test_route_domains_are_logical_contexts_in_the_topology():
    from test_reachability_core import with_vip
    r = analyze(req(source='10.0.12.85', destination='10.0.13.50'), with_vip(), now_ms=NOW)
    assert any(n['kind'] == 'route-domain' and n['device'] == 'BIGIP_01' for n in r.topology['nodes'])
    assert any(e['relation'] == 'in_routing_context' and e['to'].startswith('route-domain:BIGIP_01') for e in r.topology['edges'])


def test_every_evidence_class_the_engine_produces_is_distinguished():
    r = analyze(req(source='10.1.1.50', destination='10.9.0.10'), hsrp_pair(r2_route=False), now_ms=NOW)
    classes = {e.classification.value for e in r.evidence}
    assert {'operational', 'configuration', 'inferred', 'simulation'} <= classes
    fo = r.ha[0]['failover'][0]
    assert fo['classification'] == 'simulation' and fo['evidence']


def test_stored_conclusions_are_checked_and_invalidated_when_evidence_changes(tmp_path):
    store = tmp_path / 'c' / 'conclusions.json'
    snap = two_routers(FWD, BACK)
    first = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    Store(store).apply(first, NOW, 15 * 60000)
    assert stat.S_IMODE(os.stat(store).st_mode) == 0o600 and first.conclusions['prior'] == []
    other = analyze(req(source='10.1.1.10', destination='10.2.2.20', port=22), snap, now_ms=NOW)
    Store(store).apply(other, NOW, 15 * 60000)
    same = analyze(req(source='10.1.1.10', destination='10.2.2.10'), snap, now_ms=NOW)
    s = Store(store).apply(same, NOW + 1000, 15 * 60000)
    assert s['prior'][0]['status'] == 'valid' and s['prior'][0]['id'] == first.id
    changed = two_routers(FWD, '')                        # R2 lost its return route
    again = analyze(req(source='10.1.1.10', destination='10.2.2.10'), changed, now_ms=NOW)
    s = Store(store).apply(again, NOW + 2000, 15 * 60000)
    assert s['prior'][0]['status'] == 'invalidated' and 'evidence of R2 changed' in s['prior'][0]['reason']
    assert s['invalidated_other_flows'] == 1
    assert any('earlier conclusion for this flow (ALLOWED) is invalidated' in c['statement'] for c in again.contributing)
    late = analyze(req(source='10.1.1.10', destination='10.2.2.10'), changed, now_ms=NOW)
    s = Store(store).apply(late, NOW + 16 * 60000, 15 * 60000)
    assert s['prior'][0]['status'] == 'expired'
    assert 'outputs' not in store.read_text() and 'show ip route' not in store.read_text()


def test_fingerprints_follow_the_evidence():
    a = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(FWD, BACK), now_ms=NOW)
    b = analyze(req(source='10.1.1.10', destination='10.2.2.10'), two_routers(FWD, ''), now_ms=NOW)
    assert a.fingerprints['R1'] == b.fingerprints['R1'] and a.fingerprints['R2'] != b.fingerprints['R2']
    assert a.as_dict()['evidence_fingerprints']['R1']['sha256']

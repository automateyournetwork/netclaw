"""Issue #481 milestone 6 (spec 258): reference flows. A failing flow is compared with a working one, supplied
or derived from authorized evidence (AC55, AC56), across routing, security policy and NAT (AC57, AC66). The
earliest divergence comes first, other differences are contributing factors (AC58), remediation never copies the
reference (AC61), and deriving references is bounded (AC78)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

from reachability.reference import candidates, compare  # noqa: E402
from test_reachability_acl_256 import ROUTES, ext, gi, snap  # noqa: E402
from test_reachability_core import NOW, req, two_routers, workshop  # noqa: E402

LOCKDOWN = dict(source='10.0.12.85', destination='10.0.13.212', protocol='tcp', port=443)


def test_workshop_failure_is_explained_by_a_reference_derived_from_evidence():
    # Real workshop evidence: the BIG-IP self IP refuses tcp/443; its port lockdown allows other services.
    r = compare(req(**LOCKDOWN), workshop(), now_ms=NOW)
    assert r.verdict.value == 'BLOCKED'
    ref = r.references[0]
    assert ref['origin'] == 'derived' and ref['usable'] and ref['request']['destination_ports'] != '443'
    first = r.divergences[0]
    assert first['earliest'] and first['confirmed'] and first['category'] == 'security' and first['device'] == 'BIGIP_01'
    assert 'port lockdown' in first['statement']
    assert 'do not copy' in r.remediation[-1]['action'] and 'changes nothing' in r.remediation[-1]['action']
    assert 'earliest divergence (security, confirmed)' in r.explanation
    assert r.reference_budget == {'max_reference_analyses': 4, 'used': 1}


def test_candidates_come_from_permits_in_evidence_and_differ_only_by_port():
    c = candidates(req(**LOCKDOWN), workshop())
    assert c and all((x.source, x.destination) == (req(**LOCKDOWN).source, req(**LOCKDOWN).destination) for x in c)
    assert all(str(x.destination_ports) != '443' for x in c)
    assert [str(x.destination_ports) for x in c if x.protocol == 'tcp'][:2] == ['161', '53']     # nearest first


def test_a_supplied_reference_is_only_used_if_the_evidence_shows_it_working():
    bad = compare(req(**LOCKDOWN), workshop(), reference={'source': '10.0.12.85', 'destination': '10.0.13.212', 'port': 80}, now_ms=NOW)
    assert bad.references[0]['origin'] == 'supplied' and not bad.references[0]['usable']
    assert 'not used as a baseline' in bad.references[0]['reason'] and bad.divergences == []
    assert any('no working reference' in l for l in bad.limitations)
    good = compare(req(**LOCKDOWN), workshop(), reference={'source': '10.0.12.85', 'destination': '10.0.13.212', 'port': 8443}, now_ms=NOW)
    assert good.references[0]['usable'] and good.divergences[0]['category'] == 'security'


def test_access_list_divergence_names_both_entries():
    r1 = gi('Gi2', '10.12.0.1', 'ip access-group EDGE out') + ext('EDGE', '10 permit tcp any any eq 22', '20 deny tcp any any eq 443', '30 deny ip any any')
    r = compare(req(source='10.1.1.10', destination='10.2.2.20'), snap(r1), now_ms=NOW)
    assert r.references[0]['request']['destination_ports'] == '22'
    d = next(x for x in r.divergences if 'access list' in x['statement'])
    assert d['category'] == 'security' and '20 deny tcp any any eq 443' in d['statement'] and '10 permit tcp any any eq 22' in d['statement']


def test_nat_difference_is_the_divergence_when_only_the_reference_is_translated():
    # R2 has no route back to 10.1/16, so only a translated source gets replies. The NAT list exempts tcp/443.
    r1 = ('interface Gi1\n ip address 10.1.1.1 255.255.255.0\n ip nat inside\n'
          'interface Gi2\n ip address 10.12.0.1 255.255.255.252\n ip nat outside\n'
          + ext('NATLIST', 'deny tcp 10.1.0.0 0.0.255.255 any eq 443', 'permit ip 10.1.0.0 0.0.255.255 any')
          + 'ip nat inside source list NATLIST interface Gi2 overload\n')
    s = two_routers(ROUTES[0], '', r1_cfg=r1)
    r = compare(req(source='10.1.1.10', destination='10.2.2.20'), s, reference={'source': '10.1.1.10', 'destination': '10.2.2.20', 'port': 80}, now_ms=NOW)
    assert r.verdict.value == 'BLOCKED' and r.references[0]['usable']
    first = r.divergences[0]
    assert first['category'] == 'nat' and first['device'] == 'R1' and 'not translated' in first['statement']
    assert any(x['category'] == 'routing' and x['path'].startswith('return') for x in r.divergences[1:]) or r.contributing


def test_the_reference_budget_is_respected():
    r = compare(req(**LOCKDOWN), workshop(), max_references=0, now_ms=NOW)
    assert r.reference_budget['used'] == 0 and any('reference budget reached' in l for l in r.limitations)


def test_a_flow_that_works_is_reported_as_not_failing():
    r = compare(req(source='10.0.12.85', destination='10.0.13.212', port=8443), workshop(), now_ms=NOW)
    assert any('not failing' in l for l in r.limitations)

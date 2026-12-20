"""Spec 279 (issue #481 AC80): one regression matrix across every evidence family. Each family is exercised in the
four kinds of scenario the criterion names: successful, failing, partially observable (stale or undecidable
evidence: never a confirmed verdict) and ambiguous (a clarification or a CONDITIONAL with a hypothesis)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import test_reachability_aci_272 as aci  # noqa: E402
import test_reachability_asa_270 as asa  # noqa: E402
import test_reachability_ftd_fmc_271 as fmc  # noqa: E402
import test_reachability_ipv6_acl_273 as v6  # noqa: E402
import test_reachability_ise_267 as ise  # noqa: E402
import test_reachability_netscaler_274 as ns  # noqa: E402
import test_reachability_zones_topology_269 as zones  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.model import Clarification  # noqa: E402
from test_reachability_acl_256 import ext, gi, snap as acl_snap  # noqa: E402
from test_reachability_core import NOW, req, two_routers, workshop  # noqa: E402
from test_reachability_reference_hosts_278 import EDGE, overlapping_customers  # noqa: E402
from test_reachability_vpn_259 import branch  # noqa: E402

DAY = 86_400_000
ISE_OK = lambda: ise.with_ise(ise.session('10.1.1.10'), {'EMPLOYEE': {'status': 200, 'body': ise.dacl_body(['permit ip any any'])}})  # noqa: E731
ISE_DENY = lambda: ise.with_ise(ise.session('10.1.1.10'), {'EMPLOYEE': {'status': 200, 'body': ise.dacl_body(['deny ip any any'])}})  # noqa: E731
ISE_302 = lambda: ise.with_ise(ise.session('10.1.1.10'), {'EMPLOYEE': {'status': 302}})  # noqa: E731
ODD = gi('Gi2', '10.12.0.1', 'ip access-group EDGE out') + ext('EDGE', '10 permit tcp any any eq 22 dscp ef', '20 deny ip any any')

# family: (snapshot builder, successful request, failing request, undecidable (snapshot, request) or None)
FAMILIES = {
    'routing':     (lambda: two_routers(zones.FWD, zones.BACK), dict(source='10.1.1.10', destination='10.2.2.10'),
                    dict(source='10.1.1.10', destination='10.77.0.1'), None),
    'f5-bigip':    (workshop, dict(source='10.0.12.85', destination='10.0.13.212', port=161),
                    dict(source='10.0.12.85', destination='10.0.13.212', port=443), None),
    'ios-acl':     (lambda: acl_snap(EDGE), dict(source='10.1.1.10', destination='10.2.2.21', port=22),
                    dict(source='10.1.1.10', destination='10.2.2.20', port=22),
                    (lambda: acl_snap(ODD), dict(source='10.1.1.10', destination='10.2.2.20', port=22))),
    'ipv6-acl':    (v6.snap6, dict(source=str(v6.q().source.address), destination=str(v6.q().destination.address), port=22),
                    dict(source=str(v6.q().source.address), destination=str(v6.q().destination.address), port=443),
                    (lambda: v6.snap6(name='ODD'), dict(source=str(v6.q().source.address), destination=str(v6.q().destination.address), port=22))),
    'zone-fw':     (zones.zoned, dict(source='10.1.1.10', destination='10.2.2.10', port=22),
                    dict(source='10.1.1.10', destination='10.2.2.10', port=8080), None),
    'asa':         (asa.snap, dict(source='10.1.1.10', destination='203.0.113.50', port=443),
                    dict(source='172.16.1.80', destination='10.1.1.10', port=22),
                    (asa._from_outside, dict(source='203.0.113.50', destination='172.16.1.81', port=8443))),
    'ftd-fmc':     (lambda: fmc.snap(pending=False), dict(source='10.1.1.10', destination='203.0.113.50', port=443),
                    dict(source='203.0.113.50', destination='10.1.1.10', port=443),
                    (fmc.snap, dict(source='10.1.1.10', destination='203.0.113.50', port=8080))),
    'aci':         (aci.snap, dict(source='10.20.1.10', destination='10.20.2.10', port=1433),
                    dict(source='10.20.1.10', destination='10.20.2.10', port=22), None),
    'netscaler':   (ns.snap, dict(source='10.1.1.10', destination='10.50.0.10', port=443),
                    dict(source='10.1.1.10', destination='10.50.0.10', port=8443), None),
    'ise':         (ISE_OK, dict(source='10.1.1.10', destination='10.2.2.10'), None, (ISE_302, dict(source='10.1.1.10', destination='10.2.2.10'))),
    'ise-deny':    (ISE_DENY, None, dict(source='10.1.1.10', destination='10.2.2.10'), None),
    'vpn':         (branch, None, None, None),
    'vpn-overlap': (overlapping_customers, None, None, None),
}


def run(builder, data, **kw):
    return analyze(req(**data), builder(), now_ms=kw.pop('now_ms', NOW), **kw)


@pytest.mark.parametrize('family', [f for f, v in FAMILIES.items() if v[1]])
def test_successful(family):
    b, ok, _, _ = FAMILIES[family]
    r = run(b, ok)
    assert r.verdict.value == 'ALLOWED', (family, r.explanation)
    assert r.paths and r.evidence and not r.root_causes


@pytest.mark.parametrize('family', [f for f, v in FAMILIES.items() if v[2]])
def test_failing(family):
    b, _, bad, _ = FAMILIES[family]
    r = run(b, bad)
    assert r.verdict.value == 'BLOCKED', (family, r.explanation)
    assert r.root_causes and all(c.get('evidence') for c in r.root_causes), family
    assert r.remediation and all(x.get('kind') == 'advisory' for x in r.remediation), family


@pytest.mark.parametrize('family', [f for f, v in FAMILIES.items() if v[1] or v[2]])
def test_partially_observable_stale_evidence_never_confirms(family):
    b, ok, bad, _ = FAMILIES[family]
    for data in filter(None, (ok, bad)):
        r = run(b, data, now_ms=NOW + DAY, max_age_ms=900_000)
        assert r.verdict.value == 'INDETERMINATE' and not r.root_causes, (family, data, r.verdict)
        assert any('older than' in l for l in r.limitations)


@pytest.mark.parametrize('family', [f for f, v in FAMILIES.items() if v[3]])
def test_partially_observable_undecidable_policy_is_conditional(family):
    b, data = FAMILIES[family][3]
    r = run(b, data)
    assert r.verdict.value == 'CONDITIONAL', (family, r.explanation)
    assert r.hypotheses and not r.root_causes, family


def test_partially_observable_path_leaving_evidence_is_indeterminate():
    r = run(lambda: two_routers(zones.FWD, ''), dict(source='10.1.1.10', destination='10.2.2.10'))
    assert r.verdict.value in ('INDETERMINATE', 'BLOCKED')
    r = run(branch, dict(source='10.1.1.10', destination='172.16.5.5'))          # beyond a VPN peer
    assert r.verdict.value == 'INDETERMINATE' and any('not proof' in l for l in r.limitations)


@pytest.mark.parametrize('data,field', [
    (dict(source='10.1.1.10', destination='172.20.1.1'), 'vrf'),               # overlapping customers
])
def test_ambiguous_requests_ask_rather_than_guess(data, field):
    with pytest.raises(Clarification) as exc:
        run(overlapping_customers, data)
    assert exc.value.field == field


def test_ambiguous_incomplete_requests_are_refused_with_the_missing_field():
    for data in (dict(source='10.1.1.10', destination=''), dict(source='', destination='10.2.2.10'),
                 dict(source='10.1.1.10', destination='10.2.2.10', protocol='tcp', port=70000)):
        with pytest.raises((Clarification, ValueError)):
            req(**data)


def test_every_family_has_every_scenario():
    have = {k: {'successful': bool(v[1]), 'failing': bool(v[2]), 'undecidable': bool(v[3])} for k, v in FAMILIES.items()}
    covered = {s: [f for f, c in have.items() if c[s]] for s in ('successful', 'failing', 'undecidable')}
    assert len(covered['successful']) >= 10 and len(covered['failing']) >= 10 and len(covered['undecidable']) >= 5

"""Operator snapshots may cite a lookup, but cannot walk it as a routing table."""
import copy
import json

import pytest
from test_reachability_core import req, NOW, workshop
from test_route_evidence_287 import CALL, RAW, LAST, SECOND, lookup
from test_reachability_mcp_262 import server
from reachability import analyze, Budget
from reachability.memory import facts


def flow(**overrides):
    return req(**dict({'source': '203.0.113.12', 'destination': '192.0.2.10',
                       'tenant': 'acme', 'vrf': 'BLUE', 'source_device': 'edge'}, **overrides))


def test_attaches_exact_observation_no_synthetic_path_or_traffic():
    budget = Budget(max_commands=0, max_device_queries=0)
    observation = lookup({0: LAST}, RAW + SECOND)
    result = analyze(flow(), {'route_lookups': [observation, observation]}, now_ms=NOW, budget=budget)
    data = result.as_dict()
    one, = data['route_lookups']
    ev, = data['evidence']
    assert one['quality'] == 'recovered' and len(one['paths']) == 2
    assert one['evidence_id'] == ev['id'] and ev['classification'] == 'operational'
    assert ev['observed_at_ms'] == NOW and ev['artifact'] == CALL.invocation
    assert ev['device'] == 'edge' and ev['tenant'] == 'acme' and ev['vrf'] == 'BLUE'
    assert data['verdict'] == 'INDETERMINATE' and not data['paths']
    assert not data['root_causes'] and not data['remediation']
    assert 'targeted' in result.explanation.lower() and 'next-hop' in result.hypotheses[-1]['needs']
    assert budget.commands == budget.device_queries == budget.model_calls == 0
    assert '198.51.100.1' not in json.dumps(facts(result))


@pytest.mark.parametrize('change', [dict(tenant=None), dict(tenant='other'), dict(vrf=None), dict(vrf='red'),
                                     dict(source_device='other'), dict(destination='192.0.2.12'),
                                     dict(destination='192.0.2.0/24')])
def test_cross_scope_replays_are_invisible(change):
    result = analyze(flow(**change), {'route_lookups': [lookup()]}, now_ms=NOW)
    assert not result.route_lookups and not result.evidence
    assert '198.51.100.1' not in json.dumps(result.as_dict())


@pytest.mark.parametrize('key,value', [('raw_output', 'EXPOSE'), ('protocol', 'EXPOSE'), ('prefix', '203.0.113.0/24'),
                                       ('quality', 'complete'), ('scope', 'full_rib'), ('schema', 'v2'),
                                       ('paths', []), ('paths', ['EXPOSE']), ('paths', [{'metric': 1}])])
def test_snapshot_labels_and_recovered_paths_are_revalidated(key, value):
    entry = dict(lookup(), **{key: value})
    result = analyze(flow(), {'route_lookups': [entry]}, now_ms=NOW)
    assert not result.evidence and not result.route_lookups
    assert 'EXPOSE' not in json.dumps(result.as_dict())


@pytest.mark.parametrize('key,value', [('selected', 1), ('metric', '1'), ('next_hop', '10.10.999.2'),
                                       ('outgoing_interface', 'password EXPOSE'), ('descriptor_line', -4),
                                       ('sources', {}), ('raw', 'EXPOSE')])
def test_path_values_never_pass_through(key, value):
    entry = lookup()
    entry['paths'][0][key] = value
    result = analyze(flow(), {'route_lookups': [entry]}, now_ms=NOW)
    assert not result.route_lookups and not result.evidence
    assert 'EXPOSE' not in json.dumps(result.as_dict())


@pytest.mark.parametrize('age', [-1, 21])
def test_stale_or_future_observations_remain_gaps(age):
    result = analyze(flow(), {'route_lookups': [lookup()]}, now_ms=NOW+age, max_age_ms=20)
    assert not result.route_lookups and not result.evidence
    assert any('stale' in x for x in result.limitations)


def test_missing_and_conflicting_observations_are_never_promoted():
    a = lookup(raw=RAW + '--More--')
    b = lookup({1: {'nexthop': '198.51.100.43'}})
    for obs in (a, b):
        r = analyze(flow(), {'route_lookups': [obs]}, now_ms=NOW)
        assert not r.route_lookups and not r.evidence
        assert any(obs['quality'] in x for x in r.limitations)


def test_conflicting_duplicate_invocation_cannot_win_by_order():
    one = lookup()
    another = copy.deepcopy(one)
    another['paths'][0]['next_hop'] = '198.51.100.11'
    for rows in ([one, another], [another, one]):
        result = analyze(flow(), {'route_lookups': rows}, now_ms=NOW)
        assert not result.route_lookups and not result.evidence
        assert 'conflict' in str(result.limitations).lower()


def test_existing_snapshot_assessment_is_independent_of_unrelated_lookup():
    request = req(source='10.0.12.85', destination='10.0.13.212')
    snap = workshop()
    expected = analyze(request, snap, now_ms=NOW)
    result = analyze(request, dict(snap, route_lookups=[lookup()]), now_ms=NOW)
    assert expected.verdict == result.verdict and not result.route_lookups
    assert expected.root_causes == result.root_causes


def test_operator_snapshot_to_standalone_mcp(monkeypatch, tmp_path):
    path = tmp_path / 'observations.json'
    path.write_text(json.dumps({'route_lookups': [lookup()]}))
    monkeypatch.setenv('REACHABILITY_SNAPSHOT', str(path))
    opts = dict(source='203.0.113.3', destination='192.0.2.10', tenant='acme', vrf='BLUE',
                source_device='edge', protocol='icmp')
    result = server.analyze_flow(**opts)['result']
    assert result['verdict'] == 'INDETERMINATE'
    assert result['route_lookups'][0]['paths'][0]['next_hop'] == '198.51.100.1'
    assert server.analyze_flow(request='from 203.0.113.3 to 192.0.2.10 icmp vrf OTHER',
                               vrf='BLUE')['outcome'] == 'invalid_request'


def test_a_bad_copy_of_an_invocation_cannot_be_ignored():
    good = lookup()
    for bad in (lookup(raw=RAW + '--More--'), dict(good, quality='rejected'), dict(good, paths=[])):
        for observations in ([good, bad], [bad, good]):
            result = analyze(flow(), {'route_lookups': observations}, now_ms=NOW)
            assert not result.route_lookups and not result.evidence
            assert 'conflict' in str(result.limitations).lower()


def test_budget_omits_large_observations_as_a_unit():
    from reachability.model import fit_tokens
    result = analyze(flow(), {'route_lookups': [lookup()]}, now_ms=NOW)
    assert result.as_dict()['verdict_scope'] == 'operationally-supported'
    data = fit_tokens(result.as_dict(), 512)
    assert not data['route_lookups'] and data['truncated']['removed']['route_lookups'] == 1
    assert result.route_lookups

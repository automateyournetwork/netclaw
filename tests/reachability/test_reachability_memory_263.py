"""Spec 263 (issue #481, AC11 and AC77): reuse through the existing memory capability. Results become memory
facts; facts an agent retrieved come back in. Current evidence always wins: a remembered reference is used
only if it still works, and remembered VPN topology never confirms a root cause."""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers' / 'reachability-mcp'))
sys.path.insert(0, str(Path(__file__).parent))

import analyze as cli  # noqa: E402
from reachability import memory  # noqa: E402
from reachability.engine import analyze  # noqa: E402
from reachability.reference import compare  # noqa: E402
from test_reachability_core import NOW, req, workshop  # noqa: E402
from test_reachability_vpn_259 import branch  # noqa: E402

MAX_AGE = 15 * 60000


def stored(facts, age_ms=0):
    """What memory_get_facts would hand back: the same entity/key/value, observed age_ms ago."""
    out = []
    for f in facts:
        value = json.loads(f['value'])
        value['observed_ms'] = NOW - age_ms
        out.append({'entity': f['entity'], 'key': f['key'], 'value': json.dumps(value), 'valid_from': 'x'})
    return out


def test_results_become_memory_facts():
    r = compare(req(source='10.0.12.85', destination='10.0.13.212'), workshop(), now_ms=NOW)
    facts = memory.facts(r)
    keys = {(f['entity'], f['key']) for f in facts}
    assert ('flow:10.0.12.85->10.0.13.212', 'reachability.reference') in keys
    assert ('flow:10.0.12.85->10.0.13.212', 'reachability.verdict') in keys
    v = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    vpn = [f for f in memory.facts(v) if f['key'].startswith('reachability.vpn.')]
    assert vpn[0]['entity'] == 'BR1' and vpn[0]['key'] == 'reachability.vpn.SITES.10'
    assert json.loads(vpn[0]['value'])['remote_prefixes'] == ['172.16.0.0/16']
    assert all(len(f['value']) <= memory.MAX_VALUE for f in facts)


def test_a_remembered_reference_is_tried_first_and_saves_reference_budget():
    request = req(source='10.0.12.85', destination='10.0.13.212')
    derived = compare(request, workshop(), now_ms=NOW)
    working = next(r for r in derived.references if r['usable'])
    remembered = memory.parse(stored(memory.facts(derived)), NOW, MAX_AGE)
    refs = memory.reference_requests(remembered, request)
    again = compare(request, workshop(), now_ms=NOW, remembered=refs)
    first = again.references[0]
    assert first['origin'] == 'remembered' and first['usable'] and first['request'] == working['request']
    assert again.reference_budget['used'] == 1 <= derived.reference_budget['used']
    assert again.divergences


def test_a_remembered_reference_that_no_longer_works_is_not_trusted():
    request = req(source='10.0.12.85', destination='10.0.13.212')
    bad = [{'source': '10.0.12.85', 'destination': '10.0.13.212', 'protocol': 'tcp', 'port': 8080}]
    r = compare(request, workshop(), now_ms=NOW, remembered=bad)
    assert r.references[0]['origin'] == 'remembered' and not r.references[0]['usable']
    assert 'memory is not trusted over evidence' in r.references[0]['reason']
    assert any(x['usable'] for x in r.references[1:])                     # a derived one still found


def test_stale_and_foreign_facts_are_not_used_to_pick_a_reference():
    request = req(source='10.0.12.85', destination='10.0.13.212')
    facts = memory.facts(compare(request, workshop(), now_ms=NOW))
    old = memory.parse(stored(facts, age_ms=2 * MAX_AGE), NOW, MAX_AGE)
    assert old['references'][0]['stale'] and memory.reference_requests(old, request) == []
    junk = [{'entity': 'x', 'key': 'hostname', 'value': 'r1'}, {'entity': 'x', 'key': 'reachability.reference', 'value': '{'},
            'not a fact', {'entity': 'x', 'key': 'reachability.reference', 'value': json.dumps({'observed_ms': NOW, 'source': 'a'})}]
    assert memory.parse(junk, NOW, MAX_AGE)['rejected'] == 4


def test_remembered_vpn_topology_never_confirms_a_root_cause():
    v = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    remembered = memory.parse(stored(memory.facts(v)), NOW, MAX_AGE)
    r = memory.apply(analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(sessions=None), now_ms=NOW), remembered)
    assert r.memory['remembered_vpns'] == 1
    assert not any('remember' in c.get('statement', '') for c in r.root_causes)


def test_a_vpn_that_changed_since_it_was_remembered_is_a_contributing_factor():
    before = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    remembered = memory.parse(stored(memory.facts(before), age_ms=60000), NOW, MAX_AGE)
    down = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(sessions=' Peer  I/F  Status\n203.0.113.2  Gi2  DOWN\n'), now_ms=NOW)
    r = memory.apply(down, remembered)
    changed = [c for c in r.contributing if 'changed since it was remembered' in c['statement']]
    assert changed and 'state' in changed[0]['statement'] and changed[0]['classification'] == 'remembered vs operational'
    assert r.memory['remembered_used'] == ['reachability.vpn.SITES.10']


def test_a_remembered_destination_behind_a_vpn_points_to_the_device_to_collect():
    v = analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW)
    remembered = memory.parse(stored(memory.facts(v), age_ms=120000), NOW, MAX_AGE)
    other = workshop()                                                       # BR1 is not in this evidence
    r = memory.apply(analyze(req(source='10.0.12.85', destination='172.16.5.5'), other, now_ms=NOW), remembered)
    hyp = [h for h in r.hypotheses if h.get('classification') == 'remembered']
    assert hyp and 'collect BR1 to confirm' in hyp[0]['statement'] and hyp[0]['confirms_root_cause'] is False
    assert r.verdict.value != 'ALLOWED'


def test_a_verdict_change_since_last_time_is_reported(tmp_path):
    request = req(source='10.0.12.85', destination='10.0.13.212')
    first = analyze(request, workshop(), now_ms=NOW)
    facts = stored(memory.facts(first), age_ms=300000)
    value = json.loads(facts[-1]['value']); value['verdict'] = 'ALLOWED'; facts[-1]['value'] = json.dumps(value)
    r = memory.apply(analyze(request, workshop(), now_ms=NOW), memory.parse(facts, NOW, MAX_AGE))
    assert any('was ALLOWED 5 min ago and is BLOCKED now' in c['statement'] for c in r.contributing)


def test_cli_run_reuses_memory_and_returns_facts(tmp_path):
    snap = workshop()
    now = int(time.time() * 1000)
    for d in list(snap['devices'].values()) + list(snap['bigip'].values()):
        d['collected_ms'] = now
    path = tmp_path / 's.json'
    path.write_text(json.dumps(snap))
    args = SimpleNamespace(snapshot=str(path), testbed=None, bigip=None, insecure=False, cache=None, inventory=None, tenant=None,
                           max_age_min=15, max_devices=20, max_commands=60, reference=None, compare=True, max_references=4,
                           remembered=None)
    raw = {'source': '10.0.12.85', 'destination': '10.0.13.212', 'protocol': 'tcp', 'port': 443}
    code, first = cli.run(args, raw)
    facts = memory.facts(first)
    args.remembered = facts
    code, second = cli.run(args, raw)
    assert code == 0 and second.references[0]['origin'] == 'remembered' and second.memory['remembered_references'] == 1


def test_whole_memory_get_facts_responses_are_accepted():
    facts = memory.facts(analyze(req(source='10.1.1.10', destination='172.16.5.5'), branch(), now_ms=NOW))
    by_entity = {}
    for f in stored(facts):
        by_entity.setdefault(f['entity'], []).append({'id': 'x', 'key': f['key'], 'value': f['value'], 'valid_from': 'y'})
    responses = [{'success': True, 'data': {'entity': e, 'facts': fs}} for e, fs in by_entity.items()]
    parsed = memory.parse(responses, NOW, MAX_AGE)
    assert parsed['rejected'] == 0 and len(parsed['vpns']) == 1 and len(parsed['verdicts']) == 1
    assert memory.parse([{'entity': e, 'facts': fs} for e, fs in by_entity.items()], NOW, MAX_AGE)['rejected'] == 0

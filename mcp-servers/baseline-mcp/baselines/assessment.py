"""Rule evaluation and advisory recommendations. Never opens a device connection."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import time

from .evidence import Evidence, MAX_AGE
from .policy import OPERATORS, resolve
from .schema import Error, encode, fingerprint, integer, require, sequence, typed

STATES = ('compliant', 'non_compliant', 'approved_exception', 'unknown', 'not_assessed')


def compare(rule, observation, attributes):
    op = rule['op']
    if op not in OPERATORS:
        return 'not_assessed', 'unsupported_method'
    if observation['state'] not in ('known', 'absent'):
        return 'unknown', observation['reason']
    val, expected = observation.get('value'), rule.get('value')
    exists = observation['state'] == 'known'
    try:
        if op == 'absent':
            passed = not exists
        elif not exists:
            passed = False
        elif op == 'present':
            passed = True
        elif op == 'equals':
            passed = encode(val) == encode(expected)
        elif op in ('min', 'max'):
            passed = (integer(val) >= expected if op == 'min' else integer(val) <= expected)
        elif op == 'one_of':
            passed = encode(val) in map(encode, expected)
        elif op == 'contains':
            passed = encode(expected) in map(encode, sequence(val))
        elif op == 'set_equals':
            passed = set(map(encode, sequence(val))) == set(map(encode, expected))
        elif op == 'prefix_set':
            passed = typed(val, {'type':'prefixes'}) == typed(expected, {'type':'prefixes'})
        elif op == 'name':
            from .service import render_name
            passed = val == render_name(rule['convention'], attributes)
        else:
            return 'not_assessed', 'unsupported_method'
    except Error:
        return 'unknown', 'incompatible_evidence'
    return ('compliant', 'verified') if passed else ('non_compliant', 'mismatch')


def _exception(items, target, rule, now, service):
    for ex in items:
        if (ex.get('tenant') == target['tenant'] and ex.get('resource') == target['id']
                and ('service' not in ex or ex['service'] == service)
                and ex.get('rule') == rule['id'] and ex.get('version') == rule['version']
                and ex.get('id') and ex.get('approver') and ex.get('reason')
                and type(ex.get('approved_ms')) is int and type(ex.get('expires_ms')) is int
                and 0 < ex['approved_ms'] <= now < ex['expires_ms']):
            return {key: ex[key] for key in ('id','approver','reason','expires_ms','approved_ms')}
    return None


def _overall(findings):
    if not findings:
        return 'not_assessed'
    states = {row['state'] for row in findings}
    return next(s for s in ('non_compliant','unknown','not_assessed','approved_exception','compliant') if s in states)


def assess(versions, target, evidence, now, *, exceptions=(), service=None, max_age_ms=MAX_AGE,
           proposed=None, attributes=None):
    """Evaluate a whole resource. Proposed fields are always marked as simulated."""
    reader = Evidence(target, evidence, now, max_age_ms)
    policy = resolve(versions, target, service)
    findings = []
    for rule in policy['rules']:
        fact = rule['fact']
        observation = reader.read(rule['evidence'], fact)
        simulated = proposed is not None and rule['evidence'] == 'configuration' and fact in proposed
        if simulated:
            observation = {'state': 'known', 'value': proposed[fact]}
        state, why = compare(rule, observation, attributes if attributes is not None else target.get('attributes', {}))
        exception = _exception(exceptions, target, rule, now, service) if state == 'non_compliant' else None
        if exception:
            state, why = 'approved_exception', 'active_exception'
        findings.append({'tenant': target['tenant'], 'resource': target['id'], 'baseline': rule['baseline'],
                         'version': rule['version'], 'rule': rule['id'], 'mode': rule['mode'],
                         'severity': rule['severity'], 'method': rule['op'], 'fact': fact,
                         'kind': rule['evidence'], 'expected': rule.get('value',rule['op']),
                         'observed': observation.get('value'), 'presence': observation['state'],
                         'evidence': observation.get('evidence', []), 'simulated': simulated,
                         'state': state, 'reason': why, 'exception': exception})
    mandatory = [row for row in findings if row['mode'] == 'mandatory']
    conflicts = policy['conflicts']
    state = 'unknown' if conflicts else _overall(findings)
    satisfied = (not conflicts and bool(findings) and all(f['state'] in ('compliant', 'approved_exception')
                                                          for f in (mandatory or findings)))
    facts = {}
    for kind, key in sorted(reader.index):
        if kind != 'configuration':
            continue
        seen = reader.read(kind, key)
        facts[key] = [seen['state'], seen.get('value')]
    result = {'resource': target['id'], 'tenant': target['tenant'], 'assessed_ms': now, 'state': state,
              'findings': findings, 'conflicts': conflicts, 'satisfied': satisfied,
              'mode': 'proposal' if proposed is not None else 'observation',
              'configuration_digest': fingerprint(facts) if facts and all(
                  v[0] in ('known','absent') for v in facts.values()) else None,
              'policy_digest': fingerprint([policy['rules'], conflicts])}
    return result


def assess_group(versions, targets, evidence, now, *, exceptions=(), limit=32, **options):
    start = time.monotonic_ns()
    sequence(targets, integer(limit, 1, 64), 1)
    require(len({r['tenant'] for r in targets}) == 1 and len({r['id'] for r in targets}) == len(targets),
            'invalid_group')
    reports, count = [], 0
    for target in targets:
        report = assess(versions, target, evidence, now, exceptions=exceptions, **options)
        count += len(report['findings'])
        require(count <= 1024, 'evaluation_limit')
        reports.append(report)
    counts = Counter(r['state'] for r in reports)
    covered = sum(bool(r['findings']) and not r['conflicts'] and
                  all(f['state'] not in ('unknown','not_assessed') for f in r['findings']) for r in reports)
    return {'reports': reports,
            'coverage': {'total': len(reports), 'assessed': covered, 'unassessed': len(reports)-covered,
                         **{state: counts[state] for state in STATES}},
            'metrics': {'elapsed_ms': (time.monotonic_ns()-start)//1000000, 'rules': count, 'resources': len(reports),
                        'model_calls': 0, 'device_calls': 0, 'api_calls': 0, 'tokens': 0}}


def remediation(report):
    """Only an actual observed violation with a deterministic target has a proposed fix."""
    fixes = []
    if report['mode'] != 'observation' or report['conflicts']:
        return fixes
    for row in report['findings']:
        if row['state'] != 'non_compliant' or row['kind'] != 'configuration' or not row['evidence']:
            continue
        old, method, new = row['observed'], row['method'], row['expected']
        if method == 'contains':
            new = (old or []) + [new]
        elif method == 'absent':
            new = None
        elif method not in ('equals', 'set_equals', 'prefix_set', 'min', 'max'):
            continue
        fact = row['fact']
        fixes.append({**{k: deepcopy(row[k]) for k in ('tenant','resource','version','rule','fact','evidence')},
                      'before': old, 'after': new, 'advisory': True,
                      'impact': 'Review existing consumers of ' + fact + ' before changing the service.',
                      'dependencies': ['Confirm target ownership', 'Capture the current baseline and rollback'],
                      'verify': ['Read back ' + fact, 'Repeat the assessment and affected service checks'],
                      'rollback': {'fact': fact, 'restore': old, 'presence': row['presence']}})
    return fixes


def review_reachability(result, versions, target, evidence, now, *, reference=None, exceptions=()):
    """Bind the actual analyzer result and standards to one resource. Never rewrite its verdict."""
    require(result.request.tenant == target['tenant'] and result.request.source.device == target['id'],
            'reachability_scope_mismatch')
    report = assess(versions, target, evidence, now, exceptions=exceptions)
    other = assess(versions, target, reference, now) if reference is not None else None
    return {'operational_verdict': result.verdict.value, 'analysis_id': result.id,
            'compliance': report, 'recommendations': remediation(report), 'advisory': True,
            'reference_eligible': bool(other and other['state'] == 'compliant'),
            'reference_state': other['state'] if other else 'not_assessed',
            'proven_path_fix': False}

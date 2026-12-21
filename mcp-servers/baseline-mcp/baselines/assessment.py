"""Rule evaluation and advisory recommendations. Never opens a device connection."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import time

from .evidence import Evidence, MAX_AGE
from .policy import compare, resolve
from .schema import Error, fact_value, fingerprint, ident, integer, require, safe, sequence

STATES = ('compliant', 'non_compliant', 'approved_exception', 'unknown', 'not_assessed')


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
    if proposed is not None:
        require(isinstance(safe(proposed),dict),'invalid_proposal')
        for key, value in proposed.items():
            ident(key)
            fact_value(value)
    reader = Evidence(target, evidence, now, max_age_ms)
    policy = resolve(versions, target, service)
    findings = []
    for rule in policy['rules']:
        fact = rule['fact']
        observation = reader.read(rule['evidence'], fact, rule.get('selector'))
        simulated = proposed is not None and rule['evidence'] == 'configuration' and fact in proposed
        if simulated:
            observation = {'state': 'known', 'value': proposed[fact]}
        attrs = attributes if attributes is not None else target.get('attributes', {})
        state, why = compare(rule, observation, attrs)
        expected = rule.get('value',rule['op'])
        if rule['op']=='name':
            from .service import render_name
            try:
                expected = render_name(rule['convention'],attrs)
            except Error:
                expected = None
                state, why = 'unknown','missing_name_inputs'
        exception = _exception(exceptions, target, rule, now, service) if state == 'non_compliant' else None
        if exception:
            state, why = 'approved_exception', 'active_exception'
        findings.append({'tenant': target['tenant'], 'resource': target['id'], 'baseline': rule['baseline'],
                         'policy_tenant': rule['tenant'], 'version': rule['version'], 'rule': rule['id'], 'mode': rule['mode'],
                         'severity': rule['severity'], 'method': rule['op'], 'fact': fact,
                         'kind': rule['evidence'], 'selector': rule.get('selector'), 'expected': expected,
                         **({'convention':rule['value']} if rule['op']=='name' else {}),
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
              'service': service, 'findings': findings, 'conflicts': conflicts, 'satisfied': satisfied,
              'configuration_scope': fingerprint(sorted(facts)),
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
        elif method not in ('equals', 'set_equals', 'prefix_set', 'min', 'max', 'name'):
            continue
        fact = row['fact']
        fixes.append({**{k: deepcopy(row[k]) for k in ('tenant','resource','version','rule','fact','evidence')},
                      'before': old, 'after': new, 'advisory': True,
                      'impact': 'Review existing consumers of ' + fact + ' before changing the service.',
                      'dependencies': ['Confirm target ownership', 'Capture the current baseline and rollback'],
                      'verify': ['Read back ' + fact, 'Repeat the assessment and affected service checks'],
                      'rollback': {'fact': fact, 'restore': old, 'presence': row['presence']}})
    return fixes


def _working_peer(result, reference_id):
    """Only the analyzer can establish that a distinct comparable flow worked."""
    request = result.request.as_dict()
    if not reference_id or result.verdict.value != 'BLOCKED':
        return False
    references = [r for r in result.references if r.get('analysis_id') == reference_id]
    if len(references) != 1:
        return False
    reference = references[0]
    other = reference.get('request',{})
    return (reference.get('usable') is True and reference.get('verdict') == 'ALLOWED'
            and all(other.get(k)==request.get(k) for k in ('tenant','vrf','protocol','destination_ports',
                                                           'security_context','application'))
            and other.get('source',{}).get('device') == request['source']['device']
            and other['source']['address'] != request['source']['address']
            and other.get('destination',{}).get('address') == request['destination']['address']
            and other['destination'].get('device') == request['destination'].get('device'))


def review_reachability(result, versions, target, evidence, now, *, reference=None, reference_id=None,
                        proposed=None, exceptions=(), service=None, max_age_ms=MAX_AGE):
    """Review an authorized analyzer result without changing its verdict or approving any fix.

    The trusted host supplies the exact configuration projection for the
    candidate and reference. A descriptive sentence cannot authorize a change.
    """
    require(result.request.tenant == target['tenant'] and result.request.source.device == target['id'],
            'reachability_scope_mismatch')
    options = {'service':service, 'max_age_ms':max_age_ms}
    report = assess(versions,target,evidence,now,exceptions=exceptions,**options)
    other = assess(versions,target,reference,now,**options) if reference is not None else None
    plan = (assess(versions,target,evidence,now,proposed=proposed,exceptions=exceptions,**options)
            if proposed else None)
    covered = {r['fact'] for r in plan['findings'] if r['simulated']} if plan else set()
    checks = []
    for index, item in enumerate(result.remediation):
        if item.get('device') != target['id']:
            continue
        if not plan:
            state = 'needs_proposal'
        elif not plan['satisfied']:
            state = 'standards_blocked'
        elif not set(proposed) <= covered:
            state = 'unassessed_change'
        else:
            state = 'review_required'
        checks.append({'index':index, 'recommendation':fingerprint(item), 'resource':target['id'],
                       'state':state, 'policy_digest':report['policy_digest'], 'advisory':True})
    return {'operational_verdict': result.verdict.value, 'analysis_id': result.id,
            'compliance': report, 'recommendations': remediation(report), 'advisory': True,
            'proposal':plan, 'remediation_review':checks,
            'reference_eligible': bool(other and other['state']=='compliant' and _working_peer(result,reference_id)),
            'reference_state': other['state'] if other else 'not_assessed',
            'proven_path_fix': False}


def review_advice(result, versions, target, evidence, now, *, exceptions=(), max_age_ms=MAX_AGE):
    """Compare only complete, cited intent on the exact device, routing context and prefix."""
    attrs=target.get('attributes',{})
    request=result.request
    require(request.tenant==target['tenant'] and request.source.device==target['id']
            and request.vrf==attrs.get('vrf') and request.security_context==attrs.get('context'),
            'reachability_scope_mismatch')
    reader=Evidence(target,evidence,now,max_age_ms)
    facts=result.targeting['facts']
    advice=[]
    until=[]
    for i,item in enumerate(result.remediation):
        if (item['device']!=target['id'] or item['context']!=request.security_context
                or item['vrf']!=request.vrf):
            continue
        intent=[row for row in facts if row['id'] in item['evidence'] and row['usable']
                and row['quality']=='complete' and row['query']['capability']=='route.intent'
                and row['query']['tenant']==request.tenant and row['query']['resource']==target['id']
                and row['query']['vrf']==request.vrf and row['query']['context']==request.security_context]
        proposed={}
        if (item['category']=='routing' and len(intent)==1
                and attrs.get('route_prefix')==intent[0]['fact']['prefix']
                and all(item.get(k)==v for k,v in intent[0]['fact'].items())):
            proposed={'route.'+k:v for k,v in intent[0]['fact'].items()}
        report=assess(versions,target,evidence,now,proposed=proposed or None,
                      exceptions=exceptions,max_age_ms=max_age_ms)
        selected={r['fact'] for r in report['findings'] if r['simulated']}
        current=[reader.read('configuration',key) for key in proposed]
        if not proposed:
            state='needs_proposal'
        elif not report['satisfied']:
            state='standards_blocked'
        elif not set(proposed)<=selected:
            state='unassessed_change'
        elif any(o['state'] not in ('known','absent') for o in current):
            state='baseline_unavailable'
        else:
            state='review_required'
        rules=[]
        for row in report['findings']:
            fields=('rule','version','baseline','policy_tenant','fact','mode','state','reason','simulated')
            summary={k:row[k] for k in fields}
            if row['simulated']:
                summary['expected']=row['expected']
            if row['exception']:
                until.append(row['exception']['expires_ms'])
            rules.append(summary)
        for row in [*current,*report['findings']]:
            until.extend(ev['observed_ms']+max_age_ms for ev in row.get('evidence',[])
                         if 0<=now-ev['observed_ms']<=max_age_ms)
        advice.append(dict(index=i,state=state,policy_digest=report['policy_digest'],rules=rules,
                           conflicts=report['conflicts'],authorized=False,advisory=True))
    return advice,until

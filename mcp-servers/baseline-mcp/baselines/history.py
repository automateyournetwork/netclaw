"""Immutable comparisons and a one-shot assessment hook. No timers or delivery."""
from __future__ import annotations

from .schema import (Error, encode, fields, fingerprint, ident, integer, require, resource_id,
                     sequence)

EVENTS = ('new', 'resolved', 'changed', 'expired')


def _rows(report):
    return {(row.get('policy_tenant',report['tenant']), row['baseline'], row['rule']): row
            for row in report['findings']}


def compare_reports(before, after, notify=EVENTS):
    require(before['tenant'] == after['tenant'] and before['resource'] == after['resource']
            and before['mode'] == after['mode'] == 'observation'
            and before.get('service') == after.get('service')
            and before['assessed_ms'] <= after['assessed_ms'], 'history_mismatch')
    require(all(e in EVENTS for e in notify), 'unsupported_event')
    changed = None
    if (before['configuration_digest'] and after['configuration_digest'] and
            before.get('configuration_scope') == after.get('configuration_scope')):
        changed = before['configuration_digest'] != after['configuration_digest']
    policy_changed = before['policy_digest'] != after['policy_digest']
    old, new, events = _rows(before), _rows(after), []
    def emit(kind, key, row, previous, current):
        if kind in notify:
            events.append({'type': kind, 'resource': row['resource'], 'rule': row['rule'],
                           'policy_tenant':key[0], 'baseline':key[1], 'version':row['version'],
                           'before':previous, 'after':current})
    for k, row in new.items():
        prior = old.get(k, {})
        previous, current = prior.get('state'), row['state']
        ex = prior.get('exception')
        kind = None
        if ex and ex['expires_ms'] <= after['assessed_ms'] and not row['exception']:
            kind = 'expired'
        elif current == 'non_compliant' and previous != current:
            kind = 'new'
        elif previous == 'non_compliant' and current == 'compliant':
            kind = 'resolved'
        elif prior and (current != previous or current == 'non_compliant' and (
                encode(prior['observed']) != encode(row['observed']) or prior['version'] != row['version'])):
            kind = 'changed'
        emit(kind,k,row,previous,current)
    for k in sorted(old.keys() - new.keys()):
        emit('changed',k,old[k],old[k]['state'],'no_longer_applicable')
    if changed is None:
        state = 'unknown'
    elif changed and policy_changed:
        state = 'configuration_and_baseline_changed'
    elif policy_changed:
        state = 'baseline_changed'
    elif changed:
        state = 'compliant_change' if after['state'] == 'compliant' else 'configuration_changed'
    else:
        state = 'unchanged'
    return {'state': state, 'configuration_changed': changed, 'baseline_changed': policy_changed, 'events': events,
            'resource': after['resource'], 'service': after.get('service')}


def due(plan, now):
    fields(plan, 'id tenant targets interval_ms start_ms rate_per_minute concurrency notify')
    ident(plan['id'])
    ident(plan['tenant'])
    targets = sequence(plan['targets'], 32, 1)
    require(len({resource_id(x) for x in targets}) == len(targets), 'duplicate_target')
    interval = integer(plan['interval_ms'], 60000, 31*86400000)
    elapsed = integer(now) - integer(plan['start_ms'])
    integer(plan['rate_per_minute'], 1, 60)
    integer(plan['concurrency'], 1, 8)
    require(all(event in EVENTS for event in sequence(plan['notify'], len(EVENTS))), 'unsupported_event')
    return None if elapsed < 0 else plan['start_ms'] + (elapsed//interval)*interval


def run_due(db, plan, authorize, assessment, now):
    """For an existing scheduler. The host owns the plan, clock, database and access checks.

    Claim and commit before calling the read-only assessor. A lost result
    cannot repeat the same window. Crashed active claims require reconciliation.
    """
    slot = due(plan, now)
    tenant, targets = plan['tenant'], tuple(plan['targets'])
    require(authorize(tenant, list(targets)) is True, 'assessment_denied')
    if slot is None:
        return None
    require(not db.in_transaction, 'transaction_required')
    key = (tenant, plan['id'], slot)
    db.execute('''CREATE TABLE IF NOT EXISTS baseline_runs(
        tenant TEXT,name TEXT,slot INTEGER,scope TEXT,started INTEGER,state TEXT,
        PRIMARY KEY(tenant,name,slot))''')
    db.execute('BEGIN IMMEDIATE')
    try:
        if db.execute('SELECT 1 FROM baseline_runs WHERE tenant=? AND name=? AND slot=?', key).fetchone():
            db.rollback()
            return None
        active = db.execute("SELECT count(*) FROM baseline_runs WHERE tenant=? AND state='active'", (tenant,)).fetchone()[0]
        require(active < plan['concurrency'], 'concurrency_exhausted')
        recent = db.execute('SELECT count(*) FROM baseline_runs WHERE tenant=? AND started>?',
                            (tenant, now-60000)).fetchone()[0]
        require(recent < plan['rate_per_minute'], 'rate_exhausted')
        db.execute("INSERT INTO baseline_runs VALUES(?,?,?,?,?,'active')", (*key, fingerprint(plan), now))
        db.commit()
    except BaseException:
        db.rollback()
        raise
    state = 'unknown'
    try:
        require(authorize(tenant, list(targets)) is True, 'assessment_denied')
        result = assessment(list(targets))
        require(authorize(tenant, list(targets)) is True, 'assessment_denied')
        state = 'complete'
        return result
    except Error:
        raise
    except Exception:
        raise Error('assessment_unknown') from None
    finally:
        with db:
            db.execute("UPDATE baseline_runs SET state=? WHERE tenant=? AND name=? AND slot=? AND state='active'",
                       (state,*key))

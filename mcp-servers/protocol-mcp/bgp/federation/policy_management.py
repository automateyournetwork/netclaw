"""Revisioned resource policy, common to the standalone and quorum identity adapters."""
from .protected_contract import decode, encode, exact, require, uuid_field
from .resource_policy import (MAX_REVISION, binding_id, delegated_inactive, deny_warnings, has_possible_allow,
                              scope_covers, scopes_overlap, validate_bindings)

KEY = 'identity/resource-policy'
EMPTY = {'schema': 1, 'revision': 0, 'managers': [], 'nominations': [], 'suspended': [], 'bindings': []}
# Spec 209 FR-031 (BDR-08): a delegate whose administer right comes only from a group cannot be
# re-checked at decision time (membership is known only in the delegate's own session).
GROUP_DELEGATE_MS = 7 * 86400000


def review_queue(policy, now):
    """Delegated grants that are inactive until a root policy manager confirms or removes them."""
    if now is None:
        return []
    by_id = {binding_id(rule): i for i, rule in enumerate(policy['bindings'])}
    return [{'binding': by_id[key], 'id': key, 'granted_by': entry['granted_by'], 'at_ms': entry['at_ms'],
             'reason': 'delegate_basis_removed'}
            for key, entry in sorted(delegated_inactive(policy, now).items()) if key in by_id]


def _with_provenance(policy, provenance):
    keep = {binding_id(rule) for rule in policy['bindings']}
    provenance = {k: v for k, v in (provenance or {}).items() if k in keep}
    policy = {k: v for k, v in policy.items() if k != 'provenance'}
    return dict(policy, provenance=provenance) if provenance else policy


def read_local(db):
    # Older installations have no policy row. Reads and account operations stay compatible.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='resource_policy'").fetchone():
        return None
    row = db.execute('SELECT policy FROM resource_policy WHERE id=1').fetchone()
    return decode(row[0]) if row else None


def write_local(db, policy):
    db.execute('CREATE TABLE IF NOT EXISTS resource_policy(id INTEGER PRIMARY KEY CHECK(id=1), policy BLOB NOT NULL)')
    db.execute('INSERT OR REPLACE INTO resource_policy VALUES(1,?)', (encode(policy),))


def before_account_loss(policy, subject):
    if policy:
        require(subject not in policy['managers'], 'remove_policy_manager_first', 409)


def suspend(policy, subject):
    if policy and subject in policy['managers'] and subject not in policy['suspended']:
        return dict(policy, suspended=sorted([*policy['suspended'], subject]), revision=policy['revision']+1)
    return None


def change(current, principal, request, *, target_is_admin=False, now=None):
    """All authorization inputs must be observed in the write transaction."""
    require(principal['roles'] == ['owner'], 'administrator_required', 403)
    subject = principal['subject']
    policy = current if current is not None else EMPTY
    require(isinstance(request, dict), 'invalid_policy_change')
    action = request.get('action')
    fields = {'seed':'revision', 'read':'', 'nominate':'revision target', 'accept':'revision',
              'remove':'revision target', 'restore':'revision', 'replace':'revision bindings',
              'confirm':'revision binding'}
    require(isinstance(action, str) and action in fields, 'invalid_policy_change')
    exact(request, ('action ' + fields[action]).strip())
    if action != 'read':
        require(type(request['revision']) is int and request['revision'] == policy['revision'] < MAX_REVISION,
                'policy_revision_changed', 409)
    if action in ('seed', 'accept', 'restore'):
        if action == 'seed':
            require(current is None, 'policy_already_initialized', 409)
        elif action == 'accept':
            require(subject in policy['nominations'], 'policy_nomination_required', 403)
        else:
            require(subject in policy['suspended'], 'policy_recovery_unavailable', 409)
    else:
        require(subject in policy['managers'] and subject not in policy['suspended'], 'policy_manager_required', 403)
    if action == 'read':
        return dict(policy, needs_review=review_queue(policy, now))
    provenance = dict(policy.get('provenance') or {})
    managers = set(policy['managers'])
    pending = set(policy['nominations'])
    suspended = set(policy['suspended'])
    bindings = policy['bindings']
    if action in ('seed', 'accept'):
        managers.add(subject)
        pending.discard(subject)
    elif action == 'restore':
        suspended.remove(subject)
    elif action in ('nominate', 'remove'):
        target = request['target']
        uuid_field(target)
        if action == 'nominate':
            require(target_is_admin and target not in managers and target not in pending, 'ineligible_policy_manager', 409)
            pending.add(target)
        else:
            require(target in managers or target in pending, 'unknown_policy_manager', 404)
            managers.discard(target)
            pending.discard(target)
            suspended.discard(target)
            require(managers - suspended, 'last_policy_administrator', 409)
    elif action == 'confirm':
        # A root manager takes ownership of a delegated grant; it no longer depends on the delegate.
        require(request['binding'] in provenance, 'unknown_delegated_grant', 404)
        del provenance[request['binding']]
    else:
        validate_bindings(request['bindings'])
        bindings = request['bindings']
    require(len(managers) + len(pending) <= 256, 'policy_manager_capacity', 409)
    updated = _with_provenance({'schema':1, 'revision':policy['revision'] + 1, 'managers':sorted(managers),
                                'nominations':sorted(pending), 'suspended':sorted(suspended), 'bindings':bindings},
                               provenance)
    require(len(encode(updated)) <= 60*1024, 'policy_manager_capacity', 409)
    return updated


def _covers(ceiling, requested):
    """True only if every concrete effect matched by requested also matches ceiling."""
    return (ceiling['from_ms'] <= requested['from_ms'] < requested['until_ms'] <= ceiling['until_ms']
            and scope_covers(ceiling['scope'], requested['scope']))


def _delegate_basis(policy, actor, registration, evidence, now):
    """The active administer allows that make actor a delegate, and whether any is a direct grant."""
    from .sso_identity import scope_key
    ids, account = [], False
    for rule in policy['bindings']:
        if rule['effect'] != 'allow' or 'administer' not in rule['actions'] or not rule['from_ms'] <= now < rule['until_ms']:
            continue
        who = rule['subject']
        if who == {'account': actor}:
            account = True
        elif not (registration and 'issuer' in who and (who['issuer'], who['client']) == registration
                  and isinstance(evidence, dict)
                  and evidence.get(scope_key(who['issuer'], who['client'], who['kind'], who['id'])) is True):
            continue
        ids.append(binding_id(rule))
    return {'ids': sorted(ids), 'account': account} if ids else None


def edit(current, principal, registration, evidence, now, request, *, target_is_admin=False):
    """Return the committed policy and only the portion this actor may inspect or edit."""
    from .resource_policy import session_permissions
    actor = principal['subject']
    root = current and actor in current['managers'] and actor not in current['suspended']
    if not isinstance(request, dict) or request.get('action') not in ('read','replace') or root or not current:
        updated = change(current, principal, request, target_is_admin=target_is_admin, now=now)
        if request.get('action') == 'read':
            return current, updated
        response = dict(updated, needs_review=review_queue(updated, now))
        if request.get('action') == 'replace':
            response['warnings'] = deny_warnings(updated['bindings'])
        return updated, response
    require(actor not in current['suspended'], 'policy_manager_required', 403)
    action = request['action']
    exact(request, 'action' if action == 'read' else 'action bindings revision')
    grants = session_permissions(current, actor, registration, evidence, now)
    require(has_possible_allow(grants, 'administer'),
            'policy_manager_required', 403)
    # A scoped delegate edits only direct account grants. Origin managers retain
    # group policy, all denies, and the right to delegate policy administration.
    # Consider future denies as well as active ones across the requested lifetime.
    def assignable(rule):
        target = rule['subject'].get('account')
        actions = set(rule['actions'])
        if (not target or target in {actor, *current['managers']} or 'administer' in actions
                or rule['effect'] != 'allow' or rule['until_ms'] <= now):
            return False
        for other in current['bindings']:
            who = other['subject']
            applies = who == {'account':actor} or (
                registration and (who.get('issuer'), who.get('client')) == registration)
            if (applies and other['effect'] == 'deny' and (actions | {'administer'}).intersection(other['actions'])
                    and other['from_ms'] < rule['until_ms'] and rule['from_ms'] < other['until_ms']
                    and scopes_overlap(other['scope'], rule['scope'])):
                return False
        needed = actions | {'administer'}
        return all(any(r['effect'] == 'allow' and permission in r['actions'] and _covers(r, rule)
                       for r in grants) for permission in needed)

    visible = [r for r in current['bindings'] if assignable(r)]
    updated = current
    if action == 'replace':
        require(type(request['revision']) is int and request['revision'] == current['revision'] < MAX_REVISION,
                'policy_revision_changed', 409)
        validate_bindings(request['bindings'])
        require(all(assignable(r) for r in request['bindings']), 'outside_delegated_policy_scope', 403)
        if visible == request['bindings']:
            return current, dict(EMPTY, revision=current['revision'], bindings=visible)
        hidden = [r for r in current['bindings'] if r not in visible]
        visible = request['bindings']
        combined = hidden + visible
        validate_bindings(combined)
        basis = _delegate_basis(current, actor, registration, evidence, now)
        require(basis, 'policy_manager_required', 403)
        provenance = dict(current.get('provenance') or {})
        for rule in visible:
            key = binding_id(rule)
            if key in provenance:
                continue   # unchanged grant keeps its original delegate and basis
            if not basis['account']:
                require(rule['until_ms'] <= now + GROUP_DELEGATE_MS, 'delegated_grant_horizon', 403)
            provenance[key] = {'granted_by': actor, 'basis': basis['ids'], 'at_ms': now}
        updated = _with_provenance(dict(current, revision=current['revision']+1, bindings=combined), provenance)
        require(len(encode(updated)) <= 60*1024, 'policy_manager_capacity', 409)
    public = dict(EMPTY, revision=updated['revision'], bindings=visible)
    return updated, public

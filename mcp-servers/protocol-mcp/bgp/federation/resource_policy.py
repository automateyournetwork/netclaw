"""Closed R17 policy language. Callers supply freshly authenticated subjects and resolved effects."""
from .protected_contract import ProtectedError, encode, require, uuid_field
from .sso_identity import bounded_text

ACTIONS = frozenset(('read', 'diagnose', 'prepare', 'execute', 'approve', 'administer', 'audit'))
ROLES = {'Viewer': {'read', 'diagnose'}, 'Engineer': {'read', 'diagnose', 'prepare', 'execute'},
         'Administrator': ACTIONS, 'Approver': {'approve'}, 'Auditor': {'audit'}}
DIMENSIONS = frozenset(('device', 'device_group', 'site', 'device_role', 'tag', 'member', 'border',
                        'tool', 'mcp', 'integration', 'workflow'))
MAX_REVISION = 2**53 - 1


def valid(condition):
    require(condition, 'invalid_resource_policy', 400)


def _strings(values):
    return (isinstance(values, list) and 0 < len(values) <= 128
            and all(bounded_text(v, 255) and v != '*' for v in values) and len(set(values)) == len(values))


def validate_entitlement(value):
    valid(isinstance(value, dict) and set(value) == {'issuer', 'client', 'kind', 'id'})
    valid(value['kind'] in ('group', 'role') and bounded_text(value['issuer'], 2048)
          and bounded_text(value['client'], 255) and bounded_text(value['id'], 255))


def validate_bindings(bindings):
    valid(isinstance(bindings, list) and len(bindings) <= 256)
    for rule in bindings:
        valid(isinstance(rule, dict) and set(rule) == {'subject', 'role', 'actions', 'scope', 'effect', 'from_ms', 'until_ms'})
        subject = rule['subject']
        if isinstance(subject, dict) and set(subject) == {'account'}:
            uuid_field(subject['account'])
        else:
            validate_entitlement(subject)
        actions, role = rule['actions'], rule['role']
        valid(isinstance(role, str) and role in ROLES and _strings(actions) and set(actions) <= ROLES[role])
        valid(rule['effect'] in ('allow', 'deny') and type(rule['from_ms']) is int and type(rule['until_ms']) is int
              and 0 <= rule['from_ms'] < rule['until_ms'] <= MAX_REVISION)
        scope = rule['scope']
        valid(isinstance(scope, dict) and scope.get('other') in ('*', 'none') and set(scope) <= DIMENSIONS | {'other'})
        valid(all(_strings(values) for key, values in scope.items() if key != 'other'))
    valid(len(encode(bindings)) <= 48 * 1024)


def _matches(scope, resource):
    if scope['other'] == 'none' and resource.keys() - scope.keys():
        return False
    # A device can have several tags or belong to more than one device group.
    return all(set(values).intersection(resource.get(key, ())) for key, values in scope.items() if key != 'other')


def scope_covers(outer, inner):
    """Every possible effect in the inner scope must also match the outer scope."""
    if outer['other'] == 'none' and (inner['other'] != 'none' or inner.keys() != outer.keys()):
        return False
    return all(key in inner and set(inner[key]).issubset(values)
               for key, values in outer.items() if key != 'other')


def scopes_overlap(left, right):
    """Prove disjointness only when the typed effect cannot match both scopes."""
    a, b = left.keys() - {'other'}, right.keys() - {'other'}
    if (left['other'] == 'none' and b - a) or (right['other'] == 'none' and a - b):
        return False
    # Two distinct tags or device groups can both occur on the same device.
    return all(set(left[key]).intersection(right[key]) for key in (a & b) - {'tag', 'device_group'})


def has_possible_allow(bindings, action):
    """Hide actions whose complete allowance is covered by an applicable active denial."""
    denies = [r['scope'] for r in bindings if r['effect'] == 'deny' and action in r['actions']]
    return any(r['effect'] == 'allow' and action in r['actions'] and
               (r['scope']['other'] == '*' or len(r['scope']) > 1) and
               not any(scope_covers(deny, r['scope']) for deny in denies) for r in bindings)


def permits(bindings, subject, entitlements, action, resources, now):
    """Match one complete allow per effect. A matching deny on any effect vetoes the batch."""
    try:
        validate_bindings(bindings)
        uuid_field(subject)
        valid(isinstance(action, str) and action in ACTIONS and type(now) is int and 0 <= now <= MAX_REVISION)
        valid(isinstance(entitlements, list) and len(entitlements) <= 128)
        for group in entitlements:
            validate_entitlement(group)
        valid(isinstance(resources, list) and 0 < len(resources) <= 128)
        active = [rule for rule in bindings if (rule['subject'] == {'account': subject} or rule['subject'] in entitlements)
                  and rule['from_ms'] <= now < rule['until_ms'] and action in rule['actions']]
        for resource in resources:
            valid(isinstance(resource, dict) and resource and resource.keys() <= DIMENSIONS)
            valid(all((values == [] and key in ('device_group','tag')) or
                      _strings(values) and (key in ('device_group','tag') or len(values) == 1)
                      for key, values in resource.items()))
            # Spec 209 FR-031 (BDR-06): a deny on a dimension this request does not fill in
            # fails closed. The inventory adapter supplies known-empty tags and groups as [].
            if any(rule['effect'] == 'deny' and (rule['scope'].keys() - {'other'}) - resource.keys()
                   for rule in active):
                return False
            effects = {rule['effect'] for rule in active if _matches(rule['scope'], resource)}
            if effects != {'allow'}:
                return False
        return True
    except ProtectedError:
        return False


def machine_permits(bindings, subject, action, resources, now):
    """A machine's private policy v1 supports account IDs, with no directory authority."""
    try:
        validate_bindings(bindings)
        if any(set(rule['subject']) != {'account'} for rule in bindings):
            return False
    except ProtectedError:
        return False
    return permits(bindings, subject, [], action, resources, now)


# Dimensions present on every request of the named surfaces; a deny naming anything else
# refuses the requests that lack it, and editing such a deny returns a warning.
ALWAYS_FILLED = frozenset(('member', 'tool'))


def deny_warnings(bindings):
    return [{'code': 'deny_fails_closed', 'binding': i,
             'dimensions': sorted(rule['scope'].keys() - {'other'} - ALWAYS_FILLED)}
            for i, rule in enumerate(bindings)
            if rule['effect'] == 'deny' and rule['scope'].keys() - {'other'} - ALWAYS_FILLED]


def binding_id(binding):
    from .protected_contract import sha256
    return sha256(['netclaw.policy-binding.v1', binding])


def delegated_inactive(policy, now):
    """Spec 209 FR-031 (BDR-08): delegated grants whose granting basis is no longer active."""
    provenance = (policy or {}).get('provenance') or {}
    if not provenance:
        return {}
    live = {binding_id(rule) for rule in policy['bindings'] if rule['effect'] == 'allow'
            and 'administer' in rule['actions'] and rule['from_ms'] <= now < rule['until_ms']}
    return {key: entry for key, entry in provenance.items() if not live.intersection(entry['basis'])}


def session_permissions(policy, subject, registration, evidence, now):
    """Return the active grants and conservative denies for this authenticated session.

    Absence from an incomplete directory projection cannot erase a group deny.
    Local password sessions are scoped only to their direct account assignments.
    """
    from .sso_identity import LINKED_ISSUERS, scope_key
    # Spec 209 FR-007: for a provider the account is linked to but this session did not
    # come from, membership is unknown: its denies apply and its allows do not.
    linked = evidence.get(LINKED_ISSUERS, ()) if isinstance(evidence, dict) else ()
    inactive = delegated_inactive(policy, now)
    result = []
    for binding in (policy or {}).get('bindings', []):
        if inactive and binding['effect'] == 'allow' and binding_id(binding) in inactive:
            continue   # in the review queue until a root manager re-confirms or removes it
        who = binding['subject']
        if 'account' in who:
            if who['account'] != subject:
                continue
        elif registration is None or (who['issuer'], who['client']) != registration:
            if binding['effect'] != 'deny' or who['issuer'] not in linked:
                continue
        else:
            key = scope_key(who['issuer'], who['client'], who['kind'], who['id'])
            membership = evidence.get(key) if isinstance(evidence, dict) else None
            if membership is False or binding['effect'] == 'allow' and membership is not True:
                continue
        if binding['from_ms'] <= now < binding['until_ms']:
            result.append(dict(binding, subject={'account':subject}))
    return result


def decision(policy, subject, registration, evidence, action, resources, now, deadline):
    bindings = session_permissions(policy, subject, registration, evidence, now)
    fresh = type(deadline) is int and type(now) is int and 0 <= now < deadline <= MAX_REVISION
    allowed = fresh and permits(bindings, subject, [], action, resources, now)
    # Cap an issued decision at the earliest upcoming policy transition, including
    # activation of a deny on a future interval. Effect admission rechecks current data.
    cutoffs = [v for rule in (policy or {}).get('bindings', []) for v in (rule['from_ms'],rule['until_ms']) if now < v]
    return {'allowed':allowed, 'subject':subject, 'revision':policy['revision'] if policy else 0,
            'expires_ms':min([deadline, *cutoffs]) if type(deadline) is int else 0}


def capabilities(policy, principal, registration, evidence, now):
    if not policy:
        return {'schema':1, 'actions':[]}
    subject = principal['subject']
    rules = session_permissions(policy, subject, registration, evidence, now)
    # Navigation only. Action handlers resolve each target and reauthorize it.
    grants = {action for action in ACTIONS if has_possible_allow(rules, action)}
    actions = set()
    if 'read' in grants:
        actions.add('knowledge_search')
    if 'diagnose' in grants:
        actions.update(('diagnose','diagnose_status'))
    if 'approve' in grants:
        actions.update(('inbox','review','decide','status'))
    if 'execute' in grants:
        actions.update(('execute','execute_status'))
    if 'prepare' in grants:
        actions.update(('prepare','prepare_status','status'))
    if 'audit' in grants:
        actions.add('audit')
    if subject not in policy['suspended'] and ('administer' in grants or
            subject in policy['managers'] and principal['roles'] == ['owner']):
        actions.update(('policy_read','policy_replace'))
        if subject in policy['managers'] and principal['roles'] == ['owner']:
            actions.add('policy_confirm')   # spec 209 FR-031: re-confirm a delegated grant
    return {'schema':1,'actions':sorted(actions)}

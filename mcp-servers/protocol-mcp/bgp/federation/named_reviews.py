"""Independent named review. All state reads, authorization and writes share one identity transaction."""
import base64
import hashlib
import hmac
import re
import secrets

from .protected_contract import (ProtectedError, confirmation_method, decode, digest_field, encode, exact, require, sha256,
                                 timestamp, uuid_field)
from .resource_policy import DIMENSIONS

PREFIX = 'identity/reviews/'
PENDING = PREFIX + 'pending'
AUDIT_HEAD = PREFIX + 'head'
AUDIT_FLOOR = PREFIX + 'audit-floor'   # spec 209 T034: pages at or below it are pruned
SECRET = PREFIX + 'key'
PAGE = 8
ZERO = '0' * 64
MAX_PENDING = 32
DAY = 86_400_000


AUDIT_FIELDS = frozenset(('event','hash','actor','approver','requester','at_ms','review_id','revision','digest','action',
                          'targets','summary','change_ref','state','reason','member','tool','command_template','parameters_sha256',
                          'baseline_sha256','rollback_sha256','inventory_revision','evidence_sha256','children',
                          'confirmation_method'))
PRIVATE_AUDIT_FIELDS = frozenset(('previous','audience','resources','sequence','expires_ms'))


def item(review_id):
    uuid_field(review_id)
    return PREFIX + 'items/' + review_id


def audit_page(seq):
    return PREFIX + 'audit/' + str((seq - 1) // PAGE)


def ref(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,159}', value),
            'invalid_review_reference')


def refs(values):
    require(isinstance(values, list) and 0 < len(values) <= 32)
    for value in values:
        ref(value)
    require(len(set(values)) == len(values))
    return sorted(values)


def frozen(plan):
    from .named_change_adapter import TOOL, TEMPLATE, validate_intent
    target_leaf = isinstance(plan, dict) and plan.get('tool') == TOOL
    exact(plan, 'operation_id member resources action tool command_template parameters_sha256 baseline_sha256 '
                'rollback_sha256 inventory_revision change_ref expires_ms' + (' description_change' if target_leaf else ''))
    if target_leaf:
        require(plan['command_template'] == TEMPLATE, 'invalid_change_template')
        validate_intent(plan['description_change'])
    uuid_field(plan['operation_id'])
    require(plan['action'] == 'execute')
    for key in ('parameters_sha256', 'baseline_sha256', 'rollback_sha256'):
        digest_field(plan[key])
    for key in ('member', 'tool', 'command_template', 'inventory_revision'):
        ref(plan[key])
    timestamp(plan['expires_ms'])
    resources = plan['resources']
    require(isinstance(resources, list) and 0 < len(resources) <= 32)
    normalized = []
    for effect in resources:
        require(isinstance(effect, dict) and effect and effect.keys() <= DIMENSIONS)
        resource = {k: ([] if v == [] and k in ('tag','device_group') else refs(v)) for k, v in effect.items()}
        require(all(len(v) == 1 or k in ('tag', 'device_group') for k, v in resource.items()))
        require(resource.get('member') == [plan['member']] and resource.get('tool') == [plan['tool']],
                'review_effect_mismatch')
        normalized.append(resource)
    require(len({encode(r) for r in normalized}) == len(normalized))
    change = plan['change_ref']
    require(isinstance(change, dict))
    if change.get('mode') == 'production':
        exact(change, 'mode number change_type ci_ids')
        require(isinstance(change['number'], str) and re.fullmatch(r'CHG[0-9]{1,20}', change['number']))
        ref(change['change_type'])
        change = dict(change, ci_ids=refs(change['ci_ids']))
    else:
        exact(change, 'mode id endpoint_ids')
        require(change['mode'] == 'local-lab')
        ref(change['id'])
        change = dict(change, endpoint_ids=refs(change['endpoint_ids']))
    if target_leaf:
        require(change['mode'] == 'production' and len(change['ci_ids']) == 1 and len(normalized) == 1
                and normalized[0].get('device') == [plan['description_change']['device']], 'review_effect_mismatch')
    resolved = dict(plan, resources=sorted(normalized, key=encode), change_ref=change)
    require(len(encode(resolved)) <= 8192, 'review_too_large')
    return resolved


def state(row, now):
    if row['state'] in ('pending', 'approved') and now >= row['plan']['expires_ms']:
        return 'expired'
    return row['state']


def projection(row, now, *, include_detail=True):
    plan = row['plan']
    change = plan['change_ref']
    targets = sorted({r for effect in plan['resources'] for r in effect.get('device', [])}
                     | set(change.get('ci_ids', change.get('endpoint_ids', []))))
    summary = plan['tool'] + ' / ' + plan['command_template']
    if include_detail and 'description_change' in plan:
        from .named_change_adapter import review_summary
        summary = review_summary(plan['description_change'])
        if row.get('standards'):
            summary += ' Reviewed standards digest ' + row['standards'] + '.'
    return {'review_id': plan['operation_id'], 'revision': row['revision'], 'digest': row['digest'],
            'requester': row['requester'], 'action': plan['action'], 'targets': targets,
            'summary': summary,
            'change_ref': change.get('number', change.get('id')), 'expires_ms': plan['expires_ms'],
            'state': state(row, now)}


def audit_head(tx):
    return tx.get(AUDIT_HEAD) or {'sequence': 0, 'hash': ZERO}


def key(tx):
    material = tx.get(SECRET)
    if material is None:
        material = secrets.token_hex(32)
        tx.put(SECRET, material)
    return bytes.fromhex(material)


def confirmation(tx, row, who):
    body = ['netclaw.named-review.confirm.v1', tx.audience, who, row['digest'], row['revision']]
    return hmac.new(key(tx), encode(body), hashlib.sha256).hexdigest()


def append_event(tx, event, row, actor, *, reason=None, confirmation_method=None):
    last = audit_head(tx)
    seq = last['sequence'] + 1
    view = projection(row, tx.now, include_detail=False) if row else {}
    payload = {**view, 'audience': tx.audience, 'sequence': seq, 'previous': last['hash'], 'event': event,
               'actor': actor, 'approver': row.get('approver') if row else None, 'at_ms': tx.now,
               'resources': row['plan']['resources'] if row else []}
    if reason is not None:
        require(isinstance(reason, str) and re.fullmatch('[a-z_]{1,64}', reason))
        payload['reason'] = reason
    if confirmation_method is not None:
        payload['confirmation_method'] = confirmation_method   # client-asserted attestation (FR-034)
    if row:
        plan = row['plan']
        for field in ('member','tool','command_template','parameters_sha256','baseline_sha256',
                      'rollback_sha256','inventory_revision'):
            payload[field] = plan[field]
        if row.get('evidence_sha256'):
            payload['evidence_sha256'] = row['evidence_sha256']
    return append_payload(tx, payload)


def append_payload(tx, payload):
    require(payload.keys() <= (AUDIT_FIELDS | PRIVATE_AUDIT_FIELDS) - {'hash'}, 'invalid_audit_fields')
    if 'children' in payload:
        require(isinstance(payload['children'], list) and len(payload['children']) <= 32, 'invalid_audit_fields')
        for child in payload['children']:
            uuid_field(child)
    seq, actor, event = payload['sequence'], payload['actor'], payload['event']
    digest = sha256(['netclaw.named-audit.v1', payload])
    events = list(tx.get(audit_page(seq)) or [])
    require(len(events) == (seq - 1) % PAGE, 'named_audit_corrupt', 503)
    events.append(dict(payload, hash=digest))
    tx.put(audit_page(seq), events)
    tx.put(AUDIT_HEAD, {'sequence': seq, 'hash': digest})
    tx.event = ('named_' + event, actor, payload.get('review_id', ''), f'{seq}.{digest}')
    return seq


def authorize(tx, hashed, action, resources):
    decision = tx.decision(hashed, action, resources)
    require(decision['allowed'], 'resource_denied', 403)
    return decision['subject']


def reviewer(tx, hashed, row):
    subject = authorize(tx, hashed, 'approve', row['plan']['resources'])
    person = tx.person(hashed)
    attestor, attestor_person = tx.certifier(hashed)
    # Older, unqualified rows retain requester/auditor status. Never infer custody.
    receipt = row.get('request_attestor')
    require(isinstance(receipt, list) and len(receipt) == 2, 'independent_reviewer_required', 403)
    request_attestor, request_attestor_person = receipt
    # Spec 209 FR-031 (BDR-07): two people vouched for by the same manager are not independent;
    # otherwise one manager could attest two sock-puppet accounts and satisfy separation alone.
    require(subject != row['requester'] and person and row['request_person'] and person != row['request_person']
            and attestor and request_attestor and subject != request_attestor and row['requester'] != attestor
            and attestor != request_attestor
            and person != request_attestor_person and row['request_person'] != attestor_person,
            'independent_reviewer_required', 403)
    return subject


def current_requester(tx, row, action):
    origin = row['request_session']
    subject = authorize(tx, origin, action, row['plan']['resources'])
    require(subject == row['requester'] and row['request_person'] and
            tx.person(origin) == row['request_person'], 'requester_changed', 403)


def _standards(tx, hashed, catalog_ref, plan):
    tenant = tx.check_catalog(catalog_ref, plan)
    if tenant is not None:
        from .named_baseline import description_gate
        return description_gate(tx,hashed,tenant,plan)


def _current_catalog(tx,row,plan):
    digest = _standards(tx,row['request_session'],row['catalog_ref'],plan)
    require(row.get('standards') == digest, 'baseline_validation_changed', 409)


def prepare(tx, hashed, plan, expected_revision, catalog_ref):
    require(type(expected_revision) is int and expected_revision >= 0)
    if catalog_ref is not None:
        exact(catalog_ref, 'plan_id client_nonce')
        ref(catalog_ref['plan_id'])
        ref(catalog_ref['client_nonce'])
    who = authorize(tx, hashed, 'prepare', plan['resources'])
    standards = _standards(tx,hashed,catalog_ref,plan) if catalog_ref is not None else None
    person = tx.person(hashed)
    require(person, 'independent_enrollment_required', 403)
    old = tx.get(item(plan['operation_id']))
    if old:
        require(old['requester'] == who, 'review_not_found', 404)
        if old['plan'] == plan and old.get('standards') == standards:
            return projection(old, tx.now)
        require(old['state'] in ('pending','approved','rejected') and old['revision'] == expected_revision,
                'review_revision_changed', 409)
    else:
        require(expected_revision == 0, 'review_revision_changed', 409)
    require(tx.now < plan['expires_ms'] <= tx.now + DAY, 'review_expired', 409)
    rev = expected_revision + 1
    row = {'requester': who, 'request_session': hashed, 'request_person': person, 'request_attestor':list(tx.certifier(hashed)), 'revision': rev, 'plan': plan, 'catalog_ref': catalog_ref,
           'state': 'pending', 'digest': sha256(['netclaw.named-review.v1', tx.audience, who, rev, plan])}
    if standards is not None:
        row['standards'] = standards
        row['digest'] = sha256(['netclaw.named-standards-review.v1',row['digest'],standards])
    pending = {k:v for k,v in (tx.get(PENDING) or {}).items() if v['expires_ms'] > tx.now}
    pending[plan['operation_id']] = {'requester':who, 'request_person':person, 'request_attestor':row['request_attestor'], 'revision':rev,
                                    'plan':{'resources':plan['resources']}, 'expires_ms':plan['expires_ms']}
    require(len(pending) <= MAX_PENDING and len(encode(pending)) <= 48 * 1024, 'pending_review_capacity', 409)
    tx.put(PENDING, pending)
    tx.put(item(plan['operation_id']), row)
    append_event(tx, 'prepared', row, who)
    return projection(row, tx.now)


def review(tx, hashed, request):
    action = request['action']
    who = tx.subject(hashed)
    if action == 'inbox':
        exact(request, 'action')
        require('inbox' in tx.capabilities(hashed), 'resource_denied', 403)
        result = []
        for rid, row in (tx.get(PENDING) or {}).items():
            if row['expires_ms'] <= tx.now:
                continue
            try:
                reviewer(tx, hashed, row)
            except ProtectedError as exc:
                if exc.status != 403:
                    raise
            else:
                result.append({'review_id': rid, 'revision': row['revision']})
        return {'reviews': result}
    if action == 'audit-page':
        return query_page(tx, hashed, request)
    require(action in ('review', 'decide', 'status'), 'invalid_review_action')
    if action == 'decide':
        method = confirmation_method(request, 'action review_id revision digest decision confirmation')
    else:
        exact(request, 'action review_id')
    row = tx.get(item(request['review_id']))
    require(row is not None, 'review_not_found', 404)
    try:
        if action == 'status':
            if who == row['requester']:
                authorize(tx, hashed, 'prepare', row['plan']['resources'])
            elif who == row.get('approver'):
                reviewer(tx, hashed, row)
            else:
                authorize(tx, hashed, 'audit', row['plan']['resources'])
                return projection(row, tx.now, include_detail=False)
            return projection(row, tx.now)
        reviewer(tx, hashed, row)
    except ProtectedError as exc:
        if exc.status == 403:
            raise ProtectedError('review_not_found', 404) from None
        raise
    if action == 'review':
        current_requester(tx, row, 'prepare')
        require(state(row, tx.now) == 'pending', 'review_closed', 409)
        return dict(projection(row, tx.now), confirmation=confirmation(tx, row, hashed))
    require(type(request['revision']) is int and request['revision'] == row['revision'] and
            request['digest'] == row['digest'], 'review_revision_changed', 409)
    require(request['decision'] in ('approve', 'reject'), 'invalid_review_decision')
    require(isinstance(request['confirmation'], str) and re.fullmatch('[0-9a-f]{64}', request['confirmation']) and
            hmac.compare_digest(confirmation(tx, row, hashed), request['confirmation']), 'invalid_review_confirmation', 403)
    current_requester(tx, row, 'prepare')
    require(state(row, tx.now) != 'expired', 'review_expired', 409)
    if row.get('decision'):
        require(row['decision_session'] == hashed and row['decision'] == request['decision'], 'review_closed', 409)
        return dict(projection(row, tx.now), state=row['decision_state'])
    require(row['state'] == 'pending', 'review_closed', 409)
    if request['decision']=='approve' and row.get('standards'):
        _current_catalog(tx,row,row['plan'])
    terminal = 'approved' if request['decision'] == 'approve' else 'rejected'
    row = dict(row, state=terminal, decision=request['decision'], decision_session=hashed,
               approver=who, approver_person=tx.person(hashed), decision_state=terminal)
    pending = dict(tx.get(PENDING) or {})
    pending.pop(request['review_id'], None)
    tx.put(PENDING, pending)
    row['decision_sequence'] = append_event(tx, terminal, row, who, confirmation_method=method)
    tx.put(item(request['review_id']), row)
    return projection(row, tx.now)


def claim(tx, rid, digest, operation_id, ordinal, member, current_plan, executing_session=None):
    row = tx.get(item(rid))
    require(row and row['state'] == 'approved' and row['digest'] == digest and row['plan'] == current_plan and
            operation_id == rid and type(ordinal) is int and ordinal == 0 and member == current_plan['member'],
            'named_claim_refused', 409)
    require(state(row, tx.now) == 'approved', 'review_expired', 409)
    if row['catalog_ref'] is not None:
        _current_catalog(tx,row,current_plan)
    current_requester(tx, row, 'prepare')
    current_requester(tx, row, 'execute')
    if executing_session is not None:
        require(authorize(tx, executing_session, 'execute', current_plan['resources']) == row['requester'],
                'executing_session_changed', 403)
    require(reviewer(tx, row['decision_session'], row) == row['approver'] and
            tx.person(row['decision_session']) == row['approver_person'], 'reviewer_changed', 403)
    require(tx.get(PREFIX + 'receipts/' + str(row['decision_sequence'])), 'named_audit_unconfirmed', 503)
    row = dict(row, state='claimed')
    row['claim_sequence'] = append_event(tx, 'claimed', row, row['requester'])
    tx.put(item(rid), row)
    return dict(projection(row, tx.now), operation_id=operation_id, ordinal=ordinal, member=member)


def effect_state(tx, review_id, digest, member, next_state, evidence_sha256, current_plan, executing_session=None):
    digest_field(evidence_sha256)
    row = tx.get(item(review_id))
    require(row and digest == row['digest'] and member == row['plan']['member'], 'effect_status_mismatch',409)
    require(next_state in ('refused','possibly_sent','verified_success','verified_failure','unknown'), 'invalid_effect_state')
    if next_state == row['state']:
        require(next_state != 'possibly_sent', 'effect_already_possibly_sent',409)
        require(evidence_sha256 == row['evidence_sha256'], 'effect_receipt_mismatch',409)
        return projection(row, tx.now)
    edges = {'approved':{'refused'}, 'claimed':{'possibly_sent','unknown','refused'},
             'possibly_sent':{'verified_success','verified_failure','unknown'}}
    require(next_state in edges.get(row['state'], ()), 'effect_already_settled',409)
    if next_state == 'possibly_sent':
        # The possibly-sent marker is irreversible. A retry uses original status.
        require(tx.get(PREFIX + 'receipts/' + str(row['claim_sequence'])), 'named_audit_unconfirmed',503)
        require(tx.now < row['plan']['expires_ms'], 'review_expired',409)
        if row['catalog_ref'] is not None:
            require(current_plan is not None and frozen(current_plan) == row['plan'], 'review_catalog_changed',409)
            _current_catalog(tx,row,current_plan)
        current_requester(tx, row, 'prepare')
        current_requester(tx, row, 'execute')
        if executing_session is not None:
            require(authorize(tx, executing_session, 'execute', row['plan']['resources']) == row['requester'],
                    'executing_session_changed', 403)
        require(reviewer(tx,row['decision_session'],row) == row['approver'] and
                tx.person(row['decision_session']) == row['approver_person'], 'reviewer_changed',403)
    if next_state == 'refused':
        pending = dict(tx.get(PENDING) or {})
        if pending.pop(review_id, None) is not None:
            tx.put(PENDING, pending)
    row = dict(row, state=next_state, evidence_sha256=evidence_sha256)
    tx.put(item(review_id), row)
    append_event(tx, next_state, row, row['requester'])
    return projection(row, tx.now)


def verify_event(row):
    require(isinstance(row, dict) and sha256(['netclaw.named-audit.v1', {k:v for k,v in row.items()
            if k != 'hash'}]) == row.get('hash'), 'named_audit_corrupt', 503)


def seal_cursor(tx, data):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = secrets.token_bytes(12)
    raw = encode(data)
    require(len(raw) <= 512,'invalid_audit_cursor')
    # Encryption alone exposes length, including changes in the private chain position.
    encrypted = AESGCM(key(tx)).encrypt(nonce, raw.ljust(512, b' '), b'netclaw.named-audit.cursor.v1')
    return base64.urlsafe_b64encode(nonce + encrypted).decode()


def open_cursor(tx, value):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    require(isinstance(value, str) and 40 <= len(value) <= 2048, 'invalid_audit_cursor')
    try:
        data = base64.b64decode(value, altchars=b'-_', validate=True)
        return decode(AESGCM(key(tx)).decrypt(data[:12], data[12:], b'netclaw.named-audit.cursor.v1'))
    except (InvalidTag, ValueError):
        raise ProtectedError('invalid_audit_cursor') from None


def query_page(tx, hashed, request):
    require('audit' in tx.capabilities(hashed), 'resource_denied', 403)
    query = request['query']
    start, stop, limit = query['from_ms'], query['to_ms'], query['limit']
    timestamp(start)
    timestamp(stop)
    require(start <= stop <= start + 7*DAY and type(limit) is int and 1 <= limit <= 32, 'invalid_audit_window')
    revision, deadline = tx.query_lifetime(hashed)
    binding = sha256([tx.audience, hashed, revision, start, stop, limit])
    if request.get('cursor'):
        data = open_cursor(tx, request['cursor'])
        require(data['binding'] == binding and tx.now < data['until'], 'invalid_audit_cursor')
        deadline = min(deadline, data['until'])
        visible = data.get('visible')
        require(type(visible) is int and visible >= 0, 'invalid_audit_cursor')
        seq, expected = data['seq'], data['hash']
    else:
        visible = 0
        head = audit_head(tx)
        seq, expected = head['sequence'], head['hash']
    matched = []
    floor = tx.get(AUDIT_FLOOR) or {'sequence': 0, 'hash': ZERO}
    while seq > floor['sequence'] and len(matched) < request['remaining']:
        page = tx.get(audit_page(seq)) or []
        offset = (seq - 1) % PAGE
        require(offset < len(page), 'named_audit_corrupt', 503)
        event = page[offset]
        verify_event(event)
        require(event['sequence'] == seq and event['hash'] == expected, 'named_audit_corrupt', 503)
        seq -= 1
        expected = event['previous']
        if (event['resources'] and start <= event['at_ms'] <= stop and
            tx.decision(hashed, 'audit', event['resources'])['allowed']):
            visible += 1
            # This is a position among matching rows in this query. Only the
            # private GAIT witness gets the global sequence and predecessor.
            matched.append(dict({k:event[k] for k in AUDIT_FIELDS if k in event}, sequence=visible))
        if offset == 0:
            break
    if seq and seq == floor['sequence']:
        require(expected == floor['hash'], 'named_audit_corrupt', 503)
    more = seq > floor['sequence']
    cursor = seal_cursor(tx, {'binding':binding,'seq':seq,'hash':expected,'visible':visible,'until':min(deadline, tx.now+300_000)}) if more else None
    if not request.get('continued'):
        append_event(tx, 'audit_read', None, tx.subject(hashed))
    return {'events':matched, 'cursor':cursor}


def diagnostic_event(tx, subject, operation_id, resources, tool, arguments_digest, revision, event, evidence=None):
    """Record server-classified diagnostic facts. Signed output and raw arguments stay private."""
    from .named_delegation import TOOL, scope
    uuid_field(subject)
    uuid_field(operation_id)
    digest_field(arguments_digest)
    timestamp(revision)
    require(isinstance(resources, list) and len(resources) == 1 and isinstance(resources[0], dict),
            'invalid_diagnostic_audit')
    unit = resources[0]
    require(isinstance(unit.get('border'), list) and len(unit['border']) == 1, 'invalid_diagnostic_audit')
    border = unit['border'][0]
    ref(border)
    member = None
    if tool == 'unclassified':
        require(event == 'refused' and resources == [{'border':[border]}], 'invalid_diagnostic_audit')
    else:
        from .named_device import TOOLS as DEVICE_TOOLS, validate_resources
        require((tool == TOOL or tool in DEVICE_TOOLS) and isinstance(unit.get('member'), list) and len(unit['member']) == 1,
                'invalid_diagnostic_audit')
        member = unit['member'][0]
        ref(member)
        if tool in DEVICE_TOOLS:
            validate_resources(resources,tool)
        else:
            require(resources == scope(border,member),'invalid_diagnostic_audit')
        require(event in ('requested','admitted','dispatch_unknown','refused',
                'succeeded','outcome_unknown','status_read'), 'invalid_diagnostic_audit')
    if evidence is not None:
        digest_field(evidence)
    head = audit_head(tx)
    return append_payload(tx, {
        'audience':tx.audience, 'sequence':head['sequence'] + 1, 'previous':head['hash'],
        'event':'diagnostic_' + event, 'actor':subject, 'requester':subject, 'approver':None,
        'at_ms':tx.now, 'resources':resources, 'review_id':operation_id, 'revision':revision,
        'action':'diagnose', 'targets':[member or border], 'summary':tool, 'change_ref':None, 'state':event,
        'digest':arguments_digest, 'member':member, 'tool':tool, 'parameters_sha256':arguments_digest,
        'evidence_sha256':evidence})

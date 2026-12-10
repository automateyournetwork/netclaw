"""One signed, machine-only iN2N diagnostic, with online user and member admission.

The version-one route has no model, writable command, peer forwarding or HA
fallback. Its sole adapter is the installation's frozen subnet MCP profile.
"""
import os
from pathlib import Path
import time
import uuid

from . import protected_contract as c
from .ha.effect import CURRENT, EffectScope
from .protected_runtime import private_directory
from .resource_policy import permits

ASSERTION = 'netclaw.named.assertion.v1'
CLAIM = 'netclaw.named.claim.v1'
RESULT = 'netclaw.named.result.v1'
EXTERNAL = 'netclaw.named.external-assertion.v1'
INTERNAL = 'netclaw.named.group-assertion.v1'
ACK = 'netclaw.named.ack.v1'
CONFIRM = 'netclaw.named.ack-receipt.v1'
NAMED_SCHEMAS = (ASSERTION, CLAIM, RESULT, EXTERNAL, INTERNAL, ACK, CONFIRM)
TOOL = 'subnet_calculator'
PEER_TOOL = 'subnet-calc-mcp/subnet_calculator'
TTL_MS = 60000
CLAIM_MS = 5000


def launch_opt_in(role, installation):
    # 2.0 default: on unless the role contract sets NETCLAW_R17_NAMED_EXECUTION=0.
    # The protected launcher writes the resolved value into the service environment.
    from .protected_owner import private_file
    launch = os.environ.get('NETCLAW_PROTECTED_ROLE_CONTRACT')
    if not launch or os.environ.get('NETCLAW_R17_NAMED_EXECUTION') != '1':
        return False
    record = c.decode(private_file(Path(launch)))
    return (record.get('role') == role and record.get('installation_id') == installation
            and record.get('environment', {}).get('NETCLAW_R17_NAMED_EXECUTION', '1') == '1')


def enabled(ops, role):
    return (getattr(ops, 'named_launch_opt_in', False) and os.environ.get('NETCLAW_R17_NAMED_EXECUTION') == '1'
            and ops.role == role and not hasattr(ops, 'manifest') and not ops.open_lab)


def history_border(ops):
    """Original-result lookup belongs only to this protected named Border or signed group."""
    if ops.role != 'border' or ops.open_lab or not getattr(ops, 'owner', None):
        return False
    manifest = getattr(ops, 'manifest', None)
    return manifest is None or manifest.value.get('identity_policy') == 'named-local-v1'


def has_standalone_original(ops, subject):
    if not history_border(ops) or getattr(ops, 'manifest', None) or not getattr(ops, 'store', None):
        return False
    with ops.store.connection() as db:
        return standalone_table_exists(db) and db.execute(
            "SELECT 1 FROM named_read_operation WHERE side='border' AND subject=? LIMIT 1", (subject,)
        ).fetchone() is not None


def standalone_table_exists(db):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_read_operation'"
    ).fetchone() is not None


def scope(border_installation, member_id):
    return [{'border': [border_installation], 'member': [member_id],
             'mcp': ['subnet-calculator'], 'tool': [TOOL]}]


def validate_wire(kind, value):
    if kind in (ASSERTION, EXTERNAL, INTERNAL):
        fields = 'operation_id subject border member action resources tool_call revision issued_ms expires_ms'
        if kind == ASSERTION and 'workflow' in value:
            from .named_workflow import validate_reference
            fields += ' workflow'
            validate_reference(value['workflow'],value)
        if kind == INTERNAL:
            fields += ' recipient'
            c.exact(value['recipient'],'cluster_id generation')
            for identifier in value['recipient'].values():
                c.uuid_field(identifier)
        if kind == EXTERNAL:
            fields += ' parent_sha256 source recipient'
            c.digest_field(value['parent_sha256'])
            for audience in (value['source'], value['recipient']):
                c.exact(audience, 'cluster_id generation')
                for item in audience.values():
                    c.uuid_field(item)
            c.require(value['source']['cluster_id'] != value['recipient']['cluster_id'])
        c.exact(value, fields)
        c.uuid_field(value['subject'])
        c.validate_binding(value['border'], 'border')
        c.validate_binding(value['member'], 'member')
        c.validate_tool(value['tool_call'])
        c.require(value['tool_call']['tool'] == TOOL and value['action'] == 'diagnose'
                  and value['resources'] == scope(value['recipient']['cluster_id'] if kind == INTERNAL else
                                                 value['border']['installation_id'], value['member']['member_id']))
        c.timestamp(value['revision'])
        c.require(value['revision'] > 0)
        c.timestamp(value['issued_ms'])
        c.timestamp(value['expires_ms'])
        c.require(0 < value['expires_ms'] - value['issued_ms'] <= TTL_MS)
    elif kind == ACK:
        c.exact(value, 'operation_id assertion_sha256 result_sha256 upstream_sha256 border member')
        for field in ('assertion_sha256','result_sha256','upstream_sha256'):
            c.digest_field(value[field])
        c.validate_binding(value['border'], 'border')
        c.validate_binding(value['member'], 'member')
    elif kind == CONFIRM:
        c.exact(value, 'operation_id ack_sha256 result_sha256 member')
        c.digest_field(value['ack_sha256'])
        c.digest_field(value['result_sha256'])
        c.validate_binding(value['member'], 'member')
    elif kind == CLAIM:
        c.exact(value, 'operation_id assertion_sha256 challenge expires_ms')
        c.digest_field(value['assertion_sha256'])
        c.uuid_field(value['challenge'])
        c.timestamp(value['expires_ms'])
    else:
        c.exact(value, 'operation_id assertion_sha256 outcome output')
        c.digest_field(value['assertion_sha256'])
        c.require(value['outcome'] in ('succeeded', 'refused', 'outcome_unknown'))
        if value['outcome'] == 'succeeded':
            c.require(isinstance(value['output'], dict) and len(c.encode(value['output'])) <= 32768)
        else:
            c.require(value['output'] is None)
    c.uuid_field(value['operation_id'])


def table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS named_read_operation (
        side TEXT NOT NULL, operation_id TEXT NOT NULL, subject TEXT NOT NULL,
        client_nonce TEXT, request_digest TEXT, assertion TEXT NOT NULL,
        session_hash TEXT, state TEXT NOT NULL, result TEXT,
        PRIMARY KEY(side, operation_id), UNIQUE(side,subject,client_nonce))''')


def audit(ops, event, packet, **extra):
    principal = {'subject': packet['subject'], 'issuer': 'local',
                 'roles': ['operator'], 'display_name': 'Named operator'}
    external = {}
    if packet.get('parent_sha256'):
        phase = 'admitted' if event == 'protected_named_member_admission' else 'result'
        principal = {'subject':packet['subject'], 'issuer':'peer-org'}
        external = {'phase':phase, 'parent_sha256':packet['parent_sha256'], 'peer_cluster':packet['source'], 'cluster':packet['recipient']}
        event = 'protected_named_peer_member'
    reference = ops.audit_writer(event, {'principal': principal, **external, 'operation_id': packet['operation_id'],
                                         'member': packet['member'], 'action': 'diagnose', 'tool': TOOL,
                                         'resources': packet['resources'], 'policy_revision': packet['revision'],
                                         'arguments_digest': packet['tool_call']['arguments_sha256'], **extra})
    c.require(isinstance(reference, str) and 0 < len(reference) <= 200, 'audit_unavailable', 503)


def scoped_audit(ops, packet, event, evidence=None):
    return ops.owner.local.named_diagnostic_event(packet['subject'], packet['operation_id'], packet['resources'],
                  TOOL, packet['tool_call']['arguments_sha256'], packet['revision'], event, evidence)


def decision(ops, session_hash, resources):
    result = ops.owner.local.resource_decision_hash(session_hash, 'diagnose', resources)
    c.require(result['allowed'] is True and ops.now() < result['expires_ms'], 'named_resource_refused', 403)
    return result


def view(ops, row, auth):
    data = c.decode(row['assertion'])['payload']
    try:
        current = decision(ops, auth['session_hash'], data['resources'])
        c.require(current['subject'] == row['subject'], 'operation_not_found', 404)
    except c.ProtectedError:
        scoped_audit(ops, data, 'refused')
        raise
    result = c.decode(row['result']) if row['result'] is not None else None
    scoped_audit(ops, data, 'status_read')
    # A process loss after dispatch leaves a fence. Only a signed completion
    # can establish an outcome; seeing the same client nonce never sends again.
    pending_state = 'refused' if row['state'] == 'refused_before_dispatch' else 'outcome_unknown'
    return {'operation_id': row['operation_id'], 'client_nonce': row['client_nonce'],
            'state': result['payload']['outcome'] if result else pending_state,
            'output': result['payload']['output'] if result else None}


async def read_status(ops, params, *, reconcile=False):
    c.require(history_border(ops) and not getattr(ops, 'manifest', None), 'named_execution_unavailable', 403)
    c.exact(params, 'auth_context client_nonce')
    c.ident(params['client_nonce'])
    auth = params['auth_context']
    with ops._owner(auth) as actor:
        subject = actor['subject']
    with ops.store.connection() as db:
        c.require(standalone_table_exists(db), 'operation_not_found', 404)
        row = db.execute('SELECT * FROM named_read_operation WHERE side=? AND subject=? AND client_nonce=?',
                         ('border', subject, params['client_nonce'])).fetchone()
    c.require(row is not None, 'operation_not_found', 404)
    assertion = c.decode(row['assertion'])
    packet = c.verify(assertion, ops._trust(ops.identity), ASSERTION)
    c.require(packet['subject'] == subject and packet['border'] == ops.identity
              and packet['operation_id'] == row['operation_id'], 'operation_not_found', 404)
    if row['result'] is not None:
        try:
            current_grant = decision(ops, auth['session_hash'], packet['resources'])
            c.require(current_grant['subject'] == subject, 'operation_not_found', 404)
            await standalone_ack(ops, assertion, c.decode(row['result']))
        except Exception:
            pass
    current = view(ops, row, auth)
    if current['state'] == 'outcome_unknown' and row['result'] is None and reconcile:
        try:
            reply = await ops._send(packet['member']['member_id'], 'execution/named-result', {
                'operation_id': packet['operation_id'], 'assertion_sha256': c.sha256(assertion)})
            record_result(ops, assertion, reply)
        except Exception:
            return current
        return await read_status(ops, params)
    return current


def record_result(ops, assertion, reply):
    packet = assertion['payload']
    proof = c.verify(reply, ops._trust(packet['member']), RESULT)
    c.require(proof['assertion_sha256'] == c.sha256(assertion) and proof['operation_id'] == packet['operation_id'],
              'named_result_mismatch', 403)
    audit(ops, 'protected_named_result', packet, outcome=proof['outcome'], result_sha256=c.sha256(reply))
    scoped_audit(ops, packet, proof['outcome'], c.sha256(reply))
    with ops.store.transaction() as db:
        row = db.execute("SELECT result FROM named_read_operation WHERE side='border' AND operation_id=?",
                         (packet['operation_id'],)).fetchone()
        c.require(row is not None and (row['result'] is None or c.decode(row['result']) == reply),
                  'named_result_conflict', 409)
        db.execute("UPDATE named_read_operation SET result=?,state=? WHERE side='border' AND operation_id=?",
                   (c.encode(reply), proof['outcome'], packet['operation_id']))


def published_member_result(ops, db, row):
    """Retry only delivery of the stored signed result's GAIT evidence."""
    c.require(row and row['result'] is not None, 'named_result_unavailable', 404)
    result = c.decode(row['result'])
    if row['state'] == 'result_audit_pending':
        packet = c.decode(row['assertion'])['payload']
        outcome = result['payload']['outcome']
        audit(ops, 'protected_named_member_result', packet, outcome=outcome)
        db.execute("UPDATE named_read_operation SET state=? WHERE side='member' AND operation_id=?",
                   (outcome,packet['operation_id']))
    else:
        # Previously recorded members wrote to GAIT before persisting this terminal.
        c.require(row['state'] == result['payload']['outcome'], 'named_result_unavailable', 503)
    return result


def member_result(ops, channel, params):
    c.require(enabled(ops, 'member'), 'named_execution_unavailable', 403)
    c.exact(params, 'operation_id assertion_sha256')
    c.uuid_field(params['operation_id'])
    c.digest_field(params['assertion_sha256'])
    border = getattr(channel, 'protected_peer_binding', None)
    ops._channel(channel, border)
    with ops.store.transaction() as db:
        table(db)
        row = db.execute("SELECT * FROM named_read_operation WHERE side='member' AND operation_id=?",
                         (params['operation_id'],)).fetchone()
        c.require(row and row['result'] is not None, 'named_result_unavailable', 404)
        assertion = c.decode(row['assertion'])
        c.require(c.sha256(assertion) == params['assertion_sha256'] and assertion['payload']['border'] == border,
                  'named_result_unavailable', 404)
        return published_member_result(ops, db, row)


async def resolve_catalog(ops, member, arguments, *, workflow=None):
    params = {'arguments':arguments}
    if workflow:
        params['workflow'] = workflow
    response = await ops._send(member, 'execution/named-catalog', params)
    c.exact(response, 'member tool_call workflow' if workflow else 'member tool_call')
    if workflow:
        c.require(response['workflow']==workflow,'workflow_member_unavailable',403)
        response = {key:response[key] for key in ('member','tool_call')}
    c.validate_binding(response['member'], 'member')
    c.validate_tool(response['tool_call'])
    c.require(response['member']['member_id'] == member and response['tool_call']['tool'] == TOOL
              and response['tool_call']['arguments'] == arguments, 'foreign_catalog', 403)
    ops._trust(response['member'])
    return response


async def start_read(ops, params):
    c.require(enabled(ops, 'border'), 'named_execution_unavailable', 403)
    c.exact(params, 'auth_context client_nonce member_id tool arguments')
    for name in ('member_id', 'client_nonce'):
        c.ident(params[name])
    member, nonce, auth = params['member_id'], params['client_nonce'], params['auth_context']
    border_id = ops.identity['installation_id']
    resources = scope(border_id, member)
    with ops._owner(auth) as actor:
        subject = actor['subject']
    operation_id = str(uuid.uuid4())

    def unclassified():
        # Neither the tool label nor a client-supplied target/argument becomes
        # a public audit field before the peer's catalog has identified it.
        ops.owner.local.named_diagnostic_event(subject, operation_id, [{'border':[border_id]}],
                    'unclassified', c.sha256([params['tool'],params['member_id'],params['arguments']]), 0, 'refused')
    try:
        c.require(params['tool'] == TOOL, 'named_effect_unavailable', 403)
        c.validate_tool_arguments(TOOL, params['arguments'])
    except c.ProtectedError:
        unclassified()
        raise
    try:
        current = decision(ops, auth['session_hash'], resources)
        c.require(current['subject'] == subject, 'foreign_owner_context', 403)
    except c.ProtectedError:
        unclassified()
        raise
    digest = c.sha256({key: params[key] for key in ('member_id', 'tool', 'arguments')})

    def previous(db):
        row = db.execute('SELECT * FROM named_read_operation WHERE side=? AND subject=? AND client_nonce=?',
                         ('border', subject, nonce)).fetchone()
        if row:
            c.require(row['request_digest'] == digest, 'client_nonce_conflict', 409)
        return row

    with ops.store.connection() as db:
        table(db)
        row = previous(db)
    if row:
        return view(ops, row, auth)

    # A legacy member has no negotiated named catalog RPC. Its generic tool
    # methods cannot act on a human's behalf.
    try:
        response = await resolve_catalog(ops, member, params['arguments'])
        current = decision(ops, auth['session_hash'], resources)
    except Exception:
        unclassified()
        raise
    now = ops.now()
    payload = {**response, 'subject': subject, 'border': ops.identity, 'operation_id': operation_id,
               'action': 'diagnose', 'resources': resources, 'revision': current['revision'],
               'issued_ms': now, 'expires_ms': min(current['expires_ms'], now + TTL_MS)}
    c.require(current['subject'] == subject, 'foreign_owner_context', 403)
    from .named_workflow import child_record, reference, validate_reference
    with ops.store.connection() as db:
        nested = child_record(db,nonce)
    if nested:
        payload['workflow'] = reference(nested)
        payload['expires_ms'] = min(payload['expires_ms'],nested['expires_ms'])
        validate_reference(payload['workflow'],payload)
    envelope = ops.signer(ASSERTION, payload)
    with ops.store.transaction() as db:
        row = previous(db)
        if not row:
            db.execute('INSERT INTO named_read_operation VALUES(?,?,?,?,?,?,?,?,NULL)',
                       ('border', payload['operation_id'], subject, nonce, digest, c.encode(envelope),
                        auth['session_hash'], 'dispatch_pending'))
    if row:
        return view(ops, row, auth)
    try:
        scoped_audit(ops, payload, 'requested', c.sha256(envelope))
        audit(ops, 'protected_named_dispatch', payload)
    except Exception:
        with ops.store.transaction() as db:
            db.execute("UPDATE named_read_operation SET state='refused_before_dispatch' WHERE side='border' AND operation_id=? AND state='dispatch_pending'",
                       (operation_id,))
        raise
    try:
        reply = await ops._send(member, 'execution/named-submit', {'assertion': envelope})
        record_result(ops, envelope, reply)
    except Exception:
        # A receipt can be lost after the member's send. Preserve the original
        # dispatch reference and never manufacture a replacement operation.
        scoped_audit(ops, payload, 'dispatch_unknown', c.sha256(envelope))
    return await read_status(ops, {'auth_context': auth, 'client_nonce': nonce})


def origin_claim(ops, channel, params):
    c.require(enabled(ops, 'border'), 'named_execution_unavailable', 403)
    c.exact(params, 'operation_id assertion_sha256 challenge')
    c.uuid_field(params['operation_id'])
    c.uuid_field(params['challenge'])
    c.digest_field(params['assertion_sha256'])
    with ops.store.transaction() as db:
        table(db)
        row = db.execute('SELECT * FROM named_read_operation WHERE side=? AND operation_id=?',
                         ('border', params['operation_id'])).fetchone()
        c.require(row is not None and row['state'] == 'dispatch_pending', 'named_claim_unavailable', 403)
        envelope = c.decode(row['assertion'])
        payload = c.verify(envelope, ops._trust(ops.identity), ASSERTION)
        ops._channel(channel, payload['member'])
        c.require(c.sha256(envelope) == params['assertion_sha256'], 'named_claim_mismatch', 403)
        try:
            result = decision(ops, row['session_hash'], payload['resources'])
            now = ops.now()
            c.require(result['subject'] == row['subject'] and result['revision'] == payload['revision']
                      and payload['issued_ms'] <= now < payload['expires_ms'], 'named_policy_changed', 403)
        except c.ProtectedError:
            scoped_audit(ops, payload, 'refused', params['assertion_sha256'])
            raise
        audit(ops, 'protected_named_claim', payload, assertion_sha256=params['assertion_sha256'])
        try:
            # The GAIT write can take time. Fence policy withdrawal and record
            # this one-use claim inside the identity authority's transaction.
            from .named_workflow import child_constraints
            nested = child_constraints(db, row['client_nonce'], row['session_hash'], payload, ops.now())
            result = ops.owner.local.named_diagnostic_admit(row['session_hash'], payload, params['assertion_sha256'],
                                                          workflow_constraints=nested)
        except c.ProtectedError:
            scoped_audit(ops, payload, 'refused', params['assertion_sha256'])
            raise
        proof = ops.signer(CLAIM, {**params, 'expires_ms': min(now + CLAIM_MS, payload['expires_ms'], result['expires_ms'])})
        db.execute("UPDATE named_read_operation SET state='claimed' WHERE side='border' AND operation_id=?",
                   (params['operation_id'],))
    return proof


async def named_catalog(ops, channel, params):
    c.require((enabled(ops, 'member') or getattr(ops,'manifest',None)
               and ops.manifest.value.get('identity_policy') == 'named-local-v1'
               and getattr(ops,'named_launch_opt_in',False) and os.environ.get('NETCLAW_R17_NAMED_EXECUTION') == '1')
              and ops.role == 'member', 'named_execution_unavailable', 403)
    from .named_workflow import NAME
    workflow = 'workflow' in params
    c.exact(params, 'arguments workflow' if workflow else 'arguments')
    if workflow:
        c.require(enabled(ops,'member') and params['workflow']==NAME,'workflow_member_unavailable',403)
    c.validate_tool_arguments(TOOL, params['arguments'])
    entry = await ops.member_catalog(channel, {})
    authorizer = getattr(ops, 'named_peer_authorizer', None)
    c.require(authorizer and authorizer.named_read_ceiling(ops.identity['member_id'], PEER_TOOL),
              'named_peer_refused', 403)
    matches = [item for item in entry['tools'] if item['tool'] == TOOL and item['arguments'] == params['arguments']]
    c.require(len(matches) == 1, 'named_effect_unavailable', 403)
    return {**({'workflow':NAME} if workflow else {}), 'member': entry['member'], 'tool_call': {k: v for k, v in matches[0].items() if k != 'limits'}}


async def native_read(ops, packet, gate):
    from .protected_mcp import contract_digest, invoke_mcp, validate_binding
    runtime = ops.config['runtime']
    call = packet['tool_call']
    if isinstance(runtime, dict) and ('profiles' in runtime or 'schemaVersion' in runtime):
        c.exact(runtime, 'schemaVersion profiles')
        profiles = runtime['profiles']
        c.require(type(runtime['schemaVersion']) is int and runtime['schemaVersion'] == 1
                  and isinstance(profiles, list) and 1 <= len(profiles) <= 16, 'named_runtime_unavailable', 503)
        for profile in profiles:
            c.exact(profile, 'model_profile_id tool_call runtime')
        matches = [r['runtime'] for r in profiles if r['tool_call'] == call]
        c.require(len(matches) == 1, 'named_runtime_selection_changed', 403)
        runtime = matches[0]
    c.require(isinstance(runtime, dict), 'named_runtime_unavailable', 503)
    binding = runtime.get('mcp')
    c.require(isinstance(binding, dict) and binding.get('kind') in ('subnet', 'subnet_summary')
              and binding['tool'] == TOOL, 'named_runtime_unavailable', 503)
    validate_binding(binding, arguments=call['arguments'])
    c.require(contract_digest(binding) == call['tool_schema_sha256']
              and binding['selection_sha256'] == call['inventory_revision']
              and binding['endpoint_sha256'] == call['endpoint_sha256'], 'named_catalog_changed', 403)
    base = private_directory(Path(runtime['state_dir']) / 'named-diagnostics')
    evidence = await invoke_mcp(binding, call['arguments'], base / packet['operation_id'],
                                ha_required=True, ha_admission=gate)
    return evidence['output']


def external_member(ops):
    return (ops.role == 'member' and getattr(ops, 'manifest', None) and
            ops.manifest.value.get('identity_policy') == 'named-local-v1' and
            getattr(ops, 'named_launch_opt_in', False) and os.environ.get('NETCLAW_R17_NAMED_EXECUTION') == '1')


async def member_submit(ops, channel, params, *, external=False, group=False):
    clustered = external or group
    available = lambda: bool(external_member(ops)) if clustered else enabled(ops, 'member')
    c.require(available(), 'named_execution_unavailable', 403)
    c.exact(params, 'assertion')
    envelope = params['assertion']
    border = getattr(channel, 'protected_peer_binding', None)
    ops._channel(channel, border)
    payload = c.verify(envelope, ops._trust(border), EXTERNAL if external else INTERNAL if group else ASSERTION)
    if clustered:
        c.require(payload['recipient'] == ops.manifest.audience, 'named_audience_mismatch', 403)
    c.require(payload['border'] == border and payload['member'] == ops.identity, 'named_audience_mismatch', 403)
    operation, subject = payload['operation_id'], payload['subject']
    digest = c.sha256(envelope)
    with ops.store.transaction() as db:
        table(db)
        old = db.execute('SELECT * FROM named_read_operation WHERE side=? AND operation_id=?',
                         ('member', operation)).fetchone()
        if old:
            c.require(c.sha256(c.decode(old['assertion'])) == digest and old['result'] is not None,
                      'named_claim_spent', 409)
            return published_member_result(ops, db, old)
        c.require(payload['issued_ms'] <= ops.now() < payload['expires_ms'], 'named_assertion_expired', 403)
        db.execute('INSERT INTO named_read_operation VALUES(?,?,?,NULL,NULL,?,NULL,?,NULL)',
                   ('member', operation, subject, c.encode(envelope), 'received'))

    output, outcome = None, 'refused'
    scope_guard = None
    try:
        args = payload['tool_call']['arguments']
        candidate = await named_catalog(ops, channel, {'arguments': args})
        c.require(candidate['tool_call'] == payload['tool_call'], 'named_catalog_changed', 403)
        local = scope(ops.manifest.cluster_id if group else border['installation_id'], ops.identity['member_id'])
        # The member narrows its own catalog to the exact tuple signed by the
        # issuer, using the same conjunctive matcher as the Border.
        grant = {'subject': {'account': subject}, 'role': 'Viewer', 'effect': 'allow', 'actions': ['diagnose'],
                 'scope': dict(payload['resources'][0], other='none'),
                 'from_ms': payload['issued_ms'], 'until_ms': payload['expires_ms']}
        c.require(permits([grant], subject, [], 'diagnose', local, ops.now()), 'named_scope_refused', 403)
        authorizer = ops.named_peer_authorizer
        peer = ops.identity['member_id']
        original = authorizer.authorize(peer, 'tool', PEER_TOOL, already_trusted=True)
        c.require(original.allowed, 'named_peer_refused', 403)
        audit(ops, 'protected_named_member_admission', payload)

        async def gate(invoke):
            nonlocal scope_guard
            c.require(scope_guard is None, 'named_claim_spent', 409)
            request = {'operation_id': operation, 'assertion_sha256': digest, 'challenge': str(uuid.uuid4())}
            started = time.monotonic()
            if clustered:
                epoch = ops.attachments.contact_epoch()
                c.require(epoch is not None, 'border_transport_unavailable', 503)
                clocks = (ops.journal.monotonic(), ops.journal.wall())
                method = 'execution/named-group-claim' if group else 'execution/named-external-claim'
                signed_proof = await channel.call(method, request)
            else:
                signed_proof = await channel.call('execution/named-claim', request)
            ops._channel(channel, border)
            proof = c.verify(signed_proof, ops._trust(border), CLAIM)
            c.require(all(proof[k] == v for k, v in request.items())
                      and proof['expires_ms'] <= payload['expires_ms'], 'named_claim_mismatch', 403)
            admitted = authorizer.admit(peer, 'tool', PEER_TOOL, original, already_trusted=True)
            c.require(admitted.allowed, 'named_peer_refused', 403)

            def fresh():
                if clustered:
                    ops._channel(channel, border)
                    c.require(ops.attachments.contact_epoch() == epoch, 'border_transport_unavailable', 503)
                c.require(available() and not getattr(channel, '_closed', False)
                          and authorizer.named_read_ceiling(peer, PEER_TOOL)
                          and authorizer.still_authorized(peer, 'tool', PEER_TOOL, admitted, already_trusted=True),
                          'named_peer_refused', 403)
                left = min(proof['expires_ms'] - ops.now(), CLAIM_MS - (time.monotonic() - started) * 1000)
                if clustered:
                    left = min(left, ops.journal.fresh(clocks))
                c.require(left > 0 and ops.now() >= payload['issued_ms'], 'named_claim_expired', 403)
                return left / 1000

            fresh()
            scope_guard = EffectScope('tool', fresh)
            token = CURRENT.set(scope_guard)
            try:
                return await invoke()
            finally:
                scope_guard.active = False
                CURRENT.reset(token)

        output = await native_read(ops, payload, gate)
        c.require(scope_guard and scope_guard.handed_off, 'named_native_handoff_missing', 503)
        outcome = 'succeeded'
    except Exception:
        output = None
        outcome = 'outcome_unknown' if scope_guard and scope_guard.handed_off else 'refused'
    result = ops.signer(RESULT, {'operation_id': operation, 'assertion_sha256': digest, 'outcome': outcome, 'output': output})
    with ops.store.transaction() as db:
        db.execute("UPDATE named_read_operation SET state='result_audit_pending',result=? WHERE side='member' AND operation_id=?",
                   (c.encode(result), operation))
    # A post-effect audit outage cannot discard the original signed result.
    with ops.store.transaction() as db:
        row = db.execute("SELECT * FROM named_read_operation WHERE side='member' AND operation_id=?",
                         (operation,)).fetchone()
        return published_member_result(ops, db, row)


def ack_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS named_read_ack(
        side TEXT NOT NULL, operation_id TEXT NOT NULL, acceptance BLOB NOT NULL, confirmation BLOB,
        PRIMARY KEY(side,operation_id))""")


def ack_payload(assertion, result, border, upstream):
    p = assertion['payload']
    return {'operation_id':p['operation_id'],'result_sha256':c.sha256(result),'assertion_sha256':c.sha256(assertion),
            'member':p['member'],'border':border,'upstream_sha256':upstream}


def check_confirm(confirmation, certificate, ack):
    proof = c.verify(confirmation,certificate,CONFIRM)
    a = ack['payload']
    c.require(proof == {'operation_id':a['operation_id'],'ack_sha256':c.sha256(ack),'result_sha256':a['result_sha256'],
                        'member':a['member']},'named_ack_mismatch',403)


def accept_ack(ops,channel,params):
    clustered = bool(getattr(ops,'manifest',None))
    c.require(external_member(ops) if clustered else enabled(ops,'member'),'named_execution_unavailable',403)
    c.exact(params,'ack')
    ack = params['ack']
    border = ack['payload']['border']
    ops._channel(channel,border)
    proof = c.verify(ack,ops._trust(border),ACK)
    c.require(proof['member']==ops.identity,'named_ack_mismatch',403)
    oid = proof['operation_id']
    with ops.store.transaction() as db:
        table(db)
        ack_table(db)
        row = db.execute("SELECT * FROM named_read_operation WHERE side='member' AND operation_id=?",
                         (oid,)).fetchone()
        c.require(row and row['result'],'named_result_unavailable',404)
        original, signed_result = c.decode(row['assertion']),c.decode(row['result'])
        if clustered:
            c.require(original['payload'].get('recipient')==ops.manifest.audience,'named_ack_mismatch',403)
        else:
            c.require(original['payload']['border']==border,'named_ack_mismatch',403)
        if original['schema'] != EXTERNAL:
            c.require(proof['upstream_sha256'] == c.sha256(original),'named_ack_mismatch',403)
        c.require(ack_payload(original,signed_result,border,proof['upstream_sha256'])==proof,'named_ack_mismatch',403)
        published_member_result(ops, db, row)
        old = db.execute("SELECT * FROM named_read_ack WHERE side='member' AND operation_id=?",(oid,)).fetchone()
        if old:
            c.require(c.decode(old['acceptance'])==ack,'named_ack_conflict',409)
            return c.decode(old['confirmation'])
        confirm = ops.signer(CONFIRM,{'operation_id':oid, 'ack_sha256':c.sha256(ack),'member':ops.identity,
                                     'result_sha256':proof['result_sha256']})
        db.execute('INSERT INTO named_read_ack VALUES(?,?,?,?)',('member',oid,c.encode(ack),c.encode(confirm)))
        return confirm


async def standalone_ack(ops, assertion, result):
    p = assertion['payload']
    oid = p['operation_id']
    with ops.store.transaction() as db:
        ack_table(db)
        row = db.execute("SELECT * FROM named_read_ack WHERE side='border' AND operation_id=?",(oid,)).fetchone()
        if row and row['confirmation']:
            return
        if row:
            ack = c.decode(row['acceptance'])
        else:
            ack = ops.signer(ACK,ack_payload(assertion,result,ops.identity,c.sha256(assertion)))
            db.execute('INSERT INTO named_read_ack VALUES(?,?,?,NULL)',('border',oid,c.encode(ack)))
    reply = await ops._send(p['member']['member_id'],'execution/named-ack',{'ack':ack})
    check_confirm(reply,ops._trust(p['member']),ack)
    with ops.store.transaction() as db:
        db.execute("UPDATE named_read_ack SET confirmation=? WHERE side='border' AND operation_id=?",
                   (c.encode(reply),oid))

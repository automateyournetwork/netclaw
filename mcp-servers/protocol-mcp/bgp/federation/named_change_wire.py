"""One reviewed, conditional RESTCONF leaf change on an enrolled standalone machine."""
import asyncio
import time
import uuid

from . import protected_contract as c
from . import named_change, named_reviews, resource_policy
from .local_accounts import digest as session_hash
from .local_audit_delivery import drain_named
from .named_delegation import enabled
from .protected_owner import private_file

CHANGE = 'netclaw.named.change.v1'
PERMIT = 'netclaw.named.change-permit.v1'
RESULT = 'netclaw.named.change-result.v1'
# Spec 209 FR-023: the member's signed change-record read; the Border holds no ServiceNow token.
CONTROL = 'netclaw.named.change-control.v1'
SCHEMAS = (CHANGE, PERMIT, RESULT, CONTROL)
TERMINAL = ('verified_success','verified_failure','unknown','refused')
TOOL = 'restconf-interface-description'
WINDOW = 60_000
SEND_WINDOW = 5_000
# Largest member/Border clock difference accepted for a change-control read time.
CONTROL_SKEW = 30_000
CONTROL_FIELDS = 'mode number change_type ci_ids approval state from_ms until_ms'


def validate(schema, value):
    if schema == CHANGE:
        c.exact(value, 'operation_id subject revision digest border member plan intent_sha256 issued_ms expires_ms')
        c.validate_binding(value['border'],'border')
        c.validate_binding(value['member'],'member')
        c.uuid_field(value['subject'])
        c.timestamp(value['revision'])
        c.digest_field(value['intent_sha256'])
        c.timestamp(value['issued_ms'])
        c.timestamp(value['expires_ms'])
        plan = named_reviews.frozen(value['plan'])
        from .named_change_adapter import intent_sha256
        c.require(plan == value['plan'] and plan['operation_id'] == value['operation_id'] and
                  plan['tool'] == TOOL and plan['member'] == value['member']['member_id'] and
                  plan['change_ref']['mode'] == 'production' and 'description_change' in plan and
                  value['intent_sha256'] == intent_sha256(plan['description_change']) and
                  value['revision'] > 0 and 0 < value['expires_ms'] - value['issued_ms'] <= WINDOW and
                  value['expires_ms'] <= plan['expires_ms'])
    elif schema == CONTROL:
        c.exact(value, 'operation_id digest assertion_sha256 stage challenge origin ca_roots_sha256 control observed_ms')
        c.digest_field(value['assertion_sha256'])
        c.digest_field(value['ca_roots_sha256'])
        c.uuid_field(value['challenge'])
        c.require(value['stage'] in ('claim','send'))
        c.require(isinstance(value['origin'], str) and 0 < len(value['origin']) <= 256)
        c.timestamp(value['observed_ms'])
        control = value['control']
        c.exact(control, CONTROL_FIELDS)
        c.require(control['mode'] == 'production' and isinstance(control['ci_ids'], list) and len(control['ci_ids']) == 1
                  and all(isinstance(control[k], str) and len(control[k]) <= 64
                          for k in ('number','change_type','approval','state'))
                  and isinstance(control['ci_ids'][0], str) and len(control['ci_ids'][0]) <= 64)
        c.timestamp(control['from_ms'])
        c.timestamp(control['until_ms'])
    elif schema == PERMIT:
        c.exact(value, 'operation_id digest assertion_sha256 stage challenge expires_ms')
        c.digest_field(value['assertion_sha256'])
        c.uuid_field(value['challenge'])
        c.require(value['stage'] in ('claim','send'))
        c.timestamp(value['expires_ms'])
    else:
        c.exact(value, 'operation_id digest assertion_sha256 state evidence_sha256')
        c.digest_field(value['assertion_sha256'])
        c.digest_field(value['evidence_sha256'])
        c.require(value['state'] in TERMINAL)
    c.uuid_field(value['operation_id'])
    c.digest_field(value['digest'])


def available(ops, role):
    return enabled(ops,role) and getattr(ops,'named_state_dir',None) is not None and (
        ops.named_state_dir/'named-servicenow.json').is_file()


def recovery_available(ops, role):
    # The execution opt-in and device credentials govern new effects. An
    # existing private original can be reconciled with no device adapter.
    return (ops.role == role and not getattr(ops,'manifest',None) and not ops.open_lab
            and getattr(ops,'named_state_dir',None) is not None
            and (role != 'border' or getattr(ops,'owner',None) is not None))


def table(db):
    db.execute('''CREATE TABLE IF NOT EXISTS named_change_dispatch(
        side TEXT NOT NULL, rid TEXT NOT NULL, actor_session TEXT, assertion BLOB NOT NULL,
        result BLOB, PRIMARY KEY(side,rid))''')


def get(ops, side, rid):
    with ops.store.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_change_dispatch'").fetchone():
            return None
        return db.execute('SELECT * FROM named_change_dispatch WHERE side=? AND rid=?',(side,rid)).fetchone()


def register(ops, side, assertion, actor_session=None, *, member_certificate=None):
    rid = assertion['payload']['operation_id']
    with ops.store.transaction() as db:
        table(db)
        count = db.execute('SELECT COUNT(*) FROM named_change_dispatch WHERE side=?',(side,)).fetchone()[0]
        c.require(count < 8192, 'named_dispatch_capacity',503)
        added = db.execute('INSERT OR IGNORE INTO named_change_dispatch VALUES(?,?,?,?,NULL)',
                           (side,rid,actor_session,c.encode(assertion))).rowcount == 1
        if added and member_certificate is not None:
            c.require(side=='border' and c.key_id(member_certificate)==assertion['payload']['member']['key_id'],
                      'change_result_mismatch',403)
            db.execute('CREATE TABLE IF NOT EXISTS named_change_original_peer(rid TEXT PRIMARY KEY, certificate TEXT NOT NULL)')
            db.execute('INSERT INTO named_change_original_peer VALUES(?,?)',(rid,member_certificate))
        return added


def save_result(ops, side, packet, signed):
    with ops.store.transaction() as db:
        encoded = c.encode(signed)
        cursor = db.execute('UPDATE named_change_dispatch SET result=? WHERE side=? AND rid=? AND (result IS NULL OR result=?)',
                            (encoded,side,packet['operation_id'],encoded))
        c.require(cursor.rowcount == 1, 'change_result_conflict',409)


def audit(ops, event, packet, **metadata):
    record = {'principal':{'issuer':'local','subject':packet['subject'],'roles':['operator'],'display_name':'Named operator'},
              'operation_id':packet['operation_id'],'action':'execute','member':packet['member'],
              'review_digest':packet['digest'],'tool':TOOL,**metadata}
    if packet.get('group'):
        group = packet['group']
        record['cluster'] = {k:group[k] for k in ('cluster_id','generation')}
        record['authority_epoch'] = group['authority_epoch']
    receipt = ops.audit_writer(event, record)
    c.require(isinstance(receipt,str) and receipt,'audit_unavailable',503)
    return receipt


def actor_decision(ops, hashed, packet):
    decision = ops.owner.local.resource_decision_hash(hashed,'execute',packet['plan']['resources'])
    c.require(decision['allowed'] and decision['subject'] == packet['subject'],'change_refused',403)
    return decision


async def start(ops, cookie, request):
    c.require(available(ops,'border'),'method_refused',404)
    c.exact(request,'action review_id revision digest')
    rid, expected = request['review_id'],request['digest']
    c.uuid_field(rid)
    c.digest_field(expected)
    c.require(type(request['revision']) is int,'invalid_review_revision')
    local = ops.owner.local
    state = await asyncio.to_thread(local.named_review,cookie,{'action':'status','review_id':rid})
    principal = await asyncio.to_thread(ops.owner.session,cookie)
    subject = principal['principal']['subject']
    c.require(state['requester'] == subject and state['digest'] == expected and
              state['revision'] == request['revision'],'change_refused',403)
    if get(ops,'border',rid):
        return await status(ops,cookie,rid)
    c.require(state['state'] == 'approved','change_unapproved',409)
    ref = await asyncio.to_thread(local.named_catalog_ref,rid)
    plan, intent = await asyncio.to_thread(local.catalog_plan_hash,ref['session_hash'],ref['plan_id'],
                                          ref['client_nonce'],include_intent=True)
    plan = named_reviews.frozen(plan)
    c.require(ref['subject'] == subject and plan['operation_id'] == rid and plan['tool'] == TOOL,'change_refused',403)
    await asyncio.to_thread(local.named_catalog_ref,rid,expected_digest=expected,current_plan=plan)
    decision = await asyncio.to_thread(local.resource_decision,cookie,'execute',plan['resources'])
    c.require(decision['allowed'] and decision['subject'] == subject,'change_refused',403)
    member = ops.named_change_binding(plan['member'])
    member_certificate = ops._trust(member)
    now = ops.now()
    packet = {'operation_id':rid,'subject':subject,'revision':state['revision'],'digest':expected,'border':ops.identity,
              'member':member,'plan':plan,'intent_sha256':intent,'issued_ms':now,
              'expires_ms':min(now+WINDOW, plan['expires_ms'],decision['expires_ms'])}
    signed = ops.signer(CHANGE,packet)
    # Confirm the approved decision in independent GAIT before any dispatch.
    await asyncio.to_thread(drain_named,ops.owner)
    if register(ops,'border',signed,session_hash(cookie),member_certificate=member_certificate):
        try:
            audit(ops,'protected_named_change_dispatch',packet)
            reply = await ops._send(plan['member'],'execution/named-change',{'assertion':signed})
            await asyncio.to_thread(settle,ops,signed,reply)
        except Exception:
            # The original is recoverable from the member. Never resubmit on an ambiguous send.
            pass
    return await status(ops,cookie,rid)


def pending_result(ops, rid, verified=None):
    with ops.store.transaction() as db:
        table(db)
        db.execute('''CREATE TABLE IF NOT EXISTS named_change_border_pending(
            rid TEXT PRIMARY KEY, assertion_sha256 TEXT NOT NULL, certificate TEXT NOT NULL, signature BLOB NOT NULL)''')
        if verified:
            db.execute('INSERT OR IGNORE INTO named_change_border_pending VALUES(?,?,?,?)',(rid,*verified))
        row = db.execute('SELECT assertion_sha256,certificate,signature FROM named_change_border_pending WHERE rid=?',
                         (rid,)).fetchone()
        if verified:
            c.require(tuple(row)==verified,'change_result_conflict',409)
        return tuple(row) if row else None


def _verify_result(assertion, signed, certificate):
    packet = assertion['payload']
    c.require(c.key_id(certificate)==packet['member']['key_id'],'change_result_mismatch',403)
    proof = c.verify(signed,certificate,RESULT)
    c.require(proof['operation_id']==packet['operation_id'] and proof['digest']==packet['digest'] and
              proof['assertion_sha256']==c.sha256(assertion),'change_result_mismatch',403)
    return proof


def _publish_pending(ops, assertion, pending):
    packet = assertion['payload']
    assertion_hash, certificate, signature = pending
    c.require(assertion_hash==c.sha256(assertion),'change_result_conflict',409)
    signed = c.decode(signature)
    proof = _verify_result(assertion,signed,certificate)
    ensure_result_audited(ops,packet['operation_id'],signed,lambda: audit(
        ops,'protected_named_change_result',packet,outcome=proof['state'],evidence_sha256=proof['evidence_sha256']))
    ops.owner.local.named_effect_state(packet['operation_id'],packet['digest'],packet['plan']['member'],
                                      proof['state'],proof['evidence_sha256'])
    save_result(ops,'border',packet,signed)


def settle(ops, assertion, signed):
    packet = assertion['payload']
    with ops.store.connection() as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_change_original_peer'").fetchone()
        original = db.execute('SELECT certificate FROM named_change_original_peer WHERE rid=?',
                              (packet['operation_id'],)).fetchone() if exists else None
    # An already-received historical result is evidence, independent of a later
    # enrollment withdrawal. Every new effect still requires fresh enrollment.
    certificate = original[0] if original else ops._trust(packet['member'])
    _verify_result(assertion,signed,certificate)
    record = get(ops,'border',packet['operation_id'])
    c.require(record and c.decode(record['assertion'])==assertion,'change_result_mismatch',403)
    if record['result'] is not None:
        c.require(c.decode(record['result'])==signed,'change_result_conflict',409)
        return
    # The exact verified machine signature survives even if the peer disappears
    # before the Border GAIT sink comes back. Pending evidence is private.
    pending = pending_result(ops,packet['operation_id'],(c.sha256(assertion),certificate,c.encode(signed)))
    _publish_pending(ops,assertion,pending)


async def status(ops, cookie, rid):
    c.require(recovery_available(ops,'border'),'method_refused',404)
    c.uuid_field(rid)
    view = await asyncio.to_thread(ops.owner.local.named_review,cookie,{'action':'status','review_id':rid})
    row = get(ops,'border',rid)
    c.require(row is not None,'change_not_found',404)
    assertion = c.decode(row['assertion'])
    packet = assertion['payload']
    c.require(assertion['schema']==CHANGE and packet['border']==ops.identity and
              packet['operation_id']==rid and packet['digest']==view['digest'],'change_not_found',404)
    if row['result'] is None:
        try:
            pending = pending_result(ops,rid)
            if pending:
                await asyncio.to_thread(_publish_pending,ops,assertion,pending)
            else:
                member = packet['member']
                peer = ops.named_change_result_channel(member['member_id'])
                def current_peer():
                    c.require(ops.named_change_binding(member['member_id'])==member and
                              ops.named_change_result_channel(member['member_id']) is peer and
                              not getattr(peer,'_closed',False),'change_peer_changed',403)
                    ops._channel(peer,member)
                current_peer()
                reply = await ops._send(member['member_id'],'execution/named-change-result',
                                        {'operation_id':rid,'assertion_sha256':c.sha256(assertion)})
                current_peer()
                await asyncio.to_thread(settle,ops,assertion,reply)
            row = get(ops,'border',rid)
        except Exception:
            pass
    current = await asyncio.to_thread(ops.owner.local.named_review,cookie,{'action':'status','review_id':rid})
    c.require(current['digest'] == packet['digest'], 'change_not_found', 404)
    if row['result'] is not None:
        result = c.decode(row['result'])['payload']
        return {'review_id':rid,'state':result['state'],'evidence_sha256':result['evidence_sha256']}
    return {'review_id':rid,'state':'unknown'}


def border_servicenow(state_dir):
    """The Border's credential-free ServiceNow binding: only the origin the member must read from."""
    from . import resource_catalog
    cfg = c.decode(private_file(state_dir/'named-servicenow.json', 8192))
    c.require(isinstance(cfg, dict) and not set(cfg) & resource_catalog.SECRET_FIELDS,
              'integration_secret_on_border', 503)
    c.exact(cfg, 'origin')
    resource_catalog._origin(cfg['origin'])
    return cfg['origin']


def verified_control(state_dir, request, packet, certificate, now):
    """Verify the member-signed change control against the permit request and this Border's origin."""
    c.require(c.key_id(certificate) == packet['member']['key_id'], 'change_control_mismatch', 403)
    proof = c.verify(request['control'], certificate, CONTROL)
    c.require(proof['operation_id'] == packet['operation_id'] and proof['digest'] == packet['digest'] and
              proof['assertion_sha256'] == request['assertion_sha256'] and proof['stage'] == request['stage'] and
              proof['challenge'] == request['challenge'], 'change_control_mismatch', 403)
    c.require(proof['origin'] == border_servicenow(state_dir), 'change_control_origin', 403)
    c.require(abs(now - proof['observed_ms']) <= CONTROL_SKEW, 'change_control_stale', 403)
    return proof['control']


def origin_permit(ops, channel, request):
    c.require(available(ops,'border'),'method_refused',404)
    c.exact(request,'operation_id assertion_sha256 stage challenge observation control')
    rid, stage = request['operation_id'],request['stage']
    c.uuid_field(rid)
    c.uuid_field(request['challenge'])
    c.require(stage in ('claim','send'),'invalid_change_stage')
    row = get(ops,'border',rid)
    c.require(row is not None and row['result'] is None,'change_unavailable',403)
    assertion = c.decode(row['assertion'])
    packet = c.verify(assertion,ops._trust(ops.identity),CHANGE)
    ops._channel(channel,packet['member'])
    c.require(request['assertion_sha256'] == c.sha256(assertion) and packet['issued_ms'] <= ops.now() < packet['expires_ms'],
              'change_expired',403)
    decision = actor_decision(ops,row['actor_session'],packet)
    observed = request['observation']
    c.exact(observed,'baseline_sha256 rollback_sha256')
    c.require(all(observed[key] == packet['plan'][key] for key in observed),'change_baseline_changed',409)
    local, member = ops.owner.local,packet['member']['member_id']
    control = verified_control(ops.named_state_dir, request, packet, ops._trust(packet['member']), ops.now())
    checks = {'read_change':lambda ref:control,
              'observe_artifacts':lambda plan:observed,'clock_ms':ops.now,'executing_session':row['actor_session']}
    drain_named(ops.owner)
    if stage == 'claim':
        deadline = named_change.claim_change(local,rid,packet['digest'],member,**checks)['expires_ms']
    else:
        deadline = named_change.mark_change_send(local,rid,packet['digest'],member,c.sha256(observed),**checks)
    now = ops.now()
    expires = min(now+SEND_WINDOW, deadline, packet['expires_ms'], decision['expires_ms'])
    c.require(expires>now,'change_expired',409)
    return ops.signer(PERMIT,{'operation_id':rid,'digest':packet['digest'],'assertion_sha256':c.sha256(assertion),
                              'stage':stage,'challenge':request['challenge'],'expires_ms':expires})


def member_policy(ops,packet,resources):
    policy = c.decode(private_file(ops.named_state_dir/'named-change-policy.json',60*1024))
    c.exact(policy,'schema border bindings')
    c.require(type(policy['schema']) is int and policy['schema'] == 1 and policy['border'] == packet['border'] and
              resources == packet['plan']['resources'] and resource_policy.machine_permits(
                  policy['bindings'],packet['subject'],'execute',resources,ops.now()),'member_change_refused',403)


def member_result(ops, channel, request):
    c.require(recovery_available(ops,'member'),'method_refused',404)
    c.exact(request,'operation_id assertion_sha256')
    c.uuid_field(request['operation_id'])
    c.digest_field(request['assertion_sha256'])
    border = getattr(channel,'protected_peer_binding',None)
    ops._channel(channel,border)
    row = get(ops,'member',request['operation_id'])
    c.require(row and row['result'] is not None,'change_not_found',404)
    assertion = c.decode(row['assertion'])
    packet = assertion['payload']
    c.require(assertion['schema']==CHANGE and packet['member']==ops.identity and packet['border']==border
              and packet['operation_id']==request['operation_id'] and request['assertion_sha256']==c.sha256(assertion),
              'change_not_found',404)
    c.verify(assertion,ops._trust(border),CHANGE)
    result = c.decode(row['result'])
    _verify_result(assertion,result,ops._trust(ops.identity))
    publish_member_result(ops,packet,result)
    ops._channel(channel,border)
    return result


def publish_member_result(ops,packet,result):
    # Save the exact machine signature before a post-effect GAIT call. A status
    # query can retry audit delivery after a crash without repeating the device PUT.
    def record():
        proof = result['payload']
        return audit(ops, 'protected_named_change_result', packet, outcome=proof['state'],
                     evidence_sha256=proof['evidence_sha256'])
    ensure_result_audited(ops, packet['operation_id'], result, record)


def ensure_result_audited(ops, rid, result, record):
    """Publish a saved original only after its exact digest has an audit receipt."""
    with ops.store.transaction() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS named_change_result_audit(
            rid TEXT PRIMARY KEY, result_sha256 TEXT NOT NULL, audit_ref TEXT NOT NULL)''')
        digest = c.sha256(result)
        existing = db.execute('SELECT result_sha256 FROM named_change_result_audit WHERE rid=?',(rid,)).fetchone()
        if existing:
            c.require(existing[0] == digest, 'change_result_conflict',409)
            return
        ref = record()
        db.execute('INSERT INTO named_change_result_audit VALUES(?,?,?)',(rid,digest,ref))


async def member_apply(ops, channel, request, *, clustered=False):
    from .named_change_adapter import MemberChange, read_current_cr_bound
    if clustered:
        from .ha import named_change as group
    else:
        group = None
    enabled_member = lambda: group.available(ops,'member') if group else available(ops,'member')
    c.require(enabled_member(),'method_refused',404)
    c.exact(request,'assertion')
    assertion = request['assertion']
    border = getattr(channel,'protected_peer_binding',None)
    ops._channel(channel,border)
    packet = c.verify(assertion,ops._trust(border),group.CHANGE if group else CHANGE)
    if group:
        group.check_attachment(ops, channel, packet)
    rid, plan = packet['operation_id'], packet['plan']
    c.require(packet['member'] == ops.identity and packet['border'] == border,'change_audience_mismatch',403)
    dg = c.sha256(assertion)
    lookup = {'operation_id':rid,'assertion_sha256':dg}
    if not register(ops,'member',assertion):
        return group.member_result(ops,channel,lookup) if group else member_result(ops,channel,lookup)
    possibly_sent = False
    try:
        def current():
            ops._channel(channel,border)
            if group:
                group.check_attachment(ops, channel, packet)
            c.require(enabled_member() and packet['issued_ms'] <= ops.now() < packet['expires_ms'],
                      'change_expired',403)
        policy = group.member_policy if group else member_policy
        current()
        policy(ops,packet,plan['resources'])
        adapter = await asyncio.to_thread(MemberChange,ops.named_state_dir,plan,packet['intent_sha256'])
        async def gate(stage, observation):
            nonlocal possibly_sent
            current()
            actual = await asyncio.to_thread(lambda:adapter.resources)
            policy(ops,packet,actual)
            ref = plan['change_ref']
            control, servicenow = await asyncio.to_thread(read_current_cr_bound,ops.named_state_dir,ref)
            now = ops.now()
            c.require(control.get('mode') == 'production' and control.get('state') in ('-1','implement') and
                      control.get('approval') == 'approved' and control.get('number') == ref['number'] and
                      control.get('change_type') == ref['change_type'] and sorted(control['ci_ids']) == sorted(ref['ci_ids'])
                      and control['from_ms'] <= now < control['until_ms'],'member_change_unapproved',403)
            challenge = str(uuid.uuid4())
            start = time.monotonic()
            if group:
                clocks = (ops.journal.monotonic(), ops.journal.wall())
                epoch = ops.attachments.contact_epoch()
                c.require(epoch is not None, 'border_transport_unavailable',503)
            if stage == 'send':
                # A lost send permit reply may follow the origin's irreversible marker.
                possibly_sent = True
            method = 'execution/named-group-change-permit' if group else 'execution/named-change-permit'
            # The Border holds no ServiceNow token: it admits on this member-signed read (FR-023).
            signed_control = ops.signer(CONTROL, {'operation_id':rid,'digest':packet['digest'],'assertion_sha256':dg,
                                                  'stage':stage,'challenge':challenge,**servicenow,
                                                  'control':control,'observed_ms':ops.now()})
            proof = await channel.call(method, dict(lookup,stage=stage,challenge=challenge,observation=observation,
                                                    control=signed_control))
            verdict = c.verify(proof,ops._trust(border),group.PERMIT if group else PERMIT)
            if group:
                c.require(verdict['group'] == packet['group'], 'change_group_mismatch',403)
            c.require(verdict['challenge'] == challenge and verdict['operation_id'] == rid and verdict['digest'] == packet['digest']
                      and verdict['assertion_sha256'] == dg and verdict['stage'] == stage and
                      ops.now() < min(control['until_ms'],verdict['expires_ms'],packet['expires_ms']) and
                      (time.monotonic()-start)*1000 < SEND_WINDOW, 'change_permit_expired',403)
            current()
            policy(ops,packet,actual)
            if group:
                c.require(ops.attachments.contact_epoch() == epoch and ops.journal.fresh(clocks) > 0 and
                          ops.now() < verdict['expires_ms'], 'change_contact_expired',403)
        hashes = await asyncio.to_thread(adapter.observe)
        await gate('claim',hashes)
        audit(ops,'protected_named_change_member',packet)
        result = await adapter.execute(lambda observed:gate('send',observed))
        state, evidence = result['outcome'],result['evidence_sha256']
        c.require(possibly_sent and state in ('verified_success','verified_failure','unknown'))
        c.digest_field(evidence)
    except Exception:
        state = 'unknown' if possibly_sent else 'refused'
        evidence = c.sha256(['netclaw.named.change.failure.v1',dg,state])
    result_data = {'operation_id':rid,'digest':packet['digest'],'assertion_sha256':dg,
                   'state':state,'evidence_sha256':evidence}
    if group:
        result_data['group'] = packet['group']
    result = ops.signer(group.RESULT if group else RESULT, result_data)
    save_result(ops,'member',packet,result)
    publish_member_result(ops,packet,result)
    return result

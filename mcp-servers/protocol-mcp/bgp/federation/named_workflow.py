"""Standalone named workflow with two declared IPv4 subnet calculations."""
import uuid

from . import named_delegation as diagnostic
from . import named_reviews as audit
from . import protected_contract as c

NAME = 'paired-ipv4-subnets-v1'
LIFETIME_MS = 60_000


def resources(border, steps):
    direct = [diagnostic.scope(border, step['member_id'])[0] for step in steps]
    return direct + [dict(item, workflow=[NAME]) for item in direct]


def tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS named_workflow (
        id TEXT PRIMARY KEY, subject TEXT NOT NULL, nonce TEXT NOT NULL, digest TEXT NOT NULL,
        steps BLOB NOT NULL, session_hash TEXT NOT NULL, expires_ms INTEGER NOT NULL,
        state TEXT NOT NULL, UNIQUE(subject,nonce))''')
    db.execute('''CREATE TABLE IF NOT EXISTS named_workflow_child (
        parent TEXT NOT NULL REFERENCES named_workflow(id), ordinal INTEGER NOT NULL,
        nonce TEXT NOT NULL UNIQUE, catalog_digest TEXT, state TEXT NOT NULL,
        PRIMARY KEY(parent,ordinal))''')


def input_steps(request):
    c.exact(request, 'action workflow client_nonce steps')
    c.require(request['workflow'] == NAME and isinstance(request['steps'], list)
              and len(request['steps']) == 2, 'invalid_workflow')
    for step in request['steps']:
        c.exact(step, 'member_id cidr')
        c.ident(step['member_id'])
        c.validate_tool_arguments(diagnostic.TOOL, {'cidr':step['cidr']})
    c.require(request['steps'][0] != request['steps'][1], 'invalid_workflow')
    return request['steps']


def admission(ops, auth, subject, steps):
    units = resources(ops.identity['installation_id'], steps)
    current = diagnostic.decision(ops, auth['session_hash'], units)
    c.require(current['subject'] == subject, 'foreign_owner_context',403)
    return current


def child_record(db, nonce):
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='named_workflow_child' AND type='table'").fetchone():
        return None
    return db.execute('''SELECT w.*, s.catalog_digest,s.ordinal,s.state AS child_state FROM named_workflow w
                        JOIN named_workflow_child s ON w.id=s.parent WHERE s.nonce=?''',(nonce,)).fetchone()


def reference(row):
    return {'workflow':NAME,'parent':row['id'],'ordinal':row['ordinal'],'plan_sha256':row['digest'],
            'catalog_sha256':row['catalog_digest'],'expires_ms':row['expires_ms']}


def validate_reference(ref, packet):
    c.exact(ref, 'workflow parent ordinal plan_sha256 catalog_sha256 expires_ms')
    c.uuid_field(ref['parent'])
    c.digest_field(ref['plan_sha256'])
    c.timestamp(ref['expires_ms'])
    c.require(ref['workflow'] == NAME and type(ref['ordinal']) is int and ref['ordinal'] in (0,1) and
              ref['parent'] != packet['operation_id'] and packet['expires_ms'] <= ref['expires_ms'] and
              ref['catalog_sha256'] == c.sha256({'member':packet['member'],'tool_call':packet['tool_call']}),
              'workflow_changed',403)


def child_constraints(db, nonce, session, packet, now):
    """Checked inside the original child claim on the same protected-store transaction."""
    row = child_record(db,nonce)
    if not row:
        c.require('workflow' not in packet,'workflow_changed',403)
        return None
    c.require(packet.get('workflow') == reference(row), 'workflow_changed',403)
    steps = c.decode(row['steps'])
    step = steps[row['ordinal']]
    call = packet['tool_call']
    c.require(row['subject'] == packet['subject'] and row['session_hash'] == session and
              row['state'] == 'running' and row['child_state'] == 'claimed' and now < row['expires_ms'] and
              packet['member']['member_id'] == step['member_id'] and call['arguments'] == {'cidr':step['cidr']} and
              row['catalog_digest'] == c.sha256({'member':packet['member'],'tool_call':call}), 'workflow_changed',403)
    return resources(packet['border']['installation_id'], steps), row['expires_ms']


def event(ops, row, outcome, revision, children=None):
    steps = c.decode(row['steps'])
    units = resources(ops.identity['installation_id'],steps)
    def write(tx):
        milestone = audit.PREFIX + 'workflows/' + row['id'] + '/' + outcome
        if outcome != 'status_read' and tx.get(milestone) is not None:
            return
        head = audit.audit_head(tx)
        audit.append_payload(tx, {'audience':tx.audience,'sequence':head['sequence']+1,'previous':head['hash'],
            'actor':row['subject'],'requester':row['subject'],'approver':None,'at_ms':tx.now,
            'resources':units,'review_id':row['id'],'revision':revision,'action':'diagnose',
            'targets':[s['member_id'] for s in steps],'summary':NAME,'change_ref':None,
            'event':'workflow_'+outcome,'state':outcome,'digest':row['digest'],
            'children':children or []})
        if outcome != 'status_read':
            tx.put(milestone, {'sequence':head['sequence']+1})
    ops.owner.local._named_tx(None, 'workflow-event', {}, write)


def reserve(ops, subject, auth, nonce, steps):
    digest = c.sha256([NAME,steps])
    with ops.store.transaction() as db:
        tables(db)
        row = db.execute('SELECT * FROM named_workflow WHERE subject=? AND nonce=?',(subject,nonce)).fetchone()
        if row:
            c.require(row['digest'] == digest,'client_nonce_conflict',409)
            return row, False
        active = db.execute("SELECT count(*) FROM named_workflow WHERE subject=? AND state='running' AND expires_ms>?",
                            (subject,ops.now())).fetchone()[0]
        c.require(active < 16,'workflow_capacity',429)
        parent = str(uuid.uuid4())
        db.execute('INSERT INTO named_workflow VALUES(?,?,?,?,?,?,?,?)',
                   (parent,subject,nonce,digest,c.encode(steps),auth['session_hash'],ops.now()+LIFETIME_MS,'running'))
        for ordinal in range(2):
            db.execute('INSERT INTO named_workflow_child VALUES(?,?,?,NULL,?)',
                       (parent,ordinal,str(uuid.uuid4()),'not_started'))
        return db.execute('SELECT * FROM named_workflow WHERE id=?',(parent,)).fetchone(), True


def children(ops, parent):
    with ops.store.connection() as db:
        return db.execute('SELECT * FROM named_workflow_child WHERE parent=? ORDER BY ordinal',(parent,)).fetchall()


def finish(ops, parent, state):
    with ops.store.transaction() as db:
        db.execute("UPDATE named_workflow SET state=? WHERE id=? AND state='running'",(state,parent))


def has_original(ops, subject):
    if ops.role != 'border' or ops.open_lab or hasattr(ops, 'manifest'):
        return False
    with ops.store.connection() as db:
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='named_workflow'").fetchone():
            return False
        return db.execute('SELECT 1 FROM named_workflow WHERE subject=? LIMIT 1', (subject,)).fetchone() is not None


async def status(ops, auth, subject, nonce, *, reconcile):
    with ops.store.connection() as db:
        row = db.execute('SELECT * FROM named_workflow WHERE subject=? AND nonce=?',(subject,nonce)).fetchone()
    c.require(row,'operation_not_found',404)
    steps = c.decode(row['steps'])
    current = admission(ops,auth,subject,steps)
    output = []
    saved = children(ops,row['id'])
    c.require(all(child['catalog_digest'] for child in saved), 'workflow_unavailable',404)
    for child in saved:
        value = {'ordinal':child['ordinal'],'state':child['state']}
        if child['state'] != 'not_started':
            try:
                original = await diagnostic.read_status(ops,{'auth_context':auth,'client_nonce':child['nonce']},
                                                        reconcile=reconcile)
                value.update(state=original['state'],operation_id=original['operation_id'],output=original['output'])
            except c.ProtectedError as exc:
                if exc.code != 'operation_not_found':
                    raise
                value['state'] = 'outcome_unknown'
        output.append(value)
    state = row['state'] if row['state'] != 'running' else 'outcome_unknown'
    if all(step['state'] == 'succeeded' for step in output):
        state = 'succeeded'
    elif row['state'] == 'outcome_unknown' and any(step['state'] == 'not_started' for step in output) and all(
            step['state'] != 'outcome_unknown' for step in output):
        state = 'stopped'
    ids = [v['operation_id'] for v in output if 'operation_id' in v]
    # A lost final audit append is retried only as a receipt. Child calls stay spent.
    if row['state'] != 'running':
        event(ops,row,row['state'],current['revision'],ids)
    event(ops,row,'status_read',current['revision'],ids)
    admission(ops,auth,subject,steps)
    return {'workflow':NAME,'operation_id':row['id'],'client_nonce':nonce,'state':state,'children':output}


async def handle(ops, auth, request):
    active = diagnostic.enabled(ops, 'border')
    c.require(active or request['action'] == 'workflow_status' and ops.role == 'border' and not ops.open_lab
              and not hasattr(ops, 'manifest'), 'method_refused', 404)
    c.ident(request.get('client_nonce'))
    nonce = request['client_nonce']
    with ops._owner(auth) as actor:
        subject = actor['subject']
    if request['action'] == 'workflow_status':
        c.exact(request,'action client_nonce')
        c.require(has_original(ops, subject), 'operation_not_found', 404)
        return await status(ops,auth,subject,nonce,reconcile=True)
    c.require(request['action'] == 'workflow','invalid_workflow')
    steps = input_steps(request)
    border = ops.identity['installation_id']
    def unclassified(operation):
        ops.owner.local.named_diagnostic_event(subject,operation,[{'border':[border]}],'unclassified',
                                               c.sha256([NAME,steps]),0,'refused')
    try:
        first = admission(ops,auth,subject,steps)
    except c.ProtectedError:
        unclassified(str(uuid.uuid4()))
        raise
    row, owned = reserve(ops,subject,auth,nonce,steps)
    if not owned:
        return await status(ops,auth,subject,nonce,reconcile=False)

    revision, claimed, classified, outcome, ids = first['revision'], False, False, 'refused', []
    try:
        revision = admission(ops,auth,subject,steps)['revision']
        # Resolve both member ceilings and frozen profiles before spending either child.
        catalog = []
        for step in steps:
            resolved = await diagnostic.resolve_catalog(ops,step['member_id'],{'cidr':step['cidr']},workflow=NAME)
            catalog.append(c.sha256(resolved))
        with ops.store.transaction() as db:
            for ordinal, digest in enumerate(catalog):
                db.execute('UPDATE named_workflow_child SET catalog_digest=? WHERE parent=? AND ordinal=?',
                           (digest,row['id'],ordinal))
        classified = True
        event(ops,row,'admitted',revision)
        for child in children(ops,row['id']):
            ordinal = child['ordinal']
            step = steps[ordinal]
            admission(ops,auth,subject,steps)
            c.require(ops.now() < row['expires_ms'], 'workflow_expired',403)
            with ops.store.transaction() as db:
                changed = db.execute("""UPDATE named_workflow_child SET state='claimed'
                                        WHERE parent=? AND ordinal=? AND state='not_started'""",
                                     (row['id'],ordinal)).rowcount
                c.require(changed==1,'workflow_child_claimed',409)
            claimed = True
            result = await ops.named_read({'auth_context':auth,'member_id':step['member_id'],
                                           'client_nonce':child['nonce'],'tool':diagnostic.TOOL,
                                           'arguments':{'cidr':step['cidr']}})
            ids.append(result['operation_id'])
            outcome = result['state']
            with ops.store.transaction() as db:
                db.execute('UPDATE named_workflow_child SET state=? WHERE parent=? AND ordinal=?',
                           (outcome,row['id'],ordinal))
            claimed = False
            if outcome != 'succeeded':
                break
            # A refusal between children must never inherit the first child's success.
            outcome = 'succeeded' if ordinal == 1 else 'refused'
    except BaseException:
        outcome = 'outcome_unknown' if claimed else 'refused'
        finish(ops,row['id'],outcome)
        if classified:
            event(ops,row,outcome,revision,ids)
        else:
            unclassified(row['id'])
        raise
    finish(ops,row['id'],outcome)
    event(ops,row,outcome,revision,ids)
    return await status(ops,auth,subject,nonce,reconcile=False)

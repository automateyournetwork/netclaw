"""Typed workflow mapping and a durable, host-only change-control adapter.

The MCP and HUD cannot pass an Admission or an invocation callback. Production
hosts must obtain fresh, independently reviewed authority through their existing
change boundary. No live sender, endpoint selection or credential storage here.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import re
import sqlite3

from .assessment import assess
from .evidence import Evidence, MAX_AGE
from .policy import resolve
from .schema import (Error, decode, digest, encode, fields, fingerprint, ident, integer,
                     literal, require, safe, sequence, text, typed)
from .service import check_type, proposal_digest

ACTIONS = ('execute', 'service_request', 'change_request', 'verify')


def _destination(name):
    parts = ident(name).split('.')
    require(len(parts) <= 4 and all(re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,39}', p)
                                   and p not in ('constructor', 'prototype') for p in parts), 'invalid_mapping')
    return parts


def normalize_schema(raw):
    """Supported JSON Schema subset. Reject constraints that cannot be enforced."""
    fields(raw, 'type properties additionalProperties', 'required $id $schema title description')
    require(raw['type'] == 'object' and raw['additionalProperties'] is False
            and isinstance(raw['properties'], dict) and 0 < len(raw['properties']) <= 48, 'unsupported_schema')
    required = sequence(raw.get('required', []),48)
    require(all(isinstance(k,str) and k in raw['properties'] for k in required), 'invalid_required')
    result = {}
    for key, rule in raw['properties'].items():
        require(len(_destination(key)) == 1, 'unsupported_schema')
        fields(rule, 'type', 'enum default description title')
        require(rule['type'] in ('integer','string','boolean'), 'unsupported_schema')
        spec = {'type': 'text' if rule['type']=='string' else rule['type'], 'required': key in required}
        if 'enum' in rule:
            choices = [typed(v,spec) for v in sequence(rule['enum'],64,1)]
            spec.update(type='enum',choices=choices)
        if 'default' in rule:
            spec['default'] = typed(rule['default'],spec)
        result[key] = spec
    return safe(result)


def discover_schema(provider, workflow, version, authorize, fetch):
    """Caller binds the read-only integration, time and budget. Discovery cannot activate a binding."""
    args = tuple(ident(x) for x in (provider, workflow, version))
    require(authorize(*args) is True, 'schema_denied')
    try:
        data = fetch(*args)
    except Exception:
        raise Error('schema_unavailable') from None
    require(authorize(*args) is True, 'schema_denied')
    fields(data,'id version schema')
    require(data['id']==workflow and data['version']==version, 'schema_mismatch')
    return normalize_schema(data['schema'])


def check_binding(binding, sources):
    fields(safe(binding), 'id version provider action schema map')
    for key in ('id','provider','version'):
        ident(binding[key])
    require(binding['action'] in ACTIONS, 'unsupported_action')
    schema, mapping = binding['schema'], binding['map']
    require(isinstance(schema,dict) and isinstance(mapping,dict) and 0 < len(schema) <= 48
            and set(mapping) <= set(schema), 'invalid_mapping')
    for key, spec in schema.items():
        _destination(key)
        require(not any(k.startswith(key+'.') for k in schema), 'overlapping_mapping')
        fields(spec,'type','choices required default min max')
        check_type(spec)
        if key not in mapping:
            require('default' in spec or not spec.get('required'), 'missing_mapping')
        elif isinstance(mapping[key], dict):
            literal(fields(mapping[key],'fixed')['fixed'])
            typed(mapping[key]['fixed'],spec)
        else:
            require(ident(mapping[key]) in sources, 'unknown_variable')


def map_inputs(binding, values):
    """Build structured data only. Reject incomplete mandatory parameters."""
    result = {}
    for key, spec in binding['schema'].items():
        ref = binding['map'].get(key)
        value = ref['fixed'] if isinstance(ref,dict) else values.get(ref,spec.get('default'))
        if value is None:
            require(not spec.get('required'), 'missing_workflow_input')
            continue
        path = _destination(key)
        node = result
        for part in path[:-1]:
            node = node.setdefault(part,{})
        node[path[-1]] = typed(value,spec)
    return {**{k:binding[k] for k in ('provider','id','version','action')},
            'binding': fingerprint(binding), 'inputs': safe(result)}


@dataclass(frozen=True)
class Admission:
    """Output of a trusted, current approval and change check. Never parse this from client input."""
    operation: str
    requester: str
    approver: str
    proposal: str
    tenant: str
    resource: str
    action: str
    binding: str
    change: str
    from_ms: int
    until_ms: int
    gateway: str | None = None


class Handoff:
    """Use a dedicated installation-private SQLite connection and a trusted existing adapter."""

    def __init__(self, db, actor, authorize, admission, regenerate, invoke, clock):
        self.db, self.actor, self.authorize = db, actor, authorize
        self.admission, self.regenerate, self.invoke, self.clock = admission, regenerate, invoke, clock
        db.execute('''CREATE TABLE IF NOT EXISTS baseline_receipts (
                   operation TEXT PRIMARY KEY, actor TEXT, tenant TEXT, target TEXT, action TEXT,
                   binding TEXT, proposal TEXT, admission TEXT, state TEXT, receipt BLOB)''')
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS baseline_uncertain
                   ON baseline_receipts(tenant,target) WHERE state IN ('unknown','submitted','running')""")

    def _permit(self, action, tenant, target, binding):
        require(self.authorize(self.actor,action,tenant,target,binding) is True, 'workflow_denied')

    def _preflight(self, action):
        grant = self.admission()
        require(isinstance(grant,Admission) and grant.action == action and action in ACTIONS
                and grant.requester == self.actor and grant.approver != grant.requester, 'approval_required')
        ident(grant.operation)
        text(ident(grant.requester))
        text(ident(grant.approver))
        require(isinstance(grant.change, str) and re.fullmatch(r'CHG[0-9]{3,20}', grant.change), 'change_required')
        self._permit(action,grant.tenant,grant.resource,grant.binding)
        proposal = self.regenerate()
        require(proposal.get('validated') is True and proposal.get('state')=='validated_proposal'
                and proposal.get('workflow') and proposal['validation']['satisfied']
                and proposal['digest']==digest(grant.proposal)==proposal_digest(proposal)
                and proposal['tenant']==grant.tenant and proposal['resource']==grant.resource
                and proposal['workflow']['binding']==digest(grant.binding)
                and proposal['workflow']['action']==action, 'proposal_changed')
        self._permit(action,grant.tenant,grant.resource,grant.binding)
        require(integer(grant.from_ms) <= integer(self.clock()) < integer(grant.until_ms), 'approval_expired')
        return grant, proposal

    def dispatch(self, action):
        grant, proposal = self._preflight(action)
        require(not self.db.in_transaction, 'transaction_required')
        op = grant.operation
        receipt = {'operation':op, 'tenant':grant.tenant, 'resource':grant.resource, 'action':action,
                   'proposal':grant.proposal, 'binding':grant.binding, 'change':grant.change,
                   'approver':grant.approver,'started_ms':self.clock(),'state':'unknown','verified':False,'transitions':[]}
        if grant.gateway is not None:
            receipt['gateway']=digest(grant.gateway)
        # Claim a unique operation AND fence an uncertain target before the first possible send.
        try:
            with self.db:
                self.db.execute('INSERT INTO baseline_receipts VALUES(?,?,?,?,?,?,?,?,?,?)',
                                (op,self.actor,grant.tenant,grant.resource,action,grant.binding,grant.proposal,
                                 fingerprint(vars(grant)),'unknown',encode(receipt)))
        except sqlite3.IntegrityError:
            raise Error('operation_spent') from None
        current, approved = self._preflight(action)
        require(grant == current and approved['digest']==proposal['digest'], 'approval_changed')
        task = approved['workflow']
        try:
            result = self.invoke(task['binding'],deepcopy(task['inputs']),op)
            fields(result,'id state')
            require(result['state'] in ('submitted','running','succeeded','failed'), 'unknown_result')
            now = integer(self.clock(),receipt['started_ms'])
            receipt.update(external_id=text(ident(result['id'])), state=result['state'], received_ms=now,
                           transitions=[{'at_ms':now,'state':result['state']}])
        except Exception:
            # A lost reply, unexpected schema or timeout leaves the durable unknown receipt in place.
            return self.status(op)
        with self.db:
            self.db.execute('UPDATE baseline_receipts SET state=?,receipt=? WHERE operation=? AND actor=?',
                            (receipt['state'],encode(receipt),op,self.actor))
        return self.status(op)

    def status(self, operation):
        row = self.db.execute('SELECT receipt FROM baseline_receipts WHERE operation=? AND actor=?',
                              (ident(operation),self.actor)).fetchone()
        require(row, 'workflow_denied')
        receipt = decode(row[0])
        self._permit(receipt['action'],receipt['tenant'],receipt['resource'],receipt['binding'])
        return receipt


    def _read_permit(self, receipt):
        for action in {receipt['action'],'verify'}:
            self._permit(action,receipt['tenant'],receipt['resource'],receipt['binding'])

    def _replace(self, before, after):
        """A concurrent poll or postcheck wins exactly once. Never overwrite a newer receipt."""
        self._read_permit(before)
        require(not self.db.in_transaction,'transaction_required')
        with self.db:
            updated = self.db.execute(
                'UPDATE baseline_receipts SET state=?,receipt=? WHERE operation=? AND actor=? AND receipt=?',
                (after['state'],encode(after),before['operation'],self.actor,encode(before)))
            require(updated.rowcount == 1,'receipt_changed')
        return self.status(before['operation'])

    def refresh(self, operation, read_status):
        """One authorized status read for an acknowledged ID. Never resubmit an operation."""
        before = self.status(operation)
        self._read_permit(before)
        if before['state'] in ('succeeded','failed'):
            return before
        require(before['state'] in ('submitted','running') and before.get('external_id'),'outcome_unknown')
        try:
            result = read_status(before['binding'],before['external_id'])
        except Exception:
            raise Error('status_unavailable') from None
        self._read_permit(before)
        fields(result,'id state')
        state = result['state']
        require(result['id']==before['external_id'] and state in ('submitted','running','succeeded','failed')
                and not (before['state']=='running' and state=='submitted'),'invalid_transition')
        if state == before['state']:
            return self.status(operation)
        now = integer(self.clock(),before['received_ms'])
        updated = dict(before,state=state,received_ms=now,
                       transitions=[*before['transitions'],{'at_ms':now,'state':state}])
        return self._replace(before,updated)

    def verify(self, operation, proposal, readback, *, max_age_ms=MAX_AGE):
        """Persist a verification reference only after fresh policy, intent and independent operational proof."""
        before = self.status(operation)
        self._read_permit(before)
        require(before['state']=='succeeded' and before['action']=='execute' and
                proposal['digest']==before['proposal']==proposal_digest(proposal), 'postcheck_mismatch')
        if before['verified']:
            return before
        try:
            sample = readback(before['tenant'],before['resource'],before['binding'],before['external_id'],operation)
        except Exception:
            raise Error('readback_unavailable') from None
        self._read_permit(before)
        fields(sample,'versions target evidence operational','exceptions')
        proof = fields(sample['operational'],'tenant resource operation external_id observed_ms source id state')
        now = integer(self.clock(),before['received_ms'])
        require(all(proof[k]==before[k] for k in ('tenant','resource','operation','external_id'))
                and proof['state']=='verified' and before['received_ms'] < integer(proof['observed_ms']) <= now
                and now-proof['observed_ms'] <= integer(max_age_ms,0,86400000),'operational_unverified')
        text(ident(proof['id']))
        text(ident(proof['source']))
        check = postcheck(proposal,before,sample['versions'],sample['target'],sample['evidence'],now,
                          operational=True,exceptions=sample.get('exceptions',()),max_age_ms=max_age_ms)
        require(check['verified'],'postcheck_incomplete')
        ref = fingerprint([before['proposal'],proof,check['assessment']])
        return self._replace(before,dict(before,verified=True,verified_ms=now,verification_digest=ref,
                             transitions=[*before['transitions'],{'at_ms':now,'state':'verified'}]))


def postcheck(proposal, receipt, versions, target, evidence, now, *, operational, exceptions=(), max_age_ms=MAX_AGE):
    """On trusted readback, separate accepted jobs, intended state and actual behavior."""
    require(proposal['digest'] == receipt['proposal'] == proposal_digest(proposal)
            and proposal['validated'] is True and proposal['workflow']
            and receipt['binding']==proposal['workflow']['binding']
            and receipt['action']==proposal['workflow']['action']
            and receipt['resource']==proposal['resource']==target['id']
            and receipt['tenant']==proposal['tenant']==target['tenant'], 'postcheck_mismatch')
    selected = resolve(versions,target,proposal['service'])['services'].get(proposal['service'])
    same = (bool(selected) and selected['version']==proposal['version']
            and fingerprint(target)==proposal['resource_digest'])
    report = assess(versions,target,evidence,now,exceptions=exceptions,service=proposal['service'],
                    attributes=proposal['parameters'],max_age_ms=max_age_ms)
    reader = Evidence(target,evidence,now,max_age_ms)
    values = [reader.read('configuration',key) for key in proposal['proposed']]
    intent = bool(values) and all(row['state']=='known' and encode(row['value'])==encode(value)
                                  for row,value in zip(values,proposal['proposed'].values()))
    # Pre-change observations must never satisfy a post-deployment check.
    cited = [*values,*(r for r in report['findings'] if r['mode']=='mandatory')]
    fresh = bool(cited) and all(row.get('evidence') and all(
        receipt.get('received_ms',now) < r['observed_ms'] <= now for r in row['evidence']) for row in cited)
    exact = report['configuration_digest'] == proposal['expected_configuration_digest']
    unchanged = same and report['policy_digest']==proposal['validation']['policy_digest']
    verified = bool(receipt['state']=='succeeded' and receipt['action']=='execute' and unchanged and intent
                    and fresh and exact and report['satisfied'] and operational is True)
    return {'verified':verified,'intended_present':intent,'fresh':fresh,'same_policy':unchanged,
            'expected_configuration':exact,'assessment':report,'rollback_review':not verified}

"""Contract v3 on the protected service (spec 250, issue #472: AC1, AC2, AC8, AC10-AC16, AC21, AC22).

Spec 249 built the v3 contract, the member step ledger and the executor. This module puts them
behind the Border and member services:

Border
- ``GrantStore``: durable owner-issued grants for named non-owner users, durable per-analysis
  budgets, and a hash-chained audit table. Everything lives in SQLite in the federation database
  and survives a Border restart: a restart never refunds a budget or revives a revoked grant.
- ``AnalysisBorder``: the operator-bridge methods (grant, grants, revoke-grant, catalog, prepare,
  decision) and the two member-facing methods (``execution/analysis-step``,
  ``execution/analysis-model``) that authorize every tool step and model call of a running analysis.

Member
- ``AnalysisMember``: admits a signed v3 approval, runs the executor with the Border's per-step
  gates over the trusted channel, and signs the v3 result. Uncertain steps end the analysis with a
  signed ``partial`` receipt that names the unknown step; nothing is ever replayed.

Every refusal is a fixed code; caller values are never echoed. v1/v2 routes are untouched.
"""
import asyncio
import hashlib
from pathlib import Path
import json
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager

from . import protected_analysis as pa
from . import protected_contract as c
from .enterprise_budget import KEYS as BUDGET_KEYS
from .enterprise_contract_v3 import ContractV3Error, to_budget_limits, validate_limits_v3, within_grant

MAX_GRANT_TTL_MS = 30 * 24 * 3600 * 1000
_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_grant (
  grant_id TEXT PRIMARY KEY, owner_subject TEXT NOT NULL, grantee_subject TEXT NOT NULL, member_id TEXT NOT NULL,
  tools TEXT NOT NULL, resources TEXT NOT NULL, limits TEXT NOT NULL, created_ms INTEGER NOT NULL,
  not_after_ms INTEGER NOT NULL, revoked_ms INTEGER);
CREATE TABLE IF NOT EXISTS analysis_budget (
  operation_id TEXT PRIMARY KEY, grant_id TEXT NOT NULL, grantee_subject TEXT NOT NULL, analysis TEXT NOT NULL,
  limits TEXT NOT NULL, used TEXT NOT NULL, devices TEXT NOT NULL, started_ms INTEGER NOT NULL,
  latched TEXT, closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS analysis_audit (
  seq INTEGER PRIMARY KEY, at_ms INTEGER NOT NULL, event TEXT NOT NULL, decision TEXT NOT NULL, code TEXT NOT NULL,
  subject TEXT, grant_id TEXT, operation_id TEXT, ordinal INTEGER, tool TEXT, resource TEXT,
  prev TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analysis_step (
  operation_id TEXT NOT NULL, ordinal INTEGER NOT NULL, tool TEXT NOT NULL, arguments_sha256 TEXT NOT NULL,
  resource TEXT NOT NULL, executed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (operation_id, ordinal));
"""
# Spec 252: additive columns, idempotent. grant_sha256 binds a running analysis to the grant revision it
# was approved under; withheld records a result that arrived after its scope ended.
_COLUMNS = ("ALTER TABLE analysis_budget ADD COLUMN grant_sha256 TEXT",
            "ALTER TABLE analysis_budget ADD COLUMN withheld TEXT",
            "ALTER TABLE analysis_grant ADD COLUMN revision INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE analysis_budget ADD COLUMN parent_operation_id TEXT")
# Spec 253: what a sub-agent spends, its parent's pool spends too.
_POOL = (('tool_calls', 'max_tool_calls'), ('model_calls', 'max_model_calls'),
         ('input_tokens', 'max_input_tokens'), ('output_tokens', 'max_output_tokens'))
# Codes after which a result that arrives is withheld (spec 252), including a sub-agent's parent stopping.
LATE_CODES = ('grant_revoked', 'grant_changed', 'grant_expired', 'operation_revoked', 'principal_disabled', 'parent_closed')
_USED = ('model_calls', 'input_tokens', 'output_tokens', 'tool_calls', 'output_bytes')


def _j(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


class GrantStore:
    """Durable grants, budgets and audit for v3 analyses. One IMMEDIATE transaction per decision."""

    def __init__(self, db_path, ceilings, *, clock_ms=None):
        if not isinstance(ceilings, dict) or set(ceilings) != set(BUDGET_KEYS):
            raise c.ProtectedError('ceilings_invalid', 503)
        self.db_path, self.ceilings = str(db_path), dict(ceilings)
        self.now = clock_ms or (lambda: int(time.time() * 1000))
        with self._conn() as conn:
            conn.executescript(_SCHEMA)
            for statement in _COLUMNS:
                try:
                    conn.execute(statement)
                except sqlite3.OperationalError:
                    pass       # already present
        from .enterprise_namespace import NamespacedMemory
        self.namespaces = NamespacedMemory(Path(self.db_path).parent / 'analysis-memory')
        # Spec 253 (AC14): set by the Border; False once the analysing account is disabled or removed.
        self.subject_active = None

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA synchronous=FULL')
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _tx(self):
        with self._conn() as conn:
            conn.execute('BEGIN IMMEDIATE')
            try:
                yield conn
                conn.execute('COMMIT')
            except BaseException:
                conn.execute('ROLLBACK')
                raise

    # -- audit -----------------------------------------------------------------
    def _audit(self, conn, event, decision, code, **fields):
        last = conn.execute('SELECT seq, hash FROM analysis_audit ORDER BY seq DESC LIMIT 1').fetchone()
        seq, prev = (last['seq'] + 1, last['hash']) if last else (0, '0' * 64)
        body = {'seq': seq, 'at_ms': self.now(), 'event': event, 'decision': decision, 'code': code, 'prev': prev,
                **{k: fields.get(k) for k in ('subject', 'grant_id', 'operation_id', 'ordinal', 'tool', 'resource')}}
        digest = hashlib.sha256(_j(body).encode()).hexdigest()
        conn.execute('INSERT INTO analysis_audit VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                     (seq, body['at_ms'], event, decision, code, body['subject'], body['grant_id'], body['operation_id'],
                      body['ordinal'], body['tool'], body['resource'], prev, digest))

    def _refuse(self, event, code, **fields):
        # A refusal is recorded in its own transaction: the refused change itself was rolled back.
        with self._tx() as conn:
            self._audit(conn, event, 'deny', code, **fields)
        raise c.ProtectedError(code, 403)

    def audit_records(self):
        with self._conn() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM analysis_audit ORDER BY seq')]

    @staticmethod
    def verify_audit(records):
        prev = '0' * 64
        for index, rec in enumerate(records):
            body = {k: rec[k] for k in ('seq', 'at_ms', 'event', 'decision', 'code', 'prev', 'subject', 'grant_id',
                                        'operation_id', 'ordinal', 'tool', 'resource')}
            if rec['seq'] != index or rec['prev'] != prev or hashlib.sha256(_j(body).encode()).hexdigest() != rec['hash']:
                return False
            prev = rec['hash']
        return True

    # -- grants ------------------------------------------------------------------
    def _validate_scope(self, tools, resources, limits):
        c.require(isinstance(tools, list) and tools == sorted(set(tools)) and 1 <= len(tools) <= 6
                  and all(t in pa.analysis_tools() for t in tools) and pa.network_tools(tools), 'invalid_tools')
        c.require(isinstance(resources, list) and resources == sorted(set(resources)) and 1 <= len(resources) <= 256, 'invalid_resources')
        for item in resources:
            c.ident(item)
        c.require((pa.MEMORY in resources) == any(t in pa.PERSONAL_TOOLS for t in tools), 'invalid_resources')
        c.require((pa.SUBAGENT in resources) == any(t in pa.DELEGATION_TOOLS for t in tools), 'invalid_resources')
        c.require(pa.network_resources(resources) != [], 'invalid_resources')
        c.require(isinstance(limits, dict) and set(limits) == set(BUDGET_KEYS)
                  and all(type(v) is int and 0 < v <= self.ceilings[k] for k, v in limits.items()), 'grant_limits_invalid')

    def issue(self, owner, *, grantee_subject, member_id, tools, resources, limits, ttl_ms):
        c.require(owner.get('roles') == ['owner'] and owner.get('issuer') == 'local', 'owner_only', 403)
        try:
            c.uuid_field(grantee_subject); c.ident(member_id)
            c.require(grantee_subject != owner['subject'], 'grantee_is_owner', 403)
            self._validate_scope(tools, resources, limits)
            c.require(type(ttl_ms) is int and 0 < ttl_ms <= MAX_GRANT_TTL_MS, 'ttl_invalid')
        except c.ProtectedError as exc:
            self._refuse('grant', exc.code, subject=owner.get('subject'))
        grant_id, now = str(uuid.uuid4()), self.now()
        with self._tx() as conn:
            conn.execute('INSERT INTO analysis_grant(grant_id, owner_subject, grantee_subject, member_id, tools, resources, '
                         'limits, created_ms, not_after_ms, revoked_ms) VALUES(?,?,?,?,?,?,?,?,?,NULL)',
                         (grant_id, owner['subject'], grantee_subject, member_id, _j(tools), _j(resources), _j(limits),
                          now, now + ttl_ms))
            self._audit(conn, 'grant', 'allow', 'ok', subject=owner['subject'], grant_id=grant_id)
        return self.grant(grant_id)

    def grant(self, grant_id):
        with self._conn() as conn:
            row = conn.execute('SELECT * FROM analysis_grant WHERE grant_id=?', (grant_id,)).fetchone()
        return self._grant_value(row)

    def _grant_value(self, row):
        if row is None:
            return None
        value = dict(row)
        for key in ('tools', 'resources', 'limits'):
            value[key] = json.loads(value[key])
        value['state'] = ('revoked' if value['revoked_ms'] is not None else
                          'expired' if self.now() >= value['not_after_ms'] else 'active')
        value['grant_sha256'] = c.sha256({k: value[k] for k in ('grant_id', 'owner_subject', 'grantee_subject', 'member_id',
                                                                'tools', 'resources', 'limits', 'not_after_ms')}
                                         | ({'revision': value['revision']} if value['revision'] > 1 else {}))
        return value

    def amend(self, owner, grant_id, *, member_id, tools, resources, limits):
        """Spec 252 (AC13): the owner changes a grant's context (agent, tools, resources, budget). Its digest
        changes, so every analysis approved under the old revision is refused at its next step or model
        call (`grant_changed`) and must be prepared and approved again."""
        c.require(owner.get('roles') == ['owner'] and owner.get('issuer') == 'local', 'owner_only', 403)
        current = self.grant(grant_id) if isinstance(grant_id, str) else None
        c.require(current is not None, 'unknown_grant', 404)
        try:
            c.ident(member_id)
            self._validate_scope(tools, resources, limits)
            c.require(current['state'] == 'active', 'grant_' + current['state'], 403)
        except c.ProtectedError as exc:
            self._refuse('amend', exc.code, subject=owner.get('subject'), grant_id=grant_id)
        with self._tx() as conn:
            changed = conn.execute('UPDATE analysis_grant SET member_id=?, tools=?, resources=?, limits=?, revision=revision+1 '
                                   'WHERE grant_id=? AND revoked_ms IS NULL AND revision=?',
                                   (member_id, _j(tools), _j(resources), _j(limits), grant_id, current['revision'])).rowcount
            c.require(changed == 1, 'grant_conflict', 409)
            self._audit(conn, 'amend', 'allow', 'ok', subject=owner['subject'], grant_id=grant_id)
        return self.grant(grant_id)

    def grants(self, principal):
        with self._conn() as conn:
            if principal.get('roles') == ['owner']:
                rows = conn.execute('SELECT grant_id FROM analysis_grant ORDER BY created_ms').fetchall()
            else:
                rows = conn.execute('SELECT grant_id FROM analysis_grant WHERE grantee_subject=? ORDER BY created_ms',
                                    (principal['subject'],)).fetchall()
        return [self.grant(row['grant_id']) for row in rows]

    def revoke(self, owner, grant_id):
        c.require(owner.get('roles') == ['owner'], 'owner_only', 403)
        with self._tx() as conn:
            changed = conn.execute('UPDATE analysis_grant SET revoked_ms=? WHERE grant_id=? AND revoked_ms IS NULL',
                                   (self.now(), grant_id)).rowcount
            if changed:
                self._audit(conn, 'revoke', 'allow', 'ok', subject=owner['subject'], grant_id=grant_id)
        c.require(changed == 1 or (self.grant(grant_id) or {}).get('revoked_ms') is not None, 'unknown_grant', 404)
        return self.grant(grant_id)

    # -- analyses ------------------------------------------------------------------
    def check(self, principal, grant_id, member_id, analysis, limits):
        """The grant admits this analysis now. Non-mutating; repeated at approval inside ``open``."""
        grant = self.grant(grant_id) if isinstance(grant_id, str) else None
        # Same code for a missing grant and another user's grant: ids cannot be probed.
        if grant is None or grant['grantee_subject'] != principal.get('subject'):
            self._refuse('prepare', 'unknown_grant', subject=principal.get('subject'))
        try:
            c.require(grant['state'] == 'active', 'grant_' + grant['state'], 403)
            c.require(grant['member_id'] == member_id, 'agent_not_granted', 403)
            c.require(set(analysis['tools']) <= set(grant['tools']), 'tool_not_granted', 403)
            c.require(set(analysis['resources']) <= set(grant['resources']), 'resource_not_granted', 403)
            validate_limits_v3(limits, self.ceilings)
            within_grant(limits, grant['limits'])
        except ContractV3Error as exc:
            self._refuse('prepare', exc.code, subject=principal['subject'], grant_id=grant_id)
        except c.ProtectedError as exc:
            self._refuse('prepare', exc.code, subject=principal['subject'], grant_id=grant_id)
        return grant

    def open(self, principal, operation_id, grant_id, member_id, analysis, limits):
        grant = self.check(principal, grant_id, member_id, analysis, limits)
        budget = to_budget_limits(limits, self.ceilings)
        with self._tx() as conn:
            live = conn.execute('SELECT revoked_ms, not_after_ms FROM analysis_grant WHERE grant_id=?', (grant_id,)).fetchone()
            c.require(live['revoked_ms'] is None and self.now() < live['not_after_ms'], 'grant_revoked', 403)
            try:
                conn.execute('INSERT INTO analysis_budget(operation_id, grant_id, grantee_subject, analysis, limits, used, '
                             'devices, started_ms, latched, closed, grant_sha256) VALUES(?,?,?,?,?,?,?,?,NULL,0,?)',
                             (operation_id, grant_id, principal['subject'], _j(analysis), _j(budget),
                              _j({k: 0 for k in _USED}), _j([]), self.now(), grant['grant_sha256']))
            except sqlite3.IntegrityError:
                raise c.ProtectedError('operation_conflict', 409) from None
            self._audit(conn, 'open', 'allow', 'ok', subject=principal['subject'], grant_id=grant_id, operation_id=operation_id)
        return grant

    def _live(self, conn, operation_id):
        row = conn.execute('SELECT b.*, g.revoked_ms, g.not_after_ms, g.tools AS grant_tools, g.resources AS grant_resources '
                           'FROM analysis_budget b JOIN analysis_grant g ON g.grant_id=b.grant_id WHERE b.operation_id=?',
                           (operation_id,)).fetchone()
        c.require(row is not None, 'unknown_analysis', 404)
        revoked = conn.execute("SELECT revoked FROM protected_operation WHERE side='border' AND operation_id=?",
                               (operation_id,)).fetchone()
        limits, used = json.loads(row['limits']), json.loads(row['used'])
        bound = row['grant_sha256']
        changed = bound is not None and self._grant_value(conn.execute(
            'SELECT * FROM analysis_grant WHERE grant_id=?', (row['grant_id'],)).fetchone())['grant_sha256'] != bound
        code = (row['latched'] or ('session_closed' if row['closed'] else None)
                or ('grant_revoked' if row['revoked_ms'] is not None else None)
                or ('grant_changed' if changed else None)
                or ('operation_revoked' if revoked is not None and revoked['revoked'] else None)
                or ('grant_expired' if self.now() >= row['not_after_ms'] else None)
                or ('wall_time_exceeded' if self.now() - row['started_ms'] > limits['max_wall_seconds'] * 1000 else None))
        if code is None and self.subject_active is not None and not self.subject_active(row['grantee_subject']):
            code = 'principal_disabled'       # spec 253: background work stops with its user's account
        if code is None and row['parent_operation_id']:
            # Spec 253: a sub-agent lives only while its parent does (cancel, revoke, grant change, budget).
            parent = self._live(conn, row['parent_operation_id'])[3]
            code = 'parent_closed' if parent == 'session_closed' else parent
        return row, limits, used, code

    def _latch(self, conn, operation_id, code):
        conn.execute('UPDATE analysis_budget SET latched=COALESCE(latched, ?) WHERE operation_id=?', (code, operation_id))

    def _pool(self, conn, parent_id, delta, devices, *, pending, record):
        """Spec 253: apply a sub-agent's spend to its parent's budget. ``pending`` is a preflight (the call
        about to be made); ``record`` writes the spend even past a limit (it already happened) and latches."""
        prow = conn.execute('SELECT limits, used, devices FROM analysis_budget WHERE operation_id=?', (parent_id,)).fetchone()
        plimits, pused = json.loads(prow['limits']), json.loads(prow['used'])
        pdevices = sorted(set(json.loads(prow['devices'])) | set(devices))
        for key, value in delta.items():
            pused[key] = pused.get(key, 0) + value
        code = next((key + '_exceeded' for key, limit in _POOL if pused[key] + pending.get(key, 0) > plimits[limit]), None)
        if code is None and len(pdevices) > plimits['max_devices']:
            code = 'device_scope_exceeded'
        if code is None or record:
            conn.execute('UPDATE analysis_budget SET used=?, devices=? WHERE operation_id=?', (_j(pused), _j(pdevices), parent_id))
        if code and record:
            self._latch(conn, parent_id, code)
        return code

    def _decide(self, event, operation_id, decide, *, pending=None, record=False, **fields):
        """Run one decision in a transaction; a refusal latches budget breaches and is audited durably.
        A sub-agent's decision also spends its parent's pool, in the same transaction (spec 253)."""
        refusal = None
        with self._tx() as conn:
            row, limits, used, code = self._live(conn, operation_id)
            fields = dict(fields, subject=row['grantee_subject'], grant_id=row['grant_id'], operation_id=operation_id)
            if code is None:
                before, devices = dict(used), set(json.loads(row['devices']))
                conn.execute('SAVEPOINT decision')
                code = decide(conn, row, limits, used)
                if row['parent_operation_id'] and (code is None or record):
                    now = json.loads(conn.execute('SELECT devices FROM analysis_budget WHERE operation_id=?',
                                                  (operation_id,)).fetchone()['devices'])
                    pooled = self._pool(conn, row['parent_operation_id'], {k: used[k] - before.get(k, 0) for k in used},
                                        set(now) - devices, pending=pending or {}, record=record)
                    if pooled and not record:
                        conn.execute('ROLLBACK TO decision')
                    code = code or pooled
                conn.execute('RELEASE decision')
            if code is None:
                self._audit(conn, event, 'allow', 'ok', **fields)
                return
            if code.endswith('_exceeded'):
                self._latch(conn, operation_id, code)
            self._audit(conn, event, 'deny', code, **fields)
            refusal = code
        raise c.ProtectedError(refusal, 403)

    def authorize_step(self, operation_id, step):
        def decide(conn, row, limits, used):
            analysis = json.loads(row['analysis'])
            if step['tool'] not in analysis['tools'] or step['tool'] not in json.loads(row['grant_tools']):
                return 'tool_not_granted'
            if step['resource'] not in analysis['resources'] or step['resource'] not in json.loads(row['grant_resources']):
                return 'device_not_granted'
            devices = json.loads(row['devices'])
            if used['tool_calls'] + 1 > limits['max_tool_calls']:
                return 'tool_calls_exceeded'
            if step['resource'] not in devices and len(devices) + 1 > limits['max_devices']:
                return 'device_scope_exceeded'
            used['tool_calls'] += 1
            if step['resource'] not in devices:
                devices.append(step['resource'])
            conn.execute('INSERT INTO analysis_step(operation_id, ordinal, tool, arguments_sha256, resource) VALUES(?,?,?,?,?)',
                         (operation_id, step['ordinal'], step['tool'], step['arguments_sha256'], step['resource']))
            conn.execute('UPDATE analysis_budget SET used=?, devices=? WHERE operation_id=?', (_j(used), _j(sorted(devices)), operation_id))
            return None
        self._decide('step', operation_id, decide, ordinal=step['ordinal'], tool=step['tool'], resource=step['resource'])

    def delegate(self, operation_id, ordinal, arguments, child_operation_id, child_analysis, child_limits):
        """Spec 253 (AC9, AC14): start a sub-agent for one authorized `delegate_task` step. The child is the
        same user under the same grant (bound to the same grant digest) and spends the parent's pool; it
        may touch only the parent's network resources and may not delegate again."""
        pa.validate_delegate_call(arguments)
        with self._tx() as conn:
            row, limits, used, code = self._live(conn, operation_id)
            step = conn.execute('SELECT * FROM analysis_step WHERE operation_id=? AND ordinal=?', (operation_id, ordinal)).fetchone()
            analysis = json.loads(row['analysis'])
            fields = dict(subject=row['grantee_subject'], grant_id=row['grant_id'], operation_id=operation_id,
                          ordinal=ordinal, tool='delegate_task', resource=pa.SUBAGENT)
            denial = (code or ('nested_delegation' if row['parent_operation_id'] else None)
                      or ('step_not_authorized' if step is None or step['tool'] != 'delegate_task' or step['resource'] != pa.SUBAGENT
                          or step['arguments_sha256'] != c.sha256(arguments) else None)
                      or ('step_already_executed' if step['executed'] else None)
                      or ('resource_not_granted' if not set(arguments['resources']) <= set(pa.network_resources(analysis['resources']))
                          else None)
                      # The delegate step itself is already counted; the sub-agent's share must fit what is left.
                      or ('tool_calls_exceeded' if arguments['max_tool_calls'] > limits['max_tool_calls'] - used['tool_calls'] else None))
            if denial is None:
                try:
                    budget = to_budget_limits(child_limits, self.ceilings)
                except ContractV3Error as exc:
                    denial = exc.code
            if denial:
                self._audit(conn, 'delegate', 'deny', denial, **fields)
            else:
                conn.execute('UPDATE analysis_step SET executed=1 WHERE operation_id=? AND ordinal=?', (operation_id, ordinal))
                conn.execute('INSERT INTO analysis_budget(operation_id, grant_id, grantee_subject, analysis, limits, used, '
                             'devices, started_ms, latched, closed, grant_sha256, parent_operation_id) '
                             'VALUES(?,?,?,?,?,?,?,?,NULL,0,?,?)',
                             (child_operation_id, row['grant_id'], row['grantee_subject'], _j(child_analysis), _j(budget),
                              _j({k: 0 for k in _USED}), _j([]), self.now(), row['grant_sha256'], operation_id))
                self._audit(conn, 'delegate', 'allow', 'ok', **fields)
                self._audit(conn, 'open', 'allow', 'ok', subject=row['grantee_subject'], grant_id=row['grant_id'],
                            operation_id=child_operation_id)
        if denial:
            raise c.ProtectedError(denial, 403)

    def children(self, operation_id):
        with self._conn() as conn:
            return [r['operation_id'] for r in conn.execute(
                'SELECT operation_id FROM analysis_budget WHERE parent_operation_id=? ORDER BY started_ms, operation_id', (operation_id,))]

    def parent(self, operation_id):
        with self._conn() as conn:
            row = conn.execute('SELECT parent_operation_id FROM analysis_budget WHERE operation_id=?', (operation_id,)).fetchone()
        return row['parent_operation_id'] if row else None

    def authorize_model(self, operation_id):
        def decide(conn, row, limits, used):
            return 'model_calls_exceeded' if used['model_calls'] + 1 > limits['max_model_calls'] else None
        self._decide('model_authorize', operation_id, decide, pending={'model_calls': 1})

    def charge_model(self, operation_id, usage):
        prompt = usage.get('prompt_tokens') if isinstance(usage, dict) else None
        completion = usage.get('completion_tokens') if isinstance(usage, dict) else None

        def decide(conn, row, limits, used):
            if type(prompt) is not int or type(completion) is not int or prompt < 0 or completion < 0:
                return 'inference_usage_unavailable_exceeded'   # latched: unaccounted spend ends the analysis
            used['model_calls'] += 1
            used['input_tokens'] += prompt
            used['output_tokens'] += completion
            conn.execute('UPDATE analysis_budget SET used=? WHERE operation_id=?', (_j(used), operation_id))
            for key, limit in (('model_calls', 'max_model_calls'), ('input_tokens', 'max_input_tokens'),
                               ('output_tokens', 'max_output_tokens')):
                if used[key] > limits[limit]:
                    return key + '_exceeded'
            return None
        self._decide('model_charge', operation_id, decide, record=True)

    def memory(self, operation_id, ordinal, tool, arguments):
        """Spec 252: run one authorized memory step on the analysing user's own namespace. Only a step the
        Border authorized, with these exact arguments, once, and only while the analysis is still live."""
        from .enterprise_namespace import NamespaceError
        pa.validate_memory_call(tool, arguments)
        with self._tx() as conn:
            row, limits, used, code = self._live(conn, operation_id)
            step = conn.execute('SELECT * FROM analysis_step WHERE operation_id=? AND ordinal=?', (operation_id, ordinal)).fetchone()
            fields = dict(subject=row['grantee_subject'], grant_id=row['grant_id'], operation_id=operation_id,
                          ordinal=ordinal, tool=tool, resource=pa.MEMORY)
            denial = (code or ('step_not_authorized' if step is None or step['tool'] != tool or step['resource'] != pa.MEMORY
                               or step['arguments_sha256'] != c.sha256(arguments) else None)
                      or ('step_already_executed' if step['executed'] else None))
            if denial:
                self._audit(conn, 'memory', 'deny', denial, **fields)
            else:
                conn.execute('UPDATE analysis_step SET executed=1 WHERE operation_id=? AND ordinal=?', (operation_id, ordinal))
                self._audit(conn, 'memory', 'allow', 'ok', **fields)
                namespace = memory_namespace(row['grantee_subject'])
        if denial:
            raise c.ProtectedError(denial, 403)
        try:
            if tool == 'memory_put':
                self.namespaces.put(namespace, arguments['key'], arguments['value'])
                return {'key': arguments['key'], 'stored': True}
            try:
                return {'key': arguments['key'], 'found': True, 'value': self.namespaces.get(namespace, arguments['key'])}
            except NamespaceError as exc:
                if exc.code != 'not_found':
                    raise
                return {'key': arguments['key'], 'found': False}
        except NamespaceError as exc:
            raise c.ProtectedError(exc.code, 409) from None

    def memory_keys(self, subject):
        return self.namespaces.keys(memory_namespace(subject))

    def withhold_if_out_of_scope(self, operation_id):
        """Spec 252 (AC13): called when a result arrives. If the analysis's scope ended before it arrived
        (grant revoked, changed or expired, or the operation revoked), its data is withheld from users;
        the signed receipt is kept for audit. Decided once and recorded."""
        with self._tx() as conn:
            row, limits, used, code = self._live(conn, operation_id)
            if row['withheld'] is not None:
                return row['withheld']
            late = code if code in LATE_CODES else None
            if late:
                conn.execute('UPDATE analysis_budget SET withheld=? WHERE operation_id=?', (late, operation_id))
                self._audit(conn, 'late_result', 'deny', late, subject=row['grantee_subject'], grant_id=row['grant_id'],
                            operation_id=operation_id)
            return late

    def withheld(self, operation_id):
        with self._conn() as conn:
            row = conn.execute('SELECT withheld FROM analysis_budget WHERE operation_id=?', (operation_id,)).fetchone()
        return row['withheld'] if row else None

    def close(self, operation_id):
        with self._tx() as conn:
            conn.execute('UPDATE analysis_budget SET closed=1 WHERE operation_id=?', (operation_id,))

    def budget(self, operation_id):
        with self._conn() as conn:
            row, limits, used, code = self._live(conn, operation_id)
            return {'limits': limits, 'used': used, 'devices': json.loads(row['devices']), 'stopped': code}


def memory_namespace(subject):
    """The private namespace key of a named local account (32 hex, as enterprise_namespace requires)."""
    return hashlib.sha256(('local\0' + subject).encode()).hexdigest()[:32]


def _binding_entry(entry):
    skills = isinstance(entry, dict) and 'skills' in entry
    c.exact(entry, 'tools resources tool_schema_sha256 endpoint_sha256 inventory_revision' + (' skills' if skills else ''))
    if skills:   # spec 254: names of the pinned workspace skills; their bytes are in tool_schema_sha256
        names = entry['skills']
        c.require(isinstance(names, list) and 1 <= len(names) <= 4 and names == sorted(set(names))
                  and all(isinstance(n, str) and pa.SKILL_NAME.match(n) for n in names), 'invalid_catalog')
    pa.validate_analysis({k: entry[k] for k in ('tools', 'resources', 'tool_schema_sha256', 'endpoint_sha256',
                                                'inventory_revision')} | {'task': 'x'})


def validate_analysis_catalog(value):
    c.exact(value, 'member model_profiles bindings')
    c.validate_binding(value['member'], 'member')
    c.require(isinstance(value['model_profiles'], list) and 1 <= len(value['model_profiles']) <= 8, 'invalid_catalog')
    for model in value['model_profiles']:
        c.validate_model(model)
    c.require(isinstance(value['bindings'], list) and 1 <= len(value['bindings']) <= 8, 'invalid_catalog')
    for entry in value['bindings']:
        _binding_entry(entry)


class AnalysisBorder:
    def __init__(self, ops, grants):
        self.ops, self.grants = ops, grants

    def _principal(self, auth_context):
        ops = self.ops
        c.require(ops.role == 'border' and not ops.open_lab, 'named_review_required', 403)
        with ops._owner(auth_context) as principal:
            c.require(principal.get('issuer') == 'local' and principal.get('roles') in (['owner'], ['operator']),
                      'named_principal_required', 403)
            return principal

    # -- owner -------------------------------------------------------------------
    async def grant(self, params):
        c.exact(params, 'auth_context grantee_subject member_id tools resources limits ttl_ms')
        owner = self._principal(params['auth_context'])
        return self.grants.issue(owner, **{k: params[k] for k in ('grantee_subject', 'member_id', 'tools', 'resources', 'limits', 'ttl_ms')})

    async def revoke_grant(self, params):
        c.exact(params, 'auth_context grant_id')
        owner = self._principal(params['auth_context'])
        return self.grants.revoke(owner, params['grant_id'])

    async def amend_grant(self, params):
        c.exact(params, 'auth_context grant_id member_id tools resources limits')
        owner = self._principal(params['auth_context'])
        return self.grants.amend(owner, params['grant_id'], **{k: params[k] for k in ('member_id', 'tools', 'resources', 'limits')})

    async def list_grants(self, params):
        c.exact(params, 'auth_context')
        return {'grants': self.grants.grants(self._principal(params['auth_context']))}

    # -- grantee -----------------------------------------------------------------
    async def catalog(self, params):
        """Spec 250/252 (AC19): what a member offers. The owner sees all of it. Anyone else sees only what
        their active grants allow, and a member they hold no grant for answers like one that does not exist."""
        c.exact(params, 'auth_context member_id')
        principal = self._principal(params['auth_context'])
        c.ident(params['member_id'])
        owner = principal['roles'] == ['owner']
        granted = [g for g in self.grants.grants(principal)
                   if g['state'] == 'active' and g['member_id'] == params['member_id']] if not owner else None
        c.require(owner or granted, 'unknown_member', 404)
        value = await self.ops._send(params['member_id'], 'execution/analysis-catalog', {})
        validate_analysis_catalog(value)
        c.require(value['member']['member_id'] == params['member_id'], 'catalog_identity_mismatch', 409)
        self.ops._trust(value['member'])
        if owner:
            return value
        tools = set().union(*(g['tools'] for g in granted))
        resources = set().union(*(g['resources'] for g in granted))
        bindings = [dict(b, resources=sorted(set(b['resources']) & resources)) for b in value['bindings']
                    if set(b['tools']) <= tools and set(b['resources']) & resources]
        c.require(bindings, 'unknown_member', 404)
        return dict(value, bindings=bindings)

    async def prepare(self, params):
        c.exact(params, 'auth_context client_nonce grant_id member_id model_profile_id task tools resources limits')
        c.ident(params['client_nonce'])
        principal = self._principal(params['auth_context'])
        store = self.ops.store
        candidate = c.sha256({k: params[k] for k in ('grant_id', 'member_id', 'model_profile_id', 'task', 'tools', 'resources', 'limits')})
        old = store.get('border', client_nonce=params['client_nonce'], owner_subject=principal['subject'])
        if old:
            c.require(old['candidate_digest'] == candidate, 'client_nonce_conflict', 409)
            return self.ops._dto(old)
        # A grant that is missing or another user's answers `unknown_grant` before anything else is consulted.
        owned = self.grants.grant(params['grant_id']) if isinstance(params['grant_id'], str) else None
        if owned is None or owned['grantee_subject'] != principal['subject']:
            self.grants._refuse('prepare', 'unknown_grant', subject=principal['subject'])
        if owned['state'] != 'active':
            self.grants._refuse('prepare', 'grant_' + owned['state'], subject=principal['subject'], grant_id=owned['grant_id'])
        catalog = await self.catalog({'auth_context': params['auth_context'], 'member_id': params['member_id']})
        model = next((m for m in catalog['model_profiles'] if m['profile_id'] == params['model_profile_id']), None)
        c.require(isinstance(params['tools'], list) and isinstance(params['resources'], list), 'selection_not_supported', 403)
        binding = next((b for b in catalog['bindings'] if b['tools'] == pa.network_tools(params['tools'])), None)
        personal = [t for t in params['tools'] if t in pa.PERSONAL_TOOLS]
        delegation = [t for t in params['tools'] if t in pa.DELEGATION_TOOLS]
        c.require(model is not None and binding is not None
                  and set(params['resources']) <= (set(binding['resources']) | ({pa.MEMORY} if personal else set())
                                                   | ({pa.SUBAGENT} if delegation else set())),
                  'selection_not_supported', 403)
        analysis = {'task': params['task'], 'tools': params['tools'], 'resources': params['resources'],
                    **{k: binding[k] for k in ('tool_schema_sha256', 'endpoint_sha256', 'inventory_revision')}}
        c.require(isinstance(params['limits'], dict) and 'expires_at_ms' not in params['limits'], 'invalid_limits')
        wall = params['limits'].get('max_wall_seconds')
        c.require(type(wall) is int and 0 < wall <= 3600, 'invalid_limits')
        # The approval must be issued within the wall time of the review, and the analysis then
        # finishes before the same instant: expires - issued never exceeds the signed wall limit.
        limits = dict(params['limits'], expires_at_ms=self.ops.now() + wall * 1000)
        grant = self.grants.check(principal, params['grant_id'], params['member_id'], analysis, limits)
        review = {'principal': principal, 'border': self.ops.identity, 'member': catalog['member'], 'model_profile': model,
                  'analysis': analysis, 'limits': limits,
                  'grant': {'grant_id': grant['grant_id'], 'grant_sha256': grant['grant_sha256']}, 'change_request_ref': None}
        pa.validate_review(review)
        snapshot = {'border': self.ops._trust(self.ops.identity), 'member': self.ops._trust(catalog['member'])}
        row = store.create('border', str(uuid.uuid4()), owner_subject=principal['subject'], review=review,
                           review_digest=c.sha256(review), trust_snapshot=snapshot,
                           client_nonce=params['client_nonce'], candidate_digest=candidate)
        return self.ops._dto(row)

    async def decision(self, params):
        c.exact(params, 'auth_context operation_id revision review_digest decision')
        c.require(params['decision'] in ('approve', 'deny'))
        ops = self.ops
        principal = self._principal(params['auth_context'])
        row = ops._owned(params['operation_id'], principal)
        c.require('analysis' in row['review'], 'not_an_analysis', 404)
        c.require(row['review_digest'] == params['review_digest'], 'review_changed', 409)
        if row['state'] != 'review_pending':
            return ops._dto(row)
        c.require(row['revision'] == params['revision'], 'revision_conflict', 409)
        if params['decision'] == 'deny':
            ref = ops._audit('protected_denial', row)
            return ops._dto(store_transition(ops, row, 'review_pending', state='refused', error_code='user_denied',
                                             audit_refs={'approval': ref}))
        review = row['review']
        c.require(ops.now() < review['limits']['expires_at_ms'], 'approval_expired', 403)
        # The grant is re-checked and the budget opened in one transaction with the live grant.
        self.grants.open(principal, row['operation_id'], review['grant']['grant_id'], review['member']['member_id'],
                         review['analysis'], review['limits'])
        c.require(self.grants.grant(review['grant']['grant_id'])['grant_sha256'] == review['grant']['grant_sha256'], 'grant_changed', 409)
        row = await self._dispatch(row)
        return ops._dto(ops._owned(row['operation_id'], principal))

    async def _dispatch(self, row):
        """Sign the v3 approval for an opened analysis and submit it to its member."""
        ops, review = self.ops, row['review']
        payload = dict(review, approval_id=str(uuid.uuid4()), operation_id=row['operation_id'],
                       nonce=secrets.token_urlsafe(32), issued_at_ms=ops.now(), review_sha256=row['review_digest'])
        approval_digest = c.digest(pa.APPROVAL_V3, payload)
        ref = ops._audit('protected_approval', dict(row, approval_id=payload['approval_id'], approval_digest=approval_digest))
        approval = ops.signer(pa.APPROVAL_V3, payload)
        c.verify(approval, row['trust_snapshot']['border'], pa.APPROVAL_V3)
        row = store_transition(ops, row, 'review_pending', state='approved', approval=approval, approval_digest=approval_digest,
                               approval_nonce=payload['nonce'], approval_id=payload['approval_id'], audit_refs={'approval': ref})
        dispatch = ops._audit('protected_dispatch', row)
        row = store_transition(ops, row, 'approved', state='dispatch_pending', audit_refs=dict(row['audit_refs'], dispatch=dispatch))
        try:
            response = await ops._send(review['member']['member_id'], 'execution/submit', {'approval': approval})
            c.require(isinstance(response, dict) and response.get('operation_id') == row['operation_id'], 'invalid_submit_response')
            current = ops.store.get('border', row['operation_id'])
            row = store_transition(ops, current, current['state'], state='member_admitted', attempt_id=response.get('attempt_id'))
        except Exception:
            current = ops.store.get('border', row['operation_id'])
            if current['state'] == 'dispatch_pending':
                row = store_transition(ops, current, 'dispatch_pending', state='reconciliation_required', error_code='submit_outcome_unknown')
        return row

    # -- member-facing, per step -------------------------------------------------
    def _running(self, channel, params, fields):
        c.exact(params, fields)
        c.uuid_field(params['operation_id']); c.uuid_field(params['attempt_id']); c.digest_field(params['approval_digest'])
        row = self.ops.store.get('border', params['operation_id'])
        c.require(row is not None and 'analysis' in row['review'], 'operation_not_found', 404)
        self.ops._channel(channel, row['review']['member'])
        c.require(row['approval_digest'] == params['approval_digest'], 'effect_binding_mismatch', 409)
        c.require(row['attempt_id'] in (None, params['attempt_id']), 'attempt_conflict', 409)
        c.require(self.ops.now() < row['review']['limits']['expires_at_ms'], 'approval_expired', 403)
        return row

    async def step(self, channel, params):
        self._running(channel, params, 'operation_id approval_digest attempt_id ordinal tool arguments_sha256 resource')
        c.require(type(params['ordinal']) is int and 1 <= params['ordinal'] <= pa.MAX_STEPS, 'invalid_step')
        c.require(params['tool'] in pa.analysis_tools(), 'unsupported_tool')
        c.digest_field(params['arguments_sha256']); c.ident(params['resource'])
        self.grants.authorize_step(params['operation_id'], params)
        return {'operation_id': params['operation_id'], 'ordinal': params['ordinal'], 'authorized': True}

    async def memory(self, channel, params):
        """Spec 252: a memory step runs here, on the analysing user's namespace, after its step was authorized."""
        self._running(channel, params, 'operation_id approval_digest attempt_id ordinal tool arguments')
        c.require(type(params['ordinal']) is int and 1 <= params['ordinal'] <= pa.MAX_STEPS, 'invalid_step')
        c.require(params['tool'] in pa.PERSONAL_TOOLS, 'unsupported_tool')
        result = self.grants.memory(params['operation_id'], params['ordinal'], params['tool'], params['arguments'])
        return {'operation_id': params['operation_id'], 'ordinal': params['ordinal'], 'authorized': True, 'result': result}

    async def delegate(self, channel, params):
        """Spec 253 (AC9, AC14): a running analysis starts a sub-agent. The user approved the parent with
        `delegate_task` in it, under a grant that names it; the child is that same user, grant, member,
        model and tools (less `delegate_task`), on a subset of the parent's network resources, with limits
        inside what the parent has left. It is signed here and runs as its own analysis on the member."""
        row = self._running(channel, params, 'operation_id approval_digest attempt_id ordinal arguments')
        c.require(type(params['ordinal']) is int and 1 <= params['ordinal'] <= pa.MAX_STEPS, 'invalid_step')
        arguments = params['arguments']
        pa.validate_delegate_call(arguments)
        parent = row['approval']['payload']
        tools = [t for t in parent['analysis']['tools'] if t not in pa.DELEGATION_TOOLS]
        personal = any(t in pa.PERSONAL_TOOLS for t in tools)
        analysis = {'task': arguments['task'], 'tools': tools,
                    'resources': sorted(set(arguments['resources']) | ({pa.MEMORY} if personal else set())),
                    **{k: parent['analysis'][k] for k in ('tool_schema_sha256', 'endpoint_sha256', 'inventory_revision')}}
        budget = self.grants.budget(row['operation_id'])
        bl, bu, pl = budget['limits'], budget['used'], parent['limits']
        now = self.ops.now()
        wall = (pl['expires_at_ms'] - now) // 1000
        # The child's approval is issued after `now`, so expires - issued stays within its signed wall time.
        limits = {'expires_at_ms': now + wall * 1000, 'inference_timeout_ms': pl['inference_timeout_ms'],
                  'tool_timeout_ms': pl['tool_timeout_ms'], 'max_tool_calls': arguments['max_tool_calls'],
                  'max_inference_calls': arguments['max_tool_calls'] + 1, 'max_output_bytes': pl['max_output_bytes'],
                  'max_input_tokens': bl['max_input_tokens'] - bu['input_tokens'],
                  'max_output_tokens': bl['max_output_tokens'] - bu['output_tokens'],
                  'max_wall_seconds': wall, 'max_devices': len(analysis['resources'])}
        try:
            c.require(budget['stopped'] is None, budget['stopped'] or 'stopped', 403)
            c.require(limits['max_input_tokens'] > 0 and limits['max_output_tokens'] > 0, 'input_tokens_exceeded', 403)
            c.require(wall * 1000 >= max(pl['inference_timeout_ms'], pl['tool_timeout_ms']), 'wall_time_exceeded', 403)
            review = {k: parent[k] for k in ('principal', 'border', 'member', 'model_profile', 'grant')}
            review.update(analysis=analysis, limits=limits, change_request_ref=None)
            pa.validate_review(review)
        except (c.ProtectedError, ContractV3Error) as exc:
            self.grants._refuse('delegate', exc.code, subject=row['owner_subject'], grant_id=parent['grant']['grant_id'],
                                operation_id=row['operation_id'], ordinal=params['ordinal'], tool='delegate_task', resource=pa.SUBAGENT)
        child_id = str(uuid.uuid4())
        self.grants.delegate(row['operation_id'], params['ordinal'], arguments, child_id, analysis, limits)
        child = self.ops.store.create('border', child_id, owner_subject=row['owner_subject'], review=review,
                                      review_digest=c.sha256(review), trust_snapshot=row['trust_snapshot'])
        await self._dispatch(child)
        return {'operation_id': row['operation_id'], 'ordinal': params['ordinal'], 'authorized': True, 'child_operation_id': child_id}

    async def model(self, channel, params):
        self._running(channel, params, 'operation_id approval_digest attempt_id phase usage')
        if params['phase'] == 'authorize':
            c.require(params['usage'] is None, 'invalid_model_phase')
            self.grants.authorize_model(params['operation_id'])
        else:
            c.require(params['phase'] == 'charge', 'invalid_model_phase')
            self.grants.charge_model(params['operation_id'], params['usage'])
        return {'operation_id': params['operation_id'], 'phase': params['phase'], 'authorized': True}

    # -- results ---------------------------------------------------------------------
    def accept_result(self, row, envelope):
        ops = self.ops
        p = c.verify(envelope, row['trust_snapshot']['member'], pa.RESULT_V3)
        a = row['approval']['payload']
        c.require(all(p[k] == a[k] for k in ('operation_id', 'approval_id', 'principal', 'border', 'member', 'model_profile', 'grant')),
                  'result_binding_mismatch', 409)
        c.require(p['approval_sha256'] == row['approval_digest'] and p['analysis_sha256'] == c.sha256(a['analysis']), 'result_binding_mismatch', 409)
        c.require(row['attempt_id'] in (None, p['attempt_id']), 'attempt_conflict', 409)
        c.require(len(c.encode(p['output'])) <= a['limits']['max_output_bytes'], 'output_too_large')
        c.require(len(p['steps']) <= a['limits']['max_tool_calls'], 'result_exceeds_budget', 409)
        rd = c.digest(pa.RESULT_V3, p)
        if row['receipt_digest'] is not None:
            c.require(row['receipt_digest'] == rd, 'receipt_conflict', 409)
            return row
        ref = ops._audit('protected_result_accepted', row, receipt_digest=rd, attempt_id=p['attempt_id'], outcome=p['outcome'],
                         effect_status=p['effect_status'], error_code=p['error_code'],
                         steps=[[s['ordinal'], s['tool'], s['resource'], s['outcome']] for s in p['steps']])
        ack_payload = {'ack_id': str(uuid.uuid4()), 'operation_id': p['operation_id'], 'approval_id': p['approval_id'],
                       'attempt_id': p['attempt_id'], 'receipt_id': p['receipt_id'], 'receipt_sha256': rd,
                       'border': p['border'], 'member': p['member'], 'accepted_at_ms': ops.now(), 'audit_ref': ref}
        ack = ops.signer(pa.ACK_V3, ack_payload)
        c.verify(ack, row['trust_snapshot']['border'], pa.ACK_V3)
        state = {'succeeded': 'completed', 'failed': 'failed', 'refused': 'refused'}[p['outcome']]
        self.grants.withhold_if_out_of_scope(row['operation_id'])
        self.grants.close(row['operation_id'])
        return ops.store.transition('border', row['operation_id'], row['state'], state=state, receipt=envelope, receipt_digest=rd,
                                    ack=ack, ack_pending=1, attempt_id=p['attempt_id'], error_code=p['error_code'],
                                    audit_refs=dict(row['audit_refs'], accepted=ref))


def store_transition(ops, row, expected, **changes):
    return ops.store.transition('border', row['operation_id'], expected, **changes)


class AnalysisMember:
    def __init__(self, ops):
        self.ops = ops

    def catalog(self):
        executor = self.ops.executor
        c.require(executor is not None and hasattr(executor, 'analysis_catalog'), 'analysis_unavailable', 503)
        value = executor.analysis_catalog()
        c.require(value is not None, 'analysis_unavailable', 503)
        value = dict(value, member=self.ops.identity)
        validate_analysis_catalog(value)
        return value

    async def analysis_catalog(self, channel, params):
        c.exact(params, '')
        c.require(self.ops.role == 'member', 'wrong_role')
        self.ops._channel(channel, getattr(channel, 'protected_peer_binding', None))
        return self.catalog()

    def _check(self, payload):
        catalog = self.catalog()
        c.require(payload['model_profile'] in catalog['model_profiles'], 'profile_changed', 403)
        a = payload['analysis']
        c.require(any(b['tools'] == pa.network_tools(a['tools']) and all(b[k] == a[k] for k in ('tool_schema_sha256', 'endpoint_sha256', 'inventory_revision'))
                      for b in catalog['bindings']), 'tool_profile_changed', 403)

    async def submit(self, channel, envelope):
        ops = self.ops
        claimed = envelope['payload'].get('border')
        ops._channel(channel, claimed)
        cert = ops._trust(claimed)
        payload = c.verify(envelope, cert, pa.APPROVAL_V3)
        c.require(payload['member'] == ops.identity, 'foreign_member', 403)
        approval_digest = c.digest(pa.APPROVAL_V3, payload)
        old = ops.store.get('member', payload['operation_id'])
        if old:
            c.require(old['approval_digest'] == approval_digest, 'operation_conflict', 409)
            return ops._member_dto(old)
        c.require(payload['issued_at_ms'] <= ops.now() < payload['limits']['expires_at_ms'], 'approval_expired', 403)
        self._check(payload)
        try:
            row = ops.store.create('member', payload['operation_id'], owner_subject=payload['principal']['subject'],
                                   review=pa.review_from_payload(payload), review_digest=payload['review_sha256'], state='admitted',
                                   approval=envelope, trust_snapshot={'border': cert, 'member': ops._trust(ops.identity)})
        except c.ProtectedError as exc:
            old = ops.store.get('member', payload['operation_id'])
            if exc.code != 'operation_conflict' or not old or old['approval_digest'] != approval_digest:
                raise
            return ops._member_dto(old)
        task = asyncio.create_task(self.execute(row['operation_id'], channel))
        ops.workers.add(task)
        task.add_done_callback(ops.workers.discard)
        return ops._member_dto(row)

    async def execute(self, operation_id, channel):
        from .protected_runtime import RuntimeUnknown
        ops = self.ops
        row = ops.store.get('member', operation_id)
        try:
            attempt_id = str(uuid.uuid4())
            dispatch = ops._audit('protected_executor', dict(row, attempt_id=attempt_id))
            row = ops.store.claim_executor(operation_id, ops.now(), attempt_id=attempt_id)
            row = ops.store.transition('member', operation_id, 'executor_claimed', audit_refs={'approval': row['approval_digest'], 'dispatch': dispatch})
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            current = ops.store.get('member', operation_id)
            if current and current['state'] == 'admitted':
                ops.store.transition('member', operation_id, 'admitted', state='refused', error_code=getattr(exc, 'code', 'execution_unavailable'))
            return
        payload = row['approval']['payload']
        binding = {'operation_id': operation_id, 'approval_digest': row['approval_digest'], 'attempt_id': row['attempt_id']}

        async def ask(method, params):
            effect_channel = ops._execution_channel(channel)
            ops._channel(effect_channel, payload['border'])
            reply = await effect_channel.call(method, dict(binding, **params))
            c.require(isinstance(reply, dict) and reply.get('authorized') is True
                      and reply.get('operation_id') == operation_id, 'step_not_authorized', 403)

        async def gate(step, effect):
            # Every step: the Border's live decision, then the read, with no await in between
            # other than the read itself.
            c.require(ops.now() < payload['limits']['expires_at_ms'], 'approval_expired', 403)
            await ask('execution/analysis-step', {k: step[k] for k in ('ordinal', 'tool', 'arguments_sha256', 'resource')})
            return await effect()

        class ModelGate:
            async def authorize(self):
                await ask('execution/analysis-model', {'phase': 'authorize', 'usage': None})

            async def charge(self, usage):
                await ask('execution/analysis-model', {'phase': 'charge', 'usage': usage if isinstance(usage, dict) else None})

        def not_run(exc):
            # The Border answered with a definitive refusal: the Border-run effect did not happen.
            from .protected_runtime import RuntimeRefused
            refused = RuntimeRefused(exc.code)
            refused.effect_not_run = True
            return refused

        async def memory(tool, arguments, ordinal):
            effect_channel = ops._execution_channel(channel)
            ops._channel(effect_channel, payload['border'])
            try:
                reply = await effect_channel.call('execution/analysis-memory',
                                                  dict(binding, ordinal=ordinal, tool=tool, arguments=arguments))
            except c.ProtectedError as exc:
                raise not_run(exc) from None
            c.require(isinstance(reply, dict) and reply.get('authorized') is True and reply.get('operation_id') == operation_id
                      and isinstance(reply.get('result'), dict), 'step_not_authorized', 403)
            return reply['result']

        async def delegate(arguments, ordinal):
            """Spec 253: the Border signs the sub-agent's approval and submits it here; wait for its receipt."""
            effect_channel = ops._execution_channel(channel)
            ops._channel(effect_channel, payload['border'])
            try:
                reply = await effect_channel.call('execution/analysis-delegate', dict(binding, ordinal=ordinal, arguments=arguments))
            except c.ProtectedError as exc:
                raise not_run(exc) from None
            c.require(isinstance(reply, dict) and reply.get('authorized') is True and reply.get('operation_id') == operation_id
                      and isinstance(reply.get('child_operation_id'), str), 'step_not_authorized', 403)
            child = reply['child_operation_id']
            c.uuid_field(child)
            deadline = time.monotonic() + max(0, payload['limits']['expires_at_ms'] - ops.now()) / 1000
            while True:
                crow = ops.store.get('member', child)
                if crow is not None and crow['receipt'] is not None:
                    r = crow['receipt']['payload']
                    output = r['output'] if isinstance(r['output'], dict) else {}
                    answer = output.get('model_answer') if isinstance(output.get('model_answer'), str) else ''
                    return {'child_operation_id': child, 'outcome': r['outcome'], 'error_code': r['error_code'],
                            'steps': [[s['ordinal'], s['tool'], s['resource'], s['outcome']] for s in r['steps']],
                            'answer': answer[:pa.MAX_DELEGATE_ANSWER]}
                if crow is not None and crow['state'] in ('refused', 'outcome_unknown'):
                    return {'child_operation_id': child, 'outcome': crow['state'], 'error_code': crow['error_code'],
                            'steps': [], 'answer': ''}
                if time.monotonic() >= deadline:
                    raise RuntimeUnknown('subagent_outcome_unknown')
                await asyncio.sleep(0.2)

        tools = payload['analysis']['tools']
        extra = {**({'memory': memory} if any(t in pa.PERSONAL_TOOLS for t in tools) else {}),
                 **({'delegate': delegate} if any(t in pa.DELEGATION_TOOLS for t in tools) else {})}
        try:
            result = await ops.executor.run(payload, gate, model_gate=ModelGate(), **extra)
            steps = result['steps']
            terminal = {'output': result['output'], 'tool_evidence': result['tool_evidence'], 'usage': result['usage'],
                        'steps': steps, 'outcome': 'succeeded', 'effect_status': 'finished', 'error_code': None}
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            steps = ops.executor.analysis_steps(operation_id)
            finished = [s for s in steps if s['outcome'] == 'finished']
            unknown = isinstance(exc, RuntimeUnknown) or any(s['outcome'] == 'unknown' for s in steps)
            code = 'step_outcome_unknown' if unknown and any(s['outcome'] == 'unknown' for s in steps) else getattr(exc, 'code', 'executor_failed')
            evidence = (ops.executor.analysis_evidence(operation_id, steps)
                        if hasattr(ops.executor, 'analysis_evidence') else None) or None
            terminal = {'output': {'steps': steps, **({'tool': evidence} if evidence else {})}, 'tool_evidence': evidence,
                        'usage': {'available': False}, 'steps': steps,
                        'outcome': 'failed' if unknown else 'refused',
                        'effect_status': 'partial' if (finished or unknown) else 'not_started', 'error_code': code}
            if unknown and not steps:
                # The executor could not say whether a step ran: no receipt claims otherwise.
                ops.store.transition('member', operation_id, 'executor_claimed', state='outcome_unknown', error_code='step_outcome_unknown')
                return
        row = ops.store.transition('member', operation_id, 'executor_claimed', state='audit_pending', executor_result=terminal)
        await self.finish(row, terminal)

    async def finish(self, row, terminal):
        ops = self.ops
        if row['receipt'] is not None:
            return
        payload, output, error, outcome = row['approval']['payload'], terminal['output'], terminal['error_code'], terminal['outcome']
        if len(c.encode(output)) > payload['limits']['max_output_bytes']:
            output = {'error': 'output_overflow', 'raw_evidence_sha256': c.sha256(terminal['output']), 'steps': terminal['steps']}
            if len(c.encode(output)) > payload['limits']['max_output_bytes']:
                output = {'error': 'output_overflow', 'raw_evidence_sha256': c.sha256(terminal['output'])}
            error, outcome = 'output_overflow', 'failed'
        audit = ops._audit('protected_result', row, output_digest=c.sha256(output), tool_evidence_digest=c.sha256(terminal['tool_evidence']),
                           outcome=outcome, effect_status=terminal['effect_status'], error_code=error)
        receipt = {'receipt_id': str(uuid.uuid4()), 'operation_id': row['operation_id'], 'approval_id': row['approval_id'],
                   'approval_sha256': row['approval_digest'], 'attempt_id': row['attempt_id'], 'principal': payload['principal'],
                   'border': payload['border'], 'member': payload['member'], 'model_profile': payload['model_profile'],
                   'analysis_sha256': c.sha256(payload['analysis']), 'grant': payload['grant'],
                   'started_at_ms': row['started_ms'], 'finished_at_ms': max(ops.now(), row['started_ms']),
                   'outcome': outcome, 'effect_status': terminal['effect_status'], 'steps': terminal['steps'],
                   'output': output, 'output_sha256': c.sha256(output), 'tool_evidence_sha256': c.sha256(terminal['tool_evidence']),
                   'usage': terminal['usage'], 'audit_refs': dict(row['audit_refs'], result=audit), 'error_code': error}
        envelope = ops.signer(pa.RESULT_V3, receipt)
        c.verify(envelope, row['trust_snapshot']['member'], pa.RESULT_V3)
        ops.store.transition('member', row['operation_id'], 'audit_pending', state='result_ready', receipt=envelope,
                             receipt_digest=c.digest(pa.RESULT_V3, receipt), audit_refs=receipt['audit_refs'], error_code=error)

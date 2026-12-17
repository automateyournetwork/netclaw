"""Shared-agent grants, sessions, revocation and audit for non-owner users (spec 240, issue #472 7.1).

Standalone and NOT yet consumed by the signed protected contract. It is the tested core a later
reviewed contract version can call. Standard library only. Fails closed: any unknown grant, wrong
grantee, expired or revoked grant, tool or device outside the grant, or exhausted budget is a fixed
refusal code with no echo of caller values.

Model
- Only the owner principal can issue or revoke a grant. A grant names one grantee, one agent, the
  tools and devices that agent may use, a budget, and an expiry.
- A grantee opens a session on its own grant. A session spends a Budget. A session may spawn child
  sessions; a child's tools, devices and budget are subsets of the parent's, and revoking the parent
  (or its grant) stops every descendant.
- Every decision, allowed or refused, is appended to a hash-chained audit log that links principal,
  grant, session and parent session. The log holds identifiers and codes, never arguments or output.
"""
import hashlib
import json
import re
import threading
import time
import uuid

from .enterprise_budget import Budget, BudgetExceeded, KEYS

MAX_GRANT_TTL_MS = 24 * 3600 * 1000
MAX_DEPTH = 3
_ID = re.compile(r'^[A-Za-z0-9._:-]{1,200}$')
_ISSUERS = ('local', 'open-lab', 'device-key', 'entra')


class SharedError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def principal_key(principal):
    """Stable, path-safe identity for a validated principal. Subject is the stable id, never a name."""
    if (not isinstance(principal, dict) or principal.get('issuer') not in _ISSUERS
            or not isinstance(principal.get('subject'), str) or not _ID.match(principal['subject'])):
        raise SharedError('invalid_principal')
    return hashlib.sha256(('%s\0%s' % (principal['issuer'], principal['subject'])).encode()).hexdigest()[:32]


def _names(values, universe=None):
    if (not isinstance(values, (list, tuple, set, frozenset)) or not values
            or not all(isinstance(v, str) and _ID.match(v) for v in values)):
        raise SharedError('invalid_scope')
    values = frozenset(values)
    if universe is not None and not values <= universe:
        raise SharedError('scope_outside_universe')
    return values


class AuditLog:
    """Append-only, hash-chained. Detects edits, reordering and truncation of the middle."""

    def __init__(self):
        self._records, self._head, self._lock = [], '0' * 64, threading.Lock()

    def append(self, **fields):
        with self._lock:
            body = dict(fields, seq=len(self._records), prev=self._head)
            digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            self._records.append(dict(body, hash=digest))
            self._head = digest

    def records(self):
        with self._lock:
            return [dict(r) for r in self._records]

    @staticmethod
    def verify(records):
        prev = '0' * 64
        for i, rec in enumerate(records):
            body = {k: v for k, v in rec.items() if k != 'hash'}
            digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            if rec.get('seq') != i or rec.get('prev') != prev or rec.get('hash') != digest:
                return False
            prev = digest
        return True


class Grant:
    __slots__ = ('grant_id', 'agent_id', 'grantee', 'tools', 'devices', 'limits', 'not_after_ms', 'revoked')

    def __init__(self, grant_id, agent_id, grantee, tools, devices, limits, not_after_ms):
        self.grant_id, self.agent_id, self.grantee = grant_id, agent_id, grantee
        self.tools, self.devices, self.limits, self.not_after_ms = tools, devices, limits, not_after_ms
        self.revoked = False


class Session:
    def __init__(self, authority, grant, budget, tools, devices, parent, depth):
        self._a, self.grant, self.budget = authority, grant, budget
        self.tools, self.devices, self.parent, self.depth = tools, devices, parent, depth
        self.session_id = str(uuid.uuid4())
        self.children, self.closed = [], False

    # -- liveness -------------------------------------------------------------
    def _live(self):
        node = self
        while node is not None:
            if node.closed:
                return 'session_closed'
            node = node.parent
        if self.grant.revoked:
            return 'grant_revoked'
        if self._a.now() >= self.grant.not_after_ms:
            return 'grant_expired'
        return None

    def is_live(self):
        """True while the session, its ancestors and its grant are all still usable."""
        return self._live() is None

    def _audit(self, decision, code, **extra):
        self._a.audit.append(event=extra.pop('event', 'authorize'), decision=decision, code=code,
                             principal=self.grant.grantee, grant=self.grant.grant_id,
                             agent=self.grant.agent_id, session=self.session_id,
                             parent=self.parent.session_id if self.parent else None, **extra)

    def _refuse(self, code, **extra):
        self._audit('deny', code, **extra)
        raise SharedError(code)

    # -- use ---------------------------------------------------------------------
    def authorize_tool(self, tool, device):
        dead = self._live()
        if dead:
            self._refuse(dead, tool=str(tool)[:200] if isinstance(tool, str) else None)
        if not isinstance(tool, str) or tool not in self.tools:
            self._refuse('tool_not_granted')
        if not isinstance(device, str) or device not in self.devices:
            self._refuse('device_not_granted', tool=tool)
        try:
            self.budget.charge_tool_call(device)
        except BudgetExceeded as exc:
            self._refuse(exc.code, tool=tool)
        self._audit('allow', 'ok', tool=tool, device=device)

    def charge_model(self, input_tokens, output_tokens):
        dead = self._live()
        if dead:
            self._refuse(dead, event='model')
        try:
            self.budget.charge_model_call(input_tokens, output_tokens)
        except BudgetExceeded as exc:
            self._refuse(exc.code, event='model')
        self._audit('allow', 'ok', event='model')

    def spawn(self, tools, devices, limits=None):
        dead = self._live()
        if dead:
            self._refuse(dead, event='spawn')
        if self.depth + 1 > MAX_DEPTH:
            self._refuse('depth_exceeded', event='spawn')
        try:
            child_tools, child_devices = _names(tools), _names(devices)
        except SharedError as exc:
            self._refuse(exc.code, event='spawn')
        if not (child_tools <= self.tools and child_devices <= self.devices):
            self._refuse('child_scope_exceeds_parent', event='spawn')
        try:
            budget = self.budget.child(limits or {})
        except BudgetExceeded as exc:
            self._refuse(exc.code, event='spawn')
        child = Session(self._a, self.grant, budget, child_tools, child_devices, self, self.depth + 1)
        self.children.append(child)
        self._audit('allow', 'ok', event='spawn', child=child.session_id)
        return child

    def close(self):
        self.closed = True
        for child in self.children:
            child.close()
        self._audit('allow', 'ok', event='close')


class SharedAgentAuthority:
    def __init__(self, owner, *, tool_universe, device_universe=None, clock_ms=None):
        self._owner = principal_key(owner)
        self._tools, self._devices = frozenset(tool_universe), (frozenset(device_universe) if device_universe is not None else None)
        self.now = clock_ms or (lambda: int(time.time() * 1000))
        self.audit = AuditLog()
        self._grants, self._sessions, self._lock = {}, [], threading.Lock()

    def _owner_only(self, actor, event):
        try:
            who = principal_key(actor)
        except SharedError:
            self.audit.append(event=event, decision='deny', code='invalid_principal', principal=None)
            raise
        if who != self._owner:
            self.audit.append(event=event, decision='deny', code='owner_only', principal=who)
            raise SharedError('owner_only')
        return who

    def grant(self, actor, *, agent_id, grantee, tools, devices, limits, ttl_ms):
        self._owner_only(actor, 'grant')
        try:
            if not isinstance(agent_id, str) or not _ID.match(agent_id):
                raise SharedError('invalid_agent')
            who = principal_key(grantee)
            if who == self._owner:
                raise SharedError('grantee_is_owner')
            tools = _names(tools, self._tools)
            devices = _names(devices, self._devices)
            if (not isinstance(limits, dict) or set(limits) != set(KEYS)
                    or not all(type(v) is int and v > 0 for v in limits.values())):
                raise SharedError('budget_invalid')
            if type(ttl_ms) is not int or not 0 < ttl_ms <= MAX_GRANT_TTL_MS:
                raise SharedError('ttl_invalid')
        except SharedError as exc:
            self.audit.append(event='grant', decision='deny', code=exc.code, principal=self._owner)
            raise
        grant = Grant(str(uuid.uuid4()), agent_id, who, tools, devices, dict(limits), self.now() + ttl_ms)
        with self._lock:
            self._grants[grant.grant_id] = grant
        self.audit.append(event='grant', decision='allow', code='ok', principal=self._owner,
                          grant=grant.grant_id, grantee=who, agent=agent_id)
        return grant.grant_id

    def revoke(self, actor, grant_id):
        self._owner_only(actor, 'revoke')
        with self._lock:
            grant = self._grants.get(grant_id)
            if grant is None:
                self.audit.append(event='revoke', decision='deny', code='unknown_grant', principal=self._owner)
                raise SharedError('unknown_grant')
            grant.revoked = True
            sessions = [s for s in self._sessions if s.grant is grant]
        for session in sessions:           # stop in-flight work as well as new work
            session.budget.mark_unknown_outcome()
        self.audit.append(event='revoke', decision='allow', code='ok', principal=self._owner, grant=grant_id)

    def open_session(self, actor, grant_id):
        try:
            who = principal_key(actor)
        except SharedError:
            self.audit.append(event='open', decision='deny', code='invalid_principal', principal=None)
            raise
        with self._lock:
            grant = self._grants.get(grant_id)
        if grant is None:
            self.audit.append(event='open', decision='deny', code='unknown_grant', principal=who)
            raise SharedError('unknown_grant')
        if grant.grantee != who:
            # Same code as unknown, so a user cannot probe for another user's grant ids.
            self.audit.append(event='open', decision='deny', code='unknown_grant', principal=who, grant=grant_id)
            raise SharedError('unknown_grant')
        if grant.revoked or self.now() >= grant.not_after_ms:
            code = 'grant_revoked' if grant.revoked else 'grant_expired'
            self.audit.append(event='open', decision='deny', code=code, principal=who, grant=grant_id)
            raise SharedError(code)
        session = Session(self, grant, Budget(grant.limits), grant.tools, grant.devices, None, 0)
        with self._lock:
            self._sessions.append(session)
        session._audit('allow', 'ok', event='open')
        return session

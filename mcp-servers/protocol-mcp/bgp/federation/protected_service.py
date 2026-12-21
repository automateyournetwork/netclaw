"""Opt-in owner-approved operations over trusted iN2N; no legacy fallback."""
import asyncio
import hmac
import json
import inspect
from pathlib import Path
import secrets
import time
import uuid
from .protected_contract import (APPROVAL, RESULT, ACK, ProtectedError, ProtectedOutcomeUnknown,
    confirmation_method, decode, digest, encode, exact, ident, key_id, require, review_from_payload, sha256,
    sign, validate_binding, validate_review, verify, uuid_field, digest_field,
    validate_catalog_entry)
from .protected_store import ProtectedStore
from .protected_access import (OpenLabAccess, read_only_execution, require_lab_execution,
                               require_no_identity_store, validate_access)
from .protected_owner import OwnerAuthority, private_file, write_private


async def maybe_await(value):
    return await value if inspect.isawaitable(value) else value


def account_request(owner, method, params):
    """The private bridge accepts only the human account-management contract."""
    if method in ('owner.sso_login', 'owner.sso_refresh'):
        renewal = method == 'owner.sso_refresh'
        optional = ''.join(' ' + k for k in ('client_id', 'sid', 'proof_issued_at_ms', 'entitlements') if k in params)
        # Spec 209 FR-030: a renewal names the old session by its hash; the raw cookie never leaves the HUD.
        exact(params, 'issuer subject display_name jit fresh_until_ms' + (' session_hash' if renewal else '') + optional)
        require(('client_id' in params) == ('proof_issued_at_ms' in params) and ('sid' not in params or 'client_id' in params),
                'invalid_provider_session')
        if 'client_id' in params:
            require(isinstance(params['client_id'], str), 'invalid_provider_session')
        if renewal:
            require(isinstance(params['session_hash'], str) and len(params['session_hash']) == 64, 'invalid_session', 401)
        return owner.local.sso_admit(**params)
    if method == 'owner.sso_denied':
        # Spec 209 FR-007: `subject` is present only after the HUD verified the provider's token.
        exact(params, 'issuer client_id' + (' subject' if 'subject' in params else ''))
        return owner.local.sso_denied(params['issuer'], params['client_id'], params.get('subject'))
    if method == 'owner.sso_device_event':
        # Spec 209 FR-028: the Border audits each CLI/editor device sign-in approval or denial.
        exact(params, 'issuer client_id outcome kind started_at_ms source_address')
        return owner.local.sso_device_event(**params)
    if method == 'owner.sso_logout_event':
        optional = ''.join(' ' + k for k in ('subject', 'sid') if k in params)
        exact(params, 'issuer client_id jti issued_at_ms' + optional)
        return owner.local.sso_logout_event(**params)
    if method == 'owner.features':
        # Spec 209 BDR-29: without a session only `named` is returned (the HUD must
        # choose the sign-in form before anyone signs in). Everything else,
        # including resourceAuthorization, needs a current session.
        exact(params, 'cookie' if 'cookie' in params else '')
        signed_in = False
        if 'cookie' in params:
            try:
                owner.session(params['cookie'])
                signed_in = True
            except ProtectedError:
                signed_in = False
        if isinstance(owner, OwnerAuthority):
            with owner.locked() as db:
                owner._meta(db)
                from .policy_management import read_local
                named = owner.local.enabled(db)
                resource = named and read_local(db) is not None
        else:
            named, resource = True, hasattr(owner.local, 'resource_enabled') and owner.local.resource_enabled()
        return {'named': named, **({'resourceAuthorization': True} if signed_in and resource else {})}
    if method == 'owner.workspace_placement':
        exact(params, 'cookie placement')
        return owner.local.workspace_placement(params['cookie'], params['placement'])
    if method == 'owner.accounts':
        exact(params, 'cookie')
        return owner.local.list_accounts(params['cookie'])
    linking = method == 'owner.sso_link'
    exact(params, 'cookie csrf_token name issuer subject action' if linking else 'cookie csrf_token change')
    state = owner.session(params['cookie'])
    csrf = params['csrf_token']
    require(isinstance(csrf, str) and csrf.isascii() and hmac.compare_digest(csrf, state['csrf_token']),
            'csrf_refused', 403)
    if linking:
        return owner.local.sso_link(params['cookie'], params['name'], params['issuer'], params['subject'], params['action'])
    change = params['change']
    require(isinstance(change, dict) and isinstance(change.get('action'), str), 'invalid_account_change')
    action = change['action']
    fields = {'add': 'name display password admin', 'update': 'name display admin', 'disable': 'name',
              'enable': 'name', 'revoke': 'name', 'reset-password': 'name password',
              'change-password': 'current_password password',
              'allow-password-fallback': 'name', 'revoke-password-fallback': 'name'}
    require(action in fields, 'invalid_account_change')
    extra = ' current_password' if action == 'update' and 'current_password' in change else ''
    exact(change, 'action ' + fields[action] + extra)
    if 'admin' in change:
        require(type(change['admin']) is bool, 'invalid_account_change')
    owner.local.administer(params['cookie'], **change)
    return {'updated': True}


class ProtectedOperations:
    def __init__(self, manager, *, role, identity, signer, trust_resolver,
                 catalog_provider, owner=None, executor=None, audit_writer=None,
                 clock_ms=None, transport=None, channel_validator=None):
        require(role in ('border', 'member'), 'unsupported_role')
        validate_binding(identity, role)
        self.manager, self.role, self.identity = manager, role, identity
        self.signer, self.trust_resolver = signer, trust_resolver
        self.catalog_provider, self.owner, self.executor = catalog_provider, owner, executor
        self.now = clock_ms or (lambda: int(time.time() * 1000))
        self.transport, self.channel_validator = transport, channel_validator
        self.store = ProtectedStore(manager.db_path)
        self.audit_writer = audit_writer or self._audit_default
        self.workers = set()
        self.approval_schema, self.result_schema, self.ack_schema = APPROVAL, RESULT, ACK
        self.failure_recovery_lock = asyncio.Lock()
        self.bridge = None
        self.identity_forwarder = None
        self.retention, self.retention_task = None, None   # spec 209 T026
        from .protected_calculator import CombinedCoordinator
        self.combined = CombinedCoordinator(self)
        self._analysis_border = None   # spec 250: contract v3, created on first use
        self.analysis_ceilings = None

    @property
    def analysis_border(self):
        from .protected_analysis_service import AnalysisBorder, GrantStore
        require(self.role == 'border', 'wrong_role')
        if self._analysis_border is None:
            ceilings = self.analysis_ceilings
            if ceilings is None:
                source = Path(__file__).resolve().parents[4] / 'config' / 'enterprise-budgets.json'
                ceilings = json.loads(source.read_text())['ceilings']
            grants = GrantStore(self.manager.db_path, ceilings, clock_ms=self.now)
            grants.subject_active = self._subject_active
            self._analysis_border = AnalysisBorder(self, grants)
        return self._analysis_border

    def _subject_active(self, subject):
        """Spec 253 (AC14): an analysis, a sub-agent or background work continues only while the account
        that started it exists and is enabled."""
        local = getattr(self.owner, 'local', None)
        if local is None or not hasattr(self.owner, 'locked'):
            return True
        with self.owner.locked() as db:
            row = db.execute('SELECT disabled FROM local_account WHERE subject=?', (subject,)).fetchone()
        return row is not None and not row[0]

    @property
    def analysis_member(self):
        from .protected_analysis_service import AnalysisMember
        require(self.role == 'member', 'wrong_role')
        return AnalysisMember(self)

    # Spec 250: operator-bridge methods for contract v3 analyses.
    async def analysis_grant(self, params): return await self.analysis_border.grant(params)
    async def analysis_revoke_grant(self, params): return await self.analysis_border.revoke_grant(params)
    async def analysis_amend_grant(self, params): return await self.analysis_border.amend_grant(params)
    async def analysis_grants(self, params): return await self.analysis_border.list_grants(params)
    async def analysis_catalog(self, params): return await self.analysis_border.catalog(params)
    async def member_analysis_catalog(self, channel, params): return await self.analysis_member.analysis_catalog(channel, params)
    async def analysis_prepare(self, params): return await self.analysis_border.prepare(params)
    async def analysis_decision(self, params): return await self.analysis_border.decision(params)
    async def analysis_step(self, channel, params): return await self.analysis_border.step(channel, params)
    async def analysis_model(self, channel, params): return await self.analysis_border.model(channel, params)
    async def analysis_memory(self, channel, params): return await self.analysis_border.memory(channel, params)
    async def analysis_delegate(self, channel, params): return await self.analysis_border.delegate(channel, params)

    def _audit_default(self, event, record):
        from .gait import emit_protected
        return emit_protected(event, record=record, gait_dir=Path(self.manager.base_dir) / 'gait')

    def _audit(self, event, row, **extra):
        review = row['review']
        record = {'principal': review['principal'], 'operation_id': row['operation_id'],
                  'approval_id': row.get('approval_id'), 'approval_digest': row.get('approval_digest'),
                  'attempt_id': row.get('attempt_id'), 'member': review['member'], **extra}
        result = self.audit_writer(event, record)
        require(isinstance(result, str) and 0 < len(result) <= 200, 'audit_unavailable', 503)
        return result

    def _owner(self, context):
        require(self.role == 'border' and self.owner is not None, 'owner_unavailable', 503)
        from .protected_device import DeviceAuthority
        if isinstance(context, DeviceAuthority):
            return context.authorize(self)
        return self.owner.authorize(context)

    @property
    def open_lab(self):
        return isinstance(self.owner, OpenLabAccess)

    def _named(self):
        """Standalone named mode (spec 209 D-8, A-04): the legacy R14 path is refused."""
        if self.open_lab or not hasattr(self.owner, 'local') or not hasattr(self.owner, 'locked'):
            return False
        with self.owner.locked() as db:
            return self.owner.local.enabled(db)

    def _legacy_allowed(self):
        require(not self._named(), 'named_review_required', 403)

    def _owned(self, operation_id, principal, *, historical=False):
        row = self.store.get('border', operation_id)
        current = row is not None and (row['review']['principal'] == principal if self.open_lab
                                       else row['owner_subject'] == principal['subject'])
        require(row is not None and (current or
                historical and self.open_lab and principal['issuer'] != 'device-key'
                and row['review']['border'] == self.identity),
                'operation_not_found', 404)
        return row

    def _by_nonce(self, nonce, principal):
        if not self.open_lab or principal['issuer'] == 'device-key':
            return self.store.get('border', client_nonce=nonce, owner_subject=principal['subject'])
        # A nonce retained before the explicit lab cutover must not create a
        # second authority under the new audit principal. Ambiguity is refused.
        with self.store.connection() as conn:
            rows = conn.execute('SELECT * FROM protected_operation WHERE side=? AND client_nonce=?',
                                ('border', nonce)).fetchall()
        rows = [self.store.unpack(row) for row in rows]
        require(len(rows) <= 1, 'client_nonce_conflict', 409)
        if rows:
            return self._owned(rows[0]['operation_id'], principal, historical=True)
        return None

    def _view(self, row, principal):
        value = self._dto(row)
        if self.open_lab and row['review']['principal'] != principal:
            value['allowed_actions'] = ['reconcile']
        return value

    def _trust(self, binding):
        cert = self.trust_resolver(binding, historical=False)
        require(isinstance(cert, str) and key_id(cert) == binding['key_id'], 'authority_changed', 403)
        return cert

    def _channel(self, channel, binding):
        require(channel is not None and getattr(channel, 'strict', False) and getattr(channel, 'trusted', False), 'trusted_channel_required', 403)
        require(getattr(channel, 'attestation', None) == 'possession', 'possession_required', 403)
        current = getattr(channel, 'authority_current', None)
        if current is not None:
            require(current(), 'authority_revoked', 403)
        if self.channel_validator:
            require(self.channel_validator(channel, binding), 'foreign_channel', 403)
        else:
            require(getattr(channel, 'protected_peer_binding', None) == binding, 'foreign_channel', 403)
        self._trust(binding)

    async def _send(self, member_id, method, params):
        require(self.transport is not None, 'transport_unavailable', 503)
        return await self.transport(member_id, method, params)

    def _dto(self, row):
        receipt, ack = row.get('receipt'), row.get('ack')
        uncertain = row['state'] in ('reconciliation_required', 'outcome_unknown', 'audit_pending')
        approval = row.get('approval')
        return {'operation_id': row['operation_id'], 'client_nonce': row['client_nonce'],
                'revision': row['revision'], 'state': row['state'], 'review_digest': row['review_digest'],
                'review': row['review'], 'approval': None if not approval else {
                    'approval_id': row['approval_id'], 'digest': row['approval_digest'],
                    'expires_at_ms': approval['payload']['limits']['expires_at_ms']},
                'attempt_count': int(row['attempt_id'] is not None), 'reconciliation_required': uncertain,
                'may_have_executed': bool(row['attempt_id'] or row['effect_authorization'] or row['state'] in ('dispatch_pending', 'member_admitted', 'reconciliation_required')),
                'result': None if not receipt else self._result_view(row, receipt, ack),
                'error_code': row['error_code'], 'allowed_actions':
                    (['approve', 'deny'] if row['state'] == 'review_pending' else ['reconcile']) + ([] if row['revoked'] else ['revoke']),
                **self._lineage(row)}

    def _lineage(self, row):
        """Spec 253: a v3 analysis on the Border names its parent (if it is a sub-agent) and its sub-agents."""
        if self.role != 'border' or 'analysis' not in (row.get('review') or {}):
            return {}
        grants = self.analysis_border.grants
        return {'parent_operation_id': grants.parent(row['operation_id']), 'subagents': grants.children(row['operation_id'])}

    def _result_view(self, row, receipt, ack):
        view = {'verified': ack is not None, 'digest': row['receipt_digest'], 'durable_ack': ack is not None,
                'ack_delivery_pending': bool(row['ack_pending']), 'evidence': receipt['payload']}
        # Spec 252 (AC13): a v3 result that arrived after its scope ended keeps its signed receipt for
        # audit, but its data (tool evidence and model answer) is not shown to anyone.
        withheld = (self.analysis_border.grants.withheld(row['operation_id'])
                    if self.role == 'border' and 'analysis' in (row.get('review') or {}) else None)
        if withheld:
            evidence = dict(receipt['payload'], output={'withheld': withheld})
            view.update(evidence=evidence, withheld=withheld)
        return view

    async def catalog(self, params):
        exact(params, 'auth_context')
        with self._owner(params['auth_context']): pass
        self._legacy_allowed()
        members = await maybe_await(self.catalog_provider())
        members = members if isinstance(members, list) else [members]
        for entry in members:
            validate_catalog_entry(entry)
            self._trust(entry['member'])
        require(len({entry['member']['member_id'] for entry in members}) == len(members), 'ambiguous_catalog')
        members.sort(key=lambda entry: entry['member']['member_id'])
        result = {'revision': sha256(members), 'members': members, 'capabilities': ['calculator_combined_v1']}
        with self._owner(params['auth_context']): return result

    def _lab_execution(self, tools):
        if self.open_lab:
            require_lab_execution(self.owner.read_only_execution, tools)

    async def combined_prepare(self, params):
        from .protected_calculator import TOOLS
        self._legacy_allowed()
        self._lab_execution(TOOLS.values())
        return await self.combined.prepare(params)

    async def combined_status(self, params):
        return await self.combined.status(params)

    async def combined_cancel(self, params):
        return await self.combined.cancel(params)

    async def prepare(self, params):
        exact(params, 'auth_context client_nonce catalog_revision member_id model_profile_id tool arguments')
        ident(params['client_nonce'])
        self._legacy_allowed()
        self._lab_execution([params['tool']])
        with self._owner(params['auth_context']) as principal:
            old = self._by_nonce(params['client_nonce'], principal)
        candidate = {key: params[key] for key in ('catalog_revision', 'member_id', 'model_profile_id', 'tool', 'arguments')}
        candidate_digest = sha256(candidate)
        if old:
            require(old['candidate_digest'] == candidate_digest, 'client_nonce_conflict', 409)
            return await self.status({'auth_context': params['auth_context'], 'operation_id': old['operation_id']})
        catalog = await self.catalog({'auth_context': params['auth_context']})
        require(params['catalog_revision'] == catalog['revision'], 'catalog_changed', 409)
        member = next((entry for entry in catalog['members'] if entry['member']['member_id'] == params['member_id']), None)
        require(member is not None, 'member_not_available', 409)
        model = next((item for item in member['model_profiles'] if item['profile_id'] == params['model_profile_id']), None)
        tool = next((item for item in member['tools'] if item['tool'] == params['tool'] and item['arguments'] == params['arguments']), None)
        require(model is not None and tool is not None, 'selection_not_supported', 403)
        review_ttl = 180000 if model['provider'] == 'ollama' else 300000
        limits = dict(tool['limits'], expires_at_ms=self.now() + review_ttl)
        tool_call = {key: value for key, value in tool.items() if key != 'limits'}
        with self._owner(params['auth_context']) as principal:
            review = {'principal': principal, 'border': self.identity, 'member': member['member'],
                      'model_profile': model, 'tool_call': tool_call, 'limits': limits, 'change_request_ref': None}
            validate_review(review)
            # Immutable snapshots are trusted locally, never from submitted certificates.
            snapshot = {'border': self._trust(self.identity), 'member': self._trust(member['member'])}
            old = self._by_nonce(params['client_nonce'], principal)
            if old:
                require(old['candidate_digest'] == candidate_digest, 'client_nonce_conflict', 409)
                return self._view(old, principal)
            row = self.store.create('border', str(uuid.uuid4()), owner_subject=principal['subject'], review=review,
                                    review_digest=sha256(review), trust_snapshot=snapshot,
                                    client_nonce=params['client_nonce'], candidate_digest=candidate_digest)
            return self._dto(row)

    async def decision(self, params):
        method = confirmation_method(params, 'auth_context operation_id revision review_digest decision')
        require(params['decision'] in ('approve', 'deny'))
        with self._owner(params['auth_context']) as principal:
            row = self._owned(params['operation_id'], principal)
            require(row['review_digest'] == params['review_digest'], 'review_changed', 409)
            if row['state'] != 'review_pending':
                require((params['decision'] == 'deny' and row['state'] == 'refused') or (params['decision'] == 'approve' and row['approval'] is not None), 'decision_conflict', 409)
                return self._dto(row)
            require(type(params['revision']) is int and row['revision'] == params['revision'], 'revision_conflict', 409)
        if params['decision'] == 'approve':
            self._legacy_allowed()
            self._lab_execution([row['review']['tool_call']['tool']])
            require(self.now() < row['review']['limits']['expires_at_ms'], 'approval_expired', 403)
        if params['decision'] == 'approve' and self.store.combined_for_child(row['operation_id']):
            current = await self.catalog({'auth_context': params['auth_context']})
            member = next((m for m in current['members'] if m['member'] == row['review']['member']), None)
            expected = dict(row['review']['tool_call'], limits={k:v for k,v in row['review']['limits'].items() if k != 'expires_at_ms'})
            require(member is not None and row['review']['model_profile'] in member['model_profiles']
                    and expected in member['tools'], 'profile_changed', 403)
        draft = None
        audit_row = row
        if params['decision'] == 'approve':
            draft = dict(row['review'], approval_id=str(uuid.uuid4()), operation_id=row['operation_id'],
                         nonce=secrets.token_urlsafe(32), issued_at_ms=self.now(), review_sha256=row['review_digest'])
            audit_row = dict(row, approval_id=draft['approval_id'], approval_digest=digest(self.approval_schema, draft))
            if isinstance(self.owner, OwnerAuthority) and principal['issuer'] == 'local':
                self.owner.bind_approval(params['auth_context'], audit_row['approval_digest'])
        audit_ref = self._audit('protected_approval' if draft else 'protected_denial', audit_row,
                                **({'confirmation_method': method} if method is not None else {}))
        with self._owner(params['auth_context']) as principal:
            row = self._owned(params['operation_id'], principal)
            if row['state'] != 'review_pending':
                require((params['decision'] == 'approve' and row['approval'] is not None) or (params['decision'] == 'deny' and row['state'] == 'refused'), 'decision_conflict', 409)
                return self._dto(row)
            require(row['revision'] == params['revision'] and not row['revoked'], 'state_conflict', 409)
            if params['decision'] == 'deny':
                row = self.store.transition('border', row['operation_id'], 'review_pending', state='refused', error_code='owner_denied', audit_refs={'approval': audit_ref})
                return self._dto(row)
            require(self.now() < row['review']['limits']['expires_at_ms'], 'approval_expired', 403)
            self._trust(row['review']['member']); self._trust(self.identity)
            payload = draft
            require(payload['issued_at_ms'] <= self.now(), 'clock_rollback', 403)
            approval = self.signer(self.approval_schema, payload)
            verify(approval, row['trust_snapshot']['border'], self.approval_schema)
            row = self.store.transition('border', row['operation_id'], 'review_pending', state='approved',
                                       approval=approval, approval_digest=digest(self.approval_schema, payload), approval_nonce=payload['nonce'],
                                       approval_id=payload['approval_id'], audit_refs={'approval': audit_ref})
        dispatch_ref = self._audit('protected_dispatch', row)
        with self._owner(params['auth_context']) as principal:
            row = self._owned(params['operation_id'], principal)
            require(not row['revoked'] and self.now() < row['review']['limits']['expires_at_ms'], 'operation_revoked', 403)
            self._trust(row['review']['member'])
            row = self.store.transition('border', row['operation_id'], 'approved', state='dispatch_pending', audit_refs=dict(row['audit_refs'], dispatch=dispatch_ref))
        try:
            response = await self._send(row['review']['member']['member_id'], 'execution/submit', {'approval': row['approval']})
            require(isinstance(response, dict) and response.get('operation_id') == row['operation_id'], 'invalid_submit_response')
            current = self.store.get('border', row['operation_id'])
            row = self.store.transition('border', row['operation_id'], current['state'], state='member_admitted', attempt_id=response.get('attempt_id'))
        except Exception:
            current = self.store.get('border', row['operation_id'])
            if current['state'] == 'dispatch_pending':
                row = self.store.transition('border', row['operation_id'], 'dispatch_pending', state='reconciliation_required', error_code='submit_outcome_unknown')
        # Never return private data to a session revoked while the submit was in flight.
        with self._owner(params['auth_context']) as principal:
            return self._dto(self._owned(row['operation_id'], principal))

    async def status(self, params):
        require(set(params) in ({'auth_context', 'operation_id'}, {'auth_context', 'client_nonce'}))
        with self._owner(params['auth_context']) as principal:
            if 'operation_id' in params:
                row = self._owned(params['operation_id'], principal, historical=True)
            else:
                row = self._by_nonce(params['client_nonce'], principal)
                require(row is not None, 'operation_not_found', 404)
            return self._view(row, principal)

    async def revoke(self, params):
        exact(params, 'auth_context operation_id')
        with self._owner(params['auth_context']) as principal:
            row = self._owned(params['operation_id'], principal)
        self._audit('protected_revocation', row)
        with self._owner(params['auth_context']) as principal:
            self._owned(params['operation_id'], principal)
            return self._dto(self.store.revoke('border', params['operation_id']))

    async def reconcile(self, params):
        exact(params, 'auth_context operation_id')
        with self._owner(params['auth_context']) as principal:
            row = self._owned(params['operation_id'], principal, historical=True)
        if self.role == 'border' and 'analysis' in row['review']:
            # Spec 253: a parent's sub-agents are reconciled first (same user, so the same authority), so a
            # sub-agent's result is judged against its own scope, not its parent's completion.
            for child in self.analysis_border.grants.children(row['operation_id']):
                await self.reconcile({'auth_context': params['auth_context'], 'operation_id': child})
            row = self.store.get('border', row['operation_id'])
        if row['approval'] is not None:
            try:
                member = row['review']['member']['member_id']
                response = await self._send(member, 'execution/status', {'operation_id': row['operation_id']})
                require(response.get('operation_id') == row['operation_id'], 'invalid_status_response')
                if response.get('receipt_ready') and row['ack'] is None:
                    receipt = await self._send(member, 'execution/result', {'operation_id': row['operation_id']})
                    row = self._accept_result(row, receipt)
                elif response.get('state') == 'outcome_unknown' and row['ack'] is None:
                    row = self.store.transition('border', row['operation_id'], row['state'], state='reconciliation_required', error_code='member_outcome_unknown', attempt_id=response.get('attempt_id'))
                if row['ack'] is not None:
                    await self._send(member, 'execution/ack', {'ack': row['ack']})
                    row = self.store.transition('border', row['operation_id'], row['state'], ack_pending=0)
            except ProtectedError as exc:
                if exc.code not in ('transport_unavailable', 'operation_not_found'):
                    raise
            except Exception:
                pass  # A failed read or ACK delivery creates no new execution authority.
        with self._owner(params['auth_context']) as principal:
            return self._view(self._owned(row['operation_id'], principal, historical=True), principal)

    def _accept_result(self, row, envelope):
        from .protected_analysis import APPROVAL_V3
        if row['approval'] and row['approval']['schema'] == APPROVAL_V3:   # spec 250
            return self.analysis_border.accept_result(row, envelope)
        p = verify(envelope, row['trust_snapshot']['member'], self.result_schema)
        a = row['approval']['payload']
        require(all(p[k] == a[k] for k in ('operation_id', 'approval_id', 'principal', 'border', 'member', 'model_profile')), 'result_binding_mismatch', 409)
        require(p['approval_sha256'] == row['approval_digest'] and p['tool_call_sha256'] == sha256(a['tool_call']), 'result_binding_mismatch', 409)
        require(row['attempt_id'] in (None, p['attempt_id']), 'attempt_conflict', 409)
        require(len(encode(p['output'])) <= a['limits']['max_output_bytes'], 'output_too_large')
        rd = digest(self.result_schema, p)
        if row['receipt_digest'] is not None:
            require(row['receipt_digest'] == rd, 'receipt_conflict', 409)
            return row
        audit_ref = self._audit('protected_result_accepted', row, receipt_digest=rd, attempt_id=p['attempt_id'],
                                outcome=p['outcome'], effect_status=p['effect_status'], error_code=p['error_code'])
        ack_payload = {'ack_id': str(uuid.uuid4()), 'operation_id': p['operation_id'], 'approval_id': p['approval_id'],
                       'attempt_id': p['attempt_id'], 'receipt_id': p['receipt_id'], 'receipt_sha256': rd,
                       'border': p['border'], 'member': p['member'], 'accepted_at_ms': self.now(), 'audit_ref': audit_ref}
        ack = self.signer(self.ack_schema, ack_payload)
        verify(ack, row['trust_snapshot']['border'], self.ack_schema)
        state = {'succeeded': 'completed', 'failed': 'failed', 'refused': 'refused'}[p['outcome']]
        # Receipt and its ACK are one FULL synchronous transaction before completion.
        try:
            return self.store.transition('border', row['operation_id'], row['state'], state=state, receipt=envelope,
                                         receipt_digest=rd, ack=ack, ack_pending=1, attempt_id=p['attempt_id'], error_code=p['error_code'],
                                         audit_refs=dict(row['audit_refs'], accepted=audit_ref))
        except ProtectedError as exc:
            current = self.store.get('border', row['operation_id'])
            if exc.code not in ('state_conflict', 'immutable_evidence') or current['receipt_digest'] != rd or current['ack'] is None:
                raise
            return current

    async def named_read(self, params):
        from .named_delegation import start_read
        return await start_read(self, params)

    async def named_read_status(self, params):
        from .named_delegation import read_status
        return await read_status(self, params, reconcile=True)

    async def named_catalog(self, channel, params):
        from .named_delegation import named_catalog
        return await named_catalog(self, channel, params)

    async def named_submit(self, channel, params):
        from .named_delegation import member_submit
        return await member_submit(self, channel, params)

    async def named_ack(self, channel, params):
        from .named_delegation import accept_ack
        return accept_ack(self, channel, params)

    async def named_result(self, channel, params):
        from .named_delegation import member_result
        return member_result(self, channel, params)

    async def named_device_read(self, channel, params):
        from .named_device import read
        return await read(self, channel, params)

    async def named_device_result(self, channel, params):
        from .named_device import original
        return original(self, channel, params)

    async def named_inventory_resolve(self, channel, params):
        from .named_integration_read import member_resolve
        return await asyncio.to_thread(member_resolve, self, channel, params)

    async def named_knowledge_fact(self, channel, params):
        from .named_integration_read import member_fact
        return await asyncio.to_thread(member_fact, self, channel, params)

    async def named_evidence(self, channel, params):
        from .named_evidence import member
        return await member(self, channel, params)

    async def named_evidence_claim(self, channel, params):
        from .named_evidence import claim
        return await asyncio.to_thread(claim,self,channel,params)

    async def named_device_claim(self, channel, params):
        from .named_device import claim
        return await asyncio.to_thread(claim,self,channel,params)

    async def named_change_apply(self, channel, params):
        from .named_change_wire import member_apply
        return await member_apply(self, channel, params)

    async def named_change_result(self, channel, params):
        from .named_change_wire import member_result
        return member_result(self, channel, params)

    async def named_change_permit(self, channel, params):
        from .named_change_wire import origin_permit
        return await asyncio.to_thread(origin_permit, self, channel, params)

    async def named_claim(self, channel, params):
        from .named_delegation import origin_claim
        return origin_claim(self, channel, params)

    async def member_catalog(self, channel, params):
        exact(params, '')
        require(self.role == 'member', 'wrong_role')
        binding = getattr(channel, 'protected_peer_binding', None)
        self._channel(channel, binding)
        result = await maybe_await(self.catalog_provider())
        validate_catalog_entry(result)
        require(result['member'] == self.identity, 'catalog_identity_mismatch')
        return result

    async def submit(self, channel, params):
        exact(params, 'approval')
        require(self.role == 'member', 'wrong_role')
        envelope = params['approval']
        require(isinstance(envelope, dict) and isinstance(envelope.get('payload'), dict))
        from .protected_analysis import APPROVAL_V3
        if envelope.get('schema') == APPROVAL_V3:   # spec 250: contract v3 analysis
            return await self.analysis_member.submit(channel, envelope)
        claimed = envelope['payload'].get('border')
        self._channel(channel, claimed)
        cert = self._trust(claimed)
        payload = verify(envelope, cert, self.approval_schema)
        try:
            return await self._admit_payload(channel, envelope, payload, cert)
        except ProtectedError as exc:
            # Only a cryptographically verified payload can supply an audit principal.
            refused = {'operation_id': payload['operation_id'], 'review': review_from_payload(payload),
                       'approval_id': payload['approval_id'], 'approval_digest': digest(self.approval_schema, payload)}
            self._audit('protected_admission_refused', refused, outcome='refused',
                        effect_status='not_started', error_code=exc.code)
            raise

    async def _admit_payload(self, channel, envelope, payload, cert):
        require(payload['member'] == self.identity, 'foreign_member', 403)
        approval_digest = digest(self.approval_schema, payload)
        old = self.store.get('member', payload['operation_id'])
        if old:
            require(old['approval_digest'] == approval_digest, 'operation_conflict', 409)
            return self._member_dto(old)
        require(payload['issued_at_ms'] <= self.now() < payload['limits']['expires_at_ms'], 'approval_expired', 403)
        await self._check_catalog(payload)
        require(self.executor is not None, 'protected_runtime_unavailable', 503)
        review = review_from_payload(payload)
        try:
            row = self.store.create('member', payload['operation_id'], owner_subject=payload['principal']['subject'],
                                    review=review, review_digest=payload['review_sha256'], state='admitted', approval=envelope,
                                    trust_snapshot={'border': cert, 'member': self._trust(self.identity)})
        except ProtectedError as exc:
            old = self.store.get('member', payload['operation_id'])
            if exc.code != 'operation_conflict' or not old or old['approval_digest'] != approval_digest:
                raise
            return self._member_dto(old)
        task = asyncio.create_task(self._execute(row['operation_id'], channel))
        self.workers.add(task)
        task.add_done_callback(self.workers.discard)
        return self._member_dto(row)

    async def _check_catalog(self, payload):
        catalog = await maybe_await(self.catalog_provider())
        validate_catalog_entry(catalog)
        require(catalog['member'] == payload['member'] and payload['model_profile'] in catalog['model_profiles'], 'profile_changed', 403)
        expected = payload['tool_call']
        entry = next((item for item in catalog['tools'] if {key: value for key, value in item.items() if key != 'limits'} == expected), None)
        require(entry is not None, 'tool_profile_changed', 403)
        require(all(payload['limits'][key] == value for key, value in entry['limits'].items() if key != 'expires_at_ms'), 'limits_changed', 403)

    def _member_dto(self, row):
        return {'operation_id': row['operation_id'], 'state': row['state'], 'attempt_id': row['attempt_id'],
                'receipt_ready': row['receipt'] is not None, 'receipt_digest': row['receipt_digest'],
                'effect_claimed': bool(row['effect_claimed']), 'error_code': row['error_code']}

    def _member_lookup(self, channel, operation_id):
        row = self.store.get('member', operation_id)
        require(row is not None, 'operation_not_found', 404)
        self._channel(channel, row['review']['border'])
        return row

    async def member_status(self, channel, params):
        exact(params, 'operation_id')
        row = self._member_lookup(channel, params['operation_id'])
        if row['state'] == 'outcome_unknown' and not row['effect_finished'] and hasattr(self, 'config'):
            async with self.failure_recovery_lock:
                row = self._member_lookup(channel, params['operation_id'])
                if row['state'] == 'outcome_unknown' and not row['effect_finished'] and not any(not task.done() for task in self.workers):
                    from .protected_failure_recovery import verify_known_netbox_failure
                    try:
                        verified = await verify_known_netbox_failure(row, self.config)
                    except (ProtectedError, OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                        # An incomplete, conflicting or unsafe proof is still
                        # unknown. Never synthesize a refusal from missing data.
                        verified = None
                    if verified is not None:
                        self._channel(channel, row['review']['border'])
                        recovery_ref = self._audit('protected_failure_recovery', row,
                            failure_proof_digest=sha256(verified.proof), original_state=row['state'],
                            original_error_code=row['error_code'], outcome='failed', effect_status='finished',
                            http_status=verified.proof['http_status'])
                        row = self.store.complete_known_netbox_failure(verified, recovery_ref)
        if row['state'] == 'outcome_unknown' and row['effect_finished'] and row['executor_result'] is None:
            terminal = {'output': {'tool_evidence': row['tool_evidence']}, 'tool_evidence': row['tool_evidence'],
                        'usage': {'available': False}, 'effective_model_profile': row['review']['model_profile'],
                        'outcome': 'failed', 'effect_status': 'finished', 'error_code': 'interrupted_after_effect'}
            row = self.store.transition('member', row['operation_id'], 'outcome_unknown', state='audit_pending', executor_result=terminal)
        if row['state'] == 'audit_pending' and row['executor_result'] is not None:
            await self._finish(row, row['executor_result'])
            row = self.store.get('member', row['operation_id'])
        return self._member_dto(row)

    async def member_result(self, channel, params):
        exact(params, 'operation_id')
        row = self._member_lookup(channel, params['operation_id'])
        require(row['receipt'] is not None, 'result_not_ready', 409)
        return row['receipt']

    async def acknowledge(self, channel, params):
        exact(params, 'ack')
        envelope = params['ack']
        require(isinstance(envelope, dict) and isinstance(envelope.get('payload'), dict))
        row = self._member_lookup(channel, envelope['payload'].get('operation_id'))
        from .protected_analysis import ACK_V3, APPROVAL_V3
        p = verify(envelope, row['trust_snapshot']['border'], ACK_V3 if row['approval']['schema'] == APPROVAL_V3 else self.ack_schema)
        require(row['receipt'] is not None, 'result_not_ready', 409)
        receipt = row['receipt']['payload']
        require(all(p[k] == receipt[k] for k in ('operation_id', 'approval_id', 'attempt_id', 'receipt_id', 'border', 'member')) and p['receipt_sha256'] == row['receipt_digest'], 'ack_binding_mismatch', 409)
        if row['ack']:
            require(row['ack']['payload'] == p, 'ack_conflict', 409)
        else:
            row = self.store.transition('member', row['operation_id'], 'result_ready', state='acknowledged', ack=envelope)
        return self._member_dto(row)

    async def effect_authorize(self, channel, params):
        exact(params, 'operation_id approval_digest attempt_id tool_call_digest')
        uuid_field(params['operation_id']); uuid_field(params['attempt_id'])
        digest_field(params['approval_digest']); digest_field(params['tool_call_digest'])
        require(self.role == 'border', 'wrong_role')
        row = self.store.get('border', params['operation_id'])
        require(row is not None, 'operation_not_found', 404)
        self._channel(channel, row['review']['member'])
        require(row['approval_digest'] == params['approval_digest'] and sha256(row['review']['tool_call']) == params['tool_call_digest'], 'effect_binding_mismatch', 409)
        require(row['attempt_id'] in (None, params['attempt_id']), 'attempt_conflict', 409)
        require(row['approval']['payload']['issued_at_ms'] <= self.now() < row['review']['limits']['expires_at_ms'], 'approval_expired', 403)
        # Spec 209 A-04: an R14 approval (owner or phone) never takes effect in named mode,
        # including one issued before named mode was turned on.
        self._legacy_allowed()
        # Revocation and authorization compete in the same SQLite transaction.
        if isinstance(self.owner, OwnerAuthority) and row['review']['principal']['issuer'] == 'local':
            with self.owner.effect_authority(row['approval_digest']):
                authorization = self.store.authorize_effect(row['operation_id'], dict(params))
        else:
            authorization = self.store.authorize_effect(row['operation_id'], dict(params))
        return dict(authorization, authorized=True)

    def _execution_attempt(self, row):
        return str(uuid.uuid4())

    def _execution_channel(self, channel):
        return channel

    async def _authorize_native(self, channel, binding):
        authorization = await channel.call('execution/effect-authorize', binding)
        require(authorization == dict(binding, authorized=True), 'effect_not_authorized', 403)
        return authorization

    async def _run_guarded(self, row, payload, gate):
        return await self.executor.run(payload, gate)

    async def _execute(self, operation_id, channel):
        row = self.store.get('member', operation_id)
        try:
            attempt_id = self._execution_attempt(row)
            dispatch = self._audit('protected_executor', dict(row, attempt_id=attempt_id))
            row = self.store.claim_executor(operation_id, self.now(), attempt_id=attempt_id)
            row = self.store.transition('member', operation_id, 'executor_claimed', audit_refs={'approval': row['approval_digest'], 'dispatch': dispatch})
            payload = row['approval']['payload']
            retained = {'called': False, 'finished': False, 'evidence': None}
            async def gate(proposed_tool_call, invoke_exact_effect):
                require(callable(invoke_exact_effect), 'invalid_effect_callback')
                require(proposed_tool_call == payload['tool_call'], 'tool_call_changed', 403)
                require(not retained['called'], 'effect_already_claimed', 409)
                retained['called'] = True
                effect_channel = self._execution_channel(channel)
                self._channel(effect_channel, payload['border'])
                await self._check_catalog(payload)
                require(payload['issued_at_ms'] <= self.now() < payload['limits']['expires_at_ms'], 'approval_expired', 403)
                binding = {'operation_id': operation_id, 'approval_digest': row['approval_digest'],
                           'attempt_id': row['attempt_id'], 'tool_call_digest': sha256(payload['tool_call'])}
                authorization = await self._authorize_native(effect_channel, binding)
                self._channel(effect_channel, payload['border'])
                require(self.now() < payload['limits']['expires_at_ms'], 'approval_expired', 403)
                effect_ref = self._audit('protected_effect', row)
                self.store.claim_effect(operation_id, authorization)
                self.store.transition('member', operation_id, 'effect_claimed', audit_refs=dict(row['audit_refs'], effect=effect_ref))
                # No asynchronous boundary between durable claim and invocation.
                evidence = await invoke_exact_effect()
                encode(evidence)  # Reject unrepresentable evidence; retain the spent fence.
                retained.update(finished=True, evidence=evidence)
                self.store.transition('member', operation_id, 'effect_claimed', tool_evidence=evidence, effect_finished=1)
                return evidence
            try:
                result = await self._run_guarded(row, payload, gate)
                require(isinstance(result, dict) and set(result) == {'output', 'tool_evidence', 'usage', 'effective_model_profile'}, 'invalid_executor_result')
                require(result['effective_model_profile'] == payload['model_profile'], 'effective_profile_mismatch')
                require(result['tool_evidence'] == retained['evidence'], 'tool_evidence_mismatch')
                require(retained['finished'], 'no_tool_effect')
                terminal = dict(result, outcome='succeeded', effect_status='finished', error_code=None)
            except BaseException as exc:
                if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
                current = self.store.get('member', operation_id)
                if not retained['finished'] and (current['effect_claimed'] or isinstance(exc, ProtectedOutcomeUnknown) or not isinstance(exc, ProtectedError)):
                    self.store.transition('member', operation_id, current['state'], state='outcome_unknown', error_code='effect_outcome_unknown')
                    return
                terminal = {'output': {'tool_evidence': retained['evidence']} if retained['finished'] else {},
                            'tool_evidence': retained['evidence'], 'usage': {'available': False},
                            'effective_model_profile': payload['model_profile'],
                            'outcome': 'failed' if retained['finished'] else 'refused',
                            'effect_status': 'finished' if retained['finished'] else 'not_started',
                            'error_code': getattr(exc, 'code', 'executor_failed')}
            row = self.store.get('member', operation_id)
            # Durable pending result survives post-effect GAIT/sign/storage failure.
            row = self.store.transition('member', operation_id, row['state'], state='audit_pending', executor_result=terminal)
            await self._finish(row, terminal)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)): raise
            current = self.store.get('member', operation_id)
            if current and current['state'] in ('admitted', 'executor_claimed', 'effect_claimed'):
                self.store.transition('member', operation_id, current['state'], state='outcome_unknown' if current['attempt_id'] else 'refused', error_code=getattr(exc, 'code', 'execution_unavailable'))

    async def _finish(self, row, terminal):
        if row['receipt'] is not None: return
        payload, output = row['approval']['payload'], terminal['output']
        error, outcome = terminal['error_code'], terminal['outcome']
        if len(encode(output)) > payload['limits']['max_output_bytes']:
            output = {'error': 'output_overflow', 'raw_evidence_sha256': sha256(terminal['output'])}
            error, outcome = 'output_overflow', 'failed'
        audit = self._audit('protected_result', row, output_digest=sha256(output), tool_evidence_digest=sha256(terminal['tool_evidence']),
                            outcome=outcome, effect_status=terminal['effect_status'], error_code=error)
        receipt = {'receipt_id': str(uuid.uuid4()), 'operation_id': row['operation_id'], 'approval_id': row['approval_id'],
                   'approval_sha256': row['approval_digest'], 'attempt_id': row['attempt_id'],
                   'principal': payload['principal'], 'border': payload['border'], 'member': payload['member'],
                   'model_profile': payload['model_profile'], 'tool_call_sha256': sha256(payload['tool_call']),
                   'started_at_ms': row['started_ms'], 'finished_at_ms': max(self.now(), row['started_ms']),
                   'outcome': outcome, 'effect_status': terminal['effect_status'], 'output': output,
                   'output_sha256': sha256(output), 'tool_evidence_sha256': sha256(terminal['tool_evidence']),
                   'usage': terminal['usage'], 'audit_refs': dict(row['audit_refs'], result=audit), 'error_code': error}
        if self.result_schema.endswith('.v2'):
            receipt['cluster'] = payload['cluster']
        envelope = self.signer(self.result_schema, receipt)
        verify(envelope, row['trust_snapshot']['member'], self.result_schema)
        try:
            self.store.transition('member', row['operation_id'], 'audit_pending', state='result_ready', receipt=envelope,
                                  receipt_digest=digest(self.result_schema, receipt), audit_refs=receipt['audit_refs'], error_code=error)
        except ProtectedError as exc:
            current = self.store.get('member', row['operation_id'])
            if exc.code != 'state_conflict' or current['receipt'] is None:
                raise
            # Another reconciler durably completed this same immutable attempt.
            require(current['executor_result'] == terminal, 'receipt_conflict', 409)

    async def start(self):
        self.store.recover()
        if isinstance(self.owner, OwnerAuthority) and (self.owner.directory/'identity-notifications.json').is_file() and self.identity_forwarder is None:
            from .local_audit_delivery import forward_pending
            self.identity_forwarder = asyncio.create_task(forward_pending(self.owner))
        if isinstance(self.owner, OwnerAuthority) and self.retention_task is None:
            from .identity_retention import standalone_sweeper
            self.retention = self.retention or standalone_sweeper(self.owner)
            self.retention_task = asyncio.create_task(self.retention.run())

    async def close(self):
        if self.retention_task:
            self.retention_task.cancel()
            await asyncio.gather(self.retention_task, return_exceptions=True)
            self.retention_task = None
        if self.identity_forwarder:
            self.identity_forwarder.cancel()
            await asyncio.gather(self.identity_forwarder,return_exceptions=True)
            self.identity_forwarder = None
        if self.bridge: await self.bridge.close()
        # Cancellation does not release any spent execution/effect claim.
        for worker in list(self.workers): worker.cancel()
        if self.workers: await asyncio.gather(*self.workers, return_exceptions=True)
        if self.executor and hasattr(self.executor, 'close'):
            await maybe_await(self.executor.close())


class OperatorBridge:
    """Fixed bounded local transport. Bearer is only in an owned environment file."""
    def __init__(self, service, state_dir, installation_id):
        self.service, self.state_dir, self.installation = service, Path(state_dir), installation_id
        self.server = None
        content = private_file(self.state_dir / 'protected-operator.env', 4096).decode('ascii')
        lines = [line.strip() for line in content.splitlines() if line.strip() and not line.lstrip().startswith('#')]
        require(len(lines) == 1 and lines[0].startswith('NETCLAW_PROTECTED_OPERATOR_TOKEN='), 'bridge_credential_invalid', 503)
        self.token = lines[0].split('=', 1)[1].strip().strip('"').strip("'")
        require(len(self.token) >= 43 and len(self.token) <= 200 and self.token.isascii() and '\n' not in self.token, 'bridge_credential_invalid', 503)
        self.generation = str(uuid.uuid4())

    async def start(self):
        self.server = await asyncio.start_server(self._handle, '127.0.0.1', 0, limit=16384)
        port = self.server.sockets[0].getsockname()[1]
        write_private(self.state_dir / 'protected-operator.json', {'schemaVersion': 1, 'installationId': self.installation,
                      'port': port, 'generation': self.generation, 'credentialVariable': 'NETCLAW_PROTECTED_OPERATOR_TOKEN'})
        return port

    async def close(self):
        if self.server:
            self.server.close(); await self.server.wait_closed()

    async def _handle(self, reader, writer):
        status, result = 200, None
        try:
            header = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)
            require(len(header) <= 16384)
            lines = header.decode('ascii').split('\r\n')
            require(lines[0] == 'POST /operator HTTP/1.1', 'invalid_bridge_request')
            headers = {}
            for line in lines[1:]:
                if not line: continue
                require(':' in line)
                name, value = line.split(':', 1); name = name.lower()
                require(name not in headers)
                headers[name] = value.strip()
            require('transfer-encoding' not in headers and headers.get('content-type', '').split(';')[0] == 'application/json')
            require(secrets.compare_digest(headers.get('authorization', ''), 'Bearer ' + self.token), 'bridge_unauthorized', 401)
            require(headers.get('content-length', '').isdigit())
            length = int(headers['content-length']); require(0 < length <= 1024 * 1024)
            body = decode(await asyncio.wait_for(reader.readexactly(length), 10))
            exact(body, 'method params')
            method, params = body['method'], body['params']
            require(isinstance(params, dict))
            require(not self.service.open_lab or not method.startswith('owner.'), 'method_refused', 404)
            if method == 'cluster.discovery':
                exact(params, '')
                require(hasattr(self.service, 'cluster_discovery'), 'cluster_unavailable', 404)
                result = await self.service.cluster_discovery()
            elif method == 'cluster.info':
                require(hasattr(self.service, 'cluster_info'), 'cluster_unavailable', 404)
                result = await self.service.cluster_info(params)
            elif method in ('mobile.enrollment.info', 'mobile.enrollment.issue', 'mobile.enrollment.status'):
                # Spec 209 FR-005: phones enroll only on an open-lab Border with the read-only opt-in.
                lab_opt_in = (getattr(self.service.owner, 'read_only_execution', False)
                              or getattr(self.service, 'lab_read_only', False))
                require(self.service.open_lab and lab_opt_in, 'owner_issuance_unqualified', 403)
                require('auth_context' in params, 'lab_context_refused', 403)
                with self.service._owner(params['auth_context']):
                    args = {key: value for key, value in params.items() if key != 'auth_context'}
                    issuer = self.service.mobile_enrollment
                    result = await maybe_await(getattr(issuer, method.rsplit('.', 1)[1])(args))
            elif method == 'owner.team_knowledge':
                from .team_knowledge import handle
                result = await asyncio.to_thread(handle, self.service, params)
            elif method == 'owner.access':
                from .named_access import handle_access
                result = await handle_access(self.service, params)
            elif method in ('owner.sso_login', 'owner.sso_refresh', 'owner.sso_link', 'owner.sso_logout_event', 'owner.sso_denied',
                            'owner.sso_device_event'):
                require(self.service.role == 'border' and self.service.owner is not None, 'method_refused', 404)
                result = await asyncio.to_thread(account_request, self.service.owner, method, params)
            elif method in ('owner.features', 'owner.accounts', 'owner.manage', 'owner.workspace_placement'):
                result = await asyncio.to_thread(account_request, self.service.owner, method, params)
            elif method == 'owner.admin':
                # Spec 210 T029/T030: HUD administrator screens; refusals and changes are audited.
                from .admin_actions import handle as admin_handle
                result = await admin_handle(self.service, params, to_thread=asyncio.to_thread)
            elif method == 'owner.retention_status':
                # Spec 209 T026: administrators only; the policy, last purge per store, watermark and alarms.
                exact(params, 'cookie')
                require(self.service.role == 'border' and self.service.owner is not None, 'method_refused', 404)
                await asyncio.to_thread(self.service.owner.local.require_administrator, params['cookie'])
                retention = getattr(self.service, 'retention', None)
                require(retention is not None, 'retention_unavailable', 503)
                result = await asyncio.to_thread(retention.report)
            elif method == 'owner.audit_secrets':
                # Spec 209 T043: read-only; administrators only (enforced by `events`).
                exact(params, 'cookie')
                require(self.service.role == 'border' and self.service.owner is not None, 'method_refused', 404)
                from .identity_policy import audit_secrets
                result = await asyncio.to_thread(audit_secrets, self.service.owner.local, params['cookie'])
            elif method == 'owner.login':
                if 'ticket' in params:
                    exact(params, 'ticket')
                    require(isinstance(self.service.owner, OwnerAuthority), 'ticket_disabled', 403)
                    result = self.service.owner.login(params['ticket'])
                else:
                    exact(params, 'username password')
                    result = await asyncio.to_thread(self.service.owner.local.authenticate, params['username'], params['password'])
            elif method == 'owner.session':
                exact(params, 'cookie'); result = await asyncio.to_thread(self.service.owner.session, params['cookie'])
            elif method == 'owner.logout':
                exact(params, 'cookie csrf_token')
                result = await asyncio.to_thread(self.service.owner.logout, params['cookie'], params['csrf_token'])
            else:
                require(method in ('catalog', 'prepare', 'decision', 'status', 'reconcile', 'revoke', 'combined_prepare', 'combined_status', 'combined_cancel',
                                   'analysis_grant', 'analysis_revoke_grant', 'analysis_amend_grant', 'analysis_grants', 'analysis_catalog',
                                   'analysis_prepare', 'analysis_decision'), 'method_refused', 403)
                result = await getattr(self.service, method)(params)
            response = {'ok': True, 'result': result}
        except ProtectedError as exc:
            status, response = exc.status, {'ok': False, 'error': {'code': exc.code}}
        except Exception:
            status, response = 503, {'ok': False, 'error': {'code': 'protected_service_unavailable'}}
        data = encode(response)
        writer.write(('HTTP/1.1 %d Response\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % (status, len(data))).encode() + data)
        try: await writer.drain()
        finally: writer.close(); await writer.wait_closed()


def validate_profile(config, *, role=None, identity=None):
    """A Border cannot silently ignore a supplied local executor/credential catalog."""
    require(isinstance(config, dict), 'protected_profile_invalid')
    selected_role = config.get('role')
    require(selected_role in ('border', 'member'), 'unsupported_role')
    ha = type(config.get('schemaVersion')) is int and config['schemaVersion'] == 2
    if ha:
        exact(config, 'schemaVersion role identity access ha' if selected_role == 'border'
              else 'schemaVersion role identity catalog runtime ha')
        exact(config['ha'], 'config_file config_sha256')
        path = config['ha']['config_file']
        require(isinstance(path, str) and 0 < len(path) <= 4096 and '\x00' not in path
                and Path(path).is_absolute(), 'protected_profile_invalid')
        digest_field(config['ha']['config_sha256'])
    else:
        exact(config, ('schemaVersion role identity' + (' access' if 'access' in config else '')) if selected_role == 'border'
              else 'schemaVersion role identity catalog runtime border')
    if ha and selected_role == 'border' and config.get('access') == {'mode': 'named-local'}:
        pass  # The HA factory also requires the matching signed group policy.
    elif 'access' in config:
        validate_access(config['access'])
    require(type(config['schemaVersion']) is int and config['schemaVersion'] in (1, 2), 'protected_profile_invalid')
    validate_binding(config['identity'], selected_role)
    if role is not None:
        require(selected_role == role and config['identity'] == identity, 'local_authority_changed', 403)
    return config


def from_service(service):
    """Production-only factory: fixed private configuration and enrolled trust."""
    runtime, risk = service.runtime, service.risk
    require(runtime.installation is not None, 'installation_uninitialized', 503)
    config = validate_profile(decode(private_file(runtime.state / 'protected-profile.json')))
    if config['schemaVersion'] == 2:
        from .ha.factory import from_service as from_ha_service
        return from_ha_service(service, config)
    from .ha.config import require_ha
    require_ha(runtime.state, None)
    original_profile = encode(config)
    role = config.get('role'); require(role in ('border', 'member'), 'unsupported_role')
    require((role == 'border') == risk.is_border(), 'role_mismatch', 503)
    identity = config['identity']; validate_binding(identity, role)
    require(identity['installation_id'] == runtime.installation, 'installation_mismatch', 403)
    if role == 'border':
        own_cert, own_key = risk.hub_credential()
        require(identity['identity'] == (risk.get_risk() or {}).get('risk_name', '') + '/border', 'identity_mismatch', 403)
    else:
        own_cert = risk.self_cert_pem()
        own_key = (risk.keys_dir / 'self.key').read_text()
        enrollment = risk.protected_enrollment()
        require(enrollment is not None and enrollment['enrollment_generation'] == identity['enrollment_generation'] and enrollment['member_id'] == identity['member_id'] and enrollment['installation_id'] == runtime.installation, 'protected_enrollment_required', 503)
    require(key_id(own_cert) == identity['key_id'], 'identity_key_mismatch', 403)

    def current_profile():
        try:
            current = validate_profile(decode(private_file(runtime.state / 'protected-profile.json')),
                                       role=role, identity=identity)
            require(encode(current) == original_profile, 'local_profile_changed', 403)
            # Trust is rechecked after remote effect authorization awaits. Bind
            # that final reread too, so drift during the await cannot execute an
            # old child merely because role/identity still match.
            if role == 'member' and hasattr(executor, 'validate_catalog'):
                executor.validate_catalog(current['catalog'], runtime_config=current['runtime'])
            return current
        except Exception:
            if hasattr(executor, 'invalidate'):
                executor.invalidate()
            raise

    def trust(binding, historical=False):
        current_configuration = current_profile()
        require(not historical, 'recorded_snapshot_required')
        require(isinstance(binding, dict), 'missing_authority', 403)
        if binding == identity:
            if role == 'member':
                current = risk.protected_enrollment()
                require(current and current['enrollment_generation'] == binding['enrollment_generation'], 'authority_changed', 403)
            return own_cert
        if role == 'border':
            member = risk.get_member(binding.get('member_id')) or {}
            require(member.get('state') in ('enrolled', 'active', 'unreachable') and
                    member.get('key_fingerprint') == binding.get('key_id') and
                    member.get('enrollment_generation') == binding.get('enrollment_generation') and
                    member.get('installation_id') == binding.get('installation_id'), 'member_authority_changed', 403)
            return member['pinned_key']
        require(binding == current_configuration.get('border'), 'border_authority_changed', 403)
        channel = service.border_channel
        require(channel is not None and getattr(channel, 'protected_peer_binding', None) == binding and getattr(channel, 'protected_peer_certificate', None), 'border_unavailable', 503)
        return channel.protected_peer_certificate

    def validate_channel(channel, binding):
        if role == 'border':
            return (channel is service.member_channels.get(binding.get('member_id')) and
                    getattr(channel, 'member_id', None) == binding.get('member_id') and
                    getattr(channel, 'enrollment_generation', None) == binding.get('enrollment_generation'))
        return channel is service.border_channel and getattr(channel, 'protected_peer_binding', None) == binding

    async def transport(member_id, method, params):
        channel = service.member_channels.get(member_id)
        require(channel is not None and channel.strict and channel.trusted, 'transport_unavailable', 503)
        return await channel.call(method, params, timeout=65 if method=='execution/named-evidence' else 15)

    async def catalog():
        if role == 'member':
            current = current_profile()
            data = current['catalog']
            if not hasattr(executor, 'validate_catalog'):
                validate_catalog_entry(data)
            require(data['member'] == identity, 'catalog_identity_mismatch')
            return data
        entries = []
        for member in risk.list_members():
            if not member.get('enrollment_generation') or not member.get('installation_id'):
                continue
            channel = service.member_channels.get(member['member_id'])
            if channel is None or not channel.strict or not channel.trusted:
                continue
            try:
                entry = await channel.call('execution/catalog', {}, timeout=10)
                trust(entry['member'])
                entries.append(entry)
            except Exception:
                continue
        return entries

    def check_owner_role():
        from .human_entry import installation_role
        installation_role(runtime.home, installation=runtime.installation, require_owner=True)
        current_profile()

    if 'access' in config and role == 'border':
        require_no_identity_store(runtime.state)
    owner = (OpenLabAccess(runtime.installation, read_only_execution=read_only_execution(config.get('access')))
             if 'access' in config else
             OwnerAuthority(runtime.state, runtime.installation, check_role=check_owner_role)) if role == 'border' else None
    executor = None
    if role == 'member':
        from .protected_runtime import build_executor
        validate_catalog_entry(config['catalog'])
        require(config['catalog']['member'] == identity, 'catalog_identity_mismatch')
        # A flat executor historically checked its signed revision only on execution.
        # Never advertise an unbound upstream calculator, even before the first approval.
        from . import protected_openclaw
        if any(m['runtime_version'] == protected_openclaw.VERSION for m in config['catalog']['model_profiles']):
            from .protected_selection import check_member_bindings
            check_member_bindings(config['catalog'], config['runtime'])
        executor = build_executor(config['runtime'], manager=service.manager)
        try:
            if hasattr(executor, 'validate_catalog'):
                executor.validate_catalog(config['catalog'], runtime_config=config['runtime'])
        except BaseException:
            executor.close()
            raise
    operations = ProtectedOperations(service.manager, role=role, identity=identity,
        signer=lambda schema, payload: sign(schema, payload, own_key), trust_resolver=trust,
        catalog_provider=catalog, owner=owner, executor=executor,
        audit_writer=service.audit.protected, transport=transport, channel_validator=validate_channel)
    operations.config = config
    operations.named_state_dir = runtime.state
    if role == 'border' and 'access' not in config:
        # Spec 209 FR-023: no integration credential on a Border; members read with their own.
        from .named_integration_read import install
        install(operations, runtime.state)
    if role == 'border':
        def member_binding(member_id):
            current_profile()
            row = risk.get_member(member_id) or {}
            require(row.get('state') in ('active','enrolled','unreachable'), 'member_unavailable', 403)
            return {'member_id':member_id, 'installation_id':row['installation_id'],
                    'enrollment_generation':row['enrollment_generation'], 'key_id':row['key_fingerprint']}
        operations.named_change_binding = member_binding
        operations.named_change_result_channel = service.member_channels.get
    from .named_delegation import launch_opt_in
    operations.named_launch_opt_in = launch_opt_in(role, runtime.installation)
    operations.named_peer_authorizer = getattr(service, 'authz', None)
    operations.mobile_enrollment = getattr(service, 'mobile_enrollment', None)
    if role == 'border':
        # Check authority initialization at startup; never promote legacy cookies.
        if not operations.open_lab:
            with owner.locked() as connection: owner._meta(connection)
        operations.bridge = OperatorBridge(operations, runtime.state, runtime.installation)
    return operations

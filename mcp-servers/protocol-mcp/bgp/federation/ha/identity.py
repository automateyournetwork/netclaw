"""Quorum-owned local identity for an explicitly enrolled HA Border group."""
from contextlib import contextmanager
import base64
import hashlib
import hmac
import re
import secrets
import time
import uuid

from ..local_accounts import (
    ACCOUNT_CHANGES, FALLBACK_CHANGES, MAX_ACCOUNTS, account_summary, link_summary, bounded_directory, changed_principal,
    digest, login_name, password_bytes, validate_account_change, verifier,
)
from ..named_review_store import NamedReviewMethods, group_run, group_attest
from ..protected_contract import ProtectedError, exact, validate_principal
from .. import policy_management, resource_policy, resource_catalog
from .. import sso_identity as sso
from .config import HAError, check
from .device_binding import GroupDeviceBindingMethods

POLICY = 'identity/policy'
HEAD = 'identity/audit/head'
DIRECTORY = 'identity/directory'
IDLE_MS = 30 * 60_000
TOUCH_MS = 60_000   # spec 209 A-09: idle timeout is 30 min +/- 60 s
HARD_MS = 8 * 60 * 60_000
RECOVERY_MS = 5 * 60_000
PAGE_SIZE = 32
PAGES = 128


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _account(name):
    return 'identity/accounts/' + _hash(login_name(name))


def _custodian(name):
    return 'identity/custodians/' + _hash(login_name(name))


def _bucket(kind, hashed):
    return 'identity/' + kind + '/' + hashed[:2]


def _page(seq):
    return 'identity/audit/pages/' + str(((seq - 1) // PAGE_SIZE) % PAGES)


# Spec 209 T032 / A-10, FR-019: the audit ring raises alarms instead of freezing sessions.
REQUIRED_SINK = 'group-gait'
REQUIRED_KEY = _hash(REQUIRED_SINK)


def _ring():
    return PAGE_SIZE * PAGES


def _lag_limit():
    return _ring() * 3 // 4        # an optional sink further behind than this is evicted

STALE_MS = 24 * 60 * 60_000        # ... as is one that has not moved for a day while behind
OVERFLOW = 'identity/audit/overflow/'
OVERFLOW_PAGES = 8
OVERFLOW_BASE = 2 ** 40            # overflow events have their own sequence space above this
REFUSAL_WINDOW_MS = 60_000
SECURITY_REDUCING = frozenset({'logout', 'disable', 'revoke', 'sso_provider_logout', 'sso_account_suspended',
                               'sso_unlink', 'device_revoked', 'revoke-password-fallback'})


def _overflow_page(n):
    return OVERFLOW + str(((n - 1) // PAGE_SIZE) % OVERFLOW_PAGES)


def _wrap_due(head):
    """The next event starts a ring page that already holds events."""
    return head['last'] >= _ring() and head['last'] % PAGE_SIZE == 0


def audit_alarms(head, now):
    alarms = []
    cursor = head['sinks'].get(REQUIRED_KEY, head['first'] - 1)
    if head['last'] - cursor >= _ring() // 2:
        alarms.append('identity_audit_fill')
    if head.get('lagged'):
        alarms.append('audit_sink_lagged')
    overflow = head.get('overflow') or {}
    if overflow.get('last', 0) > overflow.get('acked', 0):
        alarms.append('identity_audit_overflow')
    return alarms


def _head(rows):
    return rows.get(HEAD) or {'last': 0, 'first': 1, 'sinks': {}}


def _once(make):
    """Compute `make()` at most once, on first use. Work functions passed to `_run`
    may retry up to 12 times; scrypt must not (spec 209 OPT-10), and it must not run
    before the caller is authorized."""
    box = []
    def get():
        if not box:
            box.append(make())
        return box[0]
    return get


def _new_password(password):
    salt = secrets.token_bytes(16)
    return {'salt': salt.hex(), 'verifier': verifier(password_bytes(password, 15), salt).hex()}


def _new_account(display, password, admin, *, external=False):
    if not external:
        from ..identity_policy import display_name   # spec 209 T043
        display_name(display)
    check(type(admin) is bool)
    principal = {'issuer': 'local', 'subject': str(uuid.uuid4()), 'display_name': display,
                 'roles': ['owner' if admin else 'operator']}
    validate_principal(principal)
    check(not external or (password is None and not admin), 'invalid_external_account')
    credential = {'salt': bytes(16).hex(), 'verifier': ''} if external else _new_password(password)
    return {'principal': principal, **credential, 'disabled': False, 'epoch': 1, 'was_admin': admin,
            'failures': 0, 'retry_ms': 0, 'restored_from': 0, 'restored_until': 0, 'restored_policy': 0}


def _index_account(rows, writes, name, account):
    # Also reconstruct a pre-directory row from a login or immutable add event.
    entry = account_summary(name, account['principal'], account['disabled'])
    directory = writes.get(DIRECTORY, rows[DIRECTORY]) or {}
    if directory.get(name) != entry:
        directory = dict(directory)
        directory[name] = entry
        bounded_directory(list(directory.values()))
        writes[DIRECTORY] = directory


def _audit_available(head):
    """Only the required GAIT sink holds the ring (spec 209 T032); optional sinks are evicted."""
    if head['last'] < _ring() or head['last'] % PAGE_SIZE:
        return True
    cursor = head['sinks'].get(REQUIRED_KEY)
    return cursor is not None and cursor >= head['first'] + PAGE_SIZE - 1


def _initial_cursor(head, sink):
    """Where a newly registered sink starts: the required sink takes the whole backlog,
    an optional one starts within the lag limit so it is not evicted at once."""
    start = head['first'] - 1
    if sink != REQUIRED_KEY and head['last'] - start > max(0, _lag_limit() - PAGE_SIZE):
        start = head['last'] - max(0, _lag_limit() - PAGE_SIZE)
    return start


def _evict_lagging(head, overwriting, now):
    """Evict optional sinks that would lose events, lag too far, or are stale; record the gap."""
    moved = head.setdefault('moved', {})
    for key, cursor in list(head['sinks'].items()):
        if key == REQUIRED_KEY:
            continue
        behind = head['last'] - cursor
        stale = behind > 0 and now - moved.get(key, now) >= STALE_MS
        if cursor < overwriting or behind > _lag_limit() or stale:
            del head['sinks'][key]
            moved.pop(key, None)
            lagged = head.setdefault('lagged', {})
            lagged[key] = {'gap_from': cursor + 1, 'gap_to': max(overwriting, cursor + 1), 'at_ms': now}
            while len(lagged) > 16:
                lagged.pop(next(iter(lagged)))


class GroupIdentity(GroupDeviceBindingMethods, NamedReviewMethods):
    """Reads and mutations require a linearizable observation of an active group leader.

    Each eligible ingress may commit *identity-only* transactions under that exact
    leader/control revision. No owner password, cookie or recovery secret is sent
    to a peer Border. The operation authority and its permanent decision budget are
    separate. Compare every join used to authorize a write, including audit pages.
    """

    def __init__(self, authority, installation_id, *, current, clock_ms=None, state_dir=None):
        self.authority = authority
        self.manifest = authority.manifest
        self.installation_id = installation_id
        self.state_dir = state_dir
        self.current = current
        self.now = clock_ms or (lambda: int(time.time() * 1000))
        self.local = self
        check(self.manifest.anchor_key_id and self.manifest.value.get('identity_policy') == 'named-local-v1',
              'signed_identity_policy_required', 403)
        check(self.manifest.node(authority.node_id)['installation_id'] == installation_id, 'identity_mismatch', 403)

    _named_tx = group_run
    attest_person = group_attest

    def _snapshot(self, keys):
        self.current()
        rows = self.authority.snapshot(sorted(keys))
        control, _ = rows['control']
        leader, _ = rows['leader']
        recovery = control.get('recovery', {})
        check(control['active'] and not recovery.get('identity_frozen') and not recovery.get('capacity_frozen'),
              'recovery_fenced', 503)
        check(isinstance(leader, dict) and leader.get('generation') == self.manifest.generation,
              'authority_unavailable', 503)
        for node_id in (self.authority.node_id, leader.get('node_id')):
            node = control['nodes'].get(node_id, {})
            check(node.get('state') == 'active' and node['key_id'] == self.manifest.node(node_id)['key_id'],
                  'authority_unavailable', 503)
        return rows

    def _run(self, keys, work, *, joins=None, audit=False):
        """Resolve joins again under a single quorum snapshot, CAS, reconcile a lost reply once."""
        base = set(keys) | {POLICY}
        if audit:
            base.add(HEAD)
        witness = secrets.token_hex(16)
        witness_key = _bucket('receipts', witness)
        base.add(witness_key)
        selected = base
        for _ in range(12):
            rows = self._snapshot(selected)
            values = {key: value for key, (value, _) in rows.items()}
            needed = base | set(joins(values) if joins else ())
            if audit:
                head = _head(values)
                needed.add(_page(head['last'] + 1))
                if _wrap_due(head):
                    needed.add(_overflow_page((head.get('overflow') or {}).get('last', 0) + 1))
            if needed != selected:
                selected = needed
                continue
            writes, result, event = work(values)
            if event:
                self._append(values, writes, event)
            if writes:
                check(set(writes) <= selected, 'unobserved_identity_write', 503)
                writes[witness_key] = witness
                compares = [(key, 'revision', revision) for key, (_, revision) in rows.items()]
                try:
                    committed, _ = self.authority.store.txn(compares, [(k, v, None) for k, v in writes.items()])
                except HAError as exc:
                    if exc.code != 'commit_unknown':
                        raise
                    try:
                        found = self._snapshot({witness_key})[witness_key][0]
                    except ProtectedError:
                        raise HAError('commit_unknown', 503) from None
                    check(found == witness, 'commit_unknown', 503)
                    committed = True
                if not committed:
                    continue
            if isinstance(result, HAError):
                raise result
            return result
        raise HAError('identity_contention', 409)

    def _append(self, rows, writes, event):
        head = _head(rows)
        now = self.now()
        seq = head['last'] + 1
        key = _page(seq)
        entries = rows[key] or []
        action, actor, target, detail = event
        overwriting = 0
        if (seq - 1) % PAGE_SIZE == 0:
            if entries:
                if not _audit_available(head):
                    # The required sink is stalled. Unacknowledged audit is never overwritten:
                    # security-reducing events go to the reserved overflow pages instead, and
                    # anything else is refused at this hard limit.
                    check(action in SECURITY_REDUCING, 'identity_audit_capacity', 503)
                    return self._append_overflow(rows, writes, head, event, now)
                overwriting = entries[-1]['seq']
                head['first'] = overwriting + 1
            entries = []
        _evict_lagging(head, overwriting, now)
        entries.append({'seq': seq, 'at_ms': now, 'event': action, 'actor': actor,
                        'target': target, 'detail': detail, 'delivered': False})
        head['last'] = seq
        writes.update({HEAD: head, key: entries})

    def _append_overflow(self, rows, writes, head, event, now):
        overflow = dict(head.get('overflow') or {'last': 0, 'acked': 0})
        n = overflow['last'] + 1
        check(n - overflow['acked'] <= OVERFLOW_PAGES * PAGE_SIZE, 'identity_audit_capacity', 503)
        key = _overflow_page(n)
        entries = [] if (n - 1) % PAGE_SIZE == 0 else list(rows.get(key) or [])
        action, actor, target, detail = event
        entries.append({'seq': OVERFLOW_BASE + n, 'at_ms': now, 'event': action, 'actor': actor,
                        'target': target, 'detail': detail, 'delivered': False, 'overflow': True})
        overflow['last'] = n
        head['overflow'] = overflow
        writes.update({HEAD: head, key: entries})

    def bootstrap(self, name, display, password, legacy_ticket=None):
        check(legacy_ticket is None, 'ha_legacy_claim_unavailable', 403)
        key = _account(name)
        account = _new_account(display, password, True)
        def create(rows):
            check(rows[POLICY] is None and rows[key] is None, 'already_initialized', 409)
            policy = {'generation': self.manifest.generation, 'allow': True, 'epoch': 1, 'accounts': 1,
                      'admins': 1, 'custodians': 0, 'factors': 0, 'first_subject': account['principal']['subject']}
            account['name'] = name
            writes = {POLICY: policy, key: account}
            _index_account(rows, writes, name, account)
            return writes, account['principal'], ('owner_created', account['principal']['subject'], '', '')
        return self._run([key, DIRECTORY], create, audit=True)

    def _policy(self, rows):
        policy = rows[POLICY]
        check(policy and policy['generation'] == self.manifest.generation, 'identity_unavailable', 503)
        return policy

    def _projection(self, account, record, session_hash):
        principal = account['principal']
        return {'reference_subject': principal['subject'], 'principal': principal, 'auth_generation': account['epoch'],
                'session_hash': session_hash, 'expires_ms': record['expires'], 'installation_id': self.installation_id,
                **sso.registration_fields(record.get('provider'))}

    def _csrf(self, cookie, *, group_session=False):
        key = cookie.encode('ascii')
        label = 'netclaw.ha.csrf.v1/' + self.manifest.generation + '/' + self.installation_id
        if group_session:
            label = 'netclaw.ha.sso.csrf.v1/' + self.manifest.generation + '/' + self.manifest.cluster_id
        return base64.urlsafe_b64encode(hmac.digest(key, label.encode(), 'sha256')).decode().rstrip('=')

    def authenticate(self, name, password):
        key = _account(name)
        secret = password_bytes(password)
        cookie = secrets.token_urlsafe(32)
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        hashes = {}  # salt -> verifier, so CAS retries never repeat scrypt (spec 209 OPT-10)
        def login(rows):
            policy = self._policy(rows)
            account = rows[key]
            now = self.now()
            salt = bytes.fromhex(account['salt']) if account else bytes(16)
            if salt not in hashes:
                hashes[salt] = verifier(secret, salt).hex()
            matched = hmac.compare_digest(hashes[salt], account['verifier'] if account else '0' * 64)
            subject = account['principal']['subject'] if account else 'unknown'
            recovered = (account and account['principal']['roles'] == ['owner'] and account['restored_policy'] == policy['epoch']
                         and account['restored_from'] <= now < account['restored_until'])
            valid = matched and account and not account['disabled'] and now >= account['retry_ms'] and (policy['allow'] or recovered)
            expires = now + HARD_MS
            if valid and account.get('sso_links'):
                # Spec 209 FR-006 (D-9): a provider-linked account signs in through its provider,
                # unless a manager opted it into a fallback valid 8 h from its last admission.
                state = account.get('sso_state') or {}
                if not (account.get('password_fallback')
                        and sso.admitted_recently(state.get('last_admitted_ms'), state.get('refused_ms'), now)):
                    account.update(failures=0, retry_ms=0)
                    return {key: account}, HAError('sso_password_disabled', 403), ('sso_password_disabled', subject, '', '')
                expires = sso.fallback_expiry(state['last_admitted_ms'], expires)
            if not valid:
                writes = {}
                if account and now >= account['retry_ms']:
                    account['failures'] = min(5, account['failures'] + 1)
                    account['retry_ms'] = now + 60_000 if account['failures'] >= 5 else 0
                    writes[key] = account
                # Spec 209 T032: at most one login_refused event per subject per minute.
                head = rows.get(HEAD)
                if head is not None:
                    refused = head.setdefault('refused', {})
                    if now - refused.get(subject, -REFUSAL_WINDOW_MS) < REFUSAL_WINDOW_MS:
                        return writes, HAError('login_refused', 401), None
                    refused[subject] = now
                    for old in sorted(refused, key=refused.get)[:max(0, len(refused) - 64)]:
                        del refused[old]
                return writes, HAError('login_refused', 401), ('login_refused', subject, '', '')
            entries = {h: rec for h, rec in (rows[bucket] or {}).items()
                       if now < rec['expires'] and now - rec['seen'] < IDLE_MS}
            check(len(entries) < 16, 'identity_session_capacity', 503)
            record = {'account': key, 'epoch': account['epoch'], 'policy_epoch': policy['epoch'],
                      'installation': self.installation_id, 'created': now, 'seen': now, 'expires': expires}
            if not policy['allow']:
                record['recovery'] = True
            entries[hashed] = record
            account.update(failures=0, retry_ms=0, name=name)
            writes = {bucket: entries, key: account}
            _index_account(rows, writes, name, account)
            result = dict(self._projection(account, record, hashed), cookie=cookie, csrf_token=self._csrf(cookie))
            return writes, result, ('login', subject, '', '')
        return self._run([key, bucket, DIRECTORY], login, audit=True)

    @staticmethod
    def _allocate_link(policy):
        count = policy.get('sso_bindings', 0)
        check(count < sso.MAX_LINKS, 'sso_binding_capacity', 409)
        policy['sso_bindings'] = count + 1

    def sso_link(self, cookie, name, issuer, subject, action):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        binding = sso.link_digest(issuer, subject)
        link = 'identity/sso-links/' + binding
        target_key = _account(name)

        def change(rows):
            actor, _ = self._active(rows, bucket, hashed)
            check(actor['principal']['roles'] == ['owner'], 'administrator_required', 403)
            target = rows[target_key]
            check(target, 'unknown_account', 404)
            policy = self._policy(rows)
            principal = target['principal']
            protected = (principal['roles'] == ['owner'] or target.get('was_admin')
                         or principal['subject'] == policy.get('first_subject'))
            sso.validate_link(actor['principal'], principal, action, protected)
            old = rows[link]
            check(old is None or old['account'] == target_key, 'sso_link_conflict', 409)
            check(action != 'unlink' or old is not None, 'sso_link_missing', 404)
            active = action == 'link'
            if old and old['active'] == active:
                return {}, {'updated': True}, None
            links = dict(target.get('sso_links') or {})
            if active:
                links[link] = issuer
            else:
                links.pop(link, None)
            writes = {link: dict(old or {}, account=target_key, active=active, issuer=issuer),
                      target_key: dict(target, epoch=target['epoch'] + 1, sso_links=links)}
            if old is None:
                self._allocate_link(policy)
                writes[POLICY] = policy
            return writes, {'updated': True}, ('sso_' + action, actor['principal']['subject'], principal['subject'], binding)
        return self._run([bucket, link, target_key], change,
                         joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    @staticmethod
    def _provider_buckets(proof):
        if not proof:
            return []
        return sorted({_bucket('sso-logout', scope) for scope in (proof['subject'], proof['sid']) if scope})

    def _provider_allowed(self, rows, proof, issued, now):
        for bucket in self._provider_buckets(proof):
            for event in (rows[bucket] or {}).values():
                if (event['until'] > now and event['cutoff'] >= issued
                        and event['scope'] in (proof['subject'], proof['sid'])
                        and event['subject'] in (None, proof['subject'])):
                    return False
        return True

    def sso_logout_event(self, issuer, client_id, jti, issued_at_ms, *, subject=None, sid=None):
        event = sso.logout_event(issuer, client_id, sid, subject, jti, issued_at_ms, self.now())
        bucket = _bucket('sso-logout', event['scope'])

        def revoke(rows):
            self._policy(rows)
            now = self.now()
            check(now - sso.FRESH_MS <= issued_at_ms <= now + sso.CLOCK_SKEW_MS, 'stale_logout_event', 401)
            entries = {j: rec for j, rec in (rows[bucket] or {}).items() if rec['until'] > now}
            if event['jti'] in entries:
                return {}, {'revoked': True}, None
            check(len(entries) < 128, 'sso_logout_capacity', 503)
            entries[event['jti']] = event
            return {bucket: entries}, {'revoked': True}, ('sso_provider_logout', 'provider', '', event['scope'])
        return self._run([bucket], revoke, audit=True)

    def sso_device_event(self, issuer, client_id, outcome, kind, started_at_ms, source_address):
        event, detail = sso.device_event(issuer, client_id, outcome, kind, started_at_ms, source_address)

        def record(rows):
            self._policy(rows)
            return {}, {'recorded': True}, (event, 'provider', kind, detail)
        return self._run([], record, audit=True)

    def sso_denied(self, issuer, client_id, subject=None):
        """A provider refusal. With the verified subject (spec 209 FR-007), suspend the linked
        account at once: the epoch moves (sessions and phones end), the fallback is cleared,
        and an account the provider provisioned is disabled."""
        if subject is None:
            detail = sso.refusal_detail(issuer, client_id)

            def record(rows):
                self._policy(rows)
                return {}, {'recorded': True}, ('sso_admission_refused', 'provider', '', detail)
            return self._run([], record, audit=True)
        binding = sso.denied_detail(issuer, client_id, subject)
        link = 'identity/sso-links/' + binding

        def suspend(rows):
            self._policy(rows)
            found = rows[link]
            account = rows[found['account']] if found else None
            if account is None:
                return {}, {'recorded': True}, ('sso_admission_refused', 'provider', '', binding)
            now = self.now()
            jit = not account['verifier']
            state = dict(account.get('sso_state') or {}, refused_ms=now)
            changed = dict(account, epoch=account['epoch'] + 1, password_fallback=False, sso_state=state,
                           disabled=account['disabled'] or jit)
            writes = {found['account']: changed, link: dict(found, refused_ms=now)}
            if changed.get('name'):
                _index_account(rows, writes, changed['name'], changed)
            return writes, {'recorded': True, 'suspended': True}, (
                'sso_suspended', 'provider', account['principal']['subject'], binding + (' jit' if jit else ''))
        return self._run([link, DIRECTORY], suspend, joins=lambda rows: [rows[link]['account']] if rows[link] else [],
                         audit=True)

    def sso_admit(self, issuer, subject, display_name, jit, fresh_until_ms, **kwargs):
        try:
            return self._sso_admit(issuer, subject, display_name, jit, fresh_until_ms, **kwargs)
        except ProtectedError as exc:
            code = exc.code
            if code in ('stale_provider_proof', 'stale_sso_membership'):
                # Spec 209: a proof outside the clock tolerance is refused and audited.
                def record(rows):
                    self._policy(rows)
                    return {}, None, ('sso_admission_refused', 'provider', '', code)
                self._run([], record, audit=True)
            raise

    def _sso_admit(self, issuer, subject, display_name, jit, fresh_until_ms, *, session_hash=None, client_id=None, sid=None, proof_issued_at_ms=None, entitlements=None):
        evidence = sso.verified_memberships(issuer, client_id, entitlements) if entitlements is not None else {}
        binding = sso.link_digest(issuer, subject)
        proof = sso.provider_scope(issuer, subject, client_id, sid)
        link = 'identity/sso-links/' + binding
        new_cookie = secrets.token_urlsafe(32)
        hashed = digest(new_cookie)
        bucket = _bucket('sessions', hashed)
        name = 'sso-' + uuid.uuid4().hex
        jit_key = _account(name)
        keys = [link, bucket, DIRECTORY, *self._provider_buckets(proof)]
        if session_hash is not None:
            # Spec 209 FR-030: the HUD passes only the old session's hash, never the raw value.
            check(isinstance(session_hash, str) and re.fullmatch('[0-9a-f]{64}', session_hash) is not None, 'invalid_session', 401)
            old_hash = session_hash
            old_bucket = _bucket('sessions', old_hash)
            keys.append(old_bucket)

        def joins(rows):
            old = rows[link]
            joined = [old['account'] if old else jit_key]
            if session_hash is not None:
                old_session = (rows[old_bucket] or {}).get(old_hash)
                if old_session:
                    check(old_session.get('sso_binding') == binding and
                          old_session.get('provider', {}).get('client') == client_id, 'sso_session_mismatch', 403)
                joined.extend(self._session_join(rows, old_bucket, old_hash))
            return joined

        def admit(rows):
            policy = self._policy(rows)
            now = self.now()
            sso.validate_admission(display_name, jit, fresh_until_ms, now)
            if proof:
                sso.validate_proof_time(proof_issued_at_ms, now)
                sso.validate_proof_bound(fresh_until_ms, proof_issued_at_ms)
                check(self._provider_allowed(rows, proof, proof_issued_at_ms, now), 'sso_provider_logged_out', 401)
            absolute = now + HARD_MS
            writes = {}
            if session_hash is not None:
                _, previous = self._active(rows, old_bucket, old_hash)
                check(previous.get('sso_binding') == binding, 'sso_session_mismatch', 403)
                absolute = previous['absolute']
            old = rows[link]
            if old is None and jit and session_hash is None:
                check(policy['accounts'] < MAX_ACCOUNTS and rows[jit_key] is None, 'identity_account_capacity', 409)
                self._allocate_link(policy)
                policy['accounts'] += 1
                target_key = jit_key
                account = dict(_new_account(display_name, None, False, external=True), name=name)
                writes.update({POLICY: policy, target_key: account, link: {'account': target_key, 'active': True}})
                _index_account(rows, writes, name, account)
                event = 'sso_provision_login'
            elif old and old['active'] and rows[old['account']] and not rows[old['account']]['disabled']:
                target_key = old['account']
                account = rows[target_key]
                event = 'sso_refresh' if session_hash is not None else 'sso_login'
            else:
                return {}, HAError('sso_refused', 403), ('sso_refused', 'unknown', '', binding)
            # Spec 209 FR-006: the provider's latest admission bounds password fallback and phones.
            state = dict(account.get('sso_state') or {}, last_admitted_ms=now)
            account = dict(account, sso_links=dict(account.get('sso_links') or {}, **{link: issuer}), sso_state=state)
            writes[target_key] = account
            writes[link] = dict(writes.get(link) or rows[link], issuer=issuer, client=client_id, last_admitted_ms=now)
            if session_hash is not None:
                del rows[old_bucket][old_hash]
                writes[old_bucket] = rows[old_bucket]
            entries = {h: rec for h, rec in (rows[bucket] or {}).items()
                       if now < rec['expires'] and now - rec['seen'] < IDLE_MS}
            check(len(entries) < 16, 'identity_session_capacity', 503)
            record = {'account': target_key, 'epoch': account['epoch'], 'policy_epoch': policy['epoch'],
                      'group': self.manifest.audience, 'sso_binding': binding, 'created': now, 'seen': now,
                      'absolute': absolute, 'expires': min(absolute, fresh_until_ms)}
            if evidence:
                record['entitlements'] = evidence
            if proof:
                record.update(provider=proof, issued=proof_issued_at_ms)
            entries[hashed] = record
            writes[bucket] = entries
            result = dict(self._projection(account, record, hashed), cookie=new_cookie,
                          csrf_token=self._csrf(new_cookie, group_session=True))
            return writes, result, (event, account['principal']['subject'], '', binding)

        return self._run(keys, admit, joins=joins, audit=True)

    def _session_join(self, rows, bucket, hashed):
        record = (rows[bucket] or {}).get(hashed)
        return [record['account'], *self._provider_buckets(record.get('provider'))] if record else []

    def _active(self, rows, bucket, hashed, *, auditing_only=False):
        policy = self._policy(rows)
        # Deny ordinary authority when a corresponding revocation could not be audited.
        # Trusted delivery cursors still advance to release the backlog.
        # Spec 209 T032: session checks never consult audit capacity. A revocation that the
        # ring cannot take goes to the overflow pages, so authority is never left unrevoked.
        del auditing_only
        record = (rows[bucket] or {}).get(hashed)
        now = self.now()
        same_scope = record and (record.get('group') == self.manifest.audience if 'sso_binding' in record
                                 else record.get('installation') == self.installation_id)
        check(same_scope and record['policy_epoch'] == policy['epoch']
              and record['created'] <= record['seen'] <= now < record['expires'] and now - record['seen'] < IDLE_MS,
              'invalid_session', 401)
        check(self._provider_allowed(rows, record.get('provider'), record.get('issued'), now), 'invalid_session', 401)
        account = rows[record['account']]
        check(account and not account['disabled'] and account['epoch'] == record['epoch'], 'invalid_session', 401)
        return account, record

    def _session(self, hashed, *, touch=False, cookie=None):
        check(isinstance(hashed, str) and re.fullmatch('[0-9a-f]{64}', hashed), 'invalid_session', 401)
        bucket = _bucket('sessions', hashed)
        def view(rows):
            account, record = self._active(rows, bucket, hashed)
            now = self.now()
            writes = {}
            if touch and now - record['seen'] >= TOUCH_MS:
                record['seen'] = now
                writes[bucket] = rows[bucket]
            result = self._projection(account, record, hashed)
            if cookie is not None:
                result['csrf_token'] = self._csrf(cookie, group_session='sso_binding' in record)
            return writes, result, None
        return self._run([bucket, HEAD], view, joins=lambda rows: self._session_join(rows, bucket, hashed))

    def _resource_context(self, rows, bucket, hashed):
        account, session = self._active(rows, bucket, hashed)
        check(not session.get('recovery'), 'recovery_session_restricted', 403)
        proof = session.get('provider')
        check('sso_binding' not in session or proof, 'sso_registration_required', 403)
        registration = (proof['issuer'], proof['client']) if proof else None
        evidence = session.get('entitlements', {})
        linked = sorted(set((account.get('sso_links') or {}).values()) - {None})
        if linked:
            evidence = dict(evidence, **{sso.LINKED_ISSUERS: linked})   # spec 209 FR-007
        return account['principal'], session, rows[policy_management.KEY], registration, evidence

    def resource_decision_rows(self, rows, bucket, hashed, action, resources):
        principal, session, policy, registration, evidence = self._resource_context(rows, bucket, hashed)
        return resource_policy.decision(policy, principal['subject'], registration, evidence, action, resources,
                                        self.now(), session['expires'])

    def resource_decision_hash(self, hashed, action, resources):
        check(isinstance(hashed, str) and re.fullmatch('[0-9a-f]{64}', hashed), 'invalid_session', 401)
        bucket = _bucket('sessions', hashed)
        def decide(rows):
            return {}, self.resource_decision_rows(rows, bucket, hashed, action, resources), None
        return self._run([bucket, HEAD, policy_management.KEY], decide, joins=lambda rows: self._session_join(rows, bucket, hashed))

    def resource_decision(self, cookie, action, resources):
        return self.resource_decision_hash(digest(cookie), action, resources)

    def resource_capabilities(self, cookie):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def read(rows):
            principal, _, policy, registration, evidence = self._resource_context(rows, bucket, hashed)
            return {}, resource_policy.capabilities(policy, principal, registration, evidence, self.now()), None
        return self._run([bucket, HEAD, policy_management.KEY], read, joins=lambda rows: self._session_join(rows, bucket, hashed))

    def publish_catalog(self, cookie, name, template, revision):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def update(rows):
            principal, _, policy, _, _ = self._resource_context(rows, bucket, hashed)
            updated = resource_catalog.publish(rows[resource_catalog.KEY], principal, policy, name, template, revision)
            return {resource_catalog.KEY: updated}, {'revision': updated['revision']}, (
                'resource_catalog_changed', principal['subject'], '', str(updated['revision']))
        return self._run([bucket, policy_management.KEY, resource_catalog.KEY], update,
                         joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def catalog_plan_hash(self, hashed, name, nonce, *, include_intent=False):
        check(isinstance(hashed, str) and re.fullmatch('[0-9a-f]{64}', hashed), 'invalid_session', 401)
        bucket = _bucket('sessions', hashed)
        def read(rows):
            principal, _, policy, registration, evidence = self._resource_context(rows, bucket, hashed)
            caps = resource_policy.capabilities(policy, principal, registration, evidence, self.now())
            check('prepare' in caps['actions'], 'unknown_plan', 404)
            return {}, (rows[resource_catalog.KEY], principal['subject']), None
        document, subject = self._run([bucket, HEAD, policy_management.KEY, resource_catalog.KEY], read,
                                      joins=lambda rows: self._session_join(rows, bucket, hashed))
        check(self.state_dir is not None, 'inventory_unavailable', 503)
        plan = resource_catalog.resolve(document, name, nonce, subject, self.state_dir, self.now())
        check(self.resource_decision_hash(hashed, 'prepare', plan['resources'])['allowed'], 'unknown_plan', 404)
        return (plan, document['plans'][name]['parameters_sha256']) if include_intent else plan

    def catalog_plan(self, cookie, name, nonce):
        return self.catalog_plan_hash(digest(cookie), name, nonce)

    def resource_enabled(self):
        return self._snapshot({policy_management.KEY})[policy_management.KEY][0] is not None

    def resource_policy(self, cookie, request):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        keys = [bucket, policy_management.KEY]
        nominate = isinstance(request, dict) and request.get('action') == 'nominate'
        if nominate:
            keys.append(DIRECTORY)
        def apply(rows):
            principal, _, current, registration, evidence = self._resource_context(rows, bucket, hashed)
            target_admin = nominate and any(entry['subject'] == request.get('target') and entry['admin']
                                            and not entry['disabled'] for entry in (rows[DIRECTORY] or {}).values())
            updated, response = policy_management.edit(current, principal, registration, evidence, self.now(),
                                                       request, target_is_admin=target_admin)
            if request['action'] == 'read':
                return {}, response, None
            event = ('resource_policy_' + request['action'], principal['subject'],
                     request.get('target', ''), str(updated['revision']))
            return {policy_management.KEY: updated}, response, event
        return self._run(keys, apply, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def workspace_placement(self, cookie, placement):
        check(isinstance(placement, str) and re.fullmatch(r'[0-9a-f]{64}', placement),
              'invalid_workspace_placement', 400)
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)

        def bind(rows):
            account, record = self._active(rows, bucket, hashed)
            bound = account.get('workspace_placement')
            if bound is not None and bound != placement:
                refusal = HAError('workspace_residency_refused', 403)
                return {}, refusal, ('workspace_residency_refused', account['principal']['subject'], '', placement)
            if bound is not None:
                return {}, {'placement': placement}, None
            writes = {record['account']: dict(account, workspace_placement=placement)}
            return writes, {'placement': placement}, ('workspace_bound', account['principal']['subject'], '', placement)
        return self._run([bucket, HEAD], bind, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def session(self, cookie):
        return self._session(digest(cookie), touch=True, cookie=cookie)

    @contextmanager
    def authorize(self, context):
        exact(context, 'principal auth_generation session_hash')
        def check_context():
            session = self._session(context['session_hash'])
            check(session['principal'] == context['principal'] and session['auth_generation'] == context['auth_generation'],
                  'foreign_owner_context', 403)
            return session['principal']
        yield check_context()
        check_context()

    def logout(self, cookie, csrf):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def end(rows):
            account, record = self._active(rows, bucket, hashed)
            expected = self._csrf(cookie, group_session='sso_binding' in record)
            check(isinstance(csrf, str) and csrf.isascii() and hmac.compare_digest(expected, csrf), 'csrf_refused', 403)
            del rows[bucket][hashed]
            return {bucket: rows[bucket]}, {'revoked': True}, ('logout', account['principal']['subject'], '', '')
        return self._run([bucket], end, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def require_administrator(self, cookie):
        """Spec 209 T026: admin-only reads such as `owner.retention_status`."""
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def admin(rows):
            account, _ = self._active(rows, bucket, hashed)
            check(account['principal']['roles'] == ['owner'], 'administrator_required', 403)
            return {}, account['principal'], None
        return self._run([HEAD, bucket, DIRECTORY], admin, joins=lambda rows: self._session_join(rows, bucket, hashed))

    # Spec 210 T029/T030: administrator gate for HUD admin screens. A refusal is itself audited.
    def admin_gate(self, cookie, action):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def gate(rows):
            account, _ = self._active(rows, bucket, hashed)
            principal = account['principal']
            if principal['roles'] != ['owner']:
                return {}, HAError('administrator_required', 403), ('admin_refused', principal['subject'], action, '')
            return {}, principal, None
        return self._run([bucket], gate, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def admin_record(self, cookie, event, detail=''):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def record(rows):
            account, _ = self._active(rows, bucket, hashed)
            principal = account['principal']
            check(principal['roles'] == ['owner'], 'administrator_required', 403)
            return {}, None, (event, principal['subject'], '', detail)
        return self._run([bucket], record, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def custodian_counts(self, cookie):
        self.admin_gate(cookie, 'recovery_status')
        def read(rows):
            policy = self._policy(rows)
            return {}, {'custodians': policy.get('custodians', 0), 'armed': policy.get('factors', 0)}, None
        return self._run([], read)

    def account_links(self, cookie):
        """Spec 210 T029: per account, active provider links and the password-fallback state."""
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def joins(rows):
            return [*self._session_join(rows, bucket, hashed), *(_account(name) for name in (rows[DIRECTORY] or {}))]
        def read(rows):
            account, _ = self._active(rows, bucket, hashed)
            check(account['principal']['roles'] == ['owner'], 'administrator_required', 403)
            result = {}
            for name in sorted(rows[DIRECTORY] or {})[:MAX_ACCOUNTS]:
                target = rows.get(_account(name)) or {}
                state = target.get('sso_state') or {}
                result[name] = {'password_fallback': bool(target.get('password_fallback')),
                                'links': [link_summary(issuer, state.get('last_admitted_ms'), state.get('refused_ms'))
                                          for issuer in (target.get('sso_links') or {}).values()]}
            return {}, {'accounts': result}, None
        return self._run([bucket, DIRECTORY], read, joins=joins)

    def list_accounts(self, cookie):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        def directory(rows):
            account, _ = self._active(rows, bucket, hashed)
            check(account['principal']['roles'] == ['owner'], 'administrator_required', 403)
            entries = list((rows[DIRECTORY] or {}).values())
            result = bounded_directory(entries) if len(entries) == self._policy(rows)['accounts'] else None
            return {}, result, None
        def read():
            return self._run([HEAD, bucket, DIRECTORY], directory, joins=lambda rows: self._session_join(rows, bucket, hashed))
        result = read()
        if result is not None:
            return result
        # Older HA account keys used one-way login-name hashes. Only learn names
        # after matching the quorum record to a successful login or a stored add.
        cursor = 0
        for _ in range((PAGES * PAGE_SIZE + 99) // 100):
            page = self.events(cookie, after=cursor, limit=100)
            if not page:
                break
            names = [e['target'] for e in page if e['event'] == 'add']
            for index in range(0, len(names), 4):
                self._learn_accounts(cookie, names[index:index + 4])
            cursor = page[-1]['seq']
            if len(page) < 100:
                break
        result = read()
        check(result is not None, 'directory_reauthentication_required', 409)
        return result

    def _learn_accounts(self, cookie, names):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        keys = {name: _account(name) for name in names}
        def learn(rows):
            actor, _ = self._active(rows, bucket, hashed)
            check(actor['principal']['roles'] == ['owner'], 'administrator_required', 403)
            writes = {}
            for name, key in keys.items():
                if rows[key]:
                    _index_account(rows, writes, name, rows[key])
            return writes, None, None
        self._run([HEAD, bucket, DIRECTORY, *keys.values()], learn, joins=lambda rows: self._session_join(rows, bucket, hashed))

    def administer(self, cookie, action, *, name='', display='', password='', admin=False, current_password=''):
        hashed = digest(cookie)
        bucket = _bucket('sessions', hashed)
        custody_actions = ('enroll-custodian', 'rotate-custodian', 'revoke-custodian')
        keys = [bucket, DIRECTORY]
        key = None
        if action == 'change-password' and not name:
            pass  # Authenticated self is resolved in the same quorum snapshot.
        elif action == 'add' or action in ACCOUNT_CHANGES:
            key = _account(name)
            keys.append(key)
        elif action in custody_actions:
            key = _custodian(name)
            keys.append(key)
        else:
            check(action in ('restrict', 'allow'), 'invalid_action')
        if action == 'disable' or action == 'update' and not admin:
            keys.append(policy_management.KEY)
        new_account = _once(lambda: _new_account(display, password, admin))
        new_password = _once(lambda: _new_password(password))
        proofs = {}
        factor = secrets.token_urlsafe(32) if action in ('enroll-custodian', 'rotate-custodian') else None
        def change(rows):
            actor, session = self._active(rows, bucket, hashed)
            check(action == 'change-password' or actor['principal']['roles'] == ['owner'], 'administrator_required', 403)
            policy = self._policy(rows)
            writes = {POLICY: policy}
            target_name = name
            if action == 'add':
                check(rows[key] is None, 'account_already_exists', 409)
                check(policy['accounts'] < MAX_ACCOUNTS, 'identity_account_capacity', 409)
                policy['accounts'] += 1
                policy['admins'] += int(admin)
                account = new_account()
                account['name'] = name
                writes[key] = account
                _index_account(rows, writes, name, account)
                result = account['principal']
            elif action in ACCOUNT_CHANGES:
                target_key = key or session['account']
                check(action != 'change-password' or target_key == session['account'], 'self_only', 403)
                target = rows[target_key]
                check(target, 'unknown_account', 404)
                target_name = name or target.get('name')
                check(target_name and _account(target_name) == target_key, 'directory_reauthentication_required', 409)
                previous = target['principal']
                was_admin = previous['roles'] == ['owner']
                protected = target.get('was_admin', False) or previous['subject'] == policy.get('first_subject')
                prove = validate_account_change(action, actor['principal'], previous, admin=admin, protected=protected)
                if not target['verifier']:
                    check(action not in ('change-password', 'reset-password') and not (action == 'update' and admin),
                          'external_only_account', 403)
                if prove:
                    check(isinstance(current_password, str) and current_password, 'current_password_required', 403)
                    if target['salt'] not in proofs:
                        proofs[target['salt']] = verifier(password_bytes(current_password), bytes.fromhex(target['salt'])).hex()
                    check_hash = proofs[target['salt']]
                    now = self.now()
                    if now < target['retry_ms'] or not hmac.compare_digest(check_hash, target['verifier']):
                        if now >= target['retry_ms']:
                            target['failures'] = min(5, target['failures'] + 1)
                            target['retry_ms'] = now + 60_000 if target['failures'] >= 5 else 0
                        return {target_key: target}, HAError('current_password_refused', 403), ('current_password_refused', actor['principal']['subject'], target_name, '')
                if action == 'disable' or action == 'update' and not admin:
                    policy_management.before_account_loss(rows[policy_management.KEY], previous['subject'])
                before = was_admin and not target['disabled']
                if action == 'update':
                    target['principal'] = changed_principal(previous, display, admin)
                    target['was_admin'] = bool(protected or was_admin or admin)
                elif action in ('enable', 'disable'):
                    target['disabled'] = action == 'disable'
                elif action in FALLBACK_CHANGES:
                    # Spec 209 FR-006 (D-9): opt-in, audited, never for a provider-provisioned account.
                    check(target['verifier'], 'external_only_account', 403)
                    target['password_fallback'] = action == 'allow-password-fallback'
                elif action in ('reset-password', 'change-password'):
                    target.update(**new_password(), failures=0, retry_ms=0)
                after = target['principal']['roles'] == ['owner'] and not target['disabled']
                policy['admins'] += int(after) - int(before)
                check(policy['admins'] >= 1, 'last_administrator', 409)
                if action == 'disable' or action == 'reset-password' or action == 'update' and not admin:
                    target.update(restored_from=0, restored_until=0)
                # Granting a fallback ends nothing; every other change ends the account's sessions.
                target.update(epoch=target['epoch'] + int(action != 'allow-password-fallback'), name=target_name)
                writes[target_key] = target
                _index_account(rows, writes, target_name, target)
                result = {'revoked': True} if action in ('disable', 'revoke') else {'updated': True}
            elif action in ('allow', 'restrict'):
                check(action != 'restrict' or policy['factors'] > 0, 'custodian_required', 409)
                policy['allow'] = action == 'allow'
                # A new restriction fences every prior exceptional login window.
                # Returning to normal policy retains the recovered administrator's active login.
                if action == 'restrict':
                    policy['epoch'] += 1
                result = {'local_login': policy['allow']}
            else:
                old = rows[key]
                check(bool(old) == (action != 'enroll-custodian'), 'custodian_state_changed', 409)
                check(old or policy['custodians'] < 128, 'custodian_capacity', 503)
                policy['custodians'] += int(old is None)
                policy['factors'] += int(factor is not None) - int(bool(old and old['factor']))
                writes[key] = {'factor': digest(factor) if factor else None, 'grant': None}
                result = {'factor': factor} if factor else {'revoked': True}
            return writes, result, (action, actor['principal']['subject'], target_name, '')
        return self._run(keys, change, joins=lambda rows: self._session_join(rows, bucket, hashed), audit=True)

    def _invalid_recovery(self, event, error):
        def refuse(rows):
            self._policy(rows)
            # Invalid user input must never be echoed into a durable audit record.
            return {}, HAError(error.code, error.status), (event, 'unknown', 'restore-admin', 'invalid_request')
        return self._run([], refuse, audit=True)

    def open_recovery(self, name, factor, reason):
        try:
            key = _custodian(name)
            from ..identity_policy import recovery_reason   # spec 209 T043: same screen as standalone
            recovery_reason(reason, factor)
        except ProtectedError as exc:
            return self._invalid_recovery('recovery_refused', exc)
        supplied = digest(factor) if isinstance(factor, str) and re.fullmatch('[A-Za-z0-9_-]{43}', factor) else None
        raw = secrets.token_urlsafe(32)
        hashed = digest(raw)
        bucket = _bucket('grants', hashed)
        def open_grant(rows):
            policy = self._policy(rows)
            custodian = rows[key]
            if not (supplied and custodian and custodian['factor'] and hmac.compare_digest(supplied, custodian['factor'])):
                return {}, HAError('recovery_refused', 403), ('recovery_refused', name if custodian else 'unknown', 'restore-admin', reason)
            now = self.now()
            entries = {h: rec for h, rec in (rows[bucket] or {}).items() if now < rec['expires']}
            check(len(entries) < 16, 'recovery_capacity', 503)
            entries[hashed] = {'custodian': name, 'created': now, 'expires': now + RECOVERY_MS}
            custodian.update(factor=None, grant=hashed)
            policy['factors'] -= 1
            return {bucket: entries, key: custodian, POLICY: policy}, {'grant': raw, 'scope': 'restore-admin',
                    'expires_ms': now + RECOVERY_MS}, ('recovery_granted', name, 'restore-admin', reason)
        return self._run([key, bucket], open_grant, audit=True)

    def restore(self, grant, name, password):
        try:
            account_key = _account(name)
            password_bytes(password, 15)
            replacement = _once(lambda: _new_password(password))
        except ProtectedError as exc:
            return self._invalid_recovery('restore_refused', exc)
        hashed = digest(grant) if isinstance(grant, str) and re.fullmatch('[A-Za-z0-9_-]{43}', grant) else '0' * 64
        bucket = _bucket('grants', hashed)
        def custodian_keys(rows):
            record = (rows[bucket] or {}).get(hashed)
            return [_custodian(record['custodian'])] if record else []
        def recover(rows):
            policy = self._policy(rows)
            target = rows[account_key]
            record = (rows[bucket] or {}).get(hashed)
            actor = record['custodian'] if record else 'unknown'
            custodian = rows[_custodian(actor)] if record else None
            now = self.now()
            valid = (record and record['created'] <= now < record['expires'] and custodian and custodian['grant'] == hashed
                     and target and target['principal']['roles'] == ['owner'])
            if not valid:
                return {}, HAError('recovery_refused', 403), ('restore_refused', actor, name if target else 'unknown', '')
            custodian['grant'] = None
            policy['admins'] += int(target['disabled'])
            target.update(**replacement(), disabled=False, failures=0, retry_ms=0, epoch=target['epoch'] + 1,
                          restored_policy=policy['epoch'], restored_from=now, restored_until=now + RECOVERY_MS)
            # Retain the bounded spent grant until expiry for attributable denial of replay.
            writes = {account_key: target, _custodian(actor): custodian, POLICY: policy}
            updated = policy_management.suspend(rows[policy_management.KEY], target['principal']['subject'])
            if updated is not None:
                writes[policy_management.KEY] = updated
            _index_account(rows, writes, name, target)
            return writes, {'restored': name}, ('administrator_restored', actor, name, '')
        return self._run([account_key, bucket, DIRECTORY, policy_management.KEY], recover, joins=custodian_keys, audit=True)

    def _events(self, cookie, after, limit, sink=None):
        check(type(limit) is int and 1 <= limit <= 100 and type(after) is int and after >= 0, 'invalid_audit_range')
        keys = [HEAD]
        if sink is None:
            hashed = digest(cookie)
            bucket = _bucket('sessions', hashed)
            keys.append(bucket)
        def start(head):
            cursor = (head['sinks'][sink] if sink in head['sinks'] else _initial_cursor(head, sink)) if sink else after
            return max(cursor + 1, head['first'])
        def joins(rows):
            head = _head(rows)
            first = start(head)
            pages = {_page(i) for i in range(first, min(head['last'] + 1, first + limit))}
            if sink is None:
                pages.update(self._session_join(rows, bucket, hashed))
            return pages
        def read(rows):
            self._policy(rows)
            if sink is None:
                account, _ = self._active(rows, bucket, hashed, auditing_only=True)
                check(account['principal']['roles'] == ['owner'], 'administrator_required', 403)
            head = _head(rows)
            first = start(head)
            result = []
            for seq in range(first, min(head['last'] + 1, first + limit)):
                event = rows[_page(seq)][(seq - 1) % PAGE_SIZE]
                check(event['seq'] == seq, 'audit_state_changed', 503)
                result.append(dict(event))
            writes = {}
            if sink is not None and sink not in head['sinks']:
                check(len(head['sinks']) < 16, 'audit_sink_capacity', 503)
                start_at = _initial_cursor(head, sink)
                if start_at > head['first'] - 1:
                    # An optional sink starts within the lag limit; the skipped backlog is a recorded gap.
                    head.setdefault('lagged', {})[sink] = {'gap_from': head['first'], 'gap_to': start_at, 'at_ms': self.now()}
                head['sinks'][sink] = start_at
                head.setdefault('moved', {})[sink] = self.now()
                writes[HEAD] = head
            return writes, result, None
        return self._run(keys, read, joins=joins)

    def events(self, cookie, after=0, limit=100):
        result = []
        while len(result) < limit:
            batch = self._events(cookie, after, limit - len(result))
            if not batch:
                break
            result.extend(event for event in batch if not event['event'].startswith('named_'))
            after = batch[-1]['seq']
        return result

    @staticmethod
    def _sink(value):
        check(isinstance(value, str) and 1 <= len(value) <= 256, 'invalid_audit_sink')
        return _hash(value)

    def pending_events(self, sink, limit=32):
        return self._events(None, 0, limit, self._sink(sink))

    def audit_status(self):
        """Ring fill, alarms, lagged sinks and pending overflow (owner.retention_status)."""
        def read(rows):
            self._policy(rows)
            head = _head(rows)
            cursor = head['sinks'].get(REQUIRED_KEY, head['first'] - 1)
            overflow = head.get('overflow') or {}
            return {}, {'fill': round((head['last'] - cursor) / _ring(), 4), 'alarms': audit_alarms(head, self.now()),
                        'lagged': sorted(head.get('lagged', {}).values(), key=lambda r: r['at_ms']),
                        'overflow_pending': overflow.get('last', 0) - overflow.get('acked', 0)}, None
        return self._run([HEAD], read)

    def retain_sinks(self, names):
        """Deregister optional sink cursors that are no longer configured. The required sink stays."""
        keep = {REQUIRED_KEY} | {self._sink(name) for name in names}
        def prune(rows):
            self._policy(rows)
            head = _head(rows)
            stale = [k for k in head['sinks'] if k not in keep]
            if not stale:
                return {}, 0, None
            for k in stale:
                del head['sinks'][k]
                head.get('moved', {}).pop(k, None)
            return {HEAD: head}, len(stale), None
        return self._run([HEAD], prune)

    def pending_overflow(self, limit=32):
        def read(rows):
            self._policy(rows)
            overflow = _head(rows).get('overflow') or {}
            first, last = overflow.get('acked', 0) + 1, overflow.get('last', 0)
            return {}, (first, min(last, first + limit - 1)), None
        first, last = self._run([HEAD], read)
        if last < first:
            return []
        pages = sorted({_overflow_page(n) for n in range(first, last + 1)})
        def collect(rows):
            out = []
            for n in range(first, last + 1):
                event = next(e for e in rows[_overflow_page(n)] or [] if e['seq'] == OVERFLOW_BASE + n)
                out.append(dict(event))
            return {}, out, None
        return self._run(pages, collect)

    def ack_overflow(self, seq):
        check(type(seq) is int and seq > OVERFLOW_BASE, 'invalid_audit_cursor')
        def ack(rows):
            self._policy(rows)
            head = _head(rows)
            overflow = dict(head.get('overflow') or {'last': 0, 'acked': 0})
            n = seq - OVERFLOW_BASE
            check(n <= overflow['last'] and n <= overflow['acked'] + 1, 'audit_cursor_changed', 409)
            if n <= overflow['acked']:
                return {}, None, None
            overflow['acked'] = n
            head['overflow'] = overflow
            return {HEAD: head}, None, None
        self._run([HEAD], ack)

    def ack_event(self, sink, seq):
        sink_key = self._sink(sink)
        check(type(seq) is int and seq > 0, 'invalid_audit_cursor')
        def ack(rows):
            self._policy(rows)
            head = _head(rows)
            cursor = head['sinks'].get(sink_key)
            check(cursor is not None and seq <= cursor + 1 and seq <= head['last'], 'audit_cursor_changed', 409)
            if seq <= cursor:
                return {}, None, None
            head['sinks'][sink_key] = seq
            head.setdefault('moved', {})[sink_key] = self.now()
            return {HEAD: head}, None, None
        self._run([HEAD], ack)

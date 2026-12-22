"""Installation-local named accounts and scoped, offline identity recovery."""
from contextlib import contextmanager
import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from .device_binding import DeviceBindingMethods
from .named_review_store import NamedReviewMethods, local_run, local_attest
from .protected_contract import ProtectedError, decode, encode, require, validate_principal
from . import policy_management, resource_policy, resource_catalog
from . import sso_identity as sso

SCHEMA = '''
CREATE TABLE IF NOT EXISTS local_policy(id INTEGER PRIMARY KEY CHECK(id=1), allow_login INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS restored_login(subject TEXT PRIMARY KEY, expires_ms INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS local_account(name TEXT PRIMARY KEY,subject TEXT UNIQUE NOT NULL,display TEXT NOT NULL,
 admin INTEGER NOT NULL,salt BLOB NOT NULL,verifier BLOB NOT NULL,disabled INTEGER NOT NULL DEFAULT 0,
 failures INTEGER NOT NULL DEFAULT 0,retry_ms INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS identity_forward_cursor(sink TEXT PRIMARY KEY,seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS local_session(session_hash TEXT PRIMARY KEY,subject TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS local_session_subject ON local_session(subject);
CREATE TABLE IF NOT EXISTS named_approval(approval_digest TEXT PRIMARY KEY,session_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recovery_custodian(name TEXT PRIMARY KEY,factor_hash TEXT);
CREATE TABLE IF NOT EXISTS recovery_grant(grant_hash TEXT PRIMARY KEY,custodian TEXT NOT NULL,reason TEXT NOT NULL,
 created_ms INTEGER NOT NULL,expires_ms INTEGER NOT NULL,used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS identity_event(seq INTEGER PRIMARY KEY,at_ms INTEGER NOT NULL,event TEXT NOT NULL,
 actor TEXT NOT NULL,target TEXT NOT NULL,detail TEXT NOT NULL,delivered INTEGER NOT NULL DEFAULT 0);
'''


def login_name(value):
    require(isinstance(value, str) and re.fullmatch('[a-z][a-z0-9._-]{0,63}', value), 'invalid_account', 400)
    return value


def password_bytes(value, minimum=1):
    require(isinstance(value, str) and minimum <= len(value) <= 256, 'invalid_credential', 400)
    return value.encode('utf-8')


def verifier(value, salt):
    return hashlib.scrypt(value, salt=salt, n=2**15, r=8, p=1, maxmem=64*1024*1024, dklen=32)


def new_credential(password):
    """(salt, verifier) for a new password; callers compute it before taking the identity lock."""
    salt = secrets.token_bytes(16)
    return salt, verifier(password_bytes(password, 15), salt)


DUMMY_SALT = bytes(16)
REFUSAL_WINDOW_MS = 60 * 1000


def digest(value):
    require(isinstance(value, str) and re.fullmatch('[A-Za-z0-9_-]{43}', value), 'invalid_credential', 401)
    return hashlib.sha256(value.encode('ascii')).hexdigest()


MAX_ACCOUNTS = 256
DIRECTORY_BYTES = 48 * 1024
FALLBACK_CHANGES = ('allow-password-fallback', 'revoke-password-fallback')
ACCOUNT_CHANGES = ('update', 'disable', 'enable', 'revoke', 'reset-password', 'change-password') + FALLBACK_CHANGES


def account_summary(name, principal, disabled):
    return {'name': name, 'subject': principal['subject'], 'display_name': principal['display_name'],
            'admin': principal['roles'] == ['owner'], 'disabled': bool(disabled)}


def link_summary(issuer, last_admitted_ms, refused_ms):
    """Spec 210 T029: what an administrator sees of one provider link."""
    from urllib.parse import urlsplit
    host = None
    if isinstance(issuer, str):
        try:
            host = urlsplit(issuer).hostname
        except ValueError:
            host = None
    refused = refused_ms is not None and (last_admitted_ms is None or refused_ms >= last_admitted_ms)
    return {'issuer_host': host, 'issuer': issuer if isinstance(issuer, str) and len(issuer) <= 2048 else None,
            'last_admitted_ms': last_admitted_ms, 'state': 'refused' if refused else 'active'}


def bounded_directory(accounts):
    require(len(accounts) <= MAX_ACCOUNTS, 'identity_account_capacity', 409)
    result = {'accounts': sorted(accounts, key=lambda entry: entry['name'])}
    require(len(encode(result)) <= DIRECTORY_BYTES, 'identity_directory_capacity', 409)
    return result


def changed_principal(target, display, admin):
    require(type(admin) is bool, 'invalid_role')
    from .identity_policy import display_name
    display_name(display)
    principal = dict(target, display_name=display, roles=['owner' if admin else 'operator'])
    validate_principal(principal)
    return principal


def validate_account_change(action, actor, target, *, admin, protected):
    self_change = actor['subject'] == target['subject']
    if action == 'change-password':
        require(self_change, 'self_only', 403)
    else:
        require(actor['roles'] == ['owner'], 'administrator_required', 403)
    if action == 'reset-password':
        require(not protected and target['roles'] != ['owner'] and not self_change, 'credential_self_service_required', 403)
    if action == 'update' and target['roles'] == ['owner'] and not admin:
        require(self_change, 'credential_self_service_required', 403)
    return action == 'change-password' or (action == 'update' and target['roles'] == ['owner'] and not admin)


@contextmanager
def transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


class LocalAccounts(DeviceBindingMethods, NamedReviewMethods):
    def __init__(self, authority):
        self.authority = authority

    _named_tx = local_run
    attest_person = local_attest

    def enabled(self, db):
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_policy'").fetchone()
        return bool(table and db.execute('SELECT 1 FROM local_policy WHERE id=1').fetchone())

    def event(self, db, action, actor, target='', detail=''):
        db.execute('INSERT INTO identity_event(at_ms,event,actor,target,detail) VALUES(?,?,?,?,?)',
                   (self.authority.now(), action, actor, target, detail))

    def principal(self, row):
        return {'issuer': 'local', 'subject': row['subject'], 'display_name': row['display'],
                'roles': ['owner' if row['admin'] else 'operator']}

    def session_principal(self, db, meta, session_hash):
        if not self.enabled(db):
            return decode(meta['principal_json'])
        row = db.execute('SELECT a.* FROM local_session s JOIN local_account a USING(subject) '
                         'WHERE s.session_hash=? AND a.disabled=0', (session_hash,)).fetchone()
        require(row is not None, 'invalid_session', 401)
        return self.principal(row)

    def insert(self, db, name, display, credential, subject, admin, *, external=False):
        """`credential` is `new_credential(password)`, computed before the lock (spec 209 OPT-10)."""
        if not external:
            from .identity_policy import display_name   # spec 209 T043
            display_name(display)
        login_name(name)
        require(type(admin) is bool, 'invalid_role')
        require(db.execute('SELECT count(*) FROM local_account').fetchone()[0] < MAX_ACCOUNTS, 'identity_account_capacity', 409)
        require(not external or (credential is None and not admin), 'invalid_external_account')
        require(external or (isinstance(credential, tuple) and len(credential) == 2), 'invalid_credential', 400)
        salt, hashed = (secrets.token_bytes(16), b'') if external else credential
        principal = {'issuer':'local','subject':subject,'display_name':display,'roles':['owner' if admin else 'operator']}
        validate_principal(principal)
        try:
            db.execute('INSERT INTO local_account(name,subject,display,admin,salt,verifier) VALUES(?,?,?,?,?,?)',
                       (name, subject, display, int(admin), salt, hashed))
        except sqlite3.IntegrityError:
            raise ProtectedError('account_already_exists', 409) from None
        self._directory(db)
        return principal

    def bootstrap(self, name, display, password, legacy_ticket=None):
        a = self.authority
        login_name(name)
        credential = new_credential(password)
        with a.locked(initialize=True) as db:
            db.executescript(SCHEMA)
            with transaction(db):
                require(not self.enabled(db), 'already_initialized', 409)
                old = db.execute('SELECT * FROM owner_meta WHERE id=1').fetchone()
                subject = str(uuid.uuid4())
                if old:
                    meta = a._meta(db)
                    ticket = db.execute('SELECT * FROM owner_ticket WHERE ticket_hash=?', (digest(legacy_ticket),)).fetchone()
                    require(ticket and ticket['generation'] == meta['generation'] and ticket['consumed_ms'] is None
                            and ticket['expires_ms']-600000 <= a.now() < ticket['expires_ms'], 'invalid_ticket', 401)
                    original = decode(meta['principal_json'])
                    subject, display = original['subject'], original['display_name']
                principal = self.insert(db, name, display, credential, subject, True)
                if old:
                    db.execute('UPDATE owner_meta SET generation=generation+1 WHERE id=1')
                    db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL', (a.now(),))
                    db.execute('DELETE FROM owner_ticket')
                else:
                    db.execute('INSERT INTO owner_meta VALUES(1,?,?,?)', (a.installation_id, 1, encode(principal).decode()))
                db.execute('INSERT INTO local_policy VALUES(1,1)')
                self.event(db, 'owner_claimed' if old else 'owner_created', subject)
                # Spec 209 FR-003: every enrolled phone loses its own authority until bound to an account.
                self.event(db, 'device_authority_suspended', subject)
        return principal

    def refusal(self, db, action, subject, now):
        """Record at most one `action` event per subject per minute (spec 209 A-01).

        Further refusals in the same window are counted, and the count is
        carried on the next window's event as `suppressed=N`."""
        db.execute('CREATE TABLE IF NOT EXISTS identity_refusal(subject TEXT PRIMARY KEY, window_ms INTEGER NOT NULL, count INTEGER NOT NULL)')
        window = now - now % REFUSAL_WINDOW_MS
        key = action + ':' + subject
        row = db.execute('SELECT window_ms, count FROM identity_refusal WHERE subject=?', (key,)).fetchone()
        if row and row[0] == window:
            db.execute('UPDATE identity_refusal SET count=count+1 WHERE subject=?', (key,))
            return
        db.execute('INSERT OR REPLACE INTO identity_refusal VALUES(?,?,1)', (key, window))
        self.event(db, action, subject, detail=f'suppressed={row[1] - 1}' if row and row[1] > 1 else '')

    def authenticate(self, name, password):
        login_name(name)
        secret = password_bytes(password)
        a = self.authority
        # scrypt runs outside the identity lock (spec 209 OPT-10, BDR-18): read
        # the salt, hash unlocked, then verify under the lock against the same salt.
        with a.locked() as db:
            a._meta(db)
            require(self.enabled(db), 'login_refused', 401)
            row = db.execute('SELECT salt FROM local_account WHERE name=?', (name,)).fetchone()
            salt = bytes(row['salt']) if row else DUMMY_SALT
        hashed = verifier(secret, salt)
        with a.locked() as db:
            meta = a._meta(db)
            require(self.enabled(db), 'login_refused', 401)
            with transaction(db):
                now = a.now()
                row = db.execute('SELECT * FROM local_account WHERE name=?', (name,)).fetchone()
                current = (bytes(row['salt']) if row else DUMMY_SALT) == salt
                allowed = db.execute('SELECT allow_login FROM local_policy WHERE id=1').fetchone()[0]
                recovery_login = not allowed
                if row and row['admin'] and not allowed:
                    allowed = db.execute('SELECT 1 FROM restored_login WHERE subject=? AND expires_ms>?', (row['subject'],now)).fetchone()
                valid = row and current and hmac.compare_digest(hashed, row['verifier']) and not row['disabled'] and allowed and now >= row['retry_ms']
                linked_refusal, expires = False, None
                if valid:
                    # Spec 209 FR-006 (D-9): a provider-linked account signs in through its provider,
                    # unless a manager opted it into a fallback valid 8 h from its last admission.
                    linked, last, refused_at, _ = self.link_state(db, row['subject'])
                    if linked:
                        if self.has_fallback(db, row['subject']) and sso.admitted_recently(last, refused_at, now):
                            expires = sso.fallback_expiry(last, now + sso.HARD_MS)
                        else:
                            valid, linked_refusal = False, True
                            db.execute('UPDATE local_account SET failures=0,retry_ms=0 WHERE name=?', (name,))
                            self.event(db, 'sso_password_disabled', row['subject'])
                if valid:
                    db.execute('UPDATE local_account SET failures=0,retry_ms=0 WHERE name=?', (name,))
                    result = a.issue_session(db, meta, now, row['subject'], expires_ms=expires)
                    if recovery_login:
                        db.execute('CREATE TABLE IF NOT EXISTS recovery_session(session_hash TEXT PRIMARY KEY)')
                        db.execute('INSERT INTO recovery_session VALUES(?)', (result['session_hash'],))
                    self.event(db, 'login', row['subject'])
                elif not linked_refusal:
                    # A password changed between the hash and the check is refused without a strike.
                    if row and current and now >= row['retry_ms']:
                        failures = row['failures'] + 1
                        db.execute('UPDATE local_account SET failures=?,retry_ms=? WHERE name=?',
                                   (failures, now+60000 if failures >= 5 else 0, name))
                    self.refusal(db, 'login_refused', row['subject'] if row else 'unknown', now)
            require(not linked_refusal, 'sso_password_disabled', 403)
            require(valid, 'login_refused', 401)
            return result

    @staticmethod
    def _sso_tables(db):
        # DDL stays within the caller's transaction on an existing R15a installation.
        db.execute('CREATE TABLE IF NOT EXISTS identity_sso_link(binding TEXT PRIMARY KEY, subject TEXT NOT NULL, active INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS identity_sso_session(session_hash TEXT PRIMARY KEY, binding TEXT NOT NULL, absolute_ms INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS identity_sso_provider(session_hash TEXT PRIMARY KEY, issuer TEXT NOT NULL, '
                   'client TEXT NOT NULL, subject_scope TEXT NOT NULL, sid_scope TEXT, issued_ms INTEGER NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS identity_sso_logout(jti TEXT PRIMARY KEY, scope TEXT NOT NULL, '
                   'subject_scope TEXT, cutoff_ms INTEGER NOT NULL, expires_ms INTEGER NOT NULL)')
        db.execute('CREATE INDEX IF NOT EXISTS identity_sso_logout_scope ON identity_sso_logout(scope)')
        # Spec 209 FR-006/FR-007 (D-9).
        db.execute('CREATE TABLE IF NOT EXISTS identity_sso_link_state(binding TEXT PRIMARY KEY, issuer TEXT, client TEXT, '
                   'last_admitted_ms INTEGER, refused_ms INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS local_password_fallback(subject TEXT PRIMARY KEY, granted_by TEXT NOT NULL, '
                   'granted_ms INTEGER NOT NULL)')

    @staticmethod
    def link_state(db, subject):
        """(linked, last_admitted_ms, refused_ms, issuers) over the account's active provider links."""
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='identity_sso_link'").fetchone():
            return False, None, None, []
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='identity_sso_link_state'").fetchone():
            rows = db.execute('SELECT s.issuer, s.last_admitted_ms, s.refused_ms FROM identity_sso_link l LEFT JOIN '
                              'identity_sso_link_state s USING(binding) WHERE l.subject=? AND l.active=1', (subject,)).fetchall()
        else:   # an installation linked before spec 209 and not admitted since
            rows = [{'issuer': None, 'last_admitted_ms': None, 'refused_ms': None}
                    for _ in db.execute('SELECT 1 FROM identity_sso_link WHERE subject=? AND active=1', (subject,))]
        if not rows:
            return False, None, None, []
        admitted = [r['last_admitted_ms'] for r in rows if r['last_admitted_ms'] is not None]
        refused = [r['refused_ms'] for r in rows if r['refused_ms'] is not None]
        return True, max(admitted, default=None), max(refused, default=None), sorted({r['issuer'] for r in rows if r['issuer']})

    @staticmethod
    def has_fallback(db, subject):
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_password_fallback'").fetchone()
        return bool(table and db.execute('SELECT 1 FROM local_password_fallback WHERE subject=?', (subject,)).fetchone())

    def provider_projection(self, db, hashed):
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='identity_sso_provider'").fetchone()
        if not exists:
            return {}
        row = db.execute('SELECT n.subject,p.issuer,p.client FROM identity_sso_session s JOIN local_session n USING(session_hash) '
                         'LEFT JOIN identity_sso_provider p USING(session_hash) WHERE s.session_hash=?', (hashed,)).fetchone()
        if row is None:
            return {}
        return dict(reference_subject=row['subject'], **(sso.registration_fields(row) if row['client'] else {}))

    def sso_logout_event(self, issuer, client_id, jti, issued_at_ms, *, subject=None, sid=None):
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            now = self.authority.now()
            event = sso.logout_event(issuer, client_id, sid, subject, jti, issued_at_ms, now)
            self._sso_tables(db)
            db.execute('DELETE FROM identity_sso_logout WHERE expires_ms<=?', (now,))
            if db.execute('SELECT 1 FROM identity_sso_logout WHERE jti=?', (event['jti'],)).fetchone():
                return {'revoked': True}
            require(db.execute('SELECT count(*) FROM identity_sso_logout').fetchone()[0] < 16384, 'sso_logout_capacity', 503)
            db.execute('INSERT INTO identity_sso_logout VALUES(?,?,?,?,?)', (event['jti'], event['scope'], event['subject'],
                                                                              event['cutoff'], event['until']))
            db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL AND '
                       'session_hash IN (SELECT session_hash FROM identity_sso_provider WHERE issued_ms<=? AND '
                       '(sid_scope=? OR subject_scope=?) AND (? IS NULL OR subject_scope=?))',
                       (now, event['cutoff'], event['scope'], event['scope'], event['subject'], event['subject']))
            self.event(db, 'sso_provider_logout', 'provider', detail=event['scope'])
            return {'revoked': True}

    def sso_device_event(self, issuer, client_id, outcome, kind, started_at_ms, source_address):
        event, detail = sso.device_event(issuer, client_id, outcome, kind, started_at_ms, source_address)
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            self.event(db, event, 'provider', kind, detail)
            return {'recorded': True}

    def sso_denied(self, issuer, client_id, subject=None):
        """A provider refusal. With the verified subject (spec 209 FR-007), suspend the linked
        account at once: sessions, phones and password fallback end; a JIT account is disabled."""
        if subject is None:
            detail = sso.refusal_detail(issuer, client_id)
            with self.authority.locked() as db, transaction(db):
                require(self.enabled(db), 'named_authority_required', 403)
                self.event(db, 'sso_admission_refused', 'provider', detail=detail)
                return {'recorded': True}
        binding = sso.denied_detail(issuer, client_id, subject)
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            self._sso_tables(db)
            now = self.authority.now()
            row = db.execute('SELECT a.* FROM identity_sso_link l JOIN local_account a USING(subject) WHERE l.binding=?',
                             (binding,)).fetchone()
            if row is None:
                self.event(db, 'sso_admission_refused', 'provider', detail=binding)
                return {'recorded': True}
            db.execute('INSERT INTO identity_sso_link_state(binding, issuer, client, refused_ms) VALUES(?,?,?,?) '
                       'ON CONFLICT(binding) DO UPDATE SET refused_ms=excluded.refused_ms', (binding, issuer, client_id, now))
            db.execute('DELETE FROM local_password_fallback WHERE subject=?', (row['subject'],))
            jit = not row['verifier']
            if jit:
                db.execute('UPDATE local_account SET disabled=1 WHERE subject=?', (row['subject'],))
            self.invalidate(db, row['subject'])
            self.revoke_account_devices(db, row['subject'], 'provider')
            self.event(db, 'sso_suspended', 'provider', row['subject'], binding + (' jit' if jit else ''))
            return {'recorded': True, 'suspended': True}

    def sso_link(self, cookie, name, issuer, subject, action):
        name = login_name(name)
        binding = sso.link_digest(issuer, subject)
        a = self.authority
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            actor = a._active(db, digest(cookie))['principal']
            require(actor['roles'] == ['owner'], 'administrator_required', 403)
            row = db.execute('SELECT * FROM local_account WHERE name=?', (name,)).fetchone()
            require(row is not None, 'unknown_account', 404)
            target = self.principal(row)
            protected = self._credential_owner(db, row)
            sso.validate_link(actor, target, action, protected)
            self._sso_tables(db)
            old = db.execute('SELECT * FROM identity_sso_link WHERE binding=?', (binding,)).fetchone()
            require(old is None or old['subject'] == target['subject'], 'sso_link_conflict', 409)
            require(action != 'unlink' or old is not None, 'sso_link_missing', 404)
            if old is None:
                self._insert_link(db, binding, target['subject'])
            db.execute('INSERT OR IGNORE INTO identity_sso_link_state(binding, issuer) VALUES(?,?)', (binding, issuer))
            if old is None:
                pass
            elif bool(old['active']) == (action == 'link'):
                return {'updated': True}
            else:
                db.execute('UPDATE identity_sso_link SET active=? WHERE binding=?', (int(action == 'link'), binding))
            self.invalidate(db, target['subject'])
            self.event(db, 'sso_' + action, actor['subject'], target['subject'], binding)
            return {'updated': True}

    @staticmethod
    def _insert_link(db, binding, subject):
        require(db.execute('SELECT count(*) FROM identity_sso_link').fetchone()[0] < sso.MAX_LINKS,
                'sso_binding_capacity', 409)
        db.execute('INSERT INTO identity_sso_link VALUES(?,?,1)', (binding, subject))

    def sso_admit(self, issuer, subject, display_name, jit, fresh_until_ms, **kwargs):
        try:
            return self._sso_admit(issuer, subject, display_name, jit, fresh_until_ms, **kwargs)
        except ProtectedError as exc:
            if exc.code in ('stale_provider_proof', 'stale_sso_membership'):
                # Spec 209: a proof outside the clock tolerance is refused and audited.
                with self.authority.locked() as db, transaction(db):
                    if self.enabled(db):
                        self.event(db, 'sso_admission_refused', 'provider', detail=exc.code)
            raise

    def _sso_admit(self, issuer, subject, display_name, jit, fresh_until_ms, *, session_hash=None, client_id=None, sid=None, proof_issued_at_ms=None, entitlements=None):
        evidence = sso.verified_memberships(issuer, client_id, entitlements) if entitlements is not None else {}
        binding = sso.link_digest(issuer, subject)
        proof = sso.provider_scope(issuer, subject, client_id, sid)
        a = self.authority
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            meta, now = a._meta(db), a.now()
            sso.validate_admission(display_name, jit, fresh_until_ms, now)
            self._sso_tables(db)
            if proof:
                sso.validate_proof_time(proof_issued_at_ms, now)
                sso.validate_proof_bound(fresh_until_ms, proof_issued_at_ms)
                blocked = db.execute('SELECT 1 FROM identity_sso_logout WHERE scope IN (?,?) AND '
                                     '(subject_scope IS NULL OR subject_scope=?) AND cutoff_ms>=? AND expires_ms>? LIMIT 1',
                                     (proof['subject'], proof['sid'], proof['subject'], proof_issued_at_ms, now)).fetchone()
                require(not blocked, 'sso_provider_logged_out', 401)
            absolute = now + sso.HARD_MS
            if session_hash is not None:
                # Spec 209 FR-030: the HUD passes only the old session's hash, never the raw value.
                require(isinstance(session_hash, str) and re.fullmatch('[0-9a-f]{64}', session_hash), 'invalid_session', 401)
                old_hash = session_hash
                a._active(db, old_hash, refresh=False)
                previous = db.execute('SELECT * FROM identity_sso_session WHERE session_hash=?', (old_hash,)).fetchone()
                require(previous and previous['binding'] == binding, 'sso_session_mismatch', 403)
                registration = self.provider_projection(db, old_hash)
                require(registration.get('sso_client_id') == client_id, 'sso_session_mismatch', 403)
                absolute = previous['absolute_ms']
            linked = db.execute('SELECT a.*, l.active FROM identity_sso_link l JOIN local_account a USING(subject) '
                                'WHERE l.binding=?', (binding,)).fetchone()
            if linked is None and jit and session_hash is None:
                name = 'sso-' + uuid.uuid4().hex
                target = self.insert(db, name, display_name, None, str(uuid.uuid4()), False, external=True)['subject']
                self._insert_link(db, binding, target)
                self.event(db, 'sso_provision', target, target, binding)
            elif linked and linked['active'] and not linked['disabled']:
                target = linked['subject']
            else:
                self.event(db, 'sso_refused', 'unknown', detail=binding)
                target = None
            if target is not None:
                if session_hash is not None:
                    db.execute('UPDATE owner_session SET revoked_ms=? WHERE session_hash=?', (now, old_hash))
                expired = ('SELECT o.session_hash FROM owner_session o JOIN identity_sso_session s USING(session_hash) '
                           'WHERE o.revoked_ms IS NOT NULL OR o.expires_ms<=?')
                db.execute('DELETE FROM local_session WHERE session_hash IN (' + expired + ')', (now,))
                db.execute('DELETE FROM owner_session WHERE session_hash IN (' + expired + ')', (now,))
                db.execute('DELETE FROM identity_sso_session WHERE NOT EXISTS '
                           '(SELECT 1 FROM owner_session o WHERE o.session_hash=identity_sso_session.session_hash)')
                db.execute('DELETE FROM identity_sso_provider WHERE NOT EXISTS '
                           '(SELECT 1 FROM owner_session o WHERE o.session_hash=identity_sso_provider.session_hash)')
                db.execute('CREATE TABLE IF NOT EXISTS resource_entitlement(session_hash TEXT PRIMARY KEY, evidence BLOB NOT NULL)')
                db.execute('DELETE FROM resource_entitlement WHERE session_hash NOT IN (SELECT session_hash FROM identity_sso_session)')
                result = a.issue_session(db, meta, now, target, expires_ms=min(absolute, fresh_until_ms))
                db.execute('INSERT INTO identity_sso_session VALUES(?,?,?)', (result['session_hash'], binding, absolute))
                if evidence:
                    db.execute('INSERT INTO resource_entitlement VALUES(?,?)', (result['session_hash'], encode(evidence)))
                result['reference_subject'] = target
                if proof:
                    db.execute('INSERT INTO identity_sso_provider VALUES(?,?,?,?,?,?)',
                               (result['session_hash'], issuer, client_id, proof['subject'], proof['sid'], proof_issued_at_ms))
                    result.update(sso.registration_fields(proof))
                # Spec 209 FR-006: the provider's latest admission bounds password fallback and phones.
                db.execute('INSERT INTO identity_sso_link_state VALUES(?,?,?,?,NULL) ON CONFLICT(binding) DO UPDATE SET '
                           'issuer=excluded.issuer, client=excluded.client, last_admitted_ms=excluded.last_admitted_ms',
                           (binding, issuer, client_id, now))
                self.event(db, 'sso_refresh' if session_hash is not None else 'sso_login', target, detail=binding)
        require(target is not None, 'sso_refused', 403)
        return result

    def invalidate(self, db, subject):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_person'").fetchone():
            db.execute('UPDATE named_person SET active=0 WHERE subject=?', (subject,))
        db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL AND session_hash IN '
                   '(SELECT session_hash FROM local_session WHERE subject=?)', (self.authority.now(), subject))

    def _directory(self, db):
        rows = db.execute('SELECT name,subject,display,admin,disabled FROM local_account ORDER BY name LIMIT ?', (MAX_ACCOUNTS + 1,))
        return bounded_directory([account_summary(row['name'], self.principal(row), row['disabled']) for row in rows])

    def _resource_context(self, db, hashed):
        require(self.enabled(db), 'named_authority_required', 403)
        session = self.authority._active(db, hashed, refresh=False)
        recovery = db.execute("SELECT 1 FROM sqlite_master WHERE name='recovery_session'").fetchone()
        require(not recovery or not db.execute('SELECT 1 FROM recovery_session WHERE session_hash=?',
                (hashed,)).fetchone(), 'recovery_session_restricted', 403)
        registered = self.provider_projection(db, hashed)
        registration = (registered['sso_issuer'], registered['sso_client_id']) if 'sso_client_id' in registered else None
        require('reference_subject' not in registered or registration, 'sso_registration_required', 403)
        evidence = {}
        if registration and db.execute("SELECT 1 FROM sqlite_master WHERE name='resource_entitlement'").fetchone():
            row = db.execute('SELECT evidence FROM resource_entitlement WHERE session_hash=?',(hashed,)).fetchone()
            if row:
                evidence = decode(row[0])
        linked = self.link_state(db, session['principal']['subject'])[3]
        if linked:
            evidence = dict(evidence, **{sso.LINKED_ISSUERS: linked})   # spec 209 FR-007
        return session, policy_management.read_local(db), registration, evidence

    def resource_decision_db(self, db, hashed, action, resources):
        session, policy, registration, evidence = self._resource_context(db, hashed)
        return resource_policy.decision(policy, session['principal']['subject'], registration, evidence, action,
                                        resources, self.authority.now(), session['expires_ms'])

    def resource_decision_hash(self, hashed, action, resources):
        with self.authority.locked() as db, transaction(db):
            return self.resource_decision_db(db, hashed, action, resources)

    def resource_decision(self, cookie, action, resources):
        return self.resource_decision_hash(digest(cookie), action, resources)

    def resource_capabilities(self, cookie):
        with self.authority.locked() as db, transaction(db):
            session, policy, registration, evidence = self._resource_context(db, digest(cookie))
            return resource_policy.capabilities(policy, session['principal'], registration, evidence, self.authority.now())

    def publish_catalog(self, cookie, name, template, revision):
        with self.authority.locked() as db, transaction(db):
            session, policy, _, _ = self._resource_context(db, digest(cookie))
            principal = session['principal']
            updated = resource_catalog.publish(resource_catalog.read_local(db), principal, policy, name, template,
                                               revision, standalone=True)
            resource_catalog.write_local(db, updated)
            self.event(db, 'resource_catalog_changed', principal['subject'], detail=str(updated['revision']))
            return {'revision': updated['revision']}

    def catalog_plan_hash(self, hashed, name, nonce, *, include_intent=False):
        with self.authority.locked() as db, transaction(db):
            session, policy, registration, evidence = self._resource_context(db, hashed)
            principal = session['principal']
            caps = resource_policy.capabilities(policy, principal, registration, evidence, self.authority.now())
            require('prepare' in caps['actions'], 'unknown_plan', 404)
            document = resource_catalog.read_local(db)
        plan = resource_catalog.resolve(document, name, nonce, principal['subject'], self.authority.directory, self.authority.now())
        require(self.resource_decision_hash(hashed, 'prepare', plan['resources'])['allowed'], 'unknown_plan', 404)
        return (plan, document['plans'][name]['parameters_sha256']) if include_intent else plan

    def catalog_plan(self, cookie, name, nonce):
        return self.catalog_plan_hash(digest(cookie), name, nonce)

    def resource_enabled(self):
        with self.authority.locked() as db:
            return self.enabled(db) and policy_management.read_local(db) is not None

    def resource_policy(self, cookie, request):
        with self.authority.locked() as db, transaction(db):
            session, current, registration, evidence = self._resource_context(db, digest(cookie))
            principal = session['principal']
            target_admin = False
            if isinstance(request, dict) and request.get('action') == 'nominate':
                from .protected_contract import uuid_field
                uuid_field(request.get('target'))
                target_admin = bool(db.execute('SELECT 1 FROM local_account WHERE subject=? AND admin=1 AND disabled=0',
                                               (request['target'],)).fetchone())
            updated, response = policy_management.edit(current, principal, registration, evidence,
                                                       self.authority.now(), request, target_is_admin=target_admin)
            if request['action'] != 'read':
                policy_management.write_local(db, updated)
                self.event(db, 'resource_policy_' + request['action'], principal['subject'],
                           request.get('target', ''), str(updated['revision']))
            return response

    def workspace_placement(self, cookie, placement):
        """Bind a named subject to its installation-approved content cohort once."""
        require(isinstance(placement, str) and re.fullmatch(r'[0-9a-f]{64}', placement),
                'invalid_workspace_placement', 400)
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            subject = self.authority._active(db, digest(cookie))['principal']['subject']
            db.execute('CREATE TABLE IF NOT EXISTS workspace_placement(subject TEXT PRIMARY KEY, policy TEXT NOT NULL)')
            row = db.execute('SELECT policy FROM workspace_placement WHERE subject=?', (subject,)).fetchone()
            mismatch = row is not None and row[0] != placement
            if row is None:
                db.execute('INSERT INTO workspace_placement VALUES(?,?)', (subject, placement))
                self.event(db, 'workspace_bound', subject, detail=placement)
            elif mismatch:
                self.event(db, 'workspace_residency_refused', subject, detail=placement)
        require(not mismatch, 'workspace_residency_refused', 403)
        return {'placement': placement}

    def require_administrator(self, cookie):
        """Spec 209 T026: admin-only reads such as `owner.retention_status`."""
        with self.authority.locked() as db:
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie))['principal']
            require(principal['roles'] == ['owner'], 'administrator_required', 403)
            return principal

    # Spec 210 T029/T030: administrator gate for HUD admin screens. A refusal is itself audited.
    def admin_gate(self, cookie, action):
        a, refused = self.authority, False
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            principal = a._active(db, digest(cookie))['principal']
            if principal['roles'] != ['owner']:
                self.event(db, 'admin_refused', principal['subject'], action)
                refused = True
        require(not refused, 'administrator_required', 403)
        return principal

    def admin_record(self, cookie, event, detail=''):
        a = self.authority
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            principal = a._active(db, digest(cookie))['principal']
            require(principal['roles'] == ['owner'], 'administrator_required', 403)
            self.event(db, event, principal['subject'], detail=detail)

    def custodian_counts(self, cookie):
        self.admin_gate(cookie, 'recovery_status')
        with self.authority.locked() as db:
            total, armed = db.execute('SELECT count(*), count(factor_hash) FROM recovery_custodian').fetchone()
            return {'custodians': total, 'armed': armed}

    def account_links(self, cookie):
        """Spec 210 T029: per account, active provider links (issuer, admission state) and the
        password-fallback state. No raw provider subject or binding is returned."""
        with self.authority.locked() as db:
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie))['principal']
            require(principal['roles'] == ['owner'], 'administrator_required', 403)
            names = {row['subject']: row['name'] for row in
                     db.execute('SELECT name, subject FROM local_account ORDER BY name LIMIT ?', (MAX_ACCOUNTS,))}
            result = {name: {'links': [], 'password_fallback': bool(self.has_fallback(db, subject))}
                      for subject, name in names.items()}
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='identity_sso_link'").fetchone():
                state = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='identity_sso_link_state'").fetchone()
                query = ('SELECT l.subject, s.issuer, s.last_admitted_ms, s.refused_ms FROM identity_sso_link l LEFT JOIN '
                         'identity_sso_link_state s USING(binding) WHERE l.active=1' if state else
                         'SELECT subject, NULL AS issuer, NULL AS last_admitted_ms, NULL AS refused_ms FROM identity_sso_link WHERE active=1')
                for row in db.execute(query):
                    if row['subject'] in names:
                        result[names[row['subject']]]['links'].append(link_summary(row['issuer'], row['last_admitted_ms'], row['refused_ms']))
            return {'accounts': result}

    def list_accounts(self, cookie):
        with self.authority.locked() as db:
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie))['principal']
            require(principal['roles'] == ['owner'], 'administrator_required', 403)
            return self._directory(db)

    def _credential_owner(self, db, row):
        # Older named databases predate the sticky credential-ownership record.
        db.execute('CREATE TABLE IF NOT EXISTS identity_admin_subject(subject TEXT PRIMARY KEY)')
        original = decode(self.authority._meta(db)['principal_json'])['subject']
        return (row['admin'] or row['subject'] == original or
                db.execute('SELECT 1 FROM identity_admin_subject WHERE subject=?', (row['subject'],)).fetchone())

    def _change(self, db, principal, action, name, display, admin, credential, proof):
        """`credential` is `new_credential(password)` and `proof` is `(salt, verifier(current_password, salt))`,
        both computed before the lock by `administer` (spec 209 OPT-10)."""
        if action == 'change-password':
            row = db.execute('SELECT * FROM local_account WHERE subject=?', (principal['subject'],)).fetchone()
            require(row and (not name or name == row['name']), 'self_only', 403)
        else:
            row = db.execute('SELECT * FROM local_account WHERE name=?', (login_name(name),)).fetchone()
        require(row is not None, 'unknown_account', 404)
        target = self.principal(row)
        protected = self._credential_owner(db, row)
        reauthenticate = validate_account_change(action, principal, target, admin=admin, protected=protected)
        if not row['verifier']:
            require(action not in ('change-password', 'reset-password') and not (action == 'update' and admin),
                    'external_only_account', 403)
        if reauthenticate:
            require(proof is not None, 'current_password_required', 403)
            require(proof[0] == bytes(row['salt']), 'credential_changed', 409)
            now = self.authority.now()
            if now < row['retry_ms'] or not hmac.compare_digest(proof[1], row['verifier']):
                if now >= row['retry_ms']:
                    count = min(5, row['failures'] + 1)
                    db.execute('UPDATE local_account SET failures=?,retry_ms=? WHERE subject=?',
                               (count, now+60000 if count >= 5 else 0, row['subject']))
                self.event(db, 'current_password_refused', principal['subject'], row['name'])
                return ProtectedError('current_password_refused', 403)
        if (action == 'disable' or action == 'update' and not admin) and row['admin'] and not row['disabled']:
            policy_management.before_account_loss(policy_management.read_local(db), row['subject'])
            others = db.execute('SELECT 1 FROM local_account WHERE admin=1 AND disabled=0 AND subject<>? LIMIT 1', (row['subject'],)).fetchone()
            require(others, 'last_administrator', 409)
        if action == 'update':
            changed_principal(target, display, admin)
            if row['admin'] or admin:
                db.execute('INSERT OR IGNORE INTO identity_admin_subject VALUES(?)', (row['subject'],))
            db.execute('UPDATE local_account SET display=?,admin=? WHERE subject=?', (display, int(admin), row['subject']))
            self._directory(db)
        elif action in ('disable', 'enable'):
            db.execute('UPDATE local_account SET disabled=? WHERE subject=?', (int(action == 'disable'), row['subject']))
        elif action in FALLBACK_CHANGES:
            # Spec 209 FR-006 (D-9): opt-in, audited, and never for an account provisioned by a provider.
            require(row['verifier'], 'external_only_account', 403)
            self._sso_tables(db)
            if action == 'allow-password-fallback':
                db.execute('INSERT OR REPLACE INTO local_password_fallback VALUES(?,?,?)',
                           (row['subject'], principal['subject'], self.authority.now()))
                self.event(db, action, principal['subject'], row['name'])
                return {'updated': True}
            db.execute('DELETE FROM local_password_fallback WHERE subject=?', (row['subject'],))
        elif action in ('reset-password', 'change-password'):
            require(credential is not None, 'invalid_credential', 400)
            salt, hashed = credential
            db.execute('UPDATE local_account SET salt=?,verifier=?,failures=0,retry_ms=0 WHERE subject=?', (salt, hashed, row['subject']))
        if action == 'disable' or action == 'reset-password' or action == 'update' and not admin:
            db.execute('DELETE FROM restored_login WHERE subject=?', (row['subject'],))
        self.invalidate(db, row['subject'])
        if action in ('disable', 'revoke'):
            self.revoke_account_devices(db, row['subject'], principal['subject'])   # spec 209 FR-003 offboarding
        self.event(db, action, principal['subject'], row['name'])
        return {'revoked': True} if action in ('disable', 'revoke') else {'updated': True}

    def _preflight(self, cookie, action, name):
        """Authorize under a short lock before any hashing, and return the salt a
        current-password proof is hashed with (None when there is none)."""
        with self.authority.locked() as db:
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie), refresh=False)['principal']
            require(action == 'change-password' or principal['roles'] == ['owner'], 'administrator_required', 403)
            if action not in ACCOUNT_CHANGES:
                return None
            if action == 'change-password':
                row = db.execute('SELECT salt FROM local_account WHERE subject=?', (principal['subject'],)).fetchone()
            else:
                row = db.execute('SELECT salt FROM local_account WHERE name=?', (login_name(name),)).fetchone()
            return bytes(row['salt']) if row and row['salt'] else None

    def administer(self, cookie, action, *, name='', display='', password='', admin=False, current_password=''):
        a = self.authority
        # Authorize, then hash outside the lock (spec 209 OPT-10, BDR-18); the
        # locked transaction below re-checks everything.
        credential = proof = None
        hashing = action in ('add', 'reset-password', 'change-password') or (
            action in ACCOUNT_CHANGES and isinstance(current_password, str) and bool(current_password))
        if hashing:
            salt = self._preflight(cookie, action, name)
            if action in ('add', 'reset-password', 'change-password'):
                credential = new_credential(password)
            if salt is not None and isinstance(current_password, str) and current_password:
                proof = (salt, verifier(password_bytes(current_password), salt))
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            principal = a._active(db, digest(cookie))['principal']
            require(action == 'change-password' or principal['roles'] == ['owner'], 'administrator_required', 403)
            actor = principal['subject']
            if action in ACCOUNT_CHANGES:
                result = self._change(db, principal, action, name, display, admin, credential, proof)
            elif action == 'add':
                result = self.insert(db, name, display, credential, str(uuid.uuid4()), admin)
            elif action in ('restrict', 'allow'):
                require(action != 'restrict' or db.execute('SELECT 1 FROM recovery_custodian WHERE factor_hash IS NOT NULL').fetchone(), 'custodian_required', 409)
                db.execute('UPDATE local_policy SET allow_login=?', (int(action == 'allow'),))
                db.execute('DELETE FROM restored_login')
                if action == 'restrict':
                    db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL', (a.now(),))
                result = {'local_login':action == 'allow'}
            elif action in ('enroll-custodian','rotate-custodian','revoke-custodian'):
                login_name(name)
                existing = db.execute('SELECT 1 FROM recovery_custodian WHERE name=?', (name,)).fetchone()
                require(bool(existing) == (action != 'enroll-custodian'), 'custodian_state_changed', 409)
                db.execute('UPDATE recovery_grant SET used=1 WHERE custodian=?', (name,))
                raw = None if action == 'revoke-custodian' else secrets.token_urlsafe(32)
                db.execute('INSERT OR REPLACE INTO recovery_custodian VALUES(?,?)', (name, digest(raw) if raw else None))
                result = {'factor':raw} if raw else {'revoked':True}
            else:
                raise ProtectedError('invalid_action')
            if action not in ACCOUNT_CHANGES:
                self.event(db, action, actor, name)
        if isinstance(result, ProtectedError):
            raise result
        return result

    def record_invalid_recovery(self, event):
        with self.authority.locked() as db, transaction(db):
            self.authority._meta(db)
            require(self.enabled(db), 'recovery_unavailable', 403)
            self.event(db, event, 'unknown', detail='invalid_input')

    def open_recovery(self, name, factor, reason):
        try:
            login_name(name)
            from .identity_policy import recovery_reason   # spec 209 T043: same screen as HA
            recovery_reason(reason, factor)
        except ProtectedError:
            self.record_invalid_recovery('recovery_refused')
            raise
        a = self.authority
        with a.locked() as db, transaction(db):
            a._meta(db)
            require(self.enabled(db), 'recovery_unavailable', 403)
            row = db.execute('SELECT factor_hash FROM recovery_custodian WHERE name=?', (name,)).fetchone()
            valid = isinstance(factor,str) and re.fullmatch('[A-Za-z0-9_-]{43}',factor) and row and row[0] and hmac.compare_digest(row[0],digest(factor))
            now = a.now()
            if valid:
                raw = secrets.token_urlsafe(32)
                db.execute('UPDATE recovery_custodian SET factor_hash=NULL WHERE name=?',(name,))
                db.execute('INSERT INTO recovery_grant VALUES(?,?,?,?,?,0)',(digest(raw),name,reason,now,now+300000))
            self.event(db,'recovery_granted' if valid else 'recovery_refused',name,'restore-admin',reason)
        require(valid, 'recovery_refused', 403)
        return {'grant':raw, 'scope':'restore-admin', 'expires_ms':now+300000}

    def restore(self, grant, name, password):
        try:
            login_name(name)
            secret = password_bytes(password,15)
        except ProtectedError:
            self.record_invalid_recovery('restore_refused')
            raise
        a = self.authority
        # Hash outside the lock (spec 209 BDR-18), but only for a grant that is
        # usable now; the locked transaction below re-checks it.
        grant_hash = digest(grant) if isinstance(grant,str) and re.fullmatch('[A-Za-z0-9_-]{43}',grant) else ''
        with a.locked() as db:
            g = db.execute('SELECT used, created_ms, expires_ms FROM recovery_grant WHERE grant_hash=?',(grant_hash,)).fetchone() if self.enabled(db) else None
            usable = g is not None and not g['used'] and g['created_ms'] <= a.now() < g['expires_ms']
        salt = secrets.token_bytes(16)
        hashed = verifier(secret, salt) if usable else b''
        with a.locked() as db, transaction(db):
            a._meta(db)
            require(self.enabled(db), 'recovery_unavailable', 403)
            grant_hash = digest(grant) if isinstance(grant,str) and re.fullmatch('[A-Za-z0-9_-]{43}',grant) else ''
            g = db.execute('SELECT * FROM recovery_grant WHERE grant_hash=?',(grant_hash,)).fetchone()
            row = db.execute('SELECT * FROM local_account WHERE name=? AND admin=1',(name,)).fetchone()
            valid = usable and g and not g['used'] and g['created_ms'] <= a.now() < g['expires_ms'] and row
            if valid:
                db.execute('UPDATE local_account SET verifier=?,salt=?,disabled=0,failures=0,retry_ms=0 WHERE name=?',(hashed,salt,name))
                db.execute('UPDATE recovery_grant SET used=1 WHERE grant_hash=?',(grant_hash,))
                self.invalidate(db,row['subject'])
                db.execute('INSERT OR REPLACE INTO restored_login VALUES(?,?)',(row['subject'],a.now()+300000))
            reason = ''
            if not valid:
                reason = ('unknown_grant' if not g else 'already_used' if g['used'] else
                          'grant_expired' if not g['created_ms'] <= a.now() < g['expires_ms'] else 'invalid_target')
            if valid:
                updated = policy_management.suspend(policy_management.read_local(db), row['subject'])
                if updated is not None:
                    policy_management.write_local(db, updated)
            self.event(db,'administrator_restored' if valid else 'restore_refused',g['custodian'] if g else 'unknown',name,reason)
        require(valid, 'recovery_refused', 403)
        return {'restored':name}

    def events(self, cookie, after=0, limit=100):
        with self.authority.locked() as db:
            principal = self.authority._active(db,digest(cookie))['principal']
            require(self.enabled(db) and principal['roles'] == ['owner'], 'administrator_required',403)
            return [dict(row) for row in db.execute("SELECT * FROM identity_event WHERE seq>? AND event NOT GLOB 'named_*' ORDER BY seq LIMIT ?", (after,min(max(limit,1),100)))]

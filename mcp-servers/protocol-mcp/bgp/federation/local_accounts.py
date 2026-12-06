"""Installation-local named accounts and scoped, offline identity recovery."""
from contextlib import contextmanager
import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from .protected_contract import ProtectedError, decode, encode, require, validate_principal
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


def digest(value):
    require(isinstance(value, str) and re.fullmatch('[A-Za-z0-9_-]{43}', value), 'invalid_credential', 401)
    return hashlib.sha256(value.encode('ascii')).hexdigest()


MAX_ACCOUNTS = 256
DIRECTORY_BYTES = 48 * 1024
ACCOUNT_CHANGES = ('update', 'disable', 'enable', 'revoke', 'reset-password', 'change-password')


def account_summary(name, principal, disabled):
    return {'name': name, 'subject': principal['subject'], 'display_name': principal['display_name'],
            'admin': principal['roles'] == ['owner'], 'disabled': bool(disabled)}


def bounded_directory(accounts):
    require(len(accounts) <= MAX_ACCOUNTS, 'identity_account_capacity', 409)
    result = {'accounts': sorted(accounts, key=lambda entry: entry['name'])}
    require(len(encode(result)) <= DIRECTORY_BYTES, 'identity_directory_capacity', 409)
    return result


def changed_principal(target, display, admin):
    require(type(admin) is bool, 'invalid_role')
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


class LocalAccounts:
    def __init__(self, authority):
        self.authority = authority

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

    def insert(self, db, name, display, password, subject, admin, *, external=False):
        login_name(name)
        require(type(admin) is bool, 'invalid_role')
        require(db.execute('SELECT count(*) FROM local_account').fetchone()[0] < MAX_ACCOUNTS, 'identity_account_capacity', 409)
        salt = secrets.token_bytes(16)
        require(not external or (password is None and not admin), 'invalid_external_account')
        hashed = b'' if external else verifier(password_bytes(password, 15), salt)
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
                principal = self.insert(db, name, display, password, subject, True)
                if old:
                    db.execute('UPDATE owner_meta SET generation=generation+1 WHERE id=1')
                    db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL', (a.now(),))
                    db.execute('DELETE FROM owner_ticket')
                else:
                    db.execute('INSERT INTO owner_meta VALUES(1,?,?,?)', (a.installation_id, 1, encode(principal).decode()))
                db.execute('INSERT INTO local_policy VALUES(1,1)')
                self.event(db, 'owner_claimed' if old else 'owner_created', subject)
        return principal

    def authenticate(self, name, password):
        login_name(name)
        secret = password_bytes(password)
        a = self.authority
        with a.locked() as db:
            meta = a._meta(db)
            require(self.enabled(db), 'login_refused', 401)
            with transaction(db):
                now = a.now()
                row = db.execute('SELECT * FROM local_account WHERE name=?', (name,)).fetchone()
                hashed = verifier(secret, row['salt'] if row else bytes(16))
                allowed = db.execute('SELECT allow_login FROM local_policy WHERE id=1').fetchone()[0]
                if row and row['admin'] and not allowed:
                    allowed = db.execute('SELECT 1 FROM restored_login WHERE subject=? AND expires_ms>?', (row['subject'],now)).fetchone()
                valid = row and hmac.compare_digest(hashed, row['verifier']) and not row['disabled'] and allowed and now >= row['retry_ms']
                if valid:
                    db.execute('UPDATE local_account SET failures=0,retry_ms=0 WHERE name=?', (name,))
                    result = a.issue_session(db, meta, now, row['subject'])
                    self.event(db, 'login', row['subject'])
                else:
                    if row and now >= row['retry_ms']:
                        failures = row['failures'] + 1
                        db.execute('UPDATE local_account SET failures=?,retry_ms=? WHERE name=?',
                                   (failures, now+60000 if failures >= 5 else 0, name))
                    self.event(db, 'login_refused', row['subject'] if row else 'unknown')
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

    def sso_denied(self, issuer, client_id):
        detail = sso.refusal_detail(issuer, client_id)
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            self.event(db, 'sso_admission_refused', 'provider', detail=detail)
            return {'recorded': True}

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

    def sso_admit(self, issuer, subject, display_name, jit, fresh_until_ms, *, cookie=None, client_id=None, sid=None, proof_issued_at_ms=None):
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
                blocked = db.execute('SELECT 1 FROM identity_sso_logout WHERE scope IN (?,?) AND '
                                     '(subject_scope IS NULL OR subject_scope=?) AND cutoff_ms>=? AND expires_ms>? LIMIT 1',
                                     (proof['subject'], proof['sid'], proof['subject'], proof_issued_at_ms, now)).fetchone()
                require(not blocked, 'sso_provider_logged_out', 401)
            absolute = now + sso.HARD_MS
            if cookie is not None:
                old_hash = digest(cookie)
                a._active(db, old_hash, refresh=False)
                previous = db.execute('SELECT * FROM identity_sso_session WHERE session_hash=?', (old_hash,)).fetchone()
                require(previous and previous['binding'] == binding, 'sso_session_mismatch', 403)
                registration = self.provider_projection(db, old_hash)
                require(registration.get('sso_client_id') == client_id, 'sso_session_mismatch', 403)
                absolute = previous['absolute_ms']
            linked = db.execute('SELECT a.*, l.active FROM identity_sso_link l JOIN local_account a USING(subject) '
                                'WHERE l.binding=?', (binding,)).fetchone()
            if linked is None and jit and cookie is None:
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
                if cookie is not None:
                    db.execute('UPDATE owner_session SET revoked_ms=? WHERE session_hash=?', (now, old_hash))
                expired = ('SELECT o.session_hash FROM owner_session o JOIN identity_sso_session s USING(session_hash) '
                           'WHERE o.revoked_ms IS NOT NULL OR o.expires_ms<=?')
                db.execute('DELETE FROM local_session WHERE session_hash IN (' + expired + ')', (now,))
                db.execute('DELETE FROM owner_session WHERE session_hash IN (' + expired + ')', (now,))
                db.execute('DELETE FROM identity_sso_session WHERE NOT EXISTS '
                           '(SELECT 1 FROM owner_session o WHERE o.session_hash=identity_sso_session.session_hash)')
                db.execute('DELETE FROM identity_sso_provider WHERE NOT EXISTS '
                           '(SELECT 1 FROM owner_session o WHERE o.session_hash=identity_sso_provider.session_hash)')
                result = a.issue_session(db, meta, now, target, expires_ms=min(absolute, fresh_until_ms))
                db.execute('INSERT INTO identity_sso_session VALUES(?,?,?)', (result['session_hash'], binding, absolute))
                result['reference_subject'] = target
                if proof:
                    db.execute('INSERT INTO identity_sso_provider VALUES(?,?,?,?,?,?)',
                               (result['session_hash'], issuer, client_id, proof['subject'], proof['sid'], proof_issued_at_ms))
                    result.update(sso.registration_fields(proof))
                self.event(db, 'sso_refresh' if cookie is not None else 'sso_login', target, detail=binding)
        require(target is not None, 'sso_refused', 403)
        return result

    def invalidate(self, db, subject):
        db.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL AND session_hash IN '
                   '(SELECT session_hash FROM local_session WHERE subject=?)', (self.authority.now(), subject))

    def _directory(self, db):
        rows = db.execute('SELECT name,subject,display,admin,disabled FROM local_account ORDER BY name LIMIT ?', (MAX_ACCOUNTS + 1,))
        return bounded_directory([account_summary(row['name'], self.principal(row), row['disabled']) for row in rows])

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

    def _change(self, db, principal, action, name, display, admin, password, current_password):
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
            require(isinstance(current_password, str) and current_password, 'current_password_required', 403)
            proof = verifier(password_bytes(current_password), row['salt'])
            now = self.authority.now()
            if now < row['retry_ms'] or not hmac.compare_digest(proof, row['verifier']):
                if now >= row['retry_ms']:
                    count = min(5, row['failures'] + 1)
                    db.execute('UPDATE local_account SET failures=?,retry_ms=? WHERE subject=?',
                               (count, now+60000 if count >= 5 else 0, row['subject']))
                self.event(db, 'current_password_refused', principal['subject'], row['name'])
                return ProtectedError('current_password_refused', 403)
        if (action == 'disable' or action == 'update' and not admin) and row['admin'] and not row['disabled']:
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
        elif action in ('reset-password', 'change-password'):
            salt = secrets.token_bytes(16)
            hashed = verifier(password_bytes(password, 15), salt)
            db.execute('UPDATE local_account SET salt=?,verifier=?,failures=0,retry_ms=0 WHERE subject=?', (salt, hashed, row['subject']))
        if action == 'disable' or action == 'reset-password' or action == 'update' and not admin:
            db.execute('DELETE FROM restored_login WHERE subject=?', (row['subject'],))
        self.invalidate(db, row['subject'])
        self.event(db, action, principal['subject'], row['name'])
        return {'revoked': True} if action in ('disable', 'revoke') else {'updated': True}

    def administer(self, cookie, action, *, name='', display='', password='', admin=False, current_password=''):
        a = self.authority
        with a.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            principal = a._active(db, digest(cookie))['principal']
            require(action == 'change-password' or principal['roles'] == ['owner'], 'administrator_required', 403)
            actor = principal['subject']
            if action in ACCOUNT_CHANGES:
                result = self._change(db, principal, action, name, display, admin, password, current_password)
            elif action == 'add':
                result = self.insert(db, name, display, password, str(uuid.uuid4()), admin)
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
            require(isinstance(reason, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._/#-]{2,119}',reason), 'recovery_reason_required')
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
        with a.locked() as db, transaction(db):
            a._meta(db)
            require(self.enabled(db), 'recovery_unavailable', 403)
            grant_hash = digest(grant) if isinstance(grant,str) and re.fullmatch('[A-Za-z0-9_-]{43}',grant) else ''
            g = db.execute('SELECT * FROM recovery_grant WHERE grant_hash=?',(grant_hash,)).fetchone()
            row = db.execute('SELECT * FROM local_account WHERE name=? AND admin=1',(name,)).fetchone()
            valid = g and not g['used'] and g['created_ms'] <= a.now() < g['expires_ms'] and row
            if valid:
                salt = secrets.token_bytes(16)
                db.execute('UPDATE local_account SET verifier=?,salt=?,disabled=0,failures=0,retry_ms=0 WHERE name=?',(verifier(secret,salt),salt,name))
                db.execute('UPDATE recovery_grant SET used=1 WHERE grant_hash=?',(grant_hash,))
                self.invalidate(db,row['subject'])
                db.execute('INSERT OR REPLACE INTO restored_login VALUES(?,?)',(row['subject'],a.now()+300000))
            reason = ''
            if not valid:
                reason = ('unknown_grant' if not g else 'already_used' if g['used'] else
                          'grant_expired' if not g['created_ms'] <= a.now() < g['expires_ms'] else 'invalid_target')
            self.event(db,'administrator_restored' if valid else 'restore_refused',g['custodian'] if g else 'unknown',name,reason)
        require(valid, 'recovery_refused', 403)
        return {'restored':name}

    def events(self, cookie, after=0, limit=100):
        with self.authority.locked() as db:
            principal = self.authority._active(db,digest(cookie))['principal']
            require(self.enabled(db) and principal['roles'] == ['owner'], 'administrator_required',403)
            return [dict(row) for row in db.execute('SELECT * FROM identity_event WHERE seq>? ORDER BY seq LIMIT ?', (after,min(max(limit,1),100)))]

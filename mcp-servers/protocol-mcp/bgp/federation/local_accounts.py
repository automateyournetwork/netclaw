"""Installation-local named accounts and scoped, offline identity recovery."""
from contextlib import contextmanager
import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from .protected_contract import ProtectedError, decode, encode, require, validate_principal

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

    def insert(self, db, name, display, password, subject, admin):
        login_name(name)
        require(type(admin) is bool, 'invalid_role')
        require(db.execute('SELECT count(*) FROM local_account').fetchone()[0] < MAX_ACCOUNTS, 'identity_account_capacity', 409)
        salt = secrets.token_bytes(16)
        hashed = verifier(password_bytes(password, 15), salt)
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

    def _change(self, db, principal, action, name, display, admin, password, current_password):
        if action == 'change-password':
            row = db.execute('SELECT * FROM local_account WHERE subject=?', (principal['subject'],)).fetchone()
            require(row and (not name or name == row['name']), 'self_only', 403)
        else:
            row = db.execute('SELECT * FROM local_account WHERE name=?', (login_name(name),)).fetchone()
        require(row is not None, 'unknown_account', 404)
        target = self.principal(row)
        # Existing named deployments may predate this sticky credential-ownership record.
        # Record an administrator before any demotion to prevent a later peer reset.
        db.execute('CREATE TABLE IF NOT EXISTS identity_admin_subject(subject TEXT PRIMARY KEY)')
        original = decode(self.authority._meta(db)['principal_json'])['subject']
        protected = row['subject'] == original or db.execute('SELECT 1 FROM identity_admin_subject WHERE subject=?', (row['subject'],)).fetchone()
        reauthenticate = validate_account_change(action, principal, target, admin=admin, protected=protected)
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

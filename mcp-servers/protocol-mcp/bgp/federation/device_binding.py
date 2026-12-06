"""Spec 209 FR-003 / A-05: bind an enrolled phone to a named account.

In named mode a phone has no authority of its own. A signed-in person asks for
a single-use 60-second ticket; the phone presents it over its pinned channel;
the Border binds that member, key fingerprint and enrollment generation to the
person's account. The phone then acts as that account, checked live on every
request, and an unbound phone is refused with `device_unbound`.
"""
import hashlib
import re
import secrets

from .protected_contract import ProtectedError, require

DEVICE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS device_binding(member_id TEXT PRIMARY KEY, key_fingerprint TEXT NOT NULL,
  enrollment_generation TEXT NOT NULL, subject TEXT NOT NULL, bound_ms INTEGER NOT NULL,
  bound_session_hash TEXT NOT NULL, revoked_ms INTEGER);
CREATE TABLE IF NOT EXISTS device_bind_ticket(ticket_hash TEXT PRIMARY KEY, subject TEXT NOT NULL,
  session_hash TEXT NOT NULL, expires_ms INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0);
'''
TICKET_MS = 60 * 1000
MAX_PENDING_TICKETS = 4      # per account
MAX_DEVICES = 16             # live bindings per account
MAX_BINDINGS = 1024          # live bindings per Border


def ticket_hash(ticket):
    require(isinstance(ticket, str) and re.fullmatch('[A-Za-z0-9_-]{43}', ticket), 'invalid_device_ticket', 403)
    return hashlib.sha256(ticket.encode('ascii')).hexdigest()


def member_field(member_id, fingerprint, generation):
    require(isinstance(member_id, str) and 0 < len(member_id) <= 128
            and isinstance(fingerprint, str) and 0 < len(fingerprint) <= 200
            and isinstance(generation, str) and 0 < len(generation) <= 64, 'invalid_device_binding')


def member_key(member_id):
    return hashlib.sha256(member_id.encode('utf-8')).hexdigest()


class DeviceBindingMethods:
    """Mixed into `LocalAccounts`; every method takes the identity lock itself."""

    @staticmethod
    def _device_tables(db):
        # Not executescript(): it commits, and these run inside the caller's transaction.
        for statement in DEVICE_SCHEMA.split(';'):
            if statement.strip():
                db.execute(statement)

    def device_bind_ticket(self, cookie):
        from .local_accounts import digest, transaction
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            active = self.authority._active(db, digest(cookie))
            subject, now = active['principal']['subject'], self.authority.now()
            self._device_tables(db)
            db.execute('DELETE FROM device_bind_ticket WHERE expires_ms<=? OR used=1', (now,))
            pending = db.execute('SELECT count(*) FROM device_bind_ticket WHERE subject=?', (subject,)).fetchone()[0]
            require(pending < MAX_PENDING_TICKETS, 'device_ticket_capacity', 429)
            ticket = secrets.token_urlsafe(32)
            db.execute('INSERT INTO device_bind_ticket VALUES(?,?,?,?,0)',
                       (ticket_hash(ticket), subject, active['session_hash'], now + TICKET_MS))
            self.event(db, 'device_bind_ticket', subject)
            return {'ticket': ticket, 'expires_ms': now + TICKET_MS}

    def bind_device(self, ticket, member_id, fingerprint, generation):
        from .local_accounts import transaction
        member_field(member_id, fingerprint, generation)
        hashed = ticket_hash(ticket)
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            self._device_tables(db)
            now = self.authority.now()
            row = db.execute('SELECT * FROM device_bind_ticket WHERE ticket_hash=?', (hashed,)).fetchone()
            usable = row is not None and not row['used'] and now < row['expires_ms']
            if row is not None:
                db.execute('UPDATE device_bind_ticket SET used=1 WHERE ticket_hash=?', (hashed,))
            session = usable and db.execute('SELECT revoked_ms FROM owner_session WHERE session_hash=?',
                                            (row['session_hash'],)).fetchone()
            account = usable and db.execute('SELECT * FROM local_account WHERE subject=? AND disabled=0',
                                            (row['subject'],)).fetchone()
            if not (usable and session and session['revoked_ms'] is None and account):
                # The spent ticket and the audit row commit; the refusal is raised after.
                self.event(db, 'device_bind_refused', row['subject'] if row is not None else 'unknown', member_key(member_id))
                refused = ProtectedError('invalid_device_ticket', 403)
            else:
                refused = None
                try:
                    result = self._bind(db, row, account, member_id, fingerprint, generation, now)
                except ProtectedError as exc:   # the ticket stays spent
                    self.event(db, 'device_bind_refused', row['subject'], member_key(member_id))
                    refused = exc
        if refused:
            raise refused
        return result

    def _bind(self, db, row, account, member_id, fingerprint, generation, now):
        current = db.execute('SELECT * FROM device_binding WHERE member_id=? AND revoked_ms IS NULL',
                             (member_id,)).fetchone()
        require(current is None or current['subject'] == row['subject'], 'device_already_bound', 409)
        if current is None:
            mine = db.execute('SELECT count(*) FROM device_binding WHERE subject=? AND revoked_ms IS NULL',
                              (row['subject'],)).fetchone()[0]
            total = db.execute('SELECT count(*) FROM device_binding WHERE revoked_ms IS NULL').fetchone()[0]
            require(mine < MAX_DEVICES and total < MAX_BINDINGS, 'device_binding_capacity', 409)
        db.execute('INSERT OR REPLACE INTO device_binding VALUES(?,?,?,?,?,?,NULL)',
                   (member_id, fingerprint, generation, row['subject'], now, row['session_hash']))
        self.event(db, 'device_bound', row['subject'], member_key(member_id))
        principal = self.principal(account)
        return {'subject': principal['subject'], 'display_name': principal['display_name'], 'bound_ms': now}

    def device_principal(self, member_id, fingerprint, generation):
        """None when named mode is off (the device keeps its own lab principal);
        otherwise the bound account's live principal, or `device_unbound`."""
        with self.authority.locked() as db:
            if not self.enabled(db):
                return None
            table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='device_binding'").fetchone()
            row = table and db.execute(
                'SELECT a.* FROM device_binding b JOIN local_account a USING(subject) WHERE b.member_id=? '
                'AND b.revoked_ms IS NULL AND b.key_fingerprint=? AND b.enrollment_generation=? AND a.disabled=0',
                (member_id, fingerprint, generation)).fetchone()
            require(row, 'device_unbound', 403)
            # Spec 209 D-9 3a: a phone on a provider-linked account needs an admission within 8 h.
            linked, last, refused_at, _ = self.link_state(db, row['subject'])
            if linked:
                from .sso_identity import admitted_recently
                require(admitted_recently(last, refused_at, self.authority.now()), 'device_reauth_required', 403)
            return self.principal(row)

    def device_list(self, cookie):
        from .local_accounts import digest
        with self.authority.locked() as db:
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie))['principal']
            table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='device_binding'").fetchone()
            if not table:
                return {'devices': []}
            # The caller's own phones. An administrator removes another person's phone by member ID.
            rows = db.execute('SELECT member_id, bound_ms FROM device_binding WHERE revoked_ms IS NULL AND subject=? '
                              'ORDER BY bound_ms LIMIT ?', (principal['subject'], MAX_DEVICES))
            return {'devices': [dict(r) for r in rows]}

    def device_revoke(self, cookie, member_id):
        from .local_accounts import digest, transaction
        require(isinstance(member_id, str) and 0 < len(member_id) <= 128, 'invalid_device_binding')
        with self.authority.locked() as db, transaction(db):
            require(self.enabled(db), 'named_authority_required', 403)
            principal = self.authority._active(db, digest(cookie))['principal']
            self._device_tables(db)
            row = db.execute('SELECT subject FROM device_binding WHERE member_id=? AND revoked_ms IS NULL',
                             (member_id,)).fetchone()
            require(row is not None, 'unknown_device', 404)
            require(row['subject'] == principal['subject'] or principal['roles'] == ['owner'],
                    'administrator_required', 403)
            db.execute('UPDATE device_binding SET revoked_ms=? WHERE member_id=?', (self.authority.now(), member_id))
            self.event(db, 'device_revoked', principal['subject'], member_key(member_id))
            return {'revoked': True}

    def unbind_device(self, member_id, fingerprint, generation):
        """Spec 209 CLI-04: the proven phone ends its own binding (Settings > Remove this device).
        Idempotent: a phone with no current binding gets `revoked: False`."""
        from .local_accounts import transaction
        member_field(member_id, fingerprint, generation)
        with self.authority.locked() as db, transaction(db):
            if not self.enabled(db):
                return {'revoked': False}
            self._device_tables(db)
            row = db.execute('SELECT subject FROM device_binding WHERE member_id=? AND revoked_ms IS NULL '
                             'AND key_fingerprint=? AND enrollment_generation=?',
                             (member_id, fingerprint, generation)).fetchone()
            if row is None:
                return {'revoked': False}
            db.execute('UPDATE device_binding SET revoked_ms=? WHERE member_id=?', (self.authority.now(), member_id))
            self.event(db, 'device_revoked', row['subject'], member_key(member_id), 'by_device')
            return {'revoked': True}

    def revoke_account_devices(self, db, subject, actor):
        """Offboarding: called inside the caller's transaction."""
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='device_binding'").fetchone():
            return 0
        count = db.execute('UPDATE device_binding SET revoked_ms=? WHERE subject=? AND revoked_ms IS NULL',
                           (self.authority.now(), subject)).rowcount
        if count:
            self.event(db, 'device_revoked', actor, subject, f'count={count}')
        return count

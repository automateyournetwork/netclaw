"""Native-owned single-owner tickets and sessions; no browser-selected identity."""
from contextlib import contextmanager
import errno
import fcntl
import hashlib
import hmac
import logging
import os
from pathlib import Path
from urllib.parse import quote
import secrets
import sqlite3
import stat
import threading
import time
import uuid
from .local_accounts import LocalAccounts, transaction
from .protected_contract import ProtectedError, decode, encode, exact, require, validate_principal

SCHEMA = '''
CREATE TABLE IF NOT EXISTS owner_meta(id INTEGER PRIMARY KEY CHECK(id=1),installation_id TEXT NOT NULL,generation INTEGER NOT NULL,principal_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS owner_ticket(ticket_hash TEXT PRIMARY KEY,generation INTEGER NOT NULL,expires_ms INTEGER NOT NULL,consumed_ms INTEGER);
CREATE TABLE IF NOT EXISTS owner_session(session_hash TEXT PRIMARY KEY,generation INTEGER NOT NULL,csrf_token TEXT NOT NULL,created_ms INTEGER NOT NULL,expires_ms INTEGER NOT NULL,last_seen_ms INTEGER NOT NULL,revoked_ms INTEGER);
'''


def private_directory(path, create=False):
    path = Path(path)
    if create:
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'unsafe_private_directory', 503)
    return path


def private_file(path, max_bytes=1024 * 1024):
    path = Path(path)
    private_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077 and info.st_size <= max_bytes, 'unsafe_private_file', 503)
        return stream.read()


DATABASE_ALARM_BYTES = 512 * 1024 * 1024
_SIDECARS = ('-journal', '-wal', '-shm')
_alarmed = set()
log = logging.getLogger(__name__)


def _private_inode(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077
            and info.st_nlink == 1)


def private_database(path, *, alarm_bytes=DATABASE_ALARM_BYTES, timeout=15):
    """Open a private SQLite database without reading its content (spec 209 A-01).

    The file and any rollback/WAL sidecar must be a regular, owner-only,
    single-link file owned by this user; a symlink is refused by O_NOFOLLOW and
    a swap between the check and the connect by the inode comparison. There is
    no size cap: a large database raises a one-time alarm and still opens.
    """
    path = Path(path)
    private_directory(path.parent)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0))
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.EMLINK):  # a symlink (EMLINK on some BSDs)
            raise ProtectedError('unsafe_private_file', 503) from None
        raise
    try:
        info = os.fstat(fd)
        require(_private_inode(info), 'unsafe_private_file', 503)
        for suffix in _SIDECARS:
            try:
                side = os.lstat(str(path) + suffix)
            except FileNotFoundError:
                continue
            require(_private_inode(side), 'unsafe_private_file', 503)
        if info.st_size > alarm_bytes and str(path) not in _alarmed:
            _alarmed.add(str(path))
            log.warning('identity database %s is %d bytes (alarm at %d); retention should keep it small',
                        path.name, info.st_size, alarm_bytes)
        conn = sqlite3.connect('file:' + quote(str(path)) + '?mode=rw', uri=True, isolation_level=None, timeout=timeout)
        try:
            after = os.lstat(path)
            require(not stat.S_ISLNK(after.st_mode) and (after.st_dev, after.st_ino) == (info.st_dev, info.st_ino),
                    'unsafe_private_file', 503)
        except BaseException:
            conn.close()
            raise
        return conn
    finally:
        os.close(fd)


def write_private(path, value):
    path = Path(path)
    private_directory(path.parent, True)
    if path.exists() or path.is_symlink():
        private_file(path)
    temporary = path.with_name(path.name + '.' + str(uuid.uuid4()) + '.tmp')
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(value if isinstance(value, bytes) else encode(value))
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if temporary.exists(): temporary.unlink()


TOUCH_MS = 60 * 1000


def token_hash(token):
    require(isinstance(token, str) and len(token) == 43 and all(c.isalnum() or c in '-_' for c in token) and token.isascii(), 'invalid_session', 401)
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


class OwnerAuthority:
    def __init__(self, state_dir, installation_id, *, clock_ms=None, check_role=None):
        self.directory = Path(state_dir)
        self.installation_id = installation_id
        self.db_path = self.directory / 'protected-owner.sqlite'
        self.lock_path = self.directory / 'protected-owner.lock'
        self.check_role = check_role
        self.now = clock_ms or (lambda: int(time.time() * 1000))
        self.local = LocalAccounts(self)
        self._thread_lock = threading.RLock()

    @contextmanager
    def locked(self, *, initialize=False):
        if self.check_role:
            self.check_role()
        private_directory(self.directory, initialize)
        with self._thread_lock:
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                info = os.fstat(fd)
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'unsafe_owner_lock', 503)
                fcntl.flock(fd, fcntl.LOCK_EX)
                if not self.db_path.exists() and initialize:
                    database_fd = os.open(self.db_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    os.close(database_fd)
                conn = private_database(self.db_path)
                conn.row_factory = sqlite3.Row
                conn.execute('PRAGMA synchronous=FULL')
                if initialize: conn.executescript(SCHEMA)
                try:
                    yield conn
                finally:
                    conn.close()
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)

    def _meta(self, conn):
        row = conn.execute('SELECT * FROM owner_meta WHERE id=1').fetchone()
        require(row is not None and row['installation_id'] == self.installation_id, 'owner_uninitialized', 503)
        return row

    def init(self, display_name, *, subject=None):
        principal = {'issuer': 'local', 'subject': subject or str(uuid.uuid4()), 'display_name': display_name, 'roles': ['owner']}
        validate_principal(principal)
        with self.locked(initialize=True) as conn:
            row = conn.execute('SELECT * FROM owner_meta WHERE id=1').fetchone()
            if row:
                require(not self.local.enabled(conn), 'legacy_owner_disabled', 403)
                require(row['installation_id'] == self.installation_id, 'foreign_owner', 403)
                return decode(row['principal_json'])
            conn.execute('INSERT INTO owner_meta VALUES(1,?,?,?)', (self.installation_id, 1, encode(principal).decode()))
        return principal

    def ticket(self, *, ttl_ms=600000):
        require(type(ttl_ms) is int and 0 < ttl_ms <= 600000)
        raw = secrets.token_urlsafe(32)
        with self.locked() as conn:
            meta = self._meta(conn)
            require(not self.local.enabled(conn), 'ticket_disabled', 403)
            conn.execute('INSERT INTO owner_ticket VALUES(?,?,?,NULL)', (token_hash(raw), meta['generation'], self.now() + ttl_ms))
        return raw

    def revoke(self):
        with self.locked() as conn:
            meta = self._meta(conn)
            conn.execute('BEGIN IMMEDIATE')
            try:
                require(not self.local.enabled(conn), 'legacy_owner_disabled', 403)
                conn.execute('UPDATE owner_meta SET generation=generation+1 WHERE id=1')
                conn.execute('UPDATE owner_session SET revoked_ms=? WHERE revoked_ms IS NULL', (self.now(),))
                conn.commit()
            except BaseException:
                conn.rollback(); raise
            return {'revoked': True, 'auth_generation': meta['generation'] + 1}

    def _projection(self, conn, meta, row):
        principal = self.local.session_principal(conn, meta, row['session_hash'])
        original = decode(meta['principal_json'])['subject']
        return {**({'reference_subject':principal['subject']} if principal['subject'] != original else {}),
                'principal': principal, 'auth_generation': meta['generation'],
                'session_hash': row['session_hash'], 'csrf_token': row['csrf_token'],
                'expires_ms': row['expires_ms'], 'installation_id': self.installation_id}

    def issue_session(self, conn, meta, now, subject=None, *, expires_ms=None):
        cookie, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        session_hash = token_hash(cookie)
        expires = expires_ms if expires_ms is not None else now + 8 * 60 * 60 * 1000
        conn.execute('INSERT INTO owner_session VALUES(?,?,?,?,?,?,NULL)', (session_hash, meta['generation'], csrf, now, expires, now))
        row = conn.execute('SELECT * FROM owner_session WHERE session_hash=?', (session_hash,)).fetchone()
        if subject is not None:
            conn.execute('INSERT INTO local_session VALUES(?,?)', (session_hash,subject))
        return dict(self._projection(conn, meta, row), cookie=cookie)

    def login(self, ticket):
        hashed = token_hash(ticket)
        with self.locked() as conn:
            meta, now = self._meta(conn), self.now()
            conn.execute('BEGIN IMMEDIATE')
            try:
                require(not self.local.enabled(conn), 'ticket_disabled', 403)
                ticket_row = conn.execute('SELECT * FROM owner_ticket WHERE ticket_hash=?', (hashed,)).fetchone()
                require(ticket_row is not None and ticket_row['generation'] == meta['generation'] and ticket_row['consumed_ms'] is None and now < ticket_row['expires_ms'] and now >= ticket_row['expires_ms'] - 600000, 'invalid_ticket', 401)
                conn.execute('UPDATE owner_ticket SET consumed_ms=? WHERE ticket_hash=? AND consumed_ms IS NULL', (now, hashed))
                result = self.issue_session(conn, meta, now)
                conn.commit()
            except BaseException:
                conn.rollback(); raise
            return result

    def _active(self, conn, session_hash, *, refresh=True):
        meta, now = self._meta(conn), self.now()
        row = conn.execute('SELECT * FROM owner_session WHERE session_hash=?', (session_hash,)).fetchone()
        require(row is not None and row['generation'] == meta['generation'] and row['revoked_ms'] is None and row['created_ms'] <= row['last_seen_ms'] <= now < row['expires_ms'] and now - row['last_seen_ms'] < 30 * 60 * 1000, 'invalid_session', 401)
        # Coarse touch (spec 209 A-01): at most one write per session per minute.
        if refresh and now - row['last_seen_ms'] >= TOUCH_MS:
            conn.execute('UPDATE owner_session SET last_seen_ms=? WHERE session_hash=?', (now, session_hash))
        return self._projection(conn, meta, row)

    def session(self, cookie):
        with self.locked() as conn:
            hashed = token_hash(cookie)
            return dict(self._active(conn, hashed), **self.local.provider_projection(conn, hashed))

    def logout(self, cookie, csrf_token):
        with self.locked() as conn, transaction(conn):
            current = self._active(conn, token_hash(cookie), refresh=False)
            require(isinstance(csrf_token, str) and hmac.compare_digest(current['csrf_token'], csrf_token), 'csrf_refused', 403)
            conn.execute('UPDATE owner_session SET revoked_ms=? WHERE session_hash=?', (self.now(), current['session_hash']))
            if self.local.enabled(conn):
                self.local.event(conn, 'logout', current['principal']['subject'])
        return {'revoked': True}

    def authority_expiry(self, context):
        """Read the server-owned hard session deadline for clipped child plans."""
        exact(context, 'principal auth_generation session_hash')
        with self.locked() as conn:
            active = self._active(conn, context['session_hash'])
            require(active['principal'] == context['principal'] and active['auth_generation'] == context['auth_generation'], 'foreign_owner_context', 403)
            return active['expires_ms']

    @contextmanager
    def effect_authority(self, approval_digest):
        """Revocation and effect admission share the identity authority lock."""
        with self.locked() as conn:
            if self.local.enabled(conn):
                row = conn.execute('SELECT session_hash FROM named_approval WHERE approval_digest=?',
                                   (approval_digest,)).fetchone()
                require(row is not None, 'named_approval_required', 403)
                current = self._active(conn, row['session_hash'], refresh=False)
                require(current['principal']['roles'] == ['owner'] and 'reference_subject' not in current,
                        'protected_execution_unavailable', 403)
            yield

    def bind_approval(self, context, approval_digest):
        with self.locked() as conn:
            if self.local.enabled(conn):
                current = self._active(conn, context['session_hash'])
                require(current['principal'] == context['principal'] and current['auth_generation'] == context['auth_generation']
                        and current['principal']['roles'] == ['owner'] and 'reference_subject' not in current,
                        'protected_execution_unavailable', 403)
                conn.execute('INSERT INTO named_approval VALUES(?,?)', (approval_digest, current['session_hash']))

    @contextmanager
    def authorize(self, context):
        exact(context, 'principal auth_generation session_hash')
        with self.locked() as conn:
            active = self._active(conn, context['session_hash'])
            require(active['principal'] == context['principal'] and active['auth_generation'] == context['auth_generation'], 'foreign_owner_context', 403)
            yield active['principal']

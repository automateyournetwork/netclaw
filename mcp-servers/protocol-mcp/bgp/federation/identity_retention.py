"""Standalone identity database retention (spec 209 T028, A-01 growth, BDR-12, OPT-13).

Housekeeping (every pass, independent of the retention policy) removes rows whose
only purpose has ended more than 24 hours ago: revoked, expired or idle sessions
and their per-session side tables, used or expired tickets and recovery grants,
expired restore markers and expired back-channel logout replay entries.

The audit sweep removes ``identity_event`` rows only when every one of these holds
(research-retention.md §2):

* delivered to the GAIT trail, and delivered at or before the verified export
  watermark (so a sealed, exported, verified segment holds it);
* older than ``days.audit``;
* at or below the configured notification sink's cursor;
* not the highest sequence. ``identity_event.seq`` has no AUTOINCREMENT, so
  keeping the newest row is what stops SQLite reusing a number and an external
  ``<installation>.<seq>`` event id colliding at a receiver.

Without a verified watermark nothing is removed from the audit table.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

DAY_MS = 86_400_000
GRACE_MS = DAY_MS
IDLE_MS = 30 * 60 * 1000
WATERMARK_FILE = 'audit-export-state.json'
VACUUM_PAGES = 2048
_OPTIONAL_SESSION_TABLES = ('local_session', 'identity_sso_session', 'identity_sso_provider',
                            'resource_entitlement', 'recovery_session')


def _tables(db):
    return {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _columns(db, table):
    return {row[1] for row in db.execute(f'PRAGMA table_info({table})')}


def ensure_schema(db, now_ms):
    """Add ``identity_event.delivered_ms``. Rows delivered before it existed are stamped
    with the migration time: later than their real delivery, so never pruned early."""
    if 'delivered_ms' not in _columns(db, 'identity_event'):
        db.execute('ALTER TABLE identity_event ADD COLUMN delivered_ms INTEGER')
        db.execute('UPDATE identity_event SET delivered_ms=? WHERE delivered=1 AND delivered_ms IS NULL', (now_ms,))
    db.execute('CREATE INDEX IF NOT EXISTS identity_event_pending ON identity_event(delivered, seq)')


def read_watermark(state_dir):
    """The verified export watermark (milliseconds), or None.

    Written by the GAIT exporter (T034) as ``{"schemaVersion":1,"exported_through_ms":N,"verified":true}``
    after a bundle's sha256 has been checked. Anything else means "no verified export".
    """
    path = Path(state_dir) / WATERMARK_FILE
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 4096:
            return None
        data = os.read(fd, 4097)
    finally:
        os.close(fd)
    try:
        value = json.loads(data)
    except ValueError:
        return None
    if (not isinstance(value, dict) or value.get('schemaVersion') != 1 or value.get('verified') is not True
            or type(value.get('exported_through_ms')) is not int or value['exported_through_ms'] <= 0):
        return None
    return value['exported_through_ms']


def _transaction(db, work):
    db.execute('BEGIN IMMEDIATE')
    try:
        result = work()
        db.execute('COMMIT')
        return result
    except BaseException:
        db.execute('ROLLBACK')
        raise


def housekeeping(authority, now_ms, limit):
    """Remove ended session, ticket and grant rows more than 24 h past their end."""
    before = now_ms - GRACE_MS
    with authority.locked() as db:
        tables = _tables(db)

        def work():
            removed = 0
            hashes = [row[0] for row in db.execute(
                'SELECT session_hash FROM owner_session WHERE coalesce(revoked_ms, min(expires_ms, last_seen_ms + ?)) < ? '
                'LIMIT ?', (IDLE_MS, before, limit))]
            for chunk in range(0, len(hashes), 500):
                part = hashes[chunk:chunk + 500]
                marks = ','.join('?' * len(part))
                for table in _OPTIONAL_SESSION_TABLES:
                    if table in tables:
                        db.execute(f'DELETE FROM {table} WHERE session_hash IN ({marks})', part)
                removed += db.execute(f'DELETE FROM owner_session WHERE session_hash IN ({marks})', part).rowcount
            if 'named_approval' in tables:
                removed += db.execute('DELETE FROM named_approval WHERE rowid IN (SELECT a.rowid FROM named_approval a '
                                      'LEFT JOIN owner_session s ON s.session_hash=a.session_hash '
                                      'WHERE s.session_hash IS NULL LIMIT ?)', (limit,)).rowcount
            removed += db.execute('DELETE FROM owner_ticket WHERE rowid IN (SELECT rowid FROM owner_ticket '
                                  'WHERE coalesce(consumed_ms, expires_ms) < ? AND expires_ms < ? LIMIT ?)',
                                  (before, before + GRACE_MS, limit)).rowcount
            if 'recovery_grant' in tables:
                removed += db.execute('DELETE FROM recovery_grant WHERE rowid IN (SELECT rowid FROM recovery_grant '
                                      'WHERE expires_ms < ? OR (used=1 AND created_ms < ?) LIMIT ?)',
                                      (before, before, limit)).rowcount
            if 'restored_login' in tables:
                removed += db.execute('DELETE FROM restored_login WHERE rowid IN (SELECT rowid FROM restored_login '
                                      'WHERE expires_ms < ? LIMIT ?)', (now_ms, limit)).rowcount
            if 'identity_sso_logout' in tables:
                removed += db.execute('DELETE FROM identity_sso_logout WHERE rowid IN (SELECT rowid FROM identity_sso_logout '
                                      'WHERE expires_ms < ? LIMIT ?)', (before, limit)).rowcount
            return removed
        removed = _transaction(db, work)
        if removed:
            db.execute(f'PRAGMA incremental_vacuum({VACUUM_PAGES})')
        return removed


def sink_floor(db, current_sink):
    """The highest sequence every configured notification sink has confirmed (the lowest
    cursor, spec 209 T036). No configured sink means GAIT is the only consumer (no extra floor)."""
    if current_sink is None:
        return None
    keys = (current_sink,) if isinstance(current_sink, str) else tuple(current_sink)
    floor = None
    for key in keys:
        row = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?', (key,)).fetchone()
        seq = row[0] if row else 0
        floor = seq if floor is None else min(floor, seq)
    return 0 if floor is None else floor


def sweep_audit(authority, cutoff_ms, limit, *, watermark_ms, current_sink=None, now_ms):
    """Remove at most ``limit`` expired, delivered, exported identity events."""
    if watermark_ms is None:
        return 0
    with authority.locked() as db:
        ensure_schema(db, now_ms)

        def work():
            top = db.execute('SELECT max(seq) FROM identity_event').fetchone()[0]
            if top is None:
                return 0
            floor = sink_floor(db, current_sink)
            ceiling = top - 1 if floor is None else min(top - 1, floor)
            return db.execute(
                'DELETE FROM identity_event WHERE seq IN (SELECT seq FROM identity_event WHERE delivered=1 '
                'AND delivered_ms IS NOT NULL AND delivered_ms <= ? AND at_ms < ? AND seq <= ? ORDER BY seq LIMIT ?)',
                (watermark_ms, cutoff_ms, ceiling, limit)).rowcount
        removed = _transaction(db, work)
        if removed:
            db.execute(f'PRAGMA incremental_vacuum({VACUUM_PAGES})')
        return removed


STALLED = 'audit_export_stalled'


def export_health(state_dir, gait_dir, oldest_unsent_ms, now_ms):
    """Spec 209 T036: raise `audit_export_stalled` when a sink has held an event for over an
    hour, or a sealed GAIT segment has waited over a day for its export."""
    from . import audit_forwarders as forwarders
    from .gait_segments import export_overdue
    from .protected_contract import ProtectedError
    from .retention import evaluate
    if forwarders.stalled(oldest_unsent_ms, now_ms):
        raise ProtectedError(STALLED, 503)
    policy, _ = evaluate(state_dir)
    if (policy is not None and policy.export == 'directory' and (Path(gait_dir) / '.git').is_dir()
            and export_overdue(gait_dir, now_ms, forwarders.EXPORT_STALL_MS)):
        raise ProtectedError(STALLED, 503)
    return 0


def standalone_sweeper(owner, *, deliver=None, clock_ms=None):
    """The standalone Border's retention sweeper (registered in ProtectedOperations.start).

    Housekeeping runs first: drain every pending event to GAIT (OPT-13), then remove
    ended sessions. The audit store sweep then prunes against the watermark and the
    notification sink's cursor.
    """
    from . import local_audit_delivery as lad
    from .retention import standalone_sweep
    now = clock_ms or owner.now
    state = Path(owner.directory)

    def drain(_now_ms, _limit):
        return lad.drain_all(owner, **({'deliver': deliver} if deliver else {}))

    gait_dir = state.parent / 'n2n' / 'gait'

    def audit(cutoff, policy, limit):
        # Spec 209 T034: seal-exported GAIT segments first (this writes the watermark),
        # then identity rows, then named-review items and pages below the audit floor.
        from .gait_segments import audit_sweep
        from .named_retention import local_sweep
        if (gait_dir / '.git').is_dir():
            try:
                audit_sweep(gait_dir, state, policy, cutoff)
            except Exception:  # noqa: BLE001 - exported rows may still go; the failure is an alarm
                sweeper.alarms.add(STALLED)
        removed = sweep_audit(owner, cutoff, limit, watermark_ms=read_watermark(state),
                              current_sink=lad.current_sink(owner), now_ms=now())
        if read_watermark(state) is not None:
            removed += local_sweep(owner, cutoff, max(0, limit - removed), now())
        return removed
    def knowledge(cutoff, _policy, limit):
        from .team_knowledge import expire_local   # spec 209 T038, D-4
        return expire_local(owner, cutoff, limit)
    sweeper = standalone_sweep(owner, {'audit': audit, 'knowledge': knowledge}, clock_ms=now)
    sweeper.housekeeping.update({'audit_drain': drain, 'identity': lambda now_ms, limit: housekeeping(owner, now_ms, limit),
                                 'export_health': lambda now_ms, _limit: export_health(
                                     state, gait_dir, lad.oldest_unsent(owner, lad.current_sink(owner) or ()), now_ms)})
    sweeper.watermark = lambda: read_watermark(state)
    return sweeper

"""Shared retention policy and sweep scheduler (spec 209 FR-016, FR-017, A-15).

One owner-private file, ``<home>/netclaw-federation/retention.json``, sets how
long each store keeps data. The Border (this module) and the HUD
(``retention-config.js``) read the same file with the same rules:

* missing file: every store keeps data for 90 days, and audit is exported to
  ``<home>/netclaw-federation/audit-archive`` before any audit prune;
* invalid file (schema, bounds, unsafe file or unsafe export directory): no
  store is pruned at all and ``retention_config_invalid`` is raised. Sign-in is
  never affected;
* ``audit.export = "none"`` is valid: audit is simply never pruned locally
  (Constitution IV), while the other stores still are.

The scheduler runs every 15 minutes in bounded batches. Each store registers a
sweep callable; the audit sweep is only ever given a cutoff when an export
destination exists, and it remains responsible for the watermark check
(research-retention.md §0, §2, §5).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

STORES = ('conversations', 'memory', 'audit', 'knowledge')
FILE_NAME = 'retention.json'
ARCHIVE_NAME = 'audit-archive'
DEFAULT_DAYS = 90
MIN_DAYS, MAX_DAYS, AUDIT_MIN_DAYS = 1, 3650, 7
DAY_MS = 86_400_000
INTERVAL_S = 15 * 60
BATCH = 2000
MAX_BATCHES = 50  # at most 100,000 rows per store per pass; the next pass continues
_MAX_FILE = 4096

INVALID = 'retention_config_invalid'
SWEEP_FAILED = 'retention_sweep_failed'
EXPORT_DISABLED = 'audit_export_disabled'


class RetentionConfigInvalid(ValueError):
    def __init__(self, reason):
        super().__init__(f'{INVALID}: {reason}')
        self.reason = reason


@dataclass(frozen=True)
class Policy:
    days: dict
    export: str  # 'directory' or 'none'
    directory: Path | None
    source: str  # 'default' or 'file'

    def as_dict(self):
        return {'schemaVersion': 1, 'days': dict(self.days),
                'audit': {'export': self.export, **({'directory': str(self.directory)} if self.directory else {})},
                'source': self.source}

    @property
    def digest(self):
        body = {k: v for k, v in self.as_dict().items() if k != 'source'}
        return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def config_path(state_dir):
    return Path(state_dir) / FILE_NAME


def default_policy(state_dir):
    return Policy({store: DEFAULT_DAYS for store in STORES}, 'directory', Path(state_dir) / ARCHIVE_NAME, 'default')


def _read_private(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0))
    except FileNotFoundError:
        return None
    except OSError as error:
        raise RetentionConfigInvalid('not a regular file') from error
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
                or info.st_nlink != 1 or info.st_size > _MAX_FILE):
            raise RetentionConfigInvalid('owner-private regular file (0600) required')
        data = os.read(fd, _MAX_FILE + 1)
    finally:
        os.close(fd)
    return data


def _strict_pairs(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise RetentionConfigInvalid('duplicate key')
    return dict(pairs)


def _days(value, store):
    if type(value) is not int or not MIN_DAYS <= value <= MAX_DAYS:
        raise RetentionConfigInvalid(f'days.{store} must be an integer from {MIN_DAYS} to {MAX_DAYS}')
    if store == 'audit' and value < AUDIT_MIN_DAYS:
        raise RetentionConfigInvalid(f'days.audit must be at least {AUDIT_MIN_DAYS}')
    return value


def check_export_directory(directory):
    """An export directory is safe when it is absent (created 0700 at first export
    under an existing parent) or a private 0700 directory owned by this user."""
    directory = Path(directory)
    if not directory.is_absolute():
        raise RetentionConfigInvalid('audit.directory must be absolute')
    try:
        info = os.lstat(directory)
    except FileNotFoundError:
        if not directory.parent.is_dir():
            raise RetentionConfigInvalid('audit.directory parent does not exist') from None
        return directory
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise RetentionConfigInvalid('audit.directory must be a private 0700 directory owned by the service user')
    return directory


def parse(raw, state_dir):
    try:
        value = json.loads(raw, object_pairs_hook=_strict_pairs)
    except RetentionConfigInvalid:
        raise
    except (ValueError, UnicodeDecodeError) as error:
        raise RetentionConfigInvalid('not JSON') from error
    if not isinstance(value, dict) or set(value) != {'schemaVersion', 'days', 'audit'} or value['schemaVersion'] != 1 \
            or type(value['schemaVersion']) is not int:
        raise RetentionConfigInvalid('schemaVersion 1 with exactly days and audit required')
    days, audit = value['days'], value['audit']
    if not isinstance(days, dict) or set(days) != set(STORES):
        raise RetentionConfigInvalid('days must name exactly ' + ', '.join(STORES))
    parsed = {store: _days(days[store], store) for store in STORES}
    if not isinstance(audit, dict) or audit.get('export') not in ('directory', 'none'):
        raise RetentionConfigInvalid('audit.export must be "directory" or "none"')
    if audit['export'] == 'none':
        if set(audit) != {'export'}:
            raise RetentionConfigInvalid('audit.export "none" takes no directory')
        return Policy(parsed, 'none', None, 'file')
    if set(audit) - {'export', 'directory'}:
        raise RetentionConfigInvalid('unknown audit field')
    directory = audit.get('directory', str(Path(state_dir) / ARCHIVE_NAME))
    if not isinstance(directory, str) or not directory:
        raise RetentionConfigInvalid('audit.directory must be a path')
    return Policy(parsed, 'directory', check_export_directory(directory), 'file')


def load(state_dir):
    """Return the effective Policy or raise RetentionConfigInvalid."""
    raw = _read_private(config_path(state_dir))
    if raw is None:
        return default_policy(state_dir)
    return parse(raw, state_dir)


def evaluate(state_dir):
    """Return ``(policy, alarms)``; an invalid file yields ``(None, ['retention_config_invalid'])``."""
    try:
        policy = load(state_dir)
    except RetentionConfigInvalid:
        return None, [INVALID]
    return policy, ([EXPORT_DISABLED] if policy.export == 'none' else [])


def cutoffs(policy, now_ms):
    """Rows older than the cutoff (milliseconds since the epoch) are expired.
    Audit has no cutoff when export is off: it is never pruned locally."""
    return {store: (None if store == 'audit' and policy.export == 'none' else now_ms - days * DAY_MS)
            for store, days in policy.days.items()}


def write(state_dir, policy_dict):
    """Installer writer: validate, then write 0600 atomically (never through a symlink)."""
    raw = json.dumps(policy_dict, indent=2, sort_keys=True).encode() + b'\n'
    parse(raw, state_dir)
    target = config_path(state_dir)
    temporary = target.with_name(f'.{FILE_NAME}.{os.getpid()}.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temporary, target)
    return target


# ---- status ---------------------------------------------------------------------------------

STATUS_SCHEMA = ('CREATE TABLE IF NOT EXISTS retention_state(store TEXT PRIMARY KEY, last_ms INTEGER NOT NULL, '
                 'removed INTEGER NOT NULL, alarm TEXT)')


class SqliteStatus:
    """Standalone status in the owner database's ``retention_state`` table.
    ``locked`` is a context manager yielding a sqlite3 connection (OwnerAuthority.locked)."""

    def __init__(self, locked):
        self.locked = locked

    def record(self, store, last_ms, removed, alarm):
        with self.locked() as db:
            db.execute(STATUS_SCHEMA)
            db.execute('INSERT INTO retention_state(store,last_ms,removed,alarm) VALUES(?,?,?,?) '
                       'ON CONFLICT(store) DO UPDATE SET last_ms=excluded.last_ms, removed=excluded.removed, '
                       'alarm=excluded.alarm', (store, last_ms, removed, alarm))

    def read(self):
        with self.locked() as db:
            db.execute(STATUS_SCHEMA)
            return {row[0]: {'last_ms': row[1], 'removed': row[2], 'alarm': row[3]}
                    for row in db.execute('SELECT store,last_ms,removed,alarm FROM retention_state ORDER BY store')}


class MemoryStatus:
    def __init__(self):
        self.rows = {}

    def record(self, store, last_ms, removed, alarm):
        self.rows[store] = {'last_ms': last_ms, 'removed': removed, 'alarm': alarm}

    def read(self):
        return {k: dict(v) for k, v in sorted(self.rows.items())}


# ---- scheduler ------------------------------------------------------------------------------

@dataclass
class Sweeper:
    """Runs the registered per-store sweeps against the current policy.

    ``sweeps`` maps a store name to ``fn(cutoff_ms, policy, limit) -> removed``.
    A sweep returning ``limit`` is called again (up to MAX_BATCHES) so each lock
    hold stays bounded. ``watermark`` is a callable returning the verified export
    watermark (or None). ``may_run`` gates a pass (HA: leader only).
    """
    state_dir: Path
    sweeps: dict = field(default_factory=dict)
    status: object = field(default_factory=MemoryStatus)
    clock_ms: object = None
    watermark: object = None
    may_run: object = None
    alarms: set = field(default_factory=set)
    # Policy-independent cleanup (ended sessions, used tickets): ``fn(now_ms, limit) -> removed``.
    # It runs even when the policy file is invalid, because it removes no retained data.
    housekeeping: dict = field(default_factory=dict)
    # Extra status merged into the report (HA: the audit ring's fill, alarms and lagged sinks).
    extra: object = None

    def now(self):
        return self.clock_ms() if self.clock_ms else int(time.time() * 1000)

    def run_once(self):
        if self.may_run is not None and not self.may_run():
            return {'skipped': 'not_leader'}
        now = self.now()
        policy, alarms = evaluate(self.state_dir)
        self.alarms = set(alarms)
        for name, clean in self.housekeeping.items():
            self._batched(name, lambda limit, clean=clean: clean(now, limit), now)
        if policy is None:
            for store in self.sweeps:
                self.status.record(store, now, 0, INVALID)
            return {'alarms': sorted(self.alarms)}
        limits = cutoffs(policy, now)
        removed_total = {}
        for store, sweep in self.sweeps.items():
            cutoff = limits.get(store)
            if cutoff is None:
                self.status.record(store, now, 0, EXPORT_DISABLED if store == 'audit' else None)
                continue
            removed_total[store] = self._batched(store, lambda limit, sweep=sweep, cutoff=cutoff: sweep(cutoff, policy, limit), now)
        return {'removed': removed_total, 'alarms': sorted(self.alarms)}

    def _batched(self, name, call, now):
        removed, alarm = 0, None
        try:
            for _ in range(MAX_BATCHES):
                count = int(call(BATCH) or 0)
                removed += count
                if count < BATCH:
                    break
        except Exception as error:  # noqa: BLE001 - a failing store never stops the others
            alarm = getattr(error, 'code', None) or SWEEP_FAILED
            self.alarms.add(alarm)
        self.status.record(name, now, removed, alarm)
        return removed

    async def run(self, interval_s=INTERVAL_S):
        while True:
            try:
                await asyncio.to_thread(self.run_once)
            except Exception:  # noqa: BLE001 - the loop must outlive any single pass
                self.alarms.add(SWEEP_FAILED)
            await asyncio.sleep(interval_s)

    def report(self):
        """The ``owner.retention_status`` result."""
        policy, alarms = evaluate(self.state_dir)
        stores = self.status.read()
        every = set(alarms) | set(self.alarms) | {row['alarm'] for row in stores.values() if row.get('alarm')}
        report = {'policy': policy.as_dict() if policy else None, 'policy_digest': policy.digest if policy else None,
                  'stores': stores,
                  'watermark': self.watermark() if self.watermark else None}
        if self.extra is not None:
            try:
                extra = self.extra()
                report['audit'] = extra
                every |= set(extra.get('alarms', ()))
            except Exception as error:  # noqa: BLE001 - status must still report the rest
                every.add(getattr(error, 'code', None) or 'audit_status_unavailable')
        every.discard(None)
        report['alarms'] = sorted(every)
        return report


def standalone_sweep(owner, sweeps=None, clock_ms=None):
    """The standalone Border's sweeper; status in ``protected-owner.sqlite``."""
    return Sweeper(Path(owner.directory), dict(sweeps or {}), SqliteStatus(owner.locked), clock_ms)


def group_sweep(state_dir, may_run, sweeps=None, status=None, clock_ms=None):
    """The HA Border's sweeper; only the elected leader runs a pass. HA status and
    per-store compaction are attached in T030 (``identity/retention/status``)."""
    return Sweeper(Path(state_dir), dict(sweeps or {}), status or MemoryStatus(), clock_ms, may_run=may_run)

"""GAIT segments: sealed, exported, then pruned (spec 209 T034, A-11, D-3; research-retention.md §5).

Deleting a file inside one git repository frees no disk space, because old blobs stay
in history. So each sealed segment is its own repository, which can be exported as a
git bundle and later removed whole. History is never rewritten.

Layout under the GAIT directory:

* the legacy root repository is **segment 0**. At its seal it gets one appended commit
  (a ``.gitignore`` for the files below). It is never rebased, amended or pruned;
* ``segments/<NNNNNN>/``: one repository per later segment. Its second commit carries
  the previous segment's checkpoint (``checkpoint.json``);
* ``checkpoints.jsonl``: append-only, one record per seal, hash-chained, kept forever;
* ``index.sqlite``: ``gait_index`` (key, segment, commit, at), ``segment_meta`` and ``exports``;
* ``ACTIVE``: the current segment number.

The export watermark is written to ``<state>/audit-export-state.json`` only after a
bundle has been created and verified. Pruning removes whole sealed segments that are
past ``days.audit`` and at or below the watermark; NetClaw never deletes archive bundles.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import time
from contextlib import closing, contextmanager
from contextvars import ContextVar
from pathlib import Path

TRAIL_FILE = 'federation-events.jsonl'
SEGMENTS = 'segments'
ACTIVE = 'ACTIVE'
CHECKPOINTS = 'checkpoints.jsonl'
INDEX = 'index.sqlite'
CHECKPOINT_FILE = 'checkpoint.json'
WATERMARK_FILE = 'audit-export-state.json'
ZERO = '0' * 64
GITIGNORE = '/segments/\n/index.sqlite*\n/checkpoints.jsonl\n/ACTIVE\n/.federation-audit.lock\n'
ROTATE_AGE_MS = 86_400_000
ROTATE_BYTES = 8 * 1024 * 1024
ROTATE_EVENTS = 50_000
MAX_LINE = 1024 * 1024
_READ_ONLY_INDEX = ContextVar('gait_read_only_index', default=False)


def now_ms():
    return int(time.time() * 1000)


def _git(directory, *args, timeout=30, binary=False):
    proc = subprocess.run(['git', '-c', 'core.fsync=all', '-C', str(directory), *args],
                          capture_output=True, timeout=timeout, check=False)
    out = proc.stdout if binary else proc.stdout.decode('utf-8', 'replace')
    return proc.returncode, out


def segment_dir(gait_dir, n):
    gait_dir = Path(gait_dir)
    return gait_dir if n == 0 else gait_dir / SEGMENTS / f'{n:06d}'


def active(gait_dir):
    try:
        value = (Path(gait_dir) / ACTIVE).read_text().strip()
    except FileNotFoundError:
        return 0
    if not value.isdigit():
        raise ValueError('invalid GAIT active segment')
    return int(value)


def _write_atomic(path, data, mode=0o600):
    path = Path(path)
    temporary = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
    try:
        os.write(fd, data if isinstance(data, bytes) else data.encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temporary, path)


@contextmanager
def read_only_index():
    """Keep nested receipt verification from creating or repairing the GAIT index."""
    token = _READ_ONLY_INDEX.set(True)
    try:
        yield
    finally:
        _READ_ONLY_INDEX.reset(token)


@contextmanager
def index(gait_dir):
    path = Path(gait_dir) / INDEX
    readonly = _READ_ONLY_INDEX.get()
    if not readonly and not path.exists():
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('unsafe GAIT index')
    if readonly:
        if path.resolve(strict=True) != path:
            raise ValueError('unsafe GAIT index')
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=10)) as db:
            yield db
        return
    db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
    try:
        db.executescript('''
            CREATE TABLE IF NOT EXISTS gait_index(key TEXT NOT NULL, segment INTEGER NOT NULL, commit_sha TEXT NOT NULL,
                at_ms INTEGER NOT NULL, PRIMARY KEY(key, commit_sha));
            CREATE INDEX IF NOT EXISTS gait_index_segment ON gait_index(segment);
            CREATE INDEX IF NOT EXISTS gait_index_commit ON gait_index(commit_sha);
            CREATE TABLE IF NOT EXISTS segment_meta(segment INTEGER PRIMARY KEY, first_ms INTEGER, last_ms INTEGER,
                count INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0, head TEXT, sealed INTEGER NOT NULL DEFAULT 0,
                pruned_ms INTEGER);
            CREATE TABLE IF NOT EXISTS exports(segment INTEGER PRIMARY KEY, bundle TEXT NOT NULL, sha256 TEXT NOT NULL,
                verified_ms INTEGER NOT NULL);
        ''')
        yield db
    finally:
        db.close()


def _head(directory):
    rc, out = _git(directory, 'rev-parse', 'HEAD')
    return out.strip() if rc == 0 else None


def _committed_trail(directory, ref='HEAD'):
    rc, out = _git(directory, 'show', f'{ref}:{TRAIL_FILE}', binary=True)
    if rc != 0:
        raise ValueError('GAIT trail unreadable')
    return out


# ---- append path ------------------------------------------------------------------------------

def open_segment(gait_dir, ensure_repo):
    """The active segment directory, ready for an append (called under the audit lock)."""
    n = active(gait_dir)
    directory = segment_dir(gait_dir, n)
    if n:
        directory.parent.mkdir(mode=0o700, exist_ok=True)
        ok, detail = ensure_repo(directory)
        if not ok:
            raise ValueError(detail)
    return n, directory


def reconcile(gait_dir, n):
    """Rebuild the index for segment `n` when it lags that segment's HEAD (one segment only)."""
    directory = segment_dir(gait_dir, n)
    head = _head(directory)
    with index(gait_dir) as db:
        row = db.execute('SELECT head FROM segment_meta WHERE segment=?', (n,)).fetchone()
        if head is None or (row and row[0] == head):
            return 0
        _, log = _git(directory, 'log', '--reverse', '--format=%H %ct', '--', TRAIL_FILE)
        commits = [line.split() for line in log.splitlines() if line.strip()]
        lines = [line for line in _committed_trail(directory).splitlines() if line.strip()]
        # The first trail commit only creates the empty file.
        appended = commits[len(commits) - len(lines):] if len(commits) >= len(lines) else []
        db.execute('BEGIN')
        db.execute('DELETE FROM gait_index WHERE segment=?', (n,))
        first = last = None
        for (sha, seconds), raw in zip(appended, lines):
            record = json.loads(raw)
            at = int(seconds) * 1000
            first = at if first is None else first
            last = at
            db.execute('INSERT OR IGNORE INTO gait_index VALUES(?,?,?,?)', (str(record.get('subject')), n, sha, at))
        size = sum(len(line) + 1 for line in lines)
        db.execute('INSERT INTO segment_meta(segment, first_ms, last_ms, count, bytes, head) VALUES(?,?,?,?,?,?) '
                   'ON CONFLICT(segment) DO UPDATE SET first_ms=excluded.first_ms, last_ms=excluded.last_ms, '
                   'count=excluded.count, bytes=excluded.bytes, head=excluded.head',
                   (n, first, last, len(lines), size, head))
        db.execute('COMMIT')
        return len(lines)


def record_append(gait_dir, n, key, commit, at, size):
    with index(gait_dir) as db:
        db.execute('BEGIN')
        db.execute('INSERT OR IGNORE INTO gait_index VALUES(?,?,?,?)', (str(key), n, commit, at))
        db.execute('INSERT INTO segment_meta(segment, first_ms, last_ms, count, bytes, head) VALUES(?,?,?,1,?,?) '
                   'ON CONFLICT(segment) DO UPDATE SET first_ms=coalesce(first_ms, excluded.first_ms), '
                   'last_ms=excluded.last_ms, count=count+1, bytes=excluded.bytes, head=excluded.head',
                   (n, at, at, size, commit))
        db.execute('COMMIT')


def rotation_due(gait_dir, n, now):
    with index(gait_dir) as db:
        row = db.execute('SELECT first_ms, count, bytes, sealed FROM segment_meta WHERE segment=?', (n,)).fetchone()
    if not row or not row[1] or row[3]:
        return False
    first, count, size, _ = row
    return now - first >= ROTATE_AGE_MS or size >= ROTATE_BYTES or count >= ROTATE_EVENTS


def checkpoints(gait_dir):
    path = Path(gait_dir) / CHECKPOINTS
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _line_sha(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def verify_chain(gait_dir):
    previous = ZERO
    for record in checkpoints(gait_dir):
        if record['prev_checkpoint_sha256'] != previous:
            raise ValueError('GAIT checkpoint chain broken')
        previous = _line_sha(record)
    return previous


def _audience_key(audience):
    return json.dumps(audience, sort_keys=True, separators=(',', ':'))


def _named_heads(data, carried):
    heads = {k: dict(v) for k, v in carried.items()}
    for raw in data.splitlines():
        if not raw.strip():
            continue
        event = (json.loads(raw).get('protected') or {}).get('named_audit')
        if event:
            heads[_audience_key(event['audience'])] = {'sequence': event['sequence'], 'hash': event['hash']}
    return heads


def seal(gait_dir, n, ensure_repo, now=None):
    """Seal segment `n`, append its checkpoint and open segment n+1 (under the audit lock)."""
    gait_dir = Path(gait_dir)
    now = now_ms() if now is None else now
    directory = segment_dir(gait_dir, n)
    reconcile(gait_dir, n)
    data = _committed_trail(directory)
    head = _head(directory)
    chain = checkpoints(gait_dir)
    carried = chain[-1]['named_heads'] if chain else {}
    with index(gait_dir) as db:
        first, last, count = db.execute('SELECT first_ms, last_ms, count FROM segment_meta WHERE segment=?', (n,)).fetchone()
    record = {'segment': n, 'first_at': first, 'last_at': last, 'count': count,
              'sha256': hashlib.sha256(data).hexdigest(), 'head': head,
              'named_heads': _named_heads(data, carried),
              'prev_checkpoint_sha256': verify_chain(gait_dir), 'sealed_at': now}
    if n == 0:
        # Segment 0 keeps its history: one appended commit, never a rewrite.
        (gait_dir / '.gitignore').write_text(GITIGNORE)
        _git(gait_dir, 'add', '.gitignore')
        _git(gait_dir, 'commit', '-m', f'gait: seal segment 0 at checkpoint {_line_sha(record)[:16]}')
    with open(gait_dir / CHECKPOINTS, 'a') as stream:
        stream.write(json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(gait_dir / CHECKPOINTS, 0o600)
    with index(gait_dir) as db:
        db.execute('UPDATE segment_meta SET sealed=1 WHERE segment=?', (n,))
    successor = segment_dir(gait_dir, n + 1)
    successor.parent.mkdir(mode=0o700, exist_ok=True)
    ok, detail = ensure_repo(successor)
    if not ok:
        raise ValueError(detail)
    (successor / CHECKPOINT_FILE).write_text(json.dumps(record, sort_keys=True, indent=1) + '\n')
    _git(successor, 'add', CHECKPOINT_FILE)
    _git(successor, 'commit', '-m', f'gait: open segment {n + 1} carrying checkpoint of segment {n}')
    _write_atomic(gait_dir / ACTIVE, f'{n + 1}\n')
    return record


# ---- reads ------------------------------------------------------------------------------------

def retained(gait_dir):
    """Segment numbers whose repository still exists, ascending."""
    gait_dir = Path(gait_dir)
    found = [0] if (gait_dir / '.git').is_dir() else []
    root = gait_dir / SEGMENTS
    if root.is_dir():
        found += sorted(int(p.name) for p in root.iterdir() if p.name.isdigit() and (p / '.git').is_dir())
    return found


def iter_records(gait_dir, from_segment=0):
    """Every committed record of every retained segment from `from_segment`, oldest first."""
    for n in retained(gait_dir):
        if n < from_segment:
            continue
        for raw in _committed_trail(segment_dir(gait_dir, n)).splitlines():
            if raw.strip():
                if len(raw) > MAX_LINE:
                    raise ValueError('GAIT record too large')
                yield n, json.loads(raw)


def trail_at(gait_dir, commit):
    """The committed trail bytes at `commit`, found through the index (any retained segment)."""
    with index(gait_dir) as db:
        row = db.execute('SELECT segment FROM gait_index WHERE commit_sha=? LIMIT 1', (commit,)).fetchone()
    candidates = [row[0]] if row else retained(gait_dir)
    for n in candidates:
        directory = segment_dir(gait_dir, n)
        if directory.is_dir():
            try:
                return _committed_trail(directory, commit)
            except ValueError:
                continue
    raise ValueError('GAIT commit not found')


def lookup(gait_dir, key):
    """Records appended under `key` (the event subject), oldest first, without `git log`."""
    with index(gait_dir) as db:
        rows = db.execute('SELECT segment, commit_sha FROM gait_index WHERE key=? ORDER BY at_ms, rowid', (str(key),)).fetchall()
    out = []
    for n, commit in rows:
        directory = segment_dir(gait_dir, n)
        if not directory.is_dir():
            continue
        lines = _committed_trail(directory, commit).splitlines()
        out.append({'segment': n, 'commit': commit, 'record': json.loads(lines[-1])})
    return out


def recent(gait_dir, limit):
    """The newest `limit` records, newest first; reads only as many segments as it needs."""
    out = []
    for n in reversed(retained(gait_dir)):
        trail = segment_dir(gait_dir, n) / TRAIL_FILE
        if not trail.exists():
            continue
        lines = [line for line in trail.read_text().splitlines() if line.strip()]
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
            if len(out) >= limit:
                return out
    return out


# ---- export, watermark, prune -----------------------------------------------------------------

def _private_directory(path):
    path = Path(path)
    if not path.exists():
        if not path.parent.is_dir():
            raise ValueError('audit archive parent missing')
        path.mkdir(mode=0o700)
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('unsafe audit archive directory')
    return path


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def export_sealed(gait_dir, archive_dir, state_dir, now=None):
    """Bundle every sealed, unexported segment, verify it, then advance the watermark."""
    gait_dir = Path(gait_dir)
    now = now_ms() if now is None else now
    archive = _private_directory(archive_dir)
    chain = {record['segment']: record for record in checkpoints(gait_dir)}
    exported = 0
    with index(gait_dir) as db:
        done = {row[0] for row in db.execute('SELECT segment FROM exports')}
    for n in sorted(chain):
        if n in done:
            continue
        directory = segment_dir(gait_dir, n)
        if not (directory / '.git').is_dir():
            raise ValueError('sealed segment missing before export')
        bundle = archive / f'gait-segment-{n:06d}.bundle'
        if bundle.exists():
            raise ValueError('archive bundle already exists')   # never overwritten
        rc, _ = _git(directory, 'bundle', 'create', str(bundle), '--all', timeout=600)
        if rc != 0:
            raise ValueError('git bundle failed')
        rc, _ = _git(directory, 'bundle', 'verify', str(bundle), timeout=600)
        if rc != 0:
            bundle.unlink()
            raise ValueError('git bundle verification failed')
        os.chmod(bundle, 0o600)
        sha = _sha256_file(bundle)
        _write_atomic(archive / f'gait-segment-{n:06d}.json',
                      json.dumps({'checkpoint': chain[n], 'bundle_sha256': sha}, sort_keys=True, indent=1) + '\n')
        with index(gait_dir) as db:
            db.execute('INSERT INTO exports VALUES(?,?,?,?)', (n, bundle.name, sha, now))
        exported += 1
    write_watermark(gait_dir, state_dir)
    return exported


def watermark(gait_dir):
    """`(segment, exported_through_ms)` of the highest contiguous exported sealed segment."""
    chain = sorted(record['segment'] for record in checkpoints(gait_dir))
    with index(gait_dir) as db:
        done = {row[0] for row in db.execute('SELECT segment FROM exports')}
    through = None
    for n in chain:
        if n not in done:
            break
        through = n
    if through is None:
        return None, None
    last = next(r['last_at'] for r in checkpoints(gait_dir) if r['segment'] == through)
    return through, last


def write_watermark(gait_dir, state_dir):
    segment, through = watermark(gait_dir)
    if segment is None or through is None:
        return None
    _write_atomic(Path(state_dir) / WATERMARK_FILE, json.dumps(
        {'schemaVersion': 1, 'exported_through_ms': through, 'segment': segment, 'verified': True}) + '\n')
    return through


def prune_sealed(gait_dir, cutoff_ms):
    """Remove whole segments that are sealed, older than the cutoff and at or below the
    verified watermark. Segment 0, the active segment and checkpoints are never removed."""
    gait_dir = Path(gait_dir)
    segment, _ = watermark(gait_dir)
    if segment is None:
        return 0
    current = active(gait_dir)
    removed = 0
    for record in checkpoints(gait_dir):
        n = record['segment']
        directory = segment_dir(gait_dir, n)
        if n == 0 or n >= current or n > segment or record['last_at'] is None or record['last_at'] >= cutoff_ms:
            continue
        if not (directory / '.git').is_dir():
            continue
        shutil.rmtree(directory)
        with index(gait_dir) as db:
            db.execute('DELETE FROM gait_index WHERE segment=?', (n,))
            db.execute('UPDATE segment_meta SET pruned_ms=? WHERE segment=?', (now_ms(), n))
        removed += 1
    return removed


def export_overdue(gait_dir, now, max_age_ms):
    """True when a sealed segment has waited longer than `max_age_ms` for its export."""
    with index(gait_dir) as db:
        done = {row[0] for row in db.execute('SELECT segment FROM exports')}
    return any(record['segment'] not in done and now - record['sealed_at'] > max_age_ms
               for record in checkpoints(gait_dir))


def audit_sweep(gait_dir, state_dir, policy, cutoff_ms):
    """Export (when configured), then prune. Returns segments pruned."""
    if policy.export != 'directory':
        return 0
    from .gait import _audit_lock
    with _audit_lock(Path(gait_dir)):
        export_sealed(gait_dir, policy.directory, state_dir)
        return prune_sealed(gait_dir, cutoff_ms)

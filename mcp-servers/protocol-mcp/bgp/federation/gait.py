"""GAIT — Git-based Audit and Immutable Trail for iN2N federation events (057).

Constitution IV requires an immutable git audit trail. The SQLite
`remote_invocation_record` table (feature 056) is queryable but mutable; this
module adds the immutable git record that complements it. Each federation
security event (delegation, enrollment, member removal, quarantine) becomes one
append-only git commit in a dedicated repo at ~/.openclaw/n2n/gait/, separate
from the netclaw source repo.

Wired from audit.py::_gait_ref — the returned commit SHA is stored in the
existing `gait_ref` column so the SQLite row and the git commit cross-reference.

Invariants (FR-012/012a):
  * append-only — never amend/rebase/force; corrections are new commits
  * attributable (actor) + time-ordered (ts + commit order)
  * unbounded — rely on `git gc`; no rotation, so history is never rewritten
"""

import json
import fcntl
import stat
from contextlib import contextmanager
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Optional, Tuple

logger = logging.getLogger("n2n.gait")

TRAIL_FILE = "federation-events.jsonl"

VALID_EVENTS = ("workflow_studio", "delegation", "enrollment", "removal", "quarantine", "protected_identity", "protected_workspace",
                "protected_approval", "protected_denial", "protected_dispatch", "protected_revocation",
                "protected_admission_refused", "protected_executor", "protected_effect", "protected_result",
                "protected_result_accepted", "protected_failure_recovery",
                "protected_named_dispatch", "protected_named_claim", "protected_named_result",
                "protected_named_member_admission", "protected_named_member_result",
                "protected_named_change_dispatch", "protected_named_change_member",
                "protected_named_change_result", "protected_named_peer_check",
                "protected_named_peer_forward", "protected_named_peer_member", "protected_named_peer_origin")

_repo_ready: dict = {}   # gait_dir(str) -> (ready, detail), cached per process


def default_gait_dir() -> Path:
    """The daemon/Border trail location. Equals <manager base_dir>/gait for a
    live Border (base_dir=~/.openclaw/n2n), so controls and the Auditor agree."""
    return Path(os.path.expanduser(
        os.environ.get("N2N_GAIT_DIR", "~/.openclaw/n2n/gait")))


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _git(gait_dir: Path, *args, timeout_s: float = 15.0) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.fsync=all", "-C", str(gait_dir), *args],
            capture_output=True, text=True, timeout=timeout_s)
        return proc.returncode, (proc.stdout + proc.stderr)
    except FileNotFoundError:
        return -1, "git not found"
    except subprocess.TimeoutExpired:
        return -1, "git timed out"
    except Exception as e:  # pragma: no cover
        return -1, f"git error: {e}"


def _owner_private(path: Path, mode: int) -> None:
    """Spec 211 (F-065): the federation trail is owner-private on every emit path,
    not only emit_protected(). Tighten an existing owned path; never loosen."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if info.st_uid == os.getuid() and not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o077:
        os.chmod(path, mode)


def ensure_repo(gait_dir: Optional[Path] = None) -> Tuple[bool, str]:
    """git init the GAIT repo if absent and confirm it is writable.
    Returns (ready, detail). Cached per gait_dir once ready."""
    gait_dir = Path(gait_dir) if gait_dir else default_gait_dir()
    key = str(gait_dir)
    if _repo_ready.get(key, (False,))[0]:
        return _repo_ready[key]
    try:
        gait_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        _owner_private(gait_dir, 0o700)
    except Exception as e:
        _repo_ready[key] = (False, f"cannot create {gait_dir}: {e}")
        return _repo_ready[key]
    if not (gait_dir / ".git").exists():
        rc, out = _git(gait_dir, "init")
        if rc != 0:
            _repo_ready[key] = (False, f"git init failed: {out.strip()[:120]}")
            return _repo_ready[key]
        # Local identity so commits succeed without global git config.
        _git(gait_dir, "config", "user.name", "netclaw-gait")
        _git(gait_dir, "config", "user.email", "gait@netclaw.local")
        trail = gait_dir / TRAIL_FILE
        if not trail.exists():
            os.close(os.open(trail, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
            _git(gait_dir, "add", TRAIL_FILE)
            _git(gait_dir, "commit", "-m", "gait: initialize federation audit trail")
    _owner_private(gait_dir / TRAIL_FILE, 0o600)
    if not os.access(gait_dir, os.W_OK):
        _repo_ready[key] = (False, f"{gait_dir} not writable")
        return _repo_ready[key]
    _repo_ready[key] = (True, "")
    return _repo_ready[key]


def _emit_unlocked(event: str, *, actor: str, subject: str, target: Optional[str] = None,
         channel_kind: str = "in2n", sqlite_row_id: Optional[int] = None,
         gait_dir: Optional[Path] = None, structured: Optional[dict] = None) -> Optional[str]:
    """Append one federation event to the trail and commit it immutably.
    Returns the commit SHA, or None on failure (best-effort — the SQLite row
    stays authoritative; production drives posture degraded if this returns None)."""
    gait_dir = Path(gait_dir) if gait_dir else default_gait_dir()
    if event not in VALID_EVENTS:
        logger.warning("gait.emit: unknown event %r (recording anyway)", event)
    ready, detail = ensure_repo(gait_dir)
    if not ready:
        logger.warning("gait.emit skipped — trail not ready: %s", detail)
        return None
    record = {
        "event": event, "actor": actor, "subject": subject, "target": target,
        "channel_kind": channel_kind, "sqlite_row_id": sqlite_row_id, "ts": _now(),
    }
    if structured is not None:
        record["protected"] = structured
    from . import gait_segments as segments
    try:
        # Spec 209 T034: append to the active segment; rotate at 1 day, 8 MiB or 50,000 events.
        n, directory = segments.open_segment(gait_dir, ensure_repo)
        segments.reconcile(gait_dir, n)
        at = segments.now_ms()
        if segments.rotation_due(gait_dir, n, at):
            segments.seal(gait_dir, n, ensure_repo, at)
            n, directory = segments.open_segment(gait_dir, ensure_repo)
        trail = directory / TRAIL_FILE
        fd = os.open(trail, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(record) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        rc, out = _git(directory, "add", TRAIL_FILE)
        if rc != 0:
            logger.warning("gait.emit git add failed: %s", out.strip()[:120])
            return None
        msg = f"gait: {event} {subject} by {actor} @ {record['ts']}"
        rc, out = _git(directory, "commit", "-m", msg)
        if rc != 0:
            logger.warning("gait.emit git commit failed: %s", out.strip()[:120])
            return None
        rc, sha = _git(directory, "rev-parse", "HEAD")
        if rc != 0:
            return None
        sha = sha.strip()
        try:
            segments.record_append(gait_dir, n, subject, sha, at, trail.stat().st_size)
        except Exception as e:  # noqa: BLE001 - the index is rebuilt from git by reconcile()
            logger.warning("gait index lagging: %s", type(e).__name__)
        return sha
    except Exception as e:  # pragma: no cover
        logger.warning("gait.emit error: %s", e)
        return None


@contextmanager
def _audit_lock(gait_dir):
    gait_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd = os.open(gait_dir / '.federation-audit.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('unsafe audit lock')
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def emit(event: str, *, actor: str, subject: str, target=None, channel_kind='in2n', sqlite_row_id=None, gait_dir=None):
    directory = Path(gait_dir) if gait_dir else default_gait_dir()
    try:
        with _audit_lock(directory):
            return _emit_unlocked(event, actor=actor, subject=subject, target=target,
                                  channel_kind=channel_kind, sqlite_row_id=sqlite_row_id, gait_dir=directory)
    except Exception:
        logger.warning('gait.emit: audit unavailable')
        return None


def emit_protected(event, *, record, gait_dir=None):
    """Required structured audit. Failure never degrades to best-effort success."""
    from .protected_contract import ProtectedError, encode, exact, ident, require, uuid_field, validate_principal
    directory = Path(gait_dir) if gait_dir else default_gait_dir()
    require(isinstance(event, str) and event.startswith('protected_') and len(event) <= 80)
    principal = record['principal']
    if event in ('protected_named_peer_check','protected_named_peer_forward','protected_named_peer_member'):
        exact(principal, 'issuer subject')
        require(principal['issuer'] == 'peer-org' and record['action'] == 'diagnose')
        if event == 'protected_named_peer_check':
            require(record['phase'] == 'preflight')
        uuid_field(principal['subject'])
        uuid_field(record['operation_id'])
        for name in ('cluster_id', 'generation'):
            uuid_field(record['peer_cluster'][name])
            uuid_field(record['cluster'][name])
    elif event == 'protected_identity' and principal.get('issuer') == 'standalone-identity-audit':
        exact(principal, 'issuer subject')
        row = record['identity_event']
        require(principal['subject'] == row['actor'] and type(row['seq']) is int and row['seq'] > 0)
        uuid_field(record['operation_id'].rsplit('.',1)[0])
        # Spec 209 OPT-13: every standalone identity event is delivered; only named
        # decision events carry (and must carry) their named-audit chain entry.
        named = row['event'].startswith('named_') and row['event'] != 'named_person_attested'
        require(record['operation_id'].endswith('.' + str(row['seq'])) and ('named_audit' in record) == named)
    elif event == 'protected_identity' and principal.get('issuer') == 'identity-audit':
        # A refused login or a named custodian can be recorded without creating
        # an executable human principal. Bind the projection to its quorum row.
        exact(principal, 'issuer subject')
        row = record['identity_event']
        uuid_field(row['cluster_id'])
        uuid_field(row['generation'])
        ident(row['actor'])
        require(principal['subject'] == row['actor'] and type(row['seq']) is int and row['seq'] > 0)
        require(record['operation_id'] == row['event_id'] == f"{row['cluster_id']}.{row['generation']}.{row['seq']}")
    else:
        validate_principal(principal)
    require(len(encode(record)) <= 65536, 'audit_record_too_large')
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = directory.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'unsafe_audit_directory')
        with _audit_lock(directory):
            result = _emit_unlocked(event, actor=record['principal']['subject'], subject=record['operation_id'],
                                    target=record.get('approval_id'), channel_kind='in2n', gait_dir=directory,
                                    structured=record)
        require(result is not None, 'audit_unavailable', 503)
        return result
    except Exception as exc:
        if isinstance(exc, ProtectedError): raise
        raise ProtectedError('audit_unavailable', 503) from None


def recent(limit: int = 50, gait_dir: Optional[Path] = None) -> list:
    """Read-only: last N events from the trail (newest first) for review/HUD. O(limit) across segments."""
    from . import gait_segments as segments
    gait_dir = Path(gait_dir) if gait_dir else default_gait_dir()
    ready, _ = ensure_repo(gait_dir)
    if not ready:
        return []
    try:
        return segments.recent(gait_dir, limit)
    except Exception:
        return []


def lookup(key, gait_dir: Optional[Path] = None) -> list:
    """Indexed lookup of the records appended under `key` (spec 209 T034)."""
    from . import gait_segments as segments
    gait_dir = Path(gait_dir) if gait_dir else default_gait_dir()
    for n in segments.retained(gait_dir):
        segments.reconcile(gait_dir, n)
    return segments.lookup(gait_dir, key)


def iter_records(gait_dir: Optional[Path] = None, from_segment: int = 0):
    from . import gait_segments as segments
    return segments.iter_records(Path(gait_dir) if gait_dir else default_gait_dir(), from_segment)


def named_head(directory, audience, *, anchor=None):
    """Verify the committed named stream across retained segments and require any retained
    checkpoint to occur in its history. Where sealed segments were pruned, the hash-chained
    segment checkpoint carries the named head across the gap; an anchor that falls inside
    a pruned range is reported as ``named_audit_checkpoint_pruned`` (spec 209 T034)."""
    from . import gait_segments as segments
    from .named_reviews import ZERO, verify_event
    from .protected_contract import ProtectedError, require
    seen, gaps = {}, []
    previous, count = ZERO, 0
    directory = Path(directory)
    require((directory / '.git').is_dir(), 'named_audit_unavailable', 503)
    audience_key = segments._audience_key(audience)
    with _audit_lock(directory):
        try:
            segments.verify_chain(directory)
            chain = {record['segment']: record for record in segments.checkpoints(directory)}
            expected = 0
            for n in segments.retained(directory):
                if n != expected:
                    carried = chain[n - 1]['named_heads'].get(audience_key)
                    if carried and carried['sequence'] > count:
                        gaps.append((count, carried['sequence']))
                        count, previous = carried['sequence'], carried['hash']
                        seen[count] = previous
                expected = n + 1
                for raw in segments._committed_trail(segments.segment_dir(directory, n)).splitlines():
                    if not raw.strip():
                        continue
                    record = json.loads(raw).get('protected') or {}
                    event = record.get('named_audit')
                    if event is None or event.get('audience') != audience:
                        continue
                    verify_event(event)
                    seq, digest = event['sequence'], event['hash']
                    require(type(seq) is int and seq > 0 and
                            record.get('identity_event', {}).get('detail') == f'{seq}.{digest}' and
                            record['identity_event'].get('event') == 'named_' + event['event'],
                            'named_audit_corrupt',503)
                    if seq in seen or seq <= count:
                        require(seen.get(seq, digest) == digest, 'named_audit_fork', 503)
                        continue
                    require(seq == count+1 and event['previous'] == previous, 'named_audit_corrupt',503)
                    seen[seq] = previous = digest
                    count = seq
        except ProtectedError:
            raise
        except (ValueError, AttributeError, KeyError, TypeError):
            raise ProtectedError('named_audit_corrupt',503) from None
    if anchor is not None:
        require(anchor['audience'] == audience, 'named_audit_checkpoint_missing', 503)
        if any(low < anchor['sequence'] < high for low, high in gaps):
            raise ProtectedError('named_audit_checkpoint_pruned', 409)
        require(seen.get(anchor['sequence']) == anchor['hash'], 'named_audit_checkpoint_missing',503)
    require(count, 'named_audit_empty',404)
    return {'schema':1, 'audience':audience, 'sequence':count, 'hash':previous}

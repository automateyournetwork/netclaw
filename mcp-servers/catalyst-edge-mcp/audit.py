"""Append-only, hash-chained audit trail (GAIT style). Never records secrets (FR-016, FR-019, FR-027)."""
from __future__ import annotations
import hashlib, json, os, re, subprocess, threading, time
from pathlib import Path

_SECRET_KEYS = re.compile(r"(pass(word)?|secret|token|api[_-]?key|authorization|cookie|community|private)", re.I)
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")


def redact(value):
    """Recursively blank secret-looking keys and long opaque tokens."""
    if isinstance(value, dict):
        return {k: ("[redacted]" if _SECRET_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _LONG_TOKEN.sub("[redacted]", value)
    return value


class Audit:
    def __init__(self, directory, border_id="edge", clock=time.time):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)
        self.path = self.dir / "audit.jsonl"
        self.border_id = border_id
        self.clock = clock
        self._lock = threading.Lock()
        self._counts: dict[str, dict[str, int]] = {}
        self._prev = self._last_hash()
        self._torn = self._ends_unclean()

    def _ends_unclean(self):
        try:
            with self.path.open("rb") as f:
                f.seek(0, 2)
                if f.tell() == 0:
                    return False
                f.seek(-1, 2)
                return f.read(1) != b"\n"
        except OSError:
            return False

    def _last_hash(self):
        if not self.path.exists():
            return "0" * 64
        last = ""
        with self.path.open() as f:
            for line in f:
                if _parse(line):          # a damaged line must not stop the app from starting
                    last = line
        row = _parse(last) if last else None
        return row["hash"] if row else "0" * 64

    def record(self, action, outcome, actor="system", approver=None, target=None, session=None, proposal_id=None, **extra):
        body = {"ts": self.clock(), "border": self.border_id, "actor": actor, "approver": approver,
                "action": action, "target": target, "outcome": outcome, "session": session,
                "proposal_id": proposal_id, "extra": redact(extra)}
        with self._lock:
            body["prev"] = self._prev
            body["hash"] = hashlib.sha256((self._prev + json.dumps(body, sort_keys=True, default=str)).encode()).hexdigest()
            # ONE O_APPEND write of the whole line. If a write ever fails part-way, the next record starts on a fresh line, so a torn
            # record can never be glued to a good one (that is what damaged line 1473 of the 2026-12-26 log looked like).
            data = (json.dumps(body, sort_keys=True, default=str) + "\n").encode()
            if self._torn:
                data = b"\n" + data
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                self._torn = True
                view = memoryview(data)
                while view:
                    n = os.write(fd, view)
                    view = view[n:]
                os.fsync(fd)
                self._torn = False
            finally:
                os.close(fd)
            self._prev = body["hash"]
            if session:
                c = self._counts.setdefault(session, {})
                c[action] = c.get(action, 0) + 1
                if outcome in ("refused", "failed", "rolled_back"):
                    c[outcome] = c.get(outcome, 0) + 1
        return body

    def summarize(self, session, actor="system", commit=True):
        """FR-027: end-of-session summary record, committed to the trail when a git repo exists."""
        counts = dict(self._counts.pop(session, {}))
        rec = self.record("session_summary", "ok", actor=actor, session=session, counts=counts)
        if commit:
            self._git_commit(f"edge audit: session {session} summary")
        return rec

    def verify_chain(self):
        prev = "0" * 64
        with self.path.open() as f:
            for line in f:
                row = _parse(line)
                if row is None:           # nothing recoverable on this line (a record is only counted if it parses whole)
                    continue
                h = row.pop("hash")
                if row["prev"] != prev:
                    return False
                if hashlib.sha256((prev + json.dumps(row, sort_keys=True, default=str)).encode()).hexdigest() != h:
                    return False
                prev = h
        return True

    def _git_commit(self, message):
        try:
            if not (self.dir / ".git").exists():
                subprocess.run(["git", "init", "-q"], cwd=self.dir, check=True, timeout=20)
                subprocess.run(["git", "config", "user.email", "edge@netclaw.local"], cwd=self.dir, check=True)
                subprocess.run(["git", "config", "user.name", "netclaw-edge"], cwd=self.dir, check=True)
            subprocess.run(["git", "add", "audit.jsonl"], cwd=self.dir, check=True, timeout=20)
            subprocess.run(["git", "commit", "-q", "-m", message], cwd=self.dir, check=False, timeout=20)
        except (OSError, subprocess.SubprocessError):
            pass  # audit file itself is the record; the commit is best effort


def _parse(line):
    """A row, or None. A line that holds a torn fragment glued in front of one complete record still yields that record."""
    line = line.strip()
    try:
        row = json.loads(line)
    except ValueError:
        i = line.rfind('{"action"')
        if i <= 0:
            return None
        try:
            row = json.loads(line[i:])
        except ValueError:
            return None
    return row if isinstance(row, dict) and "hash" in row and "prev" in row else None

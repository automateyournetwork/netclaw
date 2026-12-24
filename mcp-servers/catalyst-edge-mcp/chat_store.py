"""Server-side state for the Edge /chat tab (spec 9000). Deliberately small.

The NetClaw Canvas keeps its sessions (the whole branching workspace), attachments and evidence drafts in the BROWSER (IndexedDB +
client-side export), so the server holds only what the HUD server holds for the Canvas:
  * the thread -> gateway-session binding (hud-server/bindings.js `task()`): which gateway session a Canvas `hudThread` talks to,
    plus a title for the conversation list. No message text is stored here.
Per user (hash of the signed-in name), directory 0700, file 0600, atomic writes, bounded (500 tasks, retention days, 1 MB), and any
secret-looking string in a title is redacted before it is written.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import secrets
import time
import threading
import uuid
from pathlib import Path

SAFE_ID = re.compile(r"^[a-zA-Z0-9_.:-]{1,128}$")          # bindings.js safeId
MAX_TASKS = 500
MAX_FILE = 1024 * 1024

_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S), "[private key removed]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "[key removed]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}"), r"\1 [removed]"),
    (re.compile(r"(?i)\b(authorization|x-api-key|api[_-]?key|secret|token|passw(?:or)?d|passwd|community)\b(\s*[:=]\s*|\s+is\s+)(?!\[removed\])[^\s,;\"']{4,}"), r"\1\2[removed]"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[key removed]"),
]


def redact(text, secrets_=()) -> str:
    s = str(text)
    for v in sorted({x for x in secrets_ if isinstance(x, str) and len(x) >= 6}, key=len, reverse=True):
        s = s.replace(v, "[removed]")
    for rx, rep in _PATTERNS:
        s = rx.sub(rep, s)
    return s


def secret_values(env, extra=()) -> list:
    out = list(extra)
    for k, v in (env or {}).items():
        if isinstance(v, str) and re.search(r"(PASSWORD|SECRET|TOKEN|API_KEY|COMMUNITY|PASSPHRASE)", k, re.I):
            out.append(v)
    return out


def _digest(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


class ThreadStore:
    def __init__(self, root, retention_days=90, secrets_=lambda: (), clock=time.time):
        self.root, self.retention_days, self._secrets, self.clock = Path(root), retention_days, secrets_, clock
        self._lock = threading.RLock()

    @staticmethod
    def _mkdir(p: Path):
        p.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(p, 0o700)

    def installation_id(self) -> str:
        """Stable per box (the Canvas keys its saved workspaces to it; the HUD calls this installationId)."""
        self._mkdir(self.root)
        f = self.root / "installation-id"
        try:
            v = f.read_text().strip()
            if re.fullmatch(r"[a-f0-9-]{36}", v):
                return v
        except OSError:
            pass
        v = str(uuid.uuid4())
        self._write(f, v)
        return v

    def _write(self, path: Path, data: str):
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def _file(self, user) -> Path:
        d = self.root / _digest(str(user))[:24]
        self._mkdir(self.root)
        self._mkdir(d)
        return d / "threads.json"

    def _load(self, user) -> dict:
        try:
            st = json.loads(self._file(user).read_text(encoding="utf-8"))
            if isinstance(st, dict) and isinstance(st.get("tasks"), dict):
                return st
        except (OSError, ValueError):
            pass
        return {"version": 1, "tasks": {}}

    def _save(self, user, st):
        now = self.clock()
        cutoff = now - self.retention_days * 86400
        st["tasks"] = {k: t for k, t in st["tasks"].items() if (t.get("updatedAt") or t.get("createdAt") or 0) >= cutoff}
        data = json.dumps(st)
        while len(data) > MAX_FILE and st["tasks"]:                  # drop the oldest until it fits
            oldest = min(st["tasks"], key=lambda k: st["tasks"][k].get("updatedAt") or 0)
            del st["tasks"][oldest]
            data = json.dumps(st)
        self._write(self._file(user), data)

    def task(self, user, thread, agent="main"):
        """-> (task, newly_created) for a Canvas hudThread (bindings.js `task`)."""
        if not isinstance(thread, str) or not SAFE_ID.match(thread):
            raise ValueError("Invalid thread")
        with self._lock:
            st, key = self._load(user), _digest(thread)
            for t in st["tasks"].values():
                if (t.get("thread") == key or (t.get("resumeThread") and _digest(t["resumeThread"]) == key)) and t["gatewayKey"].startswith(f"agent:{agent}:hud:"):
                    return dict(t), False
            if len(st["tasks"]) >= MAX_TASKS:
                raise ValueError("Session task limit reached")
            tid = secrets.token_hex(24)
            t = {"id": tid, "thread": key, "publicThread": thread, "createdAt": self.clock(), "updatedAt": self.clock(),
                 "gatewayKey": f"agent:{agent}:hud:{tid}", "title": None}
            st["tasks"][tid] = t
            self._save(user, st)
            return dict(t), True

    def describe(self, user, tid, title):
        with self._lock:
            st = self._load(user)
            t = st["tasks"].get(tid)
            if not t:
                return
            if not t.get("title"):
                t["title"] = redact(re.sub(r"\s+", " ", str(title or "Chat")), self._secrets()).strip()[:100] or "Chat"
            t["updatedAt"] = self.clock()
            self._save(user, st)

    def chats(self, user, agent="main") -> list:
        with self._lock:
            st = self._load(user)
            return [dict(t) for t in st["tasks"].values() if t["gatewayKey"].startswith(f"agent:{agent}:hud:")]

    def delete_all(self, user) -> int:
        with self._lock:
            n = len(self._load(user)["tasks"])
            self._save(user, {"version": 1, "tasks": {}})
            return n

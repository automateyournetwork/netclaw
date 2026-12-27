"""Device-delegated sign-in: the switch's AAA decides; privilege maps to a role (FR-010..FR-012)."""
from __future__ import annotations
import hashlib, hmac, os, re, secrets, time
from policy import role_for_privilege, REFUSED


class AuthError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class RateLimiter:
    def __init__(self, max_failures=5, window_s=300, block_s=300, clock=time.time):
        self.max, self.window, self.block, self.clock = max_failures, window_s, block_s, clock
        self._fails, self._blocked = {}, {}

    def check(self, source):
        until = self._blocked.get(source, 0)
        if until > self.clock():
            raise AuthError("blocked", "Too many failed attempts. Try again later.")

    def fail(self, source):
        now = self.clock()
        xs = [t for t in self._fails.get(source, []) if now - t < self.window] + [now]
        self._fails[source] = xs
        if len(xs) >= self.max:
            self._blocked[source] = now + self.block
            self._fails[source] = []

    def ok(self, source):
        self._fails.pop(source, None)


class ParamikoChecker:
    """Authenticates by logging in to the switch itself, so local, TACACS+ and RADIUS all work unchanged."""
    def __init__(self, host, port=22, timeout=15):
        self.host, self.port, self.timeout = host, port, timeout

    def __call__(self, username, password):
        import paramiko
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(self.host, port=self.port, username=username, password=password,
                      look_for_keys=False, allow_agent=False, timeout=self.timeout, banner_timeout=self.timeout)
        except paramiko.AuthenticationException:
            c.close()
            return None
        except Exception as exc:
            c.close()
            raise AuthError("device_unreachable", "The device is unreachable; sign-in is unavailable.") from exc
        try:
            chan = c.invoke_shell(width=200)
            chan.settimeout(self.timeout)
            time.sleep(1.5); chan.recv(65535)
            chan.send("show privilege\n"); time.sleep(1.5)
            text = chan.recv(65535).decode(errors="replace")
            m = re.search(r"privilege level is (\d+)", text)
            return int(m.group(1)) if m else 1
        finally:
            c.close()


class SessionStore:
    def __init__(self, idle_s=900, clock=time.time, secret=None):
        self.idle_s, self.clock = idle_s, clock
        self._secret = secret or secrets.token_bytes(32)
        self._sessions = {}

    def create(self, username, privilege, role, source):
        sid = secrets.token_urlsafe(24)
        sig = hmac.new(self._secret, sid.encode(), hashlib.sha256).hexdigest()[:20]
        now = self.clock()
        for key, old in self._sessions.copy().items():
            if self._expired(old, now):
                self._sessions.pop(key, None)
        self._sessions[sid] = {"user": username, "privilege": privilege, "role": role, "source": source,
                               "issued": now, "last": now, "id": sid}
        return f"{sid}.{sig}"

    def _expired(self, session, now):
        return now - session["last"] > self.idle_s or ("until" in session and now >= session["until"])

    def get(self, token, *, touch=True):
        if not isinstance(token, str) or not token.isascii() or len(token) != 53:
            return None
        try:
            sid, sig = token.rsplit(".", 1)
        except (ValueError, AttributeError):
            return None
        good = hmac.new(self._secret, sid.encode(), hashlib.sha256).hexdigest()[:20]
        if not hmac.compare_digest(sig, good):
            return None
        s = self._sessions.get(sid)
        if not s:
            return None
        now = self.clock()
        if self._expired(s, now):
            self._sessions.pop(sid, None)
            return None
        if touch:
            s["last"] = now
        return s

    def end(self, token):
        session = self.get(token, touch=False)
        if session:
            self._sessions.pop(session["id"], None)


class DeviceAuthenticator:
    def __init__(self, checker, sessions, limiter, audit=None):
        self.check, self.sessions, self.limiter, self.audit = checker, sessions, limiter, audit

    def login(self, username, password, source):
        try:
            self.limiter.check(source)
        except AuthError:
            self._log("login", "blocked", username, source)
            raise
        privilege = self.check(username, password)          # may raise device_unreachable (fail closed)
        role = role_for_privilege(privilege)
        if privilege is None or role == REFUSED:
            self.limiter.fail(source)
            self._log("login", "refused" if privilege is not None else "failed", username, source)
            raise AuthError("denied", "Sign-in failed.")
        self.limiter.ok(source)
        token = self.sessions.create(username, privilege, role, source)
        self._log("login", "ok", username, source, privilege=privilege, role=role)
        return token, {"user": username, "privilege": privilege, "role": role}

    def _log(self, action, outcome, username, source, **extra):
        if self.audit:
            self.audit.record(action, outcome, actor=username, target=source, source=source, **extra)

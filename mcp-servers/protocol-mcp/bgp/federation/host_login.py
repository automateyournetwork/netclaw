"""Host-parent-device sign-in for NetClaw Mobile (edge) enrollment (Edge Border, spec 9000).

When the policy is ON, a phone can only enroll if it also supplies a valid username/password of the HOST PARENT DEVICE (the
Catalyst switch the Edge Border runs on). The Border verifies that login against the switch with a read-only checker, reads the
account's privilege level and records who enrolled the phone and with what privilege. Privilege 15 may resolve approvals; privilege
1-14 enrolls an ask-only device. The password:
  * exists only inside the `in2n/enroll` request (wss) and the checker call; it is never stored, logged, audited or returned;
  * is rate-limited: after MAX_FAILURES failed logins inside WINDOW_S the source IP, the user name and the token are each locked
    out for BLOCK_S, and a lockout is checked BEFORE the switch is contacted, so the Border can never be used as a password oracle
    by someone without a live enrollment token, and a locked source never reaches the switch AAA.

Policy: NETCLAW_EDGE_REQUIRE_HOST_LOGIN = 1|0. Unset: ON when this daemon runs as an Edge Border (C9K_HOST or
NETCLAW_EDGE_HOST_LOGIN_CHECKER set), otherwise OFF (every other Border behaves exactly as before).
Checker: NETCLAW_EDGE_HOST_LOGIN_CHECKER = "module:callable" (a factory returning checker(username, password) -> privilege|None,
for TACACS+/RADIUS via the Edge's own sign-in backends), else a built-in read-only SSH checker against C9K_HOST. No checker ->
fail closed (host_login_unavailable): an enabled policy never silently degrades to "no login".
"""
import importlib
import os
import re
import time
from typing import Callable, Optional

MAX_FAILURES = 5
WINDOW_S = 300
BLOCK_S = 300
USER_RE = re.compile(r"^[A-Za-z0-9._@\\-]{1,64}$")
MAX_PASSWORD = 256

# Fixed, user-facing messages (never contain the username or password).
MESSAGES = {
    "host_login_required": "Enrollment needs a sign-in with the switch account. Update the NetClaw app and scan the code again.",
    "host_login_denied": "The switch did not accept that username and password.",
    "host_login_locked": "Too many failed sign-ins. Wait a few minutes before trying again.",
    "host_login_unavailable": "The Border could not reach the switch to check the sign-in. Try again shortly.",
    "host_login_refused": "That switch account has no access, so it cannot enroll a phone.",
}


class HostLoginError(Exception):
    def __init__(self, code: str):
        super().__init__(MESSAGES[code])
        self.code = code
        self.message = MESSAGES[code]


def _flag(value) -> Optional[bool]:
    if value is None or str(value).strip() == "":
        return None
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def policy_required(env=None) -> bool:
    env = os.environ if env is None else env
    explicit = _flag(env.get("NETCLAW_EDGE_REQUIRE_HOST_LOGIN"))
    if explicit is not None:
        return explicit
    return bool(env.get("C9K_HOST") or env.get("NETCLAW_EDGE_HOST_LOGIN_CHECKER"))


class SshChecker:
    """Read-only login test against the switch: open SSH, run `show privilege`, close. Returns the privilege level or None."""

    def __init__(self, host, port=22, timeout=15):
        self.host, self.port, self.timeout = host, port, timeout

    def __call__(self, username, password):
        import paramiko
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(self.host, port=self.port, username=username, password=password, look_for_keys=False,
                      allow_agent=False, timeout=self.timeout, banner_timeout=self.timeout)
        except paramiko.AuthenticationException:
            return None
        try:
            chan = c.invoke_shell(width=200)
            time.sleep(1.5)
            chan.recv(65535)
            chan.send("show privilege\n")
            time.sleep(1.5)
            m = re.search(r"privilege level is (\d+)", chan.recv(65535).decode(errors="replace"))
            return int(m.group(1)) if m else 1
        finally:
            c.close()


def load_checker(env=None) -> Optional[Callable]:
    env = os.environ if env is None else env
    spec = (env.get("NETCLAW_EDGE_HOST_LOGIN_CHECKER") or "").strip()
    if spec:
        mod, _, attr = spec.partition(":")
        try:
            return getattr(importlib.import_module(mod), attr)()
        except Exception:   # noqa: BLE001 - a bad checker must fail closed, not fall back to something weaker
            return None
    host = env.get("C9K_HOST")
    return SshChecker(host) if host else None


class Lockout:
    """Failure counter per key (IP, user, token): MAX_FAILURES inside WINDOW_S locks the key for BLOCK_S."""

    def __init__(self, clock=time.time):
        self.clock, self._fails, self._blocked = clock, {}, {}

    def blocked(self, key) -> bool:
        return self._blocked.get(key, 0) > self.clock()

    def fail(self, key):
        now = self.clock()
        xs = [t for t in self._fails.get(key, []) if now - t < WINDOW_S] + [now]
        self._fails[key] = xs
        if len(xs) >= MAX_FAILURES:
            self._blocked[key] = now + BLOCK_S
            self._fails[key] = []

    def ok(self, key):
        self._fails.pop(key, None)


class HostLogin:
    """Policy + checker + lockout for one Border. `checker` is injectable for tests."""

    def __init__(self, required: bool, checker: Optional[Callable] = None, clock=time.time):
        self.required, self.checker = required, checker
        self.by_ip, self.by_user, self.by_token = Lockout(clock), Lockout(clock), Lockout(clock)

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        required = policy_required(env)
        return cls(required, load_checker(env) if required else None)

    def check(self, supplied, *, source: str, token_key: str):
        """Return (username, privilege). `supplied` is the raw params value. Raises HostLoginError with a fixed code. The caller
        runs this only for a token that is still usable and a phone that proved key possession. Blocking: run in a thread."""
        if not isinstance(supplied, dict) or set(supplied) - {"username", "password"}:
            raise HostLoginError("host_login_required")
        user, password = supplied.get("username"), supplied.get("password")
        if (not isinstance(user, str) or not isinstance(password, str) or not USER_RE.match(user)
                or not password or len(password) > MAX_PASSWORD or "\n" in password or "\r" in password):
            raise HostLoginError("host_login_required")
        ukey = user.lower()
        if self.by_ip.blocked(source) or self.by_user.blocked(ukey) or self.by_token.blocked(token_key):
            raise HostLoginError("host_login_locked")     # before the switch is contacted
        if self.checker is None:
            raise HostLoginError("host_login_unavailable")
        try:
            privilege = self.checker(user, password)
        except Exception:   # noqa: BLE001 - unreachable/misconfigured switch: fail closed, say nothing about why
            raise HostLoginError("host_login_unavailable") from None
        finally:
            password = None
        if privilege is None:
            for guard, key in ((self.by_ip, source), (self.by_user, ukey), (self.by_token, token_key)):
                guard.fail(key)
            raise HostLoginError("host_login_denied")
        if not isinstance(privilege, int) or privilege < 1:
            for guard, key in ((self.by_ip, source), (self.by_user, ukey), (self.by_token, token_key)):
                guard.fail(key)
            raise HostLoginError("host_login_refused")
        for guard, key in ((self.by_ip, source), (self.by_user, ukey), (self.by_token, token_key)):
            guard.ok(key)
        return user, privilege


def access_for(privilege) -> str:
    """'approver' (privilege 15: may resolve approvals) | 'ask_only' (1-14) | 'unrestricted' (no host login recorded: older enrollment)."""
    if privilege is None:
        return "unrestricted"
    return "approver" if privilege >= 15 else "ask_only"

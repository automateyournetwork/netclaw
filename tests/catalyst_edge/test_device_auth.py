import pytest
from auth import RateLimiter, SessionStore, DeviceAuthenticator, AuthError
from audit import Audit


class Clock:
    t = 0.0
    def __call__(self): return self.t


def make(priv_by_user, tmp_path, clock=None):
    clock = clock or Clock()
    def checker(u, p):
        if u == "down":
            raise AuthError("device_unreachable", "unreachable")
        return priv_by_user.get(u) if p == "good" else None
    return DeviceAuthenticator(checker, SessionStore(idle_s=900, clock=clock), RateLimiter(clock=clock), Audit(tmp_path)), clock


def test_roles(tmp_path):
    a, _ = make({"admin": 15, "viewer": 5, "zero": 0}, tmp_path)
    assert a.login("admin", "good", "1.1.1.1")[1]["role"] == "approver"
    assert a.login("viewer", "good", "1.1.1.1")[1]["role"] == "read-only"
    with pytest.raises(AuthError):
        a.login("zero", "good", "1.1.1.1")


def test_bad_password_and_rate_limit(tmp_path):
    a, c = make({"admin": 15}, tmp_path)
    for _ in range(5):
        with pytest.raises(AuthError) as e:
            a.login("admin", "bad", "9.9.9.9")
        assert e.value.code == "denied"
    with pytest.raises(AuthError) as e:
        a.login("admin", "good", "9.9.9.9")
    assert e.value.code == "blocked"
    c.t += 301
    assert a.login("admin", "good", "9.9.9.9")[0]


def test_fail_closed_when_device_unreachable(tmp_path):
    a, _ = make({}, tmp_path)
    with pytest.raises(AuthError) as e:
        a.login("down", "good", "2.2.2.2")
    assert e.value.code == "device_unreachable"


def test_idle_expiry_and_tamper(tmp_path):
    a, c = make({"admin": 15}, tmp_path)
    tok, _ = a.login("admin", "good", "3.3.3.3")
    assert a.sessions.get(tok)
    assert a.sessions.get(tok[:-1] + ("0" if tok[-1] != "0" else "1")) is None
    c.t += 901
    assert a.sessions.get(tok) is None


def test_no_secrets_in_audit(tmp_path):
    a, _ = make({"admin": 15}, tmp_path)
    tok, _ = a.login("admin", "good", "4.4.4.4")
    text = (tmp_path / "audit.jsonl").read_text()
    assert '"password"' not in text and tok not in text and tok.split(".")[0] not in text

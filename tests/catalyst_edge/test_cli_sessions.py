"""Reused CLI sessions: fewer logins, and never an answer that belongs to another command."""
import threading
import pytest
import device
from cli_sessions import SessionPool
from device import DeviceError, SshNetconfTransport


class Chan:
    def __init__(self, router):
        self.r, self.buf, self.closed, self.n = router, b"\r\nr1#", False, 0

    def recv_ready(self): return bool(self.buf)

    def recv(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, line):
        if self.closed:
            raise OSError("Socket is closed")
        cmd = line.strip(); self.n += 1
        self.r.sent.append(cmd)
        self.buf += self.r.answer(self, cmd).encode()


class Router:
    def __init__(self):
        self.logins, self.closed, self.sent, self.chans = 0, 0, [], []
        self.answer = lambda chan, cmd: f"{cmd}\r\nanswer to {cmd}\r\nr1#"

    def client(self):
        self.logins += 1
        router, chan = self, Chan(self)
        self.chans.append(chan)

        class Client:
            def invoke_shell(self, width): return chan

            def close(self):
                if not chan.closed:
                    chan.closed = True; router.closed += 1
        return Client()


@pytest.fixture
def router():
    """Only transports made by T() use this router and pool: apps started by other tests keep polling in the background."""
    r = NOW["router"] = Router()
    r.pool = SessionPool()
    yield r
    r.pool.close_all()


NOW = {}


def T(user="u", pw="p"):
    t, r = SshNetconfTransport("h", user, pw), NOW["router"]
    t.pool, t._ssh = r.pool, r.client
    return t


def test_many_shows_use_one_login_even_across_transports(router):
    for i in range(5):
        assert f"answer to show v{i}" in T().run(f"show v{i}")
    assert router.logins == 1 and router.closed == 0


def test_another_login_or_password_never_gets_this_session(router):
    T().run("show a"); T(user="x").run("show a"); T(pw="new").run("show a")
    assert router.logins == 3


def test_commands_that_are_not_show_get_their_own_session(router):
    T().run("show a"); T().run("ping 1.1.1.1"); T().run("show b")
    assert router.logins == 2 and router.closed == 1
    T().run("show a\nping 1.1.1.1")
    assert router.logins == 3 and router.closed == 2


def test_a_session_the_router_closed_is_replaced(router):
    T().run("show a"); router.chans[0].closed = True
    assert "answer to show b" in T().run("show b") and router.logins == 2


def test_a_session_that_dies_while_asking_is_replaced_once(router):
    T().run("show a")
    ok = router.answer
    def die(chan, cmd):
        if chan is router.chans[0]:
            chan.closed = True; return ""
        return ok(chan, cmd)
    router.answer = die
    assert "answer to show b" in T().run("show b") and router.logins == 2
    router.answer = lambda chan, cmd: "" if setattr(chan, "closed", True) else ""
    with pytest.raises(DeviceError):
        T().run("show c")


def test_text_nobody_asked_for_and_foreign_answers_are_never_returned(router):
    T().run("show a"); router.chans[0].buf = b"late output of show a\r\nr1#"
    assert "late output" not in T().run("show b") and router.logins == 2
    ok = router.answer
    router.answer = lambda chan, cmd: "other\r\nr1#" if chan is router.chans[1] else ok(chan, cmd)
    assert "answer to show c" in T().run("show c") and router.logins == 3


def test_an_unfinished_answer_or_configuration_mode_is_not_kept(router, monkeypatch):
    monkeypatch.setattr(device.time, "time", iter(x * 0.5 for x in range(10**6)).__next__)
    router.answer = lambda chan, cmd: f"{cmd}\r\nr1#" if cmd.startswith("terminal") else f"{cmd}\r\nhalf an ans"
    T().run("show a")
    assert router.closed == 1
    router.answer = lambda chan, cmd: f"{cmd}\r\nr1(config)#"
    T().run("show b")
    assert router.closed == 2


def test_forbidden_commands_are_still_refused(router):
    with pytest.raises(device.PolicyError):
        T().run("reload")
    assert router.logins == 0


def test_parallel_reads_each_get_their_own_answer(router):
    bad = []
    def work(i):
        for j in range(5):
            if f"answer to show {i}-{j}\r" not in T().run(f"show {i}-{j}"):
                bad.append((i, j))
    ts = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert not bad and router.logins - router.closed <= 3


class S:
    def __init__(self, born=0): self.born, self.open = born, True
    def alive(self): return self.open
    def close(self): self.open = False


def test_idle_and_old_sessions_are_closed():
    now = [0.0]
    p = SessionPool(max_idle=2, idle_s=30, max_age_s=300, clock=lambda: now[0])
    a, b, c = S(), S(), S()
    for s in (a, b, c):
        p.give("k", s)
    assert a.open and b.open and not c.open
    now[0] = 31; assert p.take("k") is None and not a.open and not b.open
    d = S(born=0); now[0] = 301; p.give("k", d); assert not d.open


def test_idle_sessions_close_without_another_command():
    p, s = SessionPool(idle_s=0.05), S(born=device.time.monotonic())
    p.give("k", s)
    device.time.sleep(0.8)
    assert not s.open

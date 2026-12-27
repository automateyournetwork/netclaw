"""The Episode 22 latency test: fixed interface, fixed commands, strict matching, honest numbers, clean-up always."""
import random

import pytest

from audit import Audit
from change_engine import ChangeEngine
from events import EventStore, device_time, normalize_syslog
from policy import PolicyError, check_latency_cli, is_forbidden


class Clock:
    def __init__(self):
        self.t = 1000.0

    def mono(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeSession:
    """One fake SSH session: each command takes 40 ms, and the switch's syslog lines arrive at `delay` seconds after the command was written."""
    def __init__(self, clk, events, switch, delay=0.12, drop=(), double=(), late=(), before_prompt=False):
        self.clk, self.events, self.sw = clk, events, switch
        self.delay, self.drop, self.double, self.late, self.before_prompt = delay, set(drop), set(double), set(late), before_prompt
        self.n = 0
        self.sent = []
        self.cpu = 3
        self.pending = []

    def _emit(self, msg, at):
        ev = normalize_syslog(msg)
        ev["received_mono"] = at
        ev["received_at"] = 5000.0 + at
        self.events.add(ev)
        ev["stored_mono"] = at + 0.0004

    def send(self, cmd):
        self.sent.append(cmd)
        t0 = self.clk.t
        self.clk.t += 0.04
        t1 = self.clk.t
        text = ""
        if cmd.startswith("do show processes cpu"):
            text = f"CPU utilization for five seconds: {self.cpu}%/0%; one minute: 3%"
        if cmd == "interface Loopback210":
            self.sw["exists"] = True
        if cmd == "no interface Loopback210":
            self.sw["exists"] = False
        if cmd in ("shutdown", "no shutdown"):
            self.n += 1
            down = cmd == "shutdown"
            at = (t1 - 0.03) if self.before_prompt else (t0 + self.delay)
            if self.n in self.late:
                at = t0 + 4.0
            if self.n not in self.drop:
                link = ("%LINK-5-CHANGED: Interface Loopback210, changed state to administratively down" if down
                        else "%LINK-3-UPDOWN: Interface Loopback210, changed state to up")
                self._emit(f"<189>1: *Dec 27 11:16:49.720: {link}", at)
                if self.n in self.double:
                    self._emit(f"<189>1: *Dec 27 11:16:49.920: {link}", at + 0.01)
                self._emit("<189>2: *Dec 27 11:16:49.722: %LINEPROTO-5-UPDOWN: Line protocol on Interface Loopback210, changed state to " + ("down" if down else "up"), at + 0.002)
        return {"t0": t0, "t1": t1, "text": text}

    def close(self):
        pass


class FakeT:
    def __init__(self, session, sw):
        self._s, self.sw = session, sw
        self.shows = []

    def run(self, cmd):
        self.shows.append(cmd)
        return "interface Loopback210\n description x\n" if (cmd.startswith("show running-config interface") and self.sw["exists"]) else ""

    def shell_session(self):
        return self._s


def engine(tmp_path, **kw):
    clk, sw = Clock(), {"exists": False}
    events = EventStore(persist_path=None, clock=lambda: 5000.0 + clk.t)
    sess = FakeSession(clk, events, sw, **kw)
    t = FakeT(sess, sw)
    eng = ChangeEngine(lambda: t, Audit(tmp_path / "audit"), tmp_path / "changes", mode="lab", state_check=None, clock=lambda: 5000.0 + clk.t, sleep=clk.sleep)
    eng.events, eng.mono, eng.rng = events, clk.mono, random.Random(1)
    return eng, sess, t, sw, clk


SESSION = {"user": "developer", "role": "approver", "id": "s1"}


def run(eng):
    out = eng.propose_latency(SESSION, {})
    eng.approve(out["id"], SESSION)
    return eng.apply(out["id"], SESSION)


def test_clean_run_reports_every_lap_and_removes_the_interface(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path)
    v = run(eng)
    ev = v["evidence"]
    assert v["state"] == "verified" and ev["heard_count"] == 60 and ev["laps_count"] == 60
    assert ev["stats"]["median_ms"] == 120.0 and ev["stats"]["max_ms"] == 120.0
    assert ev["stats"]["p95_ms"] >= ev["stats"]["median_ms"]
    assert "60 of 60 switchings heard" in ev["summary"] and "own clock" in ev["summary"]
    assert "Loopback210 is removed, checked." == ev["cleanup"]
    assert sw["exists"] is False
    assert sess.sent.count("shutdown") == 30 and sess.sent.count("no shutdown") == 30
    assert all(c in __import__("policy").LATENCY_CLI_ALLOWED for c in sess.sent)
    assert not any("write" in c or "copy" in c for c in sess.sent)


def test_pause_is_three_and_a_half_seconds_plus_a_small_random_part(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path)
    run(eng)
    laps = __import__("json").loads(next((tmp_path / "latency").glob("latency-*.json")).read_text())["laps"]
    gaps = [b["t0"] - a["t0"] for a, b in zip(laps, laps[1:])]
    assert all(eng.LAT_PAUSE_S <= g <= eng.LAT_PAUSE_S + eng.LAT_JITTER_S + 0.2 for g in gaps), (min(gaps), max(gaps))


def test_missing_double_and_late_messages_are_reported_not_hidden(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path, drop={5}, double={7}, late={9})
    v = run(eng)
    ev = v["evidence"]
    assert ev["missing"] == [5]
    assert 9 in ev["late"]
    assert ev["heard_count"] == 59
    assert "Double or unexpected link messages: 1" in ev["note"]
    assert "Missing: 1" in ev["note"] and "Late" in ev["note"]
    assert v["state"] == "verified"


def test_message_before_the_prompt_is_reported_in_either_order(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path, before_prompt=True)
    ev = run(eng)["evidence"]
    assert "Heard before the prompt came back: 60" in ev["note"]


def test_refuses_to_start_if_the_interface_exists(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path)
    sw["exists"] = True
    v = run(eng)
    assert v["state"] == "failed" and "already exists" in v["evidence"]["summary"]
    assert sess.sent == []


def test_high_cpu_stops_and_cleans_up(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path)
    orig = sess.send
    def send(cmd):
        if sess.n >= 12:
            sess.cpu = 91
        return orig(cmd)
    sess.send = send
    v = run(eng)
    assert v["state"] == "failed" and "CPU" in v["evidence"]["note"] and v["evidence"]["summary"].startswith("The test stopped itself safely")
    assert sw["exists"] is False and v["evidence"]["cleanup"] == "Loopback210 is removed, checked."


def test_three_unheard_switchings_in_a_row_abort_and_clean_up(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path, drop={4, 5, 6})
    v = run(eng)
    assert v["state"] == "failed" and "Three switchings" in v["evidence"]["note"]
    assert sw["exists"] is False


def test_policy_allows_only_the_fixed_list():
    assert check_latency_cli(["interface Loopback210", "shutdown"])
    for bad in ("interface Loopback211", "write memory", "copy running-config startup-config", "interface GigabitEthernet1/0/1",
                "no interface Loopback200", "shutdown now", "ip address 1.1.1.1 255.255.255.255"):
        with pytest.raises(PolicyError):
            check_latency_cli([bad])


def test_device_time_is_a_separate_field_and_time_stays_uncertain():
    ev = normalize_syslog("<189>9: *Dec 27 11:16:49.720 UTC: %LINK-3-UPDOWN: Interface Loopback210, changed state to up", received_at=1798370209.9)
    assert ev["time_uncertain"] is True and "received_mono" in ev
    assert abs(ev["device_time"] - 1798370209.72) < 0.001
    assert device_time("no time here %LINK", 1.0) is None
    assert "device_time" not in normalize_syslog("hello")


def test_event_search_stops_scanning_old_events_but_returns_the_same_matches():
    ev = EventStore(persist_path=None, clock=lambda: 9000.0)
    for i in range(300):
        e = normalize_syslog(f"<189>{i}: *Dec 27 11:16:49.720: %LINK-3-UPDOWN: Interface Loopback210, changed state to up")
        e["received_at"] = 8000.0 + i
        ev.add(e)
    old = ev.search(component="Loopback210", limit=500)
    new = ev.search(component="Loopback210", limit=500, since=8290.0)
    assert len(old) == 300 and [e["received_at"] for e in new] == [8000.0 + i for i in range(290, 300)]


def test_a_switch_that_announces_the_change_two_seconds_later_is_fully_heard(tmp_path):
    """Real finding 2026-12-27: this switch logs a loopback link change about 2.03 s after the command (prompt back in ~8 ms)."""
    eng, sess, t, sw, clk = engine(tmp_path, delay=2.03)
    v = run(eng)
    ev = v["evidence"]
    assert v["state"] == "verified" and ev["heard_count"] == 60 and ev["missing"] == []
    assert 2030.0 <= ev["stats"]["median_ms"] <= 2031.0
    assert "60 of 60 switchings heard." in ev["summary"]


def test_pause_is_3_5_s_and_the_plan_states_the_real_duration(tmp_path):
    eng, *_ = engine(tmp_path)
    assert eng.LAT_PAUSE_S == 3.5
    d = eng.propose_latency(SESSION, {})["diff"]
    assert "3.5 s plus a small random pause" in d and f"about {eng.latency_minutes()} minutes" in d and eng.latency_minutes() == 4
    assert "60 switchings" in d and "never writes the startup configuration" in d


def test_no_event_store_is_a_hard_error_before_anything_is_touched(tmp_path):
    eng, sess, t, sw, clk = engine(tmp_path)
    eng.events = None
    v = run(eng)
    assert v["state"] == "failed" and "event store is not attached" in v["evidence"]["summary"]
    assert sess.sent == [] and t.shows == []
    with pytest.raises(PolicyError):
        eng._lat_events(0.0)


def test_result_has_the_command_to_prompt_line(tmp_path):
    eng, *_ = engine(tmp_path)
    s = run(eng)["evidence"]["summary"]
    assert "Command to prompt back: middle 40.0 ms, slowest 40.0 ms." in s


def test_background_apply_returns_at_once_and_ends_in_the_final_state(tmp_path):
    import time as _t
    eng, sess, t, sw, clk = engine(tmp_path)
    out = eng.propose_latency(SESSION, {})
    eng.approve(out["id"], SESSION)
    v = eng.apply_background(out["id"], SESSION)
    assert v["state"] in ("applying", "applied", "verified")
    for _ in range(200):
        if eng._get(out["id"])["state"] in ("verified", "failed") and "_bg" not in eng._get(out["id"]):
            break
        _t.sleep(0.05)
    assert eng._get(out["id"])["state"] == "verified" and "_bg" not in eng._get(out["id"])

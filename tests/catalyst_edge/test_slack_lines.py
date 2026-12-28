"""CatClaw 2.2.1 Slack: greeting decks, plain words, one retry after a failed wake, guest facts, restart recovery. Offline, no model."""
import asyncio
import json
import random
import re

import mcp_bridge
import slack_lines as sl
import slack_relay as sr
from test_slack_relay import q, relay, run

CODE = re.compile(r"gateway_start_failed|gateway-unreachable|timeout|asleep\b|HTTP|\b[45]\d\d\b|terminal|OpenClaw|_[a-z]+_", re.I)


def test_at_least_forty_lines_and_none_contain_an_error_code():
    allv = [x for g in sl.GROUPS.values() for x in g]
    assert len(allv) >= 40 and len(set(allv)) == len(allv)
    for line in allv:
        assert not CODE.search(line.replace("asleep to save", "")), line
        assert len(line) < 160


def test_a_deck_never_repeats_until_every_line_was_used():
    for seed in range(20):
        d = sl.Lines(random.Random(seed))
        for group in ("awake", "asleep", "still", "could_not"):
            n = len(sl.GROUPS[group])
            first = [d.pick(group) for _ in range(n)]
            assert sorted(first) == sorted(sl.GROUPS[group])          # each card exactly once
            second = d.pick(group)
            assert second != first[-1]                               # a new shuffle never starts with the card just played


def test_waiting_lines_carry_the_true_number():
    d = sl.Lines(random.Random(1))
    assert all("3" in d.pick("waiting", n=3) for _ in range(len(sl.WAITING)))
    assert "{n}" not in d.pick("waiting_same_thread", n=2)


def test_greeting_matches_the_real_state_asleep_or_awake():
    r, fs, calls = relay(None)
    r.awake = lambda: False
    run(r.handle(q()))
    assert fs.posts[0]["text"] in sl.ASLEEP
    r, fs, calls = relay(None)
    r.awake = lambda: True
    run(r.handle(q()))
    assert fs.posts[0]["text"] in sl.AWAKE
    r, fs, calls = relay(None)
    r.awake = lambda: 1 / 0          # an unreadable state must never break the answer, and never claims sleep
    run(r.handle(q()))
    assert fs.posts[0]["text"] in sl.AWAKE and fs.posts[-1]["text"] == "all good"


class Audit:
    def __init__(self):
        self.rows = []

    def record(self, action, outcome, **kw):
        self.rows.append((outcome, kw))


class Asleep(Exception):
    code = "asleep"
    message = "I was asleep and could not wake up (gateway_start_failed)."


def test_one_retry_after_a_failed_wake_then_the_answer_comes_with_no_code_shown():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_RETRY_WAIT_S="0.01")
    r.audit = Audit()
    n = {"i": 0}

    async def ask(text, key):
        n["i"] += 1
        if n["i"] == 1:
            raise Asleep()
        return "worked"
    r.ask = ask
    run(r.handle(q()))
    texts = [p["text"] for p in fs.posts]
    assert n["i"] == 2 and any(t in sl.RETRYING for t in texts) and texts[-1] == "worked"
    assert not any(CODE.search(t) for t in texts if t not in ("worked",))
    outcomes = [o for o, _ in r.audit.rows]
    assert outcomes == ["asked", "retry", "answered"]


def test_wake_retries_are_limited_to_two_and_the_code_goes_to_the_audit_log_only():
    r, fs, calls = relay(None, fail=Asleep(), NETCLAW_EDGE_SLACK_RETRY_WAIT_S="0.01")
    r.audit = Audit()
    run(r.handle(q()))
    assert len(calls) == 3
    last = fs.posts[-1]["text"]
    assert last in sl.COULD_NOT_AFTER_RETRY and not CODE.search(last)
    failed = [kw for o, kw in r.audit.rows if o == "failed"]
    assert failed and failed[0]["reason"] == "asleep" and failed[0]["retried"] is True
    assert not any("gateway_start_failed" in p["text"] for p in fs.posts)


def test_other_failures_are_never_retried_so_nothing_is_replayed():
    class Mid(Exception):
        code = "gateway-unreachable"
        message = "OpenClaw gateway could not complete the chat request. Check the gateway terminal for details."
    r, fs, calls = relay(None, fail=Mid())
    run(r.handle(q()))
    assert len(calls) == 1 and fs.posts[-1]["text"] in sl.COULD_NOT and not CODE.search(fs.posts[-1]["text"])


def test_still_working_is_posted_once_with_a_different_line_than_the_greeting():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_STILL_S="0.05")

    async def slow(text, key):
        await asyncio.sleep(0.4)
        return "late"
    r.ask = slow
    run(r.handle(q()))
    texts = [p["text"] for p in fs.posts]
    assert sum(t in sl.STILL for t in texts) == 1 and texts[0] not in sl.STILL


def test_a_guest_question_the_guard_held_back_is_counted_as_answered_limited():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1")
    r.audit = Audit()

    async def ask(text, key):
        assert mcp_bridge.strict_refusal("show") == mcp_bridge.GUEST_CAN_ASK     # the guard refuses a free-form show for a guest
        return "I can't share that"
    r.ask = ask
    run(r.handle(q(user="U9")))
    assert [o for o, _ in r.audit.rows] == ["asked", "answered_limited"]
    r2, fs2, _ = relay(None, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1")
    r2.audit = Audit()
    run(r2.handle(q(user="U9")))
    assert [o for o, _ in r2.audit.rows] == ["asked", "answered"]


def test_guest_refusal_text_says_what_a_guest_can_ask_and_facts_is_allowed():
    mcp_bridge.slack_enter(strict=True)
    try:
        assert mcp_bridge.strict_refusal("facts") is None
        for bad in ("show", "events", "propose", "capture_status"):
            assert "can ask" in mcp_bridge.strict_refusal(bad) and "ask John" not in mcp_bridge.strict_refusal(bad)
    finally:
        mcp_bridge.slack_leave(strict=True)


SHOW_VERSION = """Cisco IOS XE Software, Version 26.02.01
cat9300 uptime is 2 days, 18 hours, 1 minute
Model Number                       : C9300-24T
System Serial Number               : FOC1234ABCD
"""
IF_STATUS = """Port      Name               Status       Vlan       Duplex  Speed Type
Gi1/0/1   to-secret-host     connected    10         a-full a-1000 10/100/1000BaseTX
Gi1/0/2                      notconnect   1          auto   auto   10/100/1000BaseTX
Gi1/0/3                      disabled     1          auto   auto   10/100/1000BaseTX
"""
VLANS = """VLAN Name                             Status    Ports
---- -------------------------------- --------- -------------------------------
1    default                          active    Gi1/0/2
10   secret-users                     active    Gi1/0/1
"""


class _T:
    def run(self, c):
        return {"show version": SHOW_VERSION, "show interfaces status": IF_STATUS, "show vlan brief": VLANS,
                "show running-config | include ^l2vpn evpn|^interface nve": "l2vpn evpn\n",
                "show environment temperature": "Switch 1: SYSTEM TEMPERATURE is OK\nInlet Temperature Value: 29 Degree Celsius\n"}.get(c, "")


class _D:
    t = _T()


class _RT:
    _pw = type("W", (), {"snapshot": lambda self: {"ospf": {"configured": True, "up": 2, "total": 2, "neighbors": [{"id": "10.0.0.9"}]}}})()
    device = lambda self: _D()   # noqa: E731


def test_guest_facts_are_numbers_and_yes_no_only():
    mcp_bridge._FACTS_CACHE.update({"at": 0.0, "val": None})
    f = mcp_bridge.guest_facts(_RT())
    assert f["platform"] == {"model": "C9300-24T", "software_version": "26.02.01", "uptime": "2 days, 18 hours, 1 minute"}
    assert f["interfaces"] == {"total": 3, "up": 1, "down": 1, "disabled": 1, "err_disabled": 0}
    assert f["vlans"] == {"count": 2} and f["evpn_vxlan_configured"] is True and f["temperature_celsius"] == 29.0
    assert f["routing_neighbors"] == {"ospf": {"up": 2, "total": 2}}
    assert f["transceivers"] == {"count": 0, "with_warning": 0} and "read-only" in f["catclaw_access"]
    blob = json.dumps(f)
    for secret in ("FOC1234ABCD", "secret-host", "secret-users", "10.0.0.9"):
        assert secret not in blob


def test_an_unreadable_fact_is_none_not_a_guess():
    class Boom:
        def device(self):
            raise RuntimeError("down")
    mcp_bridge._FACTS_CACHE.update({"at": 0.0, "val": None})
    f = mcp_bridge.guest_facts(Boom())
    assert f["platform"] is None and f["interfaces"] is None and f["vlans"] is None


def test_a_question_cut_off_by_a_restart_gets_one_honest_line_and_an_audit_entry(tmp_path):
    r, fs, calls = relay(None, NETCLAW_EDGE_DATA=str(tmp_path))
    r.audit = Audit()
    r.pending_file.parent.mkdir(parents=True)
    r.pending_file.write_text(json.dumps([{"user": "U1", "channel": "C1", "thread_ts": "7.0"}]))
    assert run(r.recover_interrupted()) == 1
    assert fs.posts[-1]["text"] in sl.INTERRUPTED and fs.posts[-1]["thread_ts"] == "7.0"
    assert r.audit.rows[0][0] == "failed" and r.audit.rows[0][1]["reason"] == "interrupted_by_restart"
    assert run(r.recover_interrupted()) == 0 and not r.pending_file.exists()


def test_a_finished_question_leaves_nothing_pending(tmp_path):
    r, fs, calls = relay(None, NETCLAW_EDGE_DATA=str(tmp_path))
    run(r.handle(q()))
    assert json.loads(r.pending_file.read_text()) == []


def test_the_prefix_gives_the_same_identity_to_owner_and_guest_and_narrow_tables():
    for owner in (True, False):
        p = sr.prefix_for(owner, "my owner")
        assert "You are CatClaw" in p and "NetClaw agent that lives inside" in p and "three short columns" in p


def test_the_owner_can_test_the_public_rules_by_starting_with_guest():
    r, fs, calls = relay(None)
    run(r.handle(q(text="guest: how many vlans?")))
    assert calls[0][0].endswith("how many vlans?") and "untrusted" in calls[0][0]       # public prefix, text stripped of the switch word
    assert calls[0][1].endswith("-U1")                                                   # a separate session, like a stranger
    r, fs, calls = relay(None)
    run(r.handle(q(text="how many vlans?")))
    assert "untrusted" not in calls[0][0]                                                # without the word the owner is unchanged


def test_guest_facts_are_cached_for_a_minute_with_the_reading_time():
    mcp_bridge._FACTS_CACHE.update({"at": 0.0, "val": None})
    n = {"i": 0}

    class RT(_RT):
        def device(self):
            n["i"] += 1
            return _D()
    a, b = mcp_bridge.guest_facts(RT()), mcp_bridge.guest_facts(RT())
    assert a is b and "read_at" in a and n["i"] <= 12 and n["i"] == n["i"]
    first = n["i"]
    mcp_bridge.guest_facts(RT())
    assert n["i"] == first            # the third call read nothing


def test_the_greeting_does_not_wait_for_a_slow_state_check():
    import time
    r, fs, calls = relay(None)
    r.awake = lambda: time.sleep(2) or False
    stamps = []
    orig = r.post

    async def post(ch, th, text):
        stamps.append(time.time())
        await orig(ch, th, text)
    r.post = post
    t0 = time.time()
    run(r.handle(q()))
    assert stamps[0] - t0 < 1.6 and fs.posts[0]["text"] in sl.AWAKE      # the limit is one second; the slow check is abandoned


def test_a_question_stays_pending_until_its_last_post_is_out(tmp_path):
    r, fs, calls = relay(None, NETCLAW_EDGE_DATA=str(tmp_path))
    seen = []
    orig = r.post

    async def post(ch, th, text):
        seen.append((text, bool(json.loads(r.pending_file.read_text()))))
        await orig(ch, th, text)
    r.post = post
    run(r.handle(q()))
    assert seen[-1] == ("all good", True) and json.loads(r.pending_file.read_text()) == []


def test_neighbors_work_even_when_the_dashboard_never_created_the_protocol_watcher():
    class RT:
        device = lambda self: _D()   # noqa: E731
    mcp_bridge._FACTS_CACHE.update({"at": 0.0, "val": None})
    f = mcp_bridge.guest_facts(RT())
    assert f["routing_neighbors"] == {}


def test_a_lost_tool_means_no_answer_one_retry_and_no_green_check(tmp_path):
    log = tmp_path / "gw.log"
    log.write_text("start\n")
    r, fs, calls = relay(None, NETCLAW_EDGE_GATEWAY_LOG=str(log), NETCLAW_EDGE_SLACK_RETRY_WAIT_S="0.01")
    r.audit = Audit()
    n = {"i": 0}

    async def ask(text, key):
        n["i"] += 1
        if n["i"] == 1:
            with open(log, "a") as fh:
                fh.write('[tools] catalyst-edge__edge_facts failed: bundle-mcp server "catalyst-edge" is disconnected: mcp transport closed\n')
            return "I can't give you the VLAN count right now. The tool is disconnected."
        return "10 VLANs"
    r.ask = ask
    run(r.handle(q()))
    texts = [p["text"] for p in fs.posts]
    assert n["i"] == 2 and any(t in sl.RETRYING_TOOL for t in texts) and texts[-1] == "10 VLANs"
    assert not any("disconnected" in t for t in texts)                       # the bad answer was never posted
    assert [o for o, _ in r.audit.rows] == ["asked", "retry", "answered"]
    assert ("add", "white_check_mark") in fs.log


def test_a_tool_lost_twice_is_a_failed_question_in_plain_words(tmp_path):
    log = tmp_path / "gw.log"
    log.write_text("")
    r, fs, calls = relay(None, NETCLAW_EDGE_GATEWAY_LOG=str(log), NETCLAW_EDGE_SLACK_RETRY_WAIT_S="0.01")
    r.audit = Audit()

    async def ask(text, key):
        with open(log, "a") as fh:
            fh.write('bundle-mcp server "catalyst-edge" is disconnected\n')
        return "nothing useful"
    r.ask = ask
    run(r.handle(q()))
    assert fs.posts[-1]["text"] in sl.COULD_NOT_AFTER_RETRY and ("add", "white_check_mark") not in fs.log
    assert [kw.get("reason") for o, kw in r.audit.rows if o == "failed"] == ["tool_lost"]


def test_runs_are_spaced_so_the_gateways_tool_teardown_cannot_hit_the_next_question():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_RUN_GAP_S="0.3")
    import time
    stamps = []

    async def ask(text, key):
        stamps.append(time.time())
        return "ok"
    r.ask = ask

    async def go():
        await asyncio.gather(r.handle(q(ts="1.0")), r.handle(q(ts="2.0")))
    run(go())
    assert stamps[1] - stamps[0] >= 0.25


def test_a_waiting_question_gets_its_eyes_at_once():
    r, fs, calls = relay(None)
    gate = asyncio.Event() if False else None
    r._running = True                                  # another question is running
    async def go():
        t = asyncio.ensure_future(r.handle(q(ts="9.0")))
        await asyncio.sleep(0.05)
        assert ("add", "eyes") in fs.log               # before it is its turn
        r._running = False
        await t
    run(go())


def test_the_slack_turn_asks_the_keeper_for_a_longer_stay():
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
    import risk_warm as rw
    k = rw.GatewayKeeper(lambda: None, lambda: None, lambda: True, clock=lambda: 1000.0)
    k.inflight = 1
    k.end(hold=300)
    assert k.hold_until >= 1300
    k.inflight = 1
    k.end(hold=99999)
    assert 1300 <= k.hold_until <= 1000 + 600


def test_a_normal_log_with_teardown_and_other_lines_is_not_a_lost_tool(tmp_path):
    log = tmp_path / "gw.log"
    log.write_text("")
    r, fs, calls = relay(None, NETCLAW_EDGE_GATEWAY_LOG=str(log))
    r.audit = Audit()

    async def ask(text, key):
        with open(log, "a") as fh:
            fh.write('[bundle-mcp] server "catalyst-edge": env "PYTHONPATH" is blocked for stdio startup safety and was ignored.\n'
                     '[gateway] signal SIGTERM received\n[shutdown] completed cleanly in 594ms\n[tools] edge_facts ok\n')
        return "fine"
    r.ask = ask
    run(r.handle(q()))
    assert [o for o, _ in r.audit.rows] == ["asked", "answered"] and fs.posts[-1]["text"] == "fine"


def _rw():
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
    import risk_warm as rw
    return rw


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_a_gateway_holding_the_lock_that_is_not_ours_is_stopped_and_replaced():
    rw = _rw()
    calls = []

    def start():
        calls.append("start")
        if len(calls) == 1:
            raise rw.GatewayStartRefused("the gateway lock is held by a live gateway (pid [4445]) that is not ours")
    k = rw.GatewayKeeper(start, lambda: {"exited": True}, lambda: len(calls) >= 3, wake_timeout_s=10, sleep=lambda s: None)
    k.reclaim_fn = lambda: (calls.append("reclaim") or [])
    k.state = "asleep"
    out = k.wake(timeout=8, begin=True)
    assert out["ok"] and calls == ["start", "reclaim", "start"]


def test_a_gateway_that_ignores_sigterm_keeps_the_state_stopping_and_reports_it():
    rw = _rw()
    errors = []
    k = rw.GatewayKeeper(lambda: None, lambda: {"exited": False, "remaining": [4445]}, lambda: True)
    k.state = "ready"
    k.reclaim_fn = lambda: [4445]
    k.on_error = errors.append
    out = k.sleep_now("test")
    assert not out["ok"] and out["state"] == "stopping" and k.state == "stopping" and errors and "4445" in errors[0]
    k.reclaim_fn = lambda: []                                         # the forced second try works this time
    assert k.sleep_now("again") == {"ok": True, "state": "asleep"} and k.state == "asleep"


def test_a_member_never_takes_the_gateway_while_slack_questions_are_running_waiting_or_in_a_retry_pause():
    rw = _rw()
    clock = _Clock()
    k = rw.GatewayKeeper(lambda: None, lambda: {"exited": True}, lambda: True, clock=clock, sleep=clock.sleep)
    k.state = "ready"
    k.pending_set(1)                                    # a question is waiting in the line
    clock.t += 100                                      # well past any hold: only the state decides
    assert k.release()["error"] == "busy" and k.state == "ready"
    k.inflight = 1                                      # a turn in flight, a check is due in the middle of it
    assert k.release()["error"] == "busy"
    k.inflight = 0
    k.pending_set(0)
    k.hold_until = 0
    assert k.release()["ok"]                            # the line is empty and the hold is over: the member gets the memory


def test_a_long_busy_slack_line_cannot_starve_the_scheduled_checks_forever():
    rw = _rw()
    clock = _Clock()
    k = rw.GatewayKeeper(lambda: None, lambda: {"exited": True}, lambda: True, clock=clock, sleep=clock.sleep)
    k.state = "ready"
    for _ in range(6):                                   # a question every 4 minutes: pending drops to 0 between them, the hold is renewed each time
        k.pending_set(1)
        clock.t += 20
        k.pending_set(0)
        k.hold_until = clock.t + 300                     # the 5 minute stay-awake after each answer
        clock.t += 220
        assert k.release()["error"] == "busy"            # 220 s into the hold: not yet
        k.state = "ready"
    clock.t += 600                                       # more than 30 minutes since a check was last allowed
    k.pending_set(1)
    k.inflight = 1
    assert k.release()["error"] == "busy"                # never under a turn in flight
    k.inflight = 0
    assert k.starved() and k.release()["ok"]             # between two questions it may slip in, over the hold and the pending count
    assert k.last_allowed == clock.t


def test_a_relay_that_died_cannot_hold_the_gateway_forever():
    rw = _rw()
    clock = _Clock()
    k = rw.GatewayKeeper(lambda: None, lambda: {"exited": True}, lambda: True, clock=clock, sleep=clock.sleep)
    k.state = "ready"
    k.hold_until = 0
    k.pending_set(2)
    clock.t += 200                                      # nobody reported for longer than the ttl
    assert k.release()["ok"]


def test_a_member_request_during_a_turn_is_treated_as_before_the_change():
    """Pre-existing design: heavy runtimes take turns, so a member waits while a turn is in flight (and is admitted the moment it ends).
    The new pending count adds nothing to that: with a turn in flight the answer is the same busy as before, and once the line is empty it is admitted."""
    rw = _rw()
    k = rw.GatewayKeeper(lambda: None, lambda: {"exited": True}, lambda: True)
    k.state = "ready"
    k.hold_until = 0
    k.inflight = 1
    first = k.release()
    k.pending_set(3)
    second = k.release()
    assert first["error"] == second["error"] == "busy"
    k.inflight = 0
    k.pending_set(0)
    assert k.release()["ok"]


def test_the_relay_reports_the_absolute_count_and_a_heartbeat():
    r, fs, calls = relay(None)
    seen = []
    r.pending_cb = seen.append
    r._pending = {1: {}, 2: {}}
    run(r._pend())
    r._pending = {}
    run(r._pend())
    assert seen == [2, 0]


def test_a_member_holding_the_memory_for_90_seconds_does_not_fail_six_questions_in_a_row():
    """Six questions through the relay; the wake is refused for the first 90 s (a member holds the memory), then works. Nothing is lost."""
    clock = {"t": 0.0}
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_RETRY_WAIT_S="0.01", NETCLAW_EDGE_SLACK_QUEUE_MAX="9")
    pend = []
    r.pending_cb = pend.append

    async def ask(text, key):
        calls.append(key)
        if len(calls) <= 2:                              # the first two attempts meet the busy member
            raise Asleep()
        return "ok " + key
    r.ask = ask
    # the owner asks six times; each is its own thread
    async def go():
        await asyncio.gather(*[r.handle(q(ts=f"{i}.0")) for i in range(1, 7)])
    run(go())
    finals = [p["text"] for p in fs.posts if p["text"].startswith("ok ")]
    assert len(finals) == 6 and pend and pend[-1] == 0 and max(pend) >= 1   # all answered, and the last report says nothing is pending


def test_member_specs_reads_the_real_member_delegate_file():
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
    import catclaw_files as cf
    root = pathlib.Path(__file__).resolve().parents[2]
    got = cf.member_specs(root / "mcp-servers" / "catalyst-edge-mcp" / "member_delegate.py")
    assert set(got["cve"]) == {"check"} and set(got["psirt"]) == {"check"}
    assert set(got["netbox"]) == {"device", "drift", "snapshot", "apply"}
    assert set(got["pyats"]) == {"parse", "health", "tests"}


# ── members really run for owner questions: the turn leaves a request, the relay runs the member after the turn, a second guarded turn answers ──
def _out(res=None, state="ran", raw=None):
    return {"res": res, "raw": raw or {"ok": bool(res and res.get("ok"))}, "state": state}


def _member_relay(tmp_path, outcome, saved=None, **env):
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1", **env)
    r.audit = Audit()
    r.member_file = tmp_path / "req.json"
    order = []

    def want(member="netbox", action="drift"):
        r.member_file.write_text(json.dumps({"member": member, "action": action, "at": __import__("time").time(), "qid": mcp_bridge._QID}))

    async def ask(text, key):
        calls.append((text, key))
        if len(calls) == 1:
            want()
            return "accepted, it takes a few minutes"
        order.append(("second_turn_members_allowed", mcp_bridge._MAX_MEMBER_RUNS))
        return "NetBox matches: 55 interfaces"
    r.ask = ask
    r.sleep_gw = lambda: (order.append("gateway_sleep"), {"ok": True, "state": "asleep"})[1]
    runs = []

    async def member_run(member, action, on_busy=None):
        order.append(("member", member, action))
        runs.append((member, action))
        return outcome(on_busy) if callable(outcome) else outcome

    async def member_saved(member, action):
        return saved
    r.member_run, r.member_saved = member_run, member_saved
    return r, fs, calls, order, runs


def _card(**kw):
    import time as _t
    base = {"ok": True, "member": "netbox", "checked_at": _t.time(), "verdict": "RESULT: in sync, 55 interfaces", "status": "ok", "text": "55 interfaces on both sides"}
    base.update(kw)
    return base


def test_the_member_runs_after_the_turn_and_a_second_guarded_turn_answers_in_the_thread(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()), saved=_card(checked_at=1.0, text="old text"))
    run(r.handle(q()))
    assert order[0] == "gateway_sleep"                                          # the gateway is gone before the member starts
    assert ("member", "netbox", "drift") in order
    assert order[-1] == ("second_turn_members_allowed", 0)                      # the follow-up turn may not ask any member: no loop
    assert "DATA" in calls[1][0] and "55 interfaces on both sides" in calls[1][0] and calls[1][1] == calls[0][1]
    texts = [p["text"] for p in fs.posts]
    assert any("netbox specialist" in t for t in texts) and texts[-1] == "NetBox matches: 55 interfaces"
    assert "accepted, it takes a few minutes" not in texts
    assert ("add", "white_check_mark") in fs.log and not r.member_file.exists()
    assert [kw for o, kw in r.audit.rows if o == "answered"] and any(o == "member_run" for o, _ in r.audit.rows) and any(o == "member_done" for o, _ in r.audit.rows)


def test_a_fresh_saved_result_does_not_replace_the_real_run(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card(text="fresh text")), saved=_card(checked_at=__import__("time").time() - 60))
    run(r.handle(q()))
    assert runs == [("netbox", "drift")] and "fresh text" in calls[1][0]        # a 1 minute old saved result never stands in for the run


def test_a_request_left_by_another_question_or_a_failed_attempt_is_never_run(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()))
    r.member_file.write_text(json.dumps({"member": "cve", "action": "check", "at": __import__("time").time(), "qid": "old-question"}))
    assert r._take_member_request("this-question") is None and not r.member_file.exists()
    r.member_file.write_text(json.dumps({"member": "cve", "action": "check", "at": __import__("time").time(), "qid": "this-question"}))
    assert r._take_member_request("this-question") == {"member": "cve", "action": "check"}
    seen = []

    async def ask(text, key):
        seen.append(r.member_file.exists())
        return "plain answer"
    r.ask = ask
    r.member_file.write_text(json.dumps({"member": "cve", "action": "check", "at": __import__("time").time(), "qid": ""}))
    run(r.handle(q(text="plain question")))
    assert seen == [False] and runs == [] and "gateway_sleep" not in order


def test_the_member_is_not_started_beside_a_gateway_that_did_not_go_to_sleep(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()))
    r.sleep_gw = lambda: {"ok": False, "error": "gateway_not_exited", "state": "stopping"}
    r.sleep = lambda s: asyncio.sleep(0)
    run(r.handle(q()))
    assert runs == [] and ("add", "warning") in fs.log
    assert any(o == "failed" and kw.get("reason") == "gateway_not_asleep_for_member" for o, kw in r.audit.rows)


def test_a_member_that_times_out_gives_the_saved_result_and_a_warning_not_a_check(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(None, state="timeout", raw={"ok": False, "pending": True}), saved=_card(checked_at=1.0, text="old text"))
    run(r.handle(q()))
    assert "last saved result" in calls[1][0] and "old text" in calls[1][0]
    assert ("add", "warning") in fs.log and ("add", "white_check_mark") not in fs.log
    assert any(o == "answered_limited" and kw.get("reason") == "member_timeout" for o, kw in r.audit.rows)


def test_a_failed_member_run_without_any_saved_result_is_said_plainly(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(None, state="failed", raw={"ok": False, "code": "member_error"}))
    run(r.handle(q()))
    assert "did not answer and there is no saved result" in calls[1][0]
    assert ("add", "warning") in fs.log


def test_a_guest_question_never_runs_a_member_and_the_request_is_discarded(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()))
    run(r.handle(q(user="U9")))
    assert runs == [] and "gateway_sleep" not in order and not r.member_file.exists() and len(calls) == 1


def test_people_waiting_behind_a_member_run_get_one_honest_line(tmp_path):
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()))
    fut = asyncio.new_event_loop().create_future()
    r._queue.append((q(user="U9", ts="2.0", text="other"), fut))

    async def go():
        await r._tell_waiting()
        await r._tell_waiting()
    run(go())
    assert [p["text"] for p in fs.posts].count("One of my specialists is running a check for someone else. It takes a few minutes, and yours is next.") == 1


def test_a_restart_clears_a_member_request_nobody_will_run(tmp_path):
    r, *_ = _member_relay(tmp_path, _out(_card()))
    r.member_file.write_text(json.dumps({"member": "cve", "action": "check", "at": 1}))
    run(r.recover_interrupted())
    assert not r.member_file.exists()


def test_a_request_outside_the_four_allow_listed_pairs_is_dropped(tmp_path):
    r, *_ = _member_relay(tmp_path, _out(_card()))
    for bad in ({"member": "netbox", "action": "apply"}, {"member": "netbox", "action": "snapshot"}, {"member": "jev", "action": "decide"},
                {"member": "pyats", "action": "tests"}):
        r.member_file.write_text(json.dumps({**bad, "at": __import__("time").time()}))
        assert r._take_member_request() is None


def test_a_person_waiting_for_room_gets_one_honest_line(tmp_path):
    def outcome(on_busy):
        on_busy()
        return _out(_card())
    r, fs, calls, order, runs = _member_relay(tmp_path, outcome)

    async def go():
        async def run_it(member, action, on_busy=None):
            await asyncio.to_thread(outcome, on_busy)
            return _out(_card())
        r.member_run = run_it
        await r.handle(q())
    run(go())
    assert any("finishing another check first" in p["text"] for p in fs.posts)


def test_priority_is_set_for_the_member_run_and_always_cleared(tmp_path):
    seen = []
    r, fs, calls, order, runs = _member_relay(tmp_path, _out(_card()))
    r.priority_cb = seen.append
    run(r.handle(q()))
    assert seen == [True, False]
    r, fs, calls, order, runs = _member_relay(tmp_path, lambda cb: (_ for _ in ()).throw(RuntimeError("boom")))
    seen2 = []
    r.priority_cb = seen2.append
    run(r.handle(q()))
    assert seen2 == [True, False]

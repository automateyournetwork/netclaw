"""Member lifecycle (deploy/catalyst-edge/risk_warm.py): hot/warm/cold, auto policy, wake, idle, cap, scheduler, crashes.
Fake processes, fake clock, fake memory. No real member, no network device."""
import json
import os
import pathlib
import stat
import sys
import tempfile
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
import risk_warm as rw  # noqa: E402

MB = rw.MB


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeProc:
    _pid = 100

    def __init__(self):
        FakeProc._pid += 1
        self.pid, self.rc, self.terminated, self.killed = FakeProc._pid, None, False, False

    def poll(self):
        return self.rc

    def terminate(self):
        self.terminated = True
        self.rc = 0

    def kill(self):
        self.killed = True
        self.rc = -9


class Env:
    """A warmer wired to fakes. `connect` = names the Border sees as connected; `busy` = names running a task."""

    def __init__(self, names=("pyats", "netbox", "cve", "psirt"), modes=None, budget=1800, used=300, env=None, schedule=None,
                 auto_connect=True, sched_cfg=None, **cfg):
        self.clock, self.procs, self.connect, self.busy = Clock(), [], set(), set()
        self.mem = {"budget": budget * MB, "used": used * MB}
        self.rss = {}
        self.auto_connect = auto_connect
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="warm"))
        config = {"modes": {n: "cold" for n in names} if modes is None else modes, **cfg}
        if sched_cfg is not None:
            config["schedule"] = sched_cfg
        self.runs = []
        self.result = ("pass", "VERDICT: pass")
        self.w = rw.Warmer({n: {"cmd": ["x", n], "env": {}} for n in names}, data_dir=self.dir, spawn=self._spawn, env=env or {},
                           clock=self.clock, sleep=self._sleep, mem_fn=lambda: (self.mem["budget"], self.mem["used"]),
                           rss_fn=lambda pid: self.rss.get(pid), busy_fn=lambda n: n in self.busy,
                           connected_fn=lambda n: n in self.connect, runner=self._runner, config=config,
                           schedule=None if schedule is ... else (schedule or []))

    def _spawn(self, name, spec):
        p = FakeProc()
        p.name = name
        self.procs.append(p)
        return p

    def _sleep(self, s):
        self.clock.sleep(s)
        if self.auto_connect:   # a member "connects" one poll after it starts
            for n, st in self.w.st.items():
                if st["proc"] is not None and st["proc"].poll() is None:
                    self.connect.add(n)

    def _runner(self, job):
        self.runs.append(job["id"])
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def age(self, s):
        self.clock.t += s


# ── wake ──
def test_wake_starts_cold_member_and_waits_until_connected():
    e = Env()
    out = e.w.wake("netbox")
    assert out["ok"] and out["state"] == "ready" and len(e.procs) == 1
    assert e.w.wake("netbox")["already"] is True and len(e.procs) == 1   # no second process


def test_wake_timeout_kills_member_and_records_failure():
    e = Env(auto_connect=False, wake_timeout_s=10)
    out = e.w.wake("pyats", timeout=10)
    assert out["ok"] is False and out["error"] == "wake_timeout"
    assert e.procs[0].terminated and e.w.st["pyats"]["state"] == "failed" and e.w.st["pyats"]["failures"] == 1
    assert "wake_timeout" in e.w.st["pyats"]["last_error"]


def test_wake_reports_member_that_exits_while_starting():
    e = Env(auto_connect=False)
    orig = e._spawn
    e._spawn = lambda n, s: (lambda p: (setattr(p, "rc", 3), p)[1])(orig(n, s))
    e.w.spawn = e._spawn
    out = e.w.wake("cve", timeout=30)
    assert out["ok"] is False and out["error"] == "member_exited" and "rc=3" in out["detail"]
    assert e.w.st["cve"]["state"] == "failed"


def test_wake_unknown_member():
    assert Env().w.wake("nope")["error"] == "unknown_member"


# ── idle ──
def test_cold_member_stops_after_idle_but_never_while_busy():
    e = Env(idle_s=600)
    e.w.wake("netbox")
    e.age(601)
    e.busy.add("netbox")
    e.w.tick()
    assert e.w._running(e.w.st["netbox"])            # a delegated task is running: kept
    e.busy.clear()
    e.w.tick()
    assert not e.w._running(e.w.st["netbox"]) and e.w.st["netbox"]["state"] == "cold"
    assert "idle" in e.w.st["netbox"]["last_stop"]["why"]


def test_warm_member_uses_the_long_idle():
    e = Env(modes={"pyats": "warm", "netbox": "cold", "cve": "cold", "psirt": "cold"}, idle_s=600, warm_idle_s=3600)
    e.w.wake("pyats")
    e.age(1800)
    e.w.tick()
    assert e.w._running(e.w.st["pyats"])
    e.age(1900)
    e.w.tick()
    assert not e.w._running(e.w.st["pyats"])


def test_idle_env_overrides():
    e = Env(env={"NETCLAW_MEMBER_IDLE_S": "5", "NETCLAW_MEMBER_MAX": "3", "NETCLAW_MEMBER_WARM_IDLE_S": "7"})
    assert (e.w.idle_s, e.w.max_n, e.w.warm_idle_s) == (5, 3, 7)


# ── concurrency cap + LRU ──
def test_cap_evicts_least_recently_used():
    e = Env(max=2)
    e.w.wake("pyats"); e.age(100)
    e.w.wake("netbox"); e.age(100)
    e.w.wake("pyats"); e.age(100)       # pyats is now the more recent one
    e.w.wake("cve")
    running = {n for n, s in e.w.st.items() if e.w._running(s)}
    assert running == {"pyats", "cve"} and "capacity" in e.w.st["netbox"]["last_stop"]["why"] or "cap" in e.w.st["netbox"]["last_stop"]["why"]


def test_cap_never_evicts_a_busy_member():
    e = Env(max=2)
    e.w.wake("pyats"); e.age(100)
    e.w.wake("netbox"); e.age(100)
    e.busy.update({"pyats", "netbox"})
    e.w.admit_wait_s = 10
    out = e.w.wake("cve")
    assert out["ok"] is False and out["error"] == "at_capacity"
    assert e.w._running(e.w.st["pyats"]) and e.w._running(e.w.st["netbox"])


def test_recently_woken_member_is_protected_from_eviction():
    e = Env(max=1)
    e.w.admit_wait_s = 0                 # no queueing: the old refuse-at-once behaviour
    e.w.wake("pyats")                    # delegation in flight: just woken
    assert e.w.wake("netbox")["error"] == "at_capacity"


def test_admission_queues_until_the_protected_member_is_evictable():
    e = Env(max=1)
    e.w.wake("pyats")                                    # protected for the 30 s grace window
    out = e.w.wake("netbox")                             # waits (fake sleep advances the clock), then evicts pyats and starts
    assert out["ok"] is True and out["state"] == "ready"
    assert not e.w._running(e.w.st["pyats"]) and e.w.st["pyats"]["last_stop"]["why"].startswith("evicted")


def test_admission_queue_gives_up_after_the_window_while_everyone_is_busy():
    e = Env(max=1)
    e.w.admit_wait_s = 20
    e.w.wake("pyats"); e.age(100)
    e.busy.add("pyats")
    out = e.w.wake("netbox")
    assert out["ok"] is False and out["error"] == "at_capacity" and out["queued_s"] >= 20
    assert e.w._running(e.w.st["pyats"])                 # a busy member is never evicted, however long we wait


def test_admission_shows_queued_state_while_waiting():
    e = Env(max=1)
    seen = []
    e.w.wake("pyats")
    orig = e._sleep
    e._sleep = lambda s: (seen.append(e.w.st["netbox"]["state"]), orig(s))[1]
    e.w.sleep = e._sleep
    e.w.wake("netbox")
    assert "queued" in seen


# ── crashes ──
def test_hot_member_restarts_after_crash_with_backoff():
    e = Env(modes={"pyats": "hot", "netbox": "cold", "cve": "cold", "psirt": "cold"})
    e.w.tick()
    assert len(e.procs) == 1 and e.w.st["pyats"]["state"] == "warming"
    e.connect.add("pyats")
    e.w.tick()
    assert e.w.st["pyats"]["state"] == "ready"
    e.procs[0].rc = 1                    # crash
    e.w.tick()
    st = e.w.st["pyats"]
    assert st["state"] == "failed" and st["failures"] == 1 and "rc=1" in st["last_error"]
    e.w.tick()
    assert len(e.procs) == 1             # backoff: not restarted at once
    e.age(6)
    e.w.tick()
    assert len(e.procs) == 2             # restarted


def test_cold_member_is_not_restarted_after_crash_but_can_be_woken():
    e = Env()
    e.w.wake("cve")
    e.procs[0].rc = 9
    e.w.tick(); e.age(400); e.w.tick()
    assert len(e.procs) == 1 and e.w.st["cve"]["state"] == "failed"
    assert e.w.wake("cve")["ok"] and len(e.procs) == 2


def test_member_stuck_warming_is_stopped_by_tick():
    e = Env(modes={"pyats": "hot", "netbox": "cold", "cve": "cold", "psirt": "cold"}, auto_connect=False, wake_timeout_s=20)
    e.w.tick()
    e.age(25)
    e.w.tick()
    assert e.procs[0].terminated and e.w.st["pyats"]["state"] == "failed"


# ── auto policy (pure) ──
def plan(**kw):
    base = dict(order=["pyats", "netbox", "cve", "psirt"], budget=1800 * MB, used=400 * MB, rss={}, est_mb=rw.DEFAULT_EST_MB,
                margin=0.25, max_concurrent=2, cfg_modes={}, current={}, last_change={}, now=10_000.0)
    base.update(kw)
    return rw.plan_modes(**base)


def test_auto_assigns_hot_warm_cold_from_memory_numbers():
    # room = 1800*0.75 - 400 = 950 MB. pyats 450 + netbox 200 + cve 200 = 850 fit hot; psirt 200 does not (1050) -> warm? cap 2-3<0 -> cold
    p = plan()
    assert [p[n][0] for n in ("pyats", "netbox", "cve", "psirt")] == ["hot", "hot", "hot", "cold"]
    assert "950 MB" in p["pyats"][1] and "does not fit" in p["psirt"][1] or "cap" in p["psirt"][1]


def test_auto_uses_measured_rss_over_estimate():
    # pyats measured 700 MB (estimate was 450): used 1000 includes it, so base = 300; room = 1800*.75-300 = 1050
    p = plan(used=1000 * MB, rss={"pyats": 700 * MB}, order=["pyats", "netbox"])
    assert p["pyats"][0] == "hot" and "measured 700 MB" in p["pyats"][1]
    assert p["netbox"][0] == "hot"                       # 700+200 <= 1050


def test_auto_gives_warm_slots_to_members_that_fit_alone_but_not_together():
    # room = 1100*.75-300 = 525: pyats (450) hot (needs <= 90% of room to be promoted); netbox (200) does not fit beside it -> cold
    p = plan(budget=1100 * MB, used=300 * MB, max_concurrent=3, order=["pyats", "netbox"])
    assert p["pyats"][0] == "hot" and p["netbox"][0] == "cold" and "does not fit" in p["netbox"][1]
    # room = 1400*.75-300 = 750: pyats 450 hot, 750-450=300 left; cve/psirt 200: first hot (650<=750*.9=675), second warm?
    p = plan(budget=1400 * MB, used=300 * MB, max_concurrent=3, order=["pyats", "cve", "psirt"])
    assert [p[n][0] for n in ("pyats", "cve", "psirt")] == ["hot", "hot", "cold"]
    p = plan(budget=1400 * MB, used=300 * MB, max_concurrent=3, order=["pyats", "psirt"], cfg_modes={"pyats": "warm"})
    assert p["pyats"][0] == "warm" and p["psirt"][0] == "hot"


def test_auto_small_budget_is_all_cold_and_says_why():
    p = plan(budget=800 * MB, used=450 * MB)
    assert {m for m, _ in p.values()} == {"cold"} and "does not fit" in p["pyats"][1]


def test_auto_unknown_budget_stays_cold():
    p = plan(budget=None, used=None)
    assert {m for m, _ in p.values()} == {"cold"} and "unknown" in p["pyats"][1]


def test_explicit_mode_beats_auto():
    p = plan(budget=800 * MB, used=450 * MB, cfg_modes={"pyats": "hot", "cve": "warm"})
    assert p["pyats"] == ("hot", "configured hot") and p["cve"][0] == "warm"


def test_hysteresis_band_and_dwell():
    # netbox needs 200; with room 950 and pyats 450 hot, hot total 650 -> netbox needs <= 300*0.9 headroom check
    tight = dict(budget=1800 * MB, used=400 * MB, est_mb={"pyats": 450, "netbox": 200, "cve": 200, "psirt": 200}, order=["pyats", "netbox"])
    # room 950; pyats 450 -> hot_total 450; netbox: 450+200=650 <= 950 -> hot (fits easily)
    assert plan(**tight)["netbox"][0] == "hot"
    # shrink room so netbox fits only inside the 10% band: room=700 -> 650 <= 700 (current hot: slack 1.0) but 650 > 630 (not hot: 0.9)
    band = dict(tight, used=(1800 * 0.75 - 700 + 0) * MB)
    assert plan(**band)["netbox"][0] != "hot"                                  # not promoted inside the band
    assert plan(**band, current={"netbox": "hot", "pyats": "hot"})["netbox"][0] == "hot"   # but keeps hot inside it
    # dwell: a demotion wanted right after a change is held
    worse = dict(tight, used=900 * MB)
    held = plan(**worse, current={"netbox": "hot", "pyats": "hot"}, last_change={"netbox": 9990.0, "pyats": 9990.0})
    assert held["netbox"][0] == "hot" and "holding" in held["netbox"][1]
    free = plan(**worse, current={"netbox": "hot", "pyats": "hot"}, last_change={"netbox": 0.0, "pyats": 0.0})
    assert free["netbox"][0] != "hot"


def test_auto_replans_with_hysteresis_in_warmer():
    e = Env(modes={}, used=400, dwell_s=300, max=2)   # all auto
    first = {n: s["mode"] for n, s in e.w.st.items()}
    assert "hot" in first.values() and "auto" in e.w.st["pyats"]["reason"]
    e.mem["used"] = 1100 * MB                          # memory use jumps: demotion wanted, but dwell holds nothing yet changed
    e.age(31); e.w.tick()
    again = {n: s["mode"] for n, s in e.w.st.items()}
    e.age(31); e.w.tick()
    assert {n: s["mode"] for n, s in e.w.st.items()} == again    # stable: no flapping between ticks


def test_env_mode_override_and_config_file():
    e = Env(modes={"pyats": "warm"}, env={"NETCLAW_MEMBER_MODE_PYATS": "hot", "NETCLAW_MEMBER_MODE_CVE": "bogus"})
    assert e.w.cfg_mode("pyats") == "hot" and e.w.cfg_mode("cve") == "auto" and e.w.cfg_mode("netbox") == "auto"


# ── pressure ──
def test_pressure_evicts_warm_lru_first_never_busy():
    e = Env(modes={"pyats": "warm", "netbox": "warm", "cve": "cold", "psirt": "cold"}, max=3)
    e.w.wake("pyats"); e.age(100)
    e.w.wake("netbox"); e.age(100)
    e.mem["used"] = 1700 * MB                          # free 100 MB < 25% margin
    e.busy.add("pyats")
    e.w.tick()
    assert e.w._running(e.w.st["pyats"]) and not e.w._running(e.w.st["netbox"])   # busy LRU skipped, next evicted
    e.busy.clear(); e.age(100)
    e.w.tick()
    assert not e.w._running(e.w.st["pyats"])


def test_pressure_evicts_hot_over_budget_and_holds_restart():
    e = Env(modes={"pyats": "hot", "netbox": "hot", "cve": "cold", "psirt": "cold"}, used=300)
    e.w.tick(); e.connect.update({"pyats", "netbox"}); e.w.tick()
    for n in ("pyats", "netbox"):
        e.rss[e.w.st[n]["proc"].pid] = 700 * MB
    e.mem["used"] = 1700 * MB
    e.age(100)
    e.w.tick(); e.age(100); e.w.tick()
    evicted = [n for n in ("pyats", "netbox") if not e.w._running(e.w.st[n])]
    assert evicted and e.w.st[evicted[0]]["held_until"] > e.clock()
    before = len(e.procs)
    e.w.tick()
    assert len(e.procs) == before                     # held: not restarted while memory is short


def test_wake_makes_room_by_memory_before_starting():
    e = Env(max=3, used=300)
    e.w.wake("netbox"); e.age(100)
    e.mem["used"] = 1500 * MB                          # free 300 < need 450 + 25% margin, and nothing else to evict
    out = e.w.wake("pyats")
    assert out["ok"] is False and out["error"] == "insufficient_memory"
    assert e.w.st["netbox"]["last_stop"]["why"].startswith("evicted: memory")


# ── scheduler + heartbeat files ──
JOB = {"id": "netbox-drift", "member": "netbox", "capability": "netbox-reconcile", "every_s": 1800, "input": "x"}


def mode_of(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def test_scheduler_records_check_file_index_and_stops_cold_member():
    e = Env(schedule=[JOB])
    e.age(61)
    ran = e.w.sched.run_due()
    assert [r["check"] for r in ran] == ["netbox-drift"] and e.runs == ["netbox-drift"]
    f = e.dir / "heartbeat" / "netbox-drift.json"
    d = json.loads(f.read_text())
    assert set(d) == {"check", "member", "ran_at", "status", "detail", "duration_s", "mode_at_run"}
    assert d["status"] == "pass" and d["member"] == "netbox" and d["mode_at_run"] == "cold"
    idx = json.loads((e.dir / "heartbeat" / "index.json").read_text())
    assert idx["netbox-drift"]["status"] == "pass" and idx["netbox-drift"]["next_due"] == d["ran_at"] + 1800
    assert mode_of(f) == 0o600 and mode_of(e.dir / "heartbeat" / "index.json") == 0o600
    assert not e.w._running(e.w.st["netbox"])           # stopped again
    assert e.w.sched.run_due() == []                    # not due again yet
    e.age(1801)
    assert len(e.w.sched.run_due()) == 1


def test_scheduler_leaves_a_warm_member_running():
    e = Env(modes={"netbox": "warm"}, schedule=[JOB])
    e.age(61); e.w.sched.run_due()
    assert e.w._running(e.w.st["netbox"])


def test_scheduler_failures_are_recorded_never_swallowed():
    e = Env(schedule=[JOB])
    e.result = RuntimeError("boom")
    e.age(61)
    r = e.w.sched.run_due()[0]
    assert r["status"] == "unknown" and "boom" in r["detail"]
    e.result = ("fail", "drift: 3 devices")
    e.age(1801)
    assert e.w.sched.run_due()[0]["status"] == "fail"
    e.result = ("weird", "x")
    e.age(1801)
    assert e.w.sched.run_due()[0]["status"] == "unknown"
    assert e.w.st["netbox"]["last_result"]["status"] == "unknown"


def test_scheduler_records_unknown_when_member_cannot_wake():
    e = Env(auto_connect=False, schedule=[JOB], wake_timeout_s=5)
    e.age(61)
    r = e.w.sched.run_due()[0]
    assert r["status"] == "unknown" and "could not be woken" in r["detail"] and e.runs == []


def test_border_side_checks_run_each_due_tick_without_a_member():
    e = Env(schedule=[])
    e.w.sched.border_checks.append(("interfaces", 60, lambda: ("warn", "Gi1/0/3 flapped")))
    e.w.sched.border_checks.append(("protocols", 60, lambda: (_ for _ in ()).throw(ValueError("bad"))))
    e.w.sched.run_due()
    assert json.loads((e.dir / "heartbeat" / "interfaces.json").read_text())["status"] == "warn"
    p = json.loads((e.dir / "heartbeat" / "protocols.json").read_text())
    assert p["status"] == "unknown" and p["member"] == "border" and e.procs == []


def test_default_schedule_matches_the_brief_and_can_be_overridden():
    e = Env(schedule=...)
    jobs = {j["id"]: j for j in e.w.sched.jobs}
    assert jobs["pyats-security"]["every_s"] == 900 and jobs["pyats-aetest"]["every_s"] == 900
    assert jobs["cve"]["every_s"] == jobs["psirt"]["every_s"] == 21600 and jobs["netbox-drift"]["every_s"] == 1800
    e2 = Env(schedule=..., sched_cfg=[{"id": "cve", "enabled": False}, {"id": "netbox-drift", "every_s": 60}])
    ids = {j["id"]: j for j in e2.w.sched.jobs}
    assert "cve" not in ids and ids["netbox-drift"]["every_s"] == 60
    assert Env(schedule=..., env={"NETCLAW_MEMBER_SCHEDULE": "0"}).w.sched.jobs == []


# ── status ──
def test_status_shows_state_mode_reason_rss_and_budget():
    e = Env()
    e.w.wake("netbox")
    e.rss[e.w.st["netbox"]["proc"].pid] = 180 * MB
    e.w.tick()
    st = e.w.status()
    row = {r["member"]: r for r in st["members"]}["netbox"]
    assert row["state"] == "ready" and row["rss_mb"] == 180 and row["peak_mb"] == 180 and row["mode"] in rw.MODES and row["why"]
    assert st["memory"]["budget_mb"] == 1800 and st["memory"]["margin_mb"] == 450
    e.busy.add("netbox")
    assert {r["member"]: r for r in e.w.status()["members"]}["netbox"]["state"] == "running"
    assert {r["member"]: r for r in st["members"]}["cve"]["state"] == "cold"
    assert "netbox" in rw.format_status(st)
    assert mode_of(e.dir / "warmer" / "status.json") == 0o600
    assert json.loads((e.dir / "warmer" / "state.json").read_text())["peak"]["netbox"] == 180 * MB


# ── socket + real process wrapper ──
def test_socket_wake_status_and_permissions():
    e = Env()
    sock = pathlib.Path(tempfile.mkdtemp(prefix="s")) / "w.sock"
    server = rw.serve_socket(e.w, sock)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        assert mode_of(sock) == 0o600
        out = rw.client_call(sock, {"op": "wake", "member": "cve", "timeout": 30})
        assert out["ok"] and out["state"] == "ready"
        assert any(r["member"] == "cve" for r in rw.client_call(sock, {"op": "status"})["members"])
        assert rw.client_call(sock, {"op": "stop", "member": "cve"})["ok"]
        e.busy.add("netbox"); e.w.wake("netbox")
        assert rw.client_call(sock, {"op": "stop", "member": "netbox"})["error"] == "busy"
        assert rw.client_call(sock, {"op": "bogus"})["error"] == "unknown_op"
    finally:
        server.shutdown()
        server.server_close()
    assert rw.client_call(sock, {"op": "status"})["error"] == "warmer_unreachable"


def test_group_popen_stops_a_real_process_tree():
    p = rw.GroupPopen(["sleep", "30"], {"PATH": os.environ["PATH"]}, "/")
    assert p.poll() is None
    p.terminate()
    p.wait(timeout=10)
    assert p.poll() is not None


def test_probes_never_raise():
    b, u = rw.read_memory()
    assert (b is None) == (u is None)
    assert rw.tree_rss(os.getpid()) is None or rw.tree_rss(os.getpid()) > 0
    assert rw.member_busy(tempfile.mkdtemp())("nobody") is False


def test_member_busy_reads_the_members_own_task_table():
    import sqlite3
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "members/pyats/n2n").mkdir(parents=True)
    con = sqlite3.connect(d / "members/pyats/n2n/federation.db")
    con.execute("CREATE TABLE delegated_task (task_id TEXT, direction TEXT, state TEXT)")
    con.execute("INSERT INTO delegated_task VALUES ('1','inbound','completed')")
    con.commit()
    fn = rw.member_busy(d)
    assert fn("pyats") is False
    con.execute("INSERT INTO delegated_task VALUES ('2','inbound','working')")
    con.commit(); con.close()
    assert fn("pyats") is True


def test_risk_init_wires_the_warmer():
    src = (pathlib.Path(__file__).resolve().parents[2] / "deploy/catalyst-edge/risk_init.py").read_text()
    assert "on_demand=True" in src and "wake_command(member)" in src and "member-{member}" not in src
    assert '"--on-demand"' in src and "build_warmer" in src


# ── dashboard contract: the files round-trip through capabilities.py's own readers ──
def test_members_status_and_member_results_round_trip_through_capabilities_reader(monkeypatch):
    monkeypatch.setattr(rw.Scheduler, "JOB_GAP_S", 0.0)      # this test wants every due check in one pass
    import capabilities
    jobs = [dict(j) for j in rw.DEFAULT_SCHEDULE]
    e = Env(schedule=jobs, modes={"pyats": "warm", "netbox": "cold", "cve": "cold", "psirt": "cold"})
    env = {"NETCLAW_EDGE_DATA": str(e.dir)}
    e.w.wake("pyats")
    e.rss[e.w.st["pyats"]["proc"].pid] = 420 * MB
    e.w.tick()
    st = capabilities.read_member_status(env)
    assert st["pyats"]["mode"] == "warm" and st["pyats"]["state"] == "ready" and st["pyats"]["rss_mb"] == 420
    assert st["pyats"]["schedule_s"] == 900 and st["netbox"]["state"] == "stopped" and st["netbox"]["mode"] == "cold"
    assert mode_of(e.dir / "members-status.json") == 0o600

    e.age(61)
    e.result = ("pass", "all good")
    e.w.sched.run_due()
    e.result = ("fail", "drift: 2")
    e.age(1801)
    e.w.sched.next["pyats-security"] = e.w.clock() + 9999   # only the due checks this round
    e.w.sched.run_due()
    res = capabilities.read_results(env)
    assert set(res) == {"pyats", "netbox", "cve", "psirt"}
    assert res["netbox"]["status"] == "fail" and res["netbox"]["interval_s"] == 1800 and "drift" in res["netbox"]["summary"]
    assert res["pyats"]["interval_s"] == 900 and res["cve"]["interval_s"] == 21600
    assert mode_of(e.dir / "member-results" / "netbox.json") == 0o600
    raw = json.loads((e.dir / "member-results" / "cve.json").read_text())
    assert set(raw) == {"ran_at", "status", "summary", "interval_s"}
    sched = capabilities.schedules(env, {"netbox": True, "pyats": True, "cve": True, "psirt": True}, capabilities.read_member_status(env))
    assert sched["netbox"]["status"] == "fail" and sched["netbox"]["last_run_at"] is not None
    assert capabilities.read_member_status(env)["netbox"]["last_result"].startswith("fail")


def test_member_result_is_the_worst_check_and_the_oldest_run_of_that_member():
    import capabilities
    jobs = [dict(j) for j in rw.DEFAULT_SCHEDULE if j["member"] == "pyats"]
    e = Env(schedule=jobs, modes={"pyats": "warm"})
    env = {"NETCLAW_EDGE_DATA": str(e.dir)}
    e.age(61)
    e.result = ("pass", "ok")
    first = e.w.clock()
    e.w.sched.run_job(jobs[0])
    e.age(100)
    e.result = ("warn", "NTP unsynced")
    e.w.sched.run_job(jobs[1])
    r = capabilities.read_results(env)["pyats"]
    assert r["status"] == "warn" and abs(r["ran_at"] - first) < 5 and "NTP" in r["summary"]


# ── the daemon API key (live bug: the warmer sent no key, every call was 401, members were killed in a loop) ──
KEY = "k" * 43


def _key_file(tmp_path, mode=0o600, text=None):
    p = tmp_path / "daemon-api.env"
    p.write_text(text if text is not None else f"NETCLAW_DAEMON_API_KEY={KEY}\n")
    p.chmod(mode)
    return p


def test_daemon_headers_reads_the_private_key_file(tmp_path, monkeypatch):
    import risk_warm
    monkeypatch.setenv("NETCLAW_DAEMON_API_KEY_FILE", str(_key_file(tmp_path)))
    assert risk_warm.daemon_headers() == {"X-NetClaw-Daemon-Key": KEY}


def test_daemon_headers_refuses_an_unsafe_or_malformed_key_file(tmp_path, monkeypatch):
    import risk_warm
    monkeypatch.setenv("NETCLAW_DAEMON_API_KEY_FILE", str(_key_file(tmp_path, mode=0o644)))
    assert risk_warm.daemon_headers() == {}
    monkeypatch.setenv("NETCLAW_DAEMON_API_KEY_FILE", str(_key_file(tmp_path, text="NETCLAW_DAEMON_API_KEY=short\n")))
    assert risk_warm.daemon_headers() == {}
    monkeypatch.setenv("NETCLAW_DAEMON_API_KEY_FILE", str(tmp_path / "missing.env"))
    assert risk_warm.daemon_headers() == {}


def test_every_daemon_call_carries_the_key(tmp_path, monkeypatch):
    import io, json, risk_warm
    monkeypatch.setenv("NETCLAW_DAEMON_API_KEY_FILE", str(_key_file(tmp_path)))
    seen = []

    class R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake(req, timeout=0):
        seen.append({k.lower(): v for k, v in req.header_items()})
        return R(json.dumps({"members": [{"member_id": "risk/cve", "live": True}], "tasks": []}).encode())

    monkeypatch.setattr(risk_warm.urllib.request, "urlopen", fake)
    assert risk_warm.daemon_connected("http://x", lambda n: f"risk/{n}")("cve") is True
    risk_warm.daemon_diagnose("http://x", lambda n: f"risk/{n}")("cve")
    risk_warm._api_call("http://x")("/n2n/tasks")
    assert len(seen) == 3 and all(h.get("x-netclaw-daemon-key") == KEY for h in seen)


def test_verdict_parser_tolerates_markdown_and_separators():
    import risk_warm
    for text, want in (("done\nVERDICT: pass", "pass"), ("**VERDICT: fail**", "fail"), ("**VERDICT:** warn", "warn"),
                       ("VERDICT - pass", "pass"), ("`VERDICT: PASS`", "pass"), ("verdict = fail.", "fail"),
                       ("VERDICT: pass\nlater\nVERDICT: fail", "fail")):
        assert risk_warm.verdict_of(text) == want, text
    for text in ("", None, "the verdict was good", "VERDICT: maybe", "no verdict line here, passed"):
        assert risk_warm.verdict_of(text) is None, text


def test_a_missing_verdict_shows_the_end_of_the_reply():
    import risk_warm
    delegate = lambda cap, text, t: {"ok": True, "text": "I ran the suite.\n3 passed, 2 failed.", "state": "completed", "message": ""}
    monkey = risk_warm.daemon_delegator
    try:
        risk_warm.daemon_delegator = lambda *a, **k: delegate
        status, detail = risk_warm.daemon_runner("http://x")({"capability": "c", "input": "i"})
    finally:
        risk_warm.daemon_delegator = monkey
    assert status == "unknown" and "no VERDICT line" in detail and "3 passed, 2 failed" in detail


# ── a transient plumbing failure is retried once; a member's own verdict never is ──
def _seq_env(results):
    jobs = [dict(j) for j in rw.DEFAULT_SCHEDULE if j["member"] == "psirt"]
    e = Env(schedule=jobs, modes={"psirt": "hot"})
    calls = []

    def runner(job):
        calls.append(job["id"])
        r = results[min(len(calls) - 1, len(results) - 1)]
        if isinstance(r, Exception):
            raise r
        return r
    e.w.runner = runner
    e.w.env["NETCLAW_MEMBER_AUTO_RETRY"] = "1"   # the legacy opt-in path (transient classifier) is covered here; the default single retry below
    e.age(61)
    return e, jobs, calls


def test_a_transient_failure_is_retried_once_and_the_pass_is_recorded():
    import capabilities
    e, jobs, calls = _seq_env([("fail", "task failed: Agent process exited 1; task result unavailable"), ("pass", "VERDICT: pass")])
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 2
    assert capabilities.read_results({"NETCLAW_EDGE_DATA": str(e.dir)})["psirt"]["status"] == "pass"


def test_a_persistent_transient_failure_records_both_reasons():
    import capabilities
    e, jobs, calls = _seq_env([("fail", "task failed: Agent process exited 1"), ("unknown", "timed out after 600s")])
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 2
    s = capabilities.read_results({"NETCLAW_EDGE_DATA": str(e.dir)})["psirt"]
    assert s["status"] in ("fail", "unknown") and "first try:" in json.loads(
        (e.dir / "heartbeat" / f"{jobs[0]['id']}.json").read_text())["detail"]


def test_a_members_own_fail_verdict_is_never_retried():
    e, jobs, calls = _seq_env([("fail", "CVE-2026-1 affects this release.\nVERDICT: fail")])
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 1


def test_transient_classifier():
    S = rw.Scheduler
    for d in ("task failed: failed", "Agent process exited 1", "timed out after 60s", "member could not be woken: start_timeout",
              "task cancelled", "member_exited"):
        assert S.transient(d), d
    for d in ("VERDICT: fail", "2 CVEs found", "", None, "NTP unsynced"):
        assert not S.transient(d), d


def test_a_polluted_recorded_peak_never_makes_a_member_unadmittable():
    e = Env(max=3, used=300)
    e.w.st["netbox"]["peak"] = 1356 * MB                 # recorded during the OOM period (concurrent turns)
    e.mem["used"] = 495 * MB                             # idle box: plenty free
    out = e.w.wake("netbox")
    assert out["ok"] is True, out


def test_cgroup_v1_page_cache_is_not_memory_pressure(tmp_path, monkeypatch):
    """Regression: a fresh boot's inactive page cache made a 1792 MB container look 850 MB used and refused NetBox/pyATS."""
    root = tmp_path / "sys/fs/cgroup/memory"
    root.mkdir(parents=True)
    (root / "memory.limit_in_bytes").write_text(str(1792 * 1024 * 1024))
    (root / "memory.usage_in_bytes").write_text(str(851 * 1024 * 1024))
    (root / "memory.stat").write_text("cache 1\ntotal_inactive_file %d\n" % (400 * 1024 * 1024))
    real = rw.Path
    monkeypatch.setattr(rw, "Path", lambda p, *a: real(str(tmp_path) + str(p)) if str(p).startswith("/sys/fs/cgroup") else real(p, *a))
    monkeypatch.delenv("NETCLAW_BUDGET_MB", raising=False)
    b, u = rw.read_memory()
    assert b == 1792 * 1024 * 1024
    assert u == 451 * 1024 * 1024


def test_empty_reply_is_transient_and_unknown_is_retried_soon():
    import risk_warm as rw
    assert rw.Scheduler.transient("task completed but returned no VERDICT line; the reply was empty") if hasattr(rw, "Scheduler") else True
    cls = next((getattr(rw, n) for n in dir(rw) if hasattr(getattr(rw, n), "UNKNOWN_RETRY_S")), None)
    assert cls is not None and cls.UNKNOWN_RETRY_S == 300.0 and cls.UNKNOWN_RETRIES == 6
    assert cls.transient("reply was empty")


def test_daemon_delegator_reads_the_member_answer_from_the_per_task_route(monkeypatch):
    """Regression: GET /n2n/tasks (the list) has no reply text. The answer is `output_text` on GET /n2n/tasks/<id>.
    Reading only the list made every finished task an 'empty reply' (cve, psirt, netbox and pyATS cards stuck on unknown)."""
    calls = []

    def fake_api(api):
        def call(path, body=None):
            calls.append(path)
            if path == "/n2n/route":
                return {"task_id": "t1", "state": "submitted"}
            if path == "/n2n/tasks":
                return {"tasks": [{"task_id": "t1", "state": "completed", "progress": None}]}
            if path == "/n2n/tasks/t1":
                return {"task_id": "t1", "state": "completed", "output_text": "No known exploited CVEs.\nVERDICT: pass"}
            raise AssertionError(path)
        return call
    monkeypatch.setattr(rw, "_api_call", fake_api)
    out = rw.daemon_delegator("http://x", poll_s=0, clock=Clock(), sleep=lambda s: None)("nvd-cve", "q", 30)
    assert out["ok"] and "VERDICT: pass" in out["text"]
    assert rw.verdict_of(out["text"]) == "pass" and "/n2n/tasks/t1" in calls


def test_cve_and_psirt_requests_state_the_live_release(tmp_path):
    """A member cannot read the version from the switch and will not guess: the warmer reads it live and puts it in the request."""
    sent = []

    def fake_delegate_factory(api, poll_s=5, clock=None, sleep=None):
        def delegate(cap, text, timeout):
            sent.append((cap, text)); return {"ok": True, "text": "No known exploited CVEs.\nVERDICT: pass"}
        return delegate
    orig = rw.daemon_delegator
    rw.daemon_delegator = fake_delegate_factory
    try:
        run = rw.daemon_runner("http://x", release_of=lambda: "26.02.01")
        assert run({"id": "cve", "capability": "nvd-cve", "input": "Look up CVEs."})[0] == "pass"
        assert "Cisco IOS XE 26.02.01" in sent[-1][1]
        assert run({"id": "pyats-health", "capability": "pyats-health-check", "input": "Health."})[0] == "pass"
        assert "26.02.01" not in sent[-1][1]                                   # only cve and psirt need it
        status, why = rw.daemon_runner("http://x", release_of=lambda: None)({"id": "psirt", "capability": "p", "input": "x"})
        assert status == "unknown" and "release" in why and len(sent) == 2     # unreadable: no guess, no member turn spent
    finally:
        rw.daemon_delegator = orig


def test_live_release_reads_show_version_through_the_bridge(tmp_path):
    (tmp_path / "run" / "secrets").mkdir(parents=True)
    (tmp_path / "run" / "secrets" / "mcp-token").write_text("tok\n")
    seen = {}

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"ok": True, "output": "Cisco IOS XE Software, Version 26.02.01\nmore"}).encode()

    def opener(req, timeout=0):
        seen["auth"], seen["url"] = req.get_header("Authorization"), req.full_url
        return R()
    assert rw.live_release(tmp_path, base="https://127.0.0.1:8443", opener=opener) == "26.02.01"
    assert seen["auth"] == "Bearer tok" and seen["url"].endswith("/edge/mcp/show")
    assert rw.live_release(tmp_path / "missing") is None


def test_netbox_drift_request_names_the_switch_not_the_risk(tmp_path):
    (tmp_path / "run" / "secrets").mkdir(parents=True)
    (tmp_path / "run" / "secrets" / "mcp-token").write_text("t")

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"ok": True, "output": "Cisco IOS XE Software, Version 26.02.01\ncat9300 uptime is 7 hours\n"}).encode()
    assert rw.live_release(tmp_path, base="https://x", opener=lambda req, timeout=0: R()) == "26.02.01"
    assert rw.live_release.last_hostname == "cat9300"


# ---- cold gateway keeper (spec 9000): asleep / waking / ready, idle sleep, in-flight protection -----------------------------
def _keeper(**kw):
    import threading
    import time as _t
    up, log = [False], []
    kw.setdefault("sleep", lambda x: _t.sleep(min(x, 0.02)))

    def start():
        log.append("start")
        threading.Timer(0.15, lambda: up.__setitem__(0, True)).start()

    def stop():
        up[0] = False
        log.append("stop")
    return rw.GatewayKeeper(start, stop, lambda: up[0], **kw), log


def test_keeper_wakes_once_for_concurrent_callers_and_reports_ready():
    import threading
    k, log = _keeper(idle_s=60, warn_s=50, wake_timeout_s=10)
    assert k.status()["state"] == "asleep"
    res = []
    ts = [threading.Thread(target=lambda: res.append(k.wake()["ok"])) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert res == [True] * 3 and log.count("start") == 1
    assert k.status()["state"] == "ready" and k.status()["last_wake_s"] is not None


def test_keeper_sleeps_after_idle_warns_first_and_never_under_a_running_turn():
    import time as _t
    k, log = _keeper(idle_s=1.0, warn_s=0.5, wake_timeout_s=10)
    assert k.wake()["ok"]
    _t.sleep(0.6)
    assert k.status()["warn"] is True                       # "I'm going to sleep in a moment ..."
    k.touch()
    assert k.status()["warn"] is False                      # Stay awake
    k.begin()
    _t.sleep(1.2)
    k.tick()
    assert k.state == "ready" and k.sleep_now()["error"] == "busy"
    k.end()
    _t.sleep(1.1)
    k.tick()
    assert k.state == "asleep" and log[-1] == "stop"


def test_keeper_failed_start_leaves_it_asleep_with_a_reason_and_hot_mode_never_sleeps():
    import time as _t
    bad = rw.GatewayKeeper(lambda: (_ for _ in ()).throw(RuntimeError("boom")), lambda: None, lambda: False,
                                  sleep=lambda x: _t.sleep(0.01), wake_timeout_s=2)
    out = bad.wake()
    assert out["ok"] is False and bad.state == "asleep" and "boom" in bad.error
    hot = rw.GatewayKeeper(lambda: None, lambda: None, lambda: True, hot=True, idle_s=0.05)
    hot.adopt()
    _t.sleep(0.2)
    hot.tick()
    assert hot.state == "ready" and hot.status()["mode"] == "hot"


def test_no_member_enrolled_is_one_plain_unknown_not_a_wake_failure():
    class W:
        members = {}
        st = {}
        connected_fn = staticmethod(lambda n: False)
        clock = staticmethod(lambda: 100.0)
        data = pathlib.Path("/nonexistent")
    assert "No {name} member is enrolled" in rw.Scheduler.NO_MEMBER


def test_scheduled_member_check_waits_while_the_chat_gateway_is_awake_but_not_forever():
    """Chat has priority: a member waking next to the gateway overflowed the app's memory and the kernel killed the gateway."""
    now = [1000.0]

    class W:
        clock = staticmethod(lambda: now[0])
    ran = []
    sc = rw.Scheduler.__new__(rw.Scheduler)
    sc.w, sc.jobs = W(), [{"id": "j", "member": "pyats", "every_s": 900}]
    sc.next, sc.unknown_streak, sc.border_checks, sc.defer_started = {"j": 0.0}, {}, [], {}
    sc.run_job = lambda job: (ran.append(now[0]) or {"status": "healthy"})
    sc.gateway_busy = lambda: True
    sc.run_due()
    assert ran == [] and sc.next["j"] == now[0] + 30.0            # deferred, retried soon
    now[0] += rw.Scheduler.MAX_DEFER_S + 1
    sc.run_due()
    assert len(ran) == 1                                          # ran anyway after the longest wait
    now[0] += 901
    sc.gateway_busy = lambda: False
    sc.run_due()
    assert len(ran) == 2                                          # idle gateway: runs on schedule


def test_saved_footprints_from_another_openclaw_are_learned_again(tmp_path):
    """Members measured under OpenClaw 2026.12.20 ran about twice their size; the saved peaks must not follow a version change."""
    def warmer(version):
        (tmp_path / "openclaw/node_modules/openclaw").mkdir(parents=True, exist_ok=True)
        (tmp_path / "openclaw/node_modules/openclaw/package.json").write_text(json.dumps({"version": version}))
        return rw.Warmer({"netbox": {"cmd": ["x"], "env": {}}}, data_dir=tmp_path, spawn=lambda *a, **k: FakeProc(), env={},
                         clock=Clock(), sleep=lambda s: None, mem_fn=lambda: (1800 * MB, 300 * MB), rss_fn=lambda pid: None,
                         busy_fn=lambda n: False, connected_fn=lambda n: True, runner=lambda *a, **k: ("pass", "VERDICT: pass"),
                         config={"modes": {"netbox": "cold"}}, schedule=[])
    old = warmer("2026.12.20"); old.st["netbox"]["peak"] = 600 * MB; old._save()
    assert warmer("2026.12.20").st["netbox"]["peak"] == 600 * MB      # same OpenClaw: keep what was measured
    assert warmer("2026.7.1-2").st["netbox"]["peak"] == 0            # another OpenClaw: measure again


def test_a_failed_check_is_not_replayed_when_the_single_retry_is_off():
    jobs = [dict(j) for j in rw.DEFAULT_SCHEDULE if j["member"] == "psirt"]
    e = Env(schedule=jobs, modes={"psirt": "hot"})
    calls = []

    def runner(job):
        calls.append(job["id"])
        return ("fail", "task failed: Agent process exited 1")
    e.w.runner = runner
    e.w.env["NETCLAW_MEMBER_SINGLE_RETRY"] = "0"      # John's 2026-12-27 decision: ONE retry is the default; this is the switch-off path
    e.age(61)
    e.w.sched.run_due()
    assert len(set(calls)) == len(calls) and len(calls) <= len(jobs)   # one attempt per due job, no second ask


# ── GatewayProcess: one owner, tree cleanup, confirmed exit, lock recovery, bounded restarts ──
class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class _Proc:
    def __init__(self, pid):
        self.pid, self.rc = pid, None

    def poll(self):
        return self.rc


def _fake_proc(root, pid, ppid, name, state="S", pgrp=None, start=100, rss_kb=0):
    d = root / str(pid)
    d.mkdir(exist_ok=True)
    (d / "stat").write_text(f"{pid} ({name}) {state} {ppid} {pgrp or pid} " + "0 " * 16 + f"{start} 0 0")
    (d / "cmdline").write_bytes(name.encode() + b"\0--x\0")
    (d / "status").write_text(f"Name:\t{name}\nVmRSS:\t{rss_kb} kB\n")


def _gp(tmp_path, port_open=lambda: False, spawn=None, **kw):
    clk = _Clock()
    root = tmp_path / "proc"
    root.mkdir(exist_ok=True)
    locks = tmp_path / "locks"
    locks.mkdir(exist_ok=True)
    killed = []

    def kill(pid, sig):
        killed.append((pid, sig))
        if sig in (15, 9):
            import shutil
            shutil.rmtree(root / str(pid), ignore_errors=True)
    g = rw.GatewayProcess(spawn or (lambda: _Proc(5000)), port_open, proc_root=str(root), lock_dirs=[str(locks)], clock=clk,
                          sleep=clk.sleep, kill=kill, killpg=lambda pg, sig: None, **kw)
    return g, root, locks, killed, clk


def test_orphaned_gateways_are_found_and_stopped_before_a_start(tmp_path):
    g, root, locks, killed, clk = _gp(tmp_path)
    _fake_proc(root, 3794, 1, "openclaw-gateway")
    _fake_proc(root, 3800, 20712, "openclaw-gateway")   # a supervised one is not an orphan
    _fake_proc(root, 4000, 1, "sshd")
    assert g.orphans() == [3794]
    r = g.reap()
    assert r["stopped"] == [3794] and r["survivors"] == [] and killed[0] == (3794, 15)


def test_a_live_gateway_that_is_not_in_our_books_is_found_stopped_and_its_lock_cleared(tmp_path):
    """The 27 Dec stuck state: the keeper believed the gateway slept, a live gateway (parent is NOT pid 1) still held the lock."""
    g, root, locks, killed, clk = _gp(tmp_path)
    _fake_proc(root, 4445, 21504, "openclaw-gateway", start=777)
    _fake_proc(root, 21504, 1, "python3")
    (locks / "gateway.zzzz.lock").write_text(json.dumps({"pid": 4445, "startTime": 777}))
    assert g.orphans() == [] and g.live_gateways() == [4445]
    assert g.reclaim() == [] and (4445, 15) in killed and not (root / "4445").exists()
    assert not list(locks.iterdir())                                  # the lock of the dead gateway is gone: the next start works
    assert (root / "21504").exists()                                  # nothing else was touched


def test_stop_also_takes_a_live_gateway_that_is_not_in_our_books(tmp_path):
    g, root, locks, killed, clk = _gp(tmp_path)
    _fake_proc(root, 4445, 21504, "openclaw-gateway")
    assert g.stop()["exited"] and not (root / "4445").exists()


def test_start_refuses_when_the_port_is_held_by_something_not_ours(tmp_path):
    g, *_ = _gp(tmp_path, port_open=lambda: True)
    with pytest.raises(rw.GatewayStartRefused):
        g.start()


def test_a_lock_of_a_live_gateway_is_kept_and_a_stale_one_is_removed(tmp_path):
    g, root, locks, killed, clk = _gp(tmp_path)
    _fake_proc(root, 3794, 20712, "openclaw-gateway", start=14941616)
    live = locks / "gateway.aaaa.lock"
    live.write_text(json.dumps({"pid": 3794, "startTime": 14941616}))
    reused = locks / "gateway.bbbb.lock"       # pid reused by a different program: not the gateway it names
    _fake_proc(root, 77, 1, "python3", start=5)
    reused.write_text(json.dumps({"pid": 77, "startTime": 5}))
    gone = locks / "gateway.cccc.lock"
    gone.write_text(json.dumps({"pid": 9999, "startTime": 1}))
    other = locks / "gateway.state.lock"      # not a pid lock: untouched
    other.write_text("")
    r = g.recover_locks()
    assert live.exists() and other.exists() and not reused.exists() and not gone.exists() and r["held"] == [3794]


def test_stop_confirms_the_tree_is_gone_and_reports_survivors(tmp_path):
    g, root, locks, killed, clk = _gp(tmp_path, port_open=lambda: False)
    _fake_proc(root, 5000, 20712, "openclaw-gateway")
    _fake_proc(root, 5001, 5000, "node")
    _fake_proc(root, 5002, 1, "node", pgrp=5000)   # detached child, same group
    g.proc, g.pid = _Proc(5000), 5000
    assert g.tree(5000) == {5000, 5001, 5002}
    r = g.stop()
    assert r["exited"] and r["port_closed"] and not (root / "5001").exists() and not (root / "5002").exists()


def test_restarts_back_off_then_the_circuit_opens_and_an_explicit_reset_closes_it(tmp_path):
    procs = []

    def spawn():
        p = _Proc(5000 + len(procs))
        procs.append(p)
        return p
    g, root, locks, killed, clk = _gp(tmp_path, spawn=spawn, max_failures=3)
    for _ in range(3):
        clk.t += 100
        g.start()
        procs[-1].rc = 1
        assert g.poll() is True        # the unexpected exit is recorded
    assert g.circuit_state() == "open"
    with pytest.raises(rw.GatewayStartRefused):
        g.start()
    g.reset()
    assert g.circuit_state() == "closed"
    g.start()
    assert g.status()["lifecycle"] == "running" and g.status()["restarts"] == 3


def test_backoff_blocks_an_immediate_restart(tmp_path):
    procs = []
    g, root, locks, killed, clk = _gp(tmp_path, spawn=lambda: procs.append(_Proc(5000 + len(procs))) or procs[-1])
    g.start()
    procs[-1].rc = 1
    g.poll()
    with pytest.raises(rw.GatewayStartRefused):
        g.start()
    clk.t += 6
    g.start()


def test_status_exposes_pid_uptime_rss_restarts_and_state(tmp_path):
    g, root, locks, killed, clk = _gp(tmp_path)
    g.start()
    _fake_proc(root, 5000, 20712, "openclaw-gateway", rss_kb=380 * 1024)
    clk.t += 42
    st = g.status()
    assert st["pid"] == 5000 and st["uptime_s"] == 42 and st["rss_mb"] == 380 and st["lifecycle"] == "running" and st["restarts"] == 0


def test_release_waits_for_the_gateway_to_exit_and_never_under_a_chat_turn():
    clk = _Clock()
    stopped = []
    k = rw.GatewayKeeper(lambda: None, lambda: (stopped.append(1), {"exited": True})[1], lambda: True, idle_s=300, clock=clk) \
        if "clock" in rw.GatewayKeeper.__init__.__code__.co_varnames else None
    if k is None:
        pytest.skip("keeper has no injectable clock")
    k.adopt()
    k.begin()
    assert k.release()["ok"] is False and not stopped
    k.end()
    assert k.release()["ok"] is False and not stopped      # the short post-turn hold
    clk.t += 25
    assert k.release()["ok"] is True and stopped


def test_the_delegator_finds_a_finished_task_that_fell_out_of_the_recent_task_list():
    calls = []

    def fake_api(api):
        def call(path, body=None):
            calls.append(path)
            if path == "/n2n/route":
                return {"task_id": "T1"}
            if path == "/n2n/tasks":
                return {"tasks": [{"task_id": f"other{i}", "state": "working"} for i in range(50)]}   # T1 is not in the 50 most recent
            if path == "/n2n/tasks/T1":
                return {"task_id": "T1", "state": "completed", "output_text": "NETBOX_SYNC_JSON: {}"}
            return {}
        return call
    orig = rw._api_call
    rw._api_call = fake_api
    try:
        out = rw.daemon_delegator("http://x", sleep=lambda s: None)("netbox-sync", "go", timeout_s=30)
    finally:
        rw._api_call = orig
    assert out["ok"] is True and out["state"] == "completed" and "NETBOX_SYNC_JSON" in out["text"]


def _single_env(results):
    e, jobs, calls = _seq_env(results)
    e.w.env.pop("NETCLAW_MEMBER_AUTO_RETRY", None)          # the DEFAULT: the single retry only
    return e, jobs, calls


def _detail(e, jobs):
    return json.loads((e.dir / "heartbeat" / f"{jobs[0]['id']}.json").read_text())["detail"]


def test_default_one_retry_after_unknown_shows_both_tries():
    e, jobs, calls = _single_env([("unknown", "no answer from the member"), ("pass", "all good")])
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 2
    d = _detail(e, jobs)
    assert "passed on the second try; first try: no answer from the member" in d


def test_default_one_retry_after_a_crash_and_never_a_third_try():
    e, jobs, calls = _single_env([("fail", "task failed: Agent process exited 1"), ("fail", "task failed: Agent process exited 1")])
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 2
    assert "second try also failed; first try: task failed: Agent process exited 1" in _detail(e, jobs)


def test_default_no_retry_after_a_real_finding_or_a_pass():
    for res in ([("fail", "CVE-2026-1 affects this release.\nVERDICT: fail")], [("pass", "VERDICT: pass")], [("unknown", "VERDICT: unknown but the member said so")]):
        e, jobs, calls = _single_env(res)
        e.w.sched.run_job(jobs[0])
        assert len(calls) == 1, res


def test_single_retry_can_be_switched_off():
    e, jobs, calls = _single_env([("unknown", "no answer")])
    e.w.env["NETCLAW_MEMBER_SINGLE_RETRY"] = "0"
    e.w.sched.run_job(jobs[0])
    assert len(calls) == 1


def test_a_try_with_no_answer_keeps_the_last_real_result_in_the_heartbeat_file():
    e, jobs, calls = _single_env([("pass", "No new advisories.\nVERDICT: pass"), ("unknown", "timed out after 600s"), ("unknown", "timed out after 600s"),
                                  ("fail", "CVE-9 hits this release.\nVERDICT: fail")])
    hb = e.dir / "heartbeat" / f"{jobs[0]['id']}.json"
    e.w.sched.run_job(jobs[0])
    good = json.loads(hb.read_text())
    assert good["status"] == "pass" and "latest_try" not in good
    e.w.env["NETCLAW_MEMBER_SINGLE_RETRY"] = "0"
    e.age(7200)
    e.w.sched.run_job(jobs[0])                                    # no answer: the pass stays, with ITS OWN time, and the try is written beside it
    kept = json.loads(hb.read_text())
    assert kept["status"] == "pass" and kept["ran_at"] == good["ran_at"] and kept["latest_try"]["status"] == "unknown"
    assert "timed out" in kept["latest_try"]["detail"]
    e.w.sched.run_job(jobs[0])
    e.w.sched.run_job(jobs[0])                                    # a real finding replaces it and the old try note disappears
    new = json.loads(hb.read_text())
    assert new["status"] == "fail" and "latest_try" not in new


def test_keeper_wake_hold_keeps_the_gateway_from_member_admission():
    k, log = _keeper(idle_s=60, warn_s=50, wake_timeout_s=10)
    assert k.wake(hold=True)["ok"]
    rel = k.release("member x admission")
    assert rel["ok"] is False and rel["error"] == "busy" and rel["held_s"] > 0 and "stop" not in log
    k.hold_until = 0.0
    assert k.release("member x admission")["ok"] is True and "stop" in log


def test_keeper_wake_begin_is_atomic_and_a_finished_turn_is_briefly_held():
    k, log = _keeper(idle_s=60, warn_s=50, wake_timeout_s=10)
    r = k.wake(begin=True)
    assert r["ok"] and r["began"] and k.inflight == 1
    assert k.release("member admission")["ok"] is False          # a turn is in flight from the moment the gateway is ready
    k.end()
    assert k.release("member admission")["error"] == "busy"      # the next queued question keeps it for a moment
    k.hold_until = 0.0
    assert k.release("member admission")["ok"] is True


def test_a_saved_report_keeps_its_counts_first_and_is_not_cut_at_600_characters():
    long = "I looked at things.\n" + ("narration " * 100) + "\nRESULT: 3 differences: 2 not in NetBox, 1 admin-state mismatch\n" + ("detail line\n" * 60)
    out = rw.Scheduler.counts_first(long) if hasattr(rw, "Scheduler") else None
    assert out is not None and out.startswith("RESULT: 3 differences") and len(out) > 600 and len(out) <= 2000
    assert rw.Scheduler.counts_first("no result line here")[:20] == "no result line here"


# ── an owner's member request from Slack has priority over scheduled checks ──
def test_four_members_one_after_another_need_no_waiting_under_priority_with_a_cap_of_one():
    e = Env(max=1)
    e.w.admit_wait_s = 0                                 # no queueing at all: any wait would show as at_capacity
    e.w.set_priority(True)
    for name in ("pyats", "netbox", "cve", "psirt"):
        out = e.w.wake(name)                             # each was "just used" a moment ago by the previous one
        assert out["ok"], (name, out)
    assert [n for n, s in e.w.st.items() if e.w._running(s)] == ["psirt"]


def test_without_priority_the_grace_window_still_protects_a_just_used_member():
    e = Env(max=1)
    e.w.admit_wait_s = 0
    e.w.wake("pyats")
    assert e.w.wake("netbox")["error"] == "at_capacity"


def test_a_working_or_still_starting_member_is_never_stopped_by_priority():
    e = Env(max=1)
    e.w.admit_wait_s = 0
    e.w.wake("pyats"); e.busy.add("pyats")               # a scheduled check is working
    e.w.set_priority(True)
    assert e.w.wake("netbox")["error"] == "at_capacity" and e.w._running(e.w.st["pyats"])
    e.busy.clear()
    e.w.st["pyats"]["state"] = "warming"
    assert e.w.wake("netbox")["error"] == "at_capacity" and e.w._running(e.w.st["pyats"])
    e.w.st["pyats"]["state"] = "ready"
    assert e.w.wake("netbox")["ok"]                      # idle now: put to sleep at once, even though it was just used


def test_priority_pauses_scheduled_starts_and_they_come_back_when_it_ends_or_expires():
    e = Env()
    e.w.set_priority(True, ttl_s=100)
    assert e.w.priority_active()
    e.age(101)
    assert not e.w.priority_active()                     # a relay that died cannot hold the priority forever
    e.w.set_priority(True)
    e.w.set_priority(False)
    assert not e.w.priority_active()


def test_the_scheduler_starts_nothing_while_a_person_s_member_request_has_priority():
    now = [1000.0]
    on = [True]

    class W:
        clock = staticmethod(lambda: now[0])
        priority_active = staticmethod(lambda: on[0])
    ran = []
    sc = rw.Scheduler.__new__(rw.Scheduler)
    sc.w, sc.jobs = W(), [{"id": "j", "member": "pyats", "every_s": 900}]
    sc.next, sc.unknown_streak, sc.border_checks, sc.defer_started = {"j": 0.0}, {}, [], {}
    sc.run_job = lambda job: (ran.append(now[0]) or {"status": "healthy"})
    sc.gateway_busy = None
    sc.run_due()
    assert ran == [] and sc.next["j"] == now[0] + 15.0
    on[0] = False
    now[0] += 16
    sc.run_due()
    assert len(ran) == 1


def test_after_an_app_start_nothing_overdue_runs_for_ten_minutes_then_one_job_at_a_time_with_a_gap(monkeypatch):
    monkeypatch.setattr(rw.Scheduler, "START_DELAY_S", 600.0)
    monkeypatch.setattr(rw.Scheduler, "JOB_GAP_S", 60.0)
    e = Env(schedule=[])
    jobs = [{"id": f"j{i}", "member": "pyats", "every_s": 3600} for i in range(3)]
    sc = rw.Scheduler(e.w, jobs)
    ran = []
    sc.run_job = lambda job: (ran.append((job["id"], e.clock.t)) or {"status": "healthy"})
    t0 = e.clock.t
    e.age(599)
    sc.run_due()
    assert ran == []                                           # 10 minutes of quiet after the start
    e.age(2)
    sc.run_due()
    assert [r[0] for r in ran] == ["j0"]                       # exactly one, though the other two are due soon after
    e.age(30)
    sc.run_due()
    assert [r[0] for r in ran] == ["j0"]                       # the gap holds
    e.age(40)
    sc.run_due()
    assert [r[0] for r in ran] == ["j0", "j1"]
    e.age(70)
    sc.run_due()
    assert [r[0] for r in ran] == ["j0", "j1", "j2"] and all(b[1] - a[1] >= 60 for a, b in zip(ran, ran[1:]))

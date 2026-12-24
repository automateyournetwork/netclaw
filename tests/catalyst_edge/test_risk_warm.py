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
def test_members_status_and_member_results_round_trip_through_capabilities_reader():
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
    assert s["status"] in ("fail", "unknown") and "retried once" in json.loads(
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

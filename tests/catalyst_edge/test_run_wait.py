"""Delegator.run_wait: one job, waited on, busy answers retried, live state changing meanwhile cannot start a second job."""
import threading
import time

import member_delegate as md

ENV = {}


def deleg(router, **kw):
    return md.Delegator(ENV, router=router, wait_s=0.2, timeout_s=5, **kw)


GOOD = {"ok": True, "member": "psirt", "task_id": "t", "text": "RESULT: none\nVERDICT: pass"}
CTX = {"release": lambda: "26.02.01"}


def test_a_busy_answer_after_pending_is_retried_and_then_runs(monkeypatch):
    calls = []

    def router(req, timeout):
        calls.append(1)
        time.sleep(0.3)                                  # longer than the short wait: the old code answered "pending" here
        return {"ok": False, "code": "at_capacity", "message": "busy"} if len(calls) < 3 else GOOD
    d = deleg(router)
    told = []
    out = d.run_wait("psirt", "check", CTX, {"at_capacity"}, 30.0, 5.0, lambda: told.append(1), sleep=lambda s: None)
    assert out["state"] == "ran" and out["res"]["ok"] and len(calls) == 3 and told == [1]      # asked again twice, told the person once


def test_a_failed_job_with_a_last_good_result_is_still_seen_as_failed():
    n = {"i": 0}

    def router(req, timeout):
        n["i"] += 1
        return GOOD if n["i"] == 1 else {"ok": False, "code": "member_error", "message": "x"}
    d = deleg(router)
    first = d.run_wait("psirt", "check", CTX, set(), 5.0, 5.0)
    assert first["state"] == "ran"
    second = d.run_wait("psirt", "check", CTX, set(), 5.0, 5.0)
    assert second["state"] == "failed" and second["raw"]["ok"] is False and second["res"]["ok"]        # the saved result comes back, the failure is not hidden


def test_live_switch_state_changing_between_start_and_end_starts_exactly_one_job():
    calls = []
    state = {"v": 1}

    def router(req, timeout):
        calls.append(req["input"])
        state["v"] += 1                                  # the switch changes while the member works
        time.sleep(0.4)
        return {"ok": True, "member": "netbox", "task_id": "t", "text": "RESULT: ok\nVERDICT: pass"}
    d = deleg(router)
    ctx = {"live_interfaces": lambda: {f"Gi1/0/{state['v']}": {"admin": "up"}}, "release": lambda: "26.02.01"}
    out = d.run_wait("netbox", "drift", ctx, set(), 5.0, 5.0)
    assert out["state"] == "ran" and len(calls) == 1


def test_a_member_that_fails_for_good_is_reported_at_once_not_after_the_limit():
    d = deleg(lambda req, timeout: {"ok": False, "code": "member_error", "message": "boom"})
    t0 = time.time()
    out = d.run_wait("psirt", "check", CTX, {"at_capacity"}, 300.0, 300.0)
    assert out["state"] == "failed" and time.time() - t0 < 3


def test_busy_forever_gives_up_after_the_busy_window_with_the_saved_result():
    d = deleg(lambda req, timeout: {"ok": False, "code": "at_capacity", "message": "busy"})
    now = {"t": 0.0}
    d.clock = lambda: now["t"]
    out = d.run_wait("psirt", "check", CTX, {"at_capacity"}, 25.0, 5.0, sleep=lambda s: now.__setitem__("t", now["t"] + s))
    assert out["state"] == "busy" and out["raw"]["code"] == "at_capacity"


def test_it_joins_a_job_the_dashboard_already_started():
    gate = threading.Event()
    calls = []

    def router(req, timeout):
        calls.append(1)
        gate.wait(3)
        return GOOD
    d = deleg(router)
    first = {}
    t = threading.Thread(target=lambda: first.update(d.run("psirt", "check", {}, CTX, True)))
    t.start()
    time.sleep(0.1)
    threading.Timer(0.3, gate.set).start()
    out = d.run_wait("psirt", "check", CTX, set(), 5.0, 5.0)
    t.join()
    assert out["state"] == "ran" and len(calls) == 1                                          # waited for the running job, no second one


def test_a_member_that_exits_during_its_start_gets_two_retries_then_an_honest_failure_not_thirty():
    calls = []

    def router(req, timeout):
        calls.append(1)
        return {"ok": False, "code": "member_exited", "message": "gone"}
    d = deleg(router)
    out = d.run_wait("psirt", "check", CTX, {"at_capacity"}, 300.0, 5.0, sleep=lambda s: None, retry_codes=("member_exited",), retry_max=2)
    assert out["state"] == "failed" and out["raw"]["code"] == "member_exited" and len(calls) == 3        # first try + two retries


def test_a_retried_start_that_then_works_is_a_normal_run():
    seq = iter([{"ok": False, "code": "member_exited", "message": "gone"}, GOOD])
    d = deleg(lambda req, timeout: next(seq))
    out = d.run_wait("psirt", "check", CTX, set(), 300.0, 5.0, sleep=lambda s: None, retry_codes=("member_exited",), retry_max=2)
    assert out["state"] == "ran"

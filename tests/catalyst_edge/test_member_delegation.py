"""Owner rule: the Border is a Border. CVE / PSIRT / NetBox / pyATS work is done by the member that dialed in, delegated by the
Border (warmer -> RiskRouter -> member). Nothing here touches a network, a device or a real member."""
import ast
import json
import pathlib
import threading
import time

import pytest
import member_delegate as md
import sys
import tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge"))
import risk_warm as rw  # noqa: E402
from test_edge_app import make, login, FakeRouter, delegating
from test_risk_warm import Env

APP = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"
BORDER_FILES = ["edge_app.py", "edge_app_main.py", "edge_boot.py", "edge_ready.py", "member_delegate.py", "capabilities.py", "security_checks.py", "runtime.py", "members.py",
                "chat_app.py", "chat_gateway.py", "chat_store.py", "netbox_sync.py"]
CHEATERS = {"cve_check", "cve_report", "psirt_check", "psirt_report", "netbox_device", "netbox_drift", "pyats_call", "pyats_health",
            "run_aetest", "psirt", "pyats_engine"}


# ---- the Border does not do member work ----------------------------------------------------------------------------------
@pytest.mark.parametrize("name", BORDER_FILES)
def test_border_code_never_imports_or_calls_in_process_member_helpers(name):
    tree = ast.parse((APP / name).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not {a.name for a in node.names} & {"psirt", "pyats_engine"}, (name, "imports a member-side module")
        if isinstance(node, ast.ImportFrom):
            assert node.module not in ("psirt", "pyats_engine"), (name, node.module)
            assert not ({a.name for a in node.names} & CHEATERS), (name, "imports a member helper")
        if isinstance(node, ast.Attribute):
            assert node.attr not in CHEATERS - {"psirt", "pyats_engine"}, (name, node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__" and node.args:
            assert getattr(node.args[0], "value", None) not in ("psirt", "pyats_engine"), name


@pytest.mark.parametrize("name", BORDER_FILES)
def test_border_code_holds_no_member_credentials_or_vulnerability_endpoints(name):
    text = (APP / name).read_text()
    for needle in ("NETBOX_TOKEN", "CISCO_PSIRT_OPENVULN", "CISCO_CLIENT", "NVD_API_KEY", "services.nvd.nist.gov", "apix.cisco.com",
                   "cisa.gov", "/api/dcim/", "netbox_create_object", "netbox_update_object", "netbox-crud", "guard_policy", "netbox_sync_member"):
        assert needle not in text, (name, needle)


def test_members_module_keeps_only_the_pure_parser():
    import members
    assert [n for n in dir(members) if not n.startswith("_") and callable(getattr(members, n)) and getattr(getattr(members, n), "__module__", "") == "members"] == []
    assert members.parse_version("Cisco IOS XE Software, Version 26.02.01\nModel Number : C9300-48P")["release"] == "26.02.01"
    assert not (APP / "psirt.py").exists()


def test_the_in_process_pyats_runner_is_gone_from_the_app_environment(tmp_path):
    """tests/run reaches no switch from the app: with a router that refuses, nothing falls back to built-in checks."""
    c, rt = make(tmp_path, {"op": 15})
    login(c, "op")
    delegating(rt, FakeRouter(ok=False, stage="warmer", code="warmer_unreachable", message="the RISK member supervisor is not reachable"))
    rt.device = lambda: (_ for _ in ()).throw(AssertionError("the Border app must not read the switch for member work"))
    r = c.post("/edge/api/tests", json={"tests": ["cpu"]}).json()
    assert r["ok"] is False and r["code"] == "warmer_unreachable" and "results" not in r


# ---- delegation behaviour --------------------------------------------------------------------------------------------------
def test_every_dashboard_action_has_a_member_capability():
    caps = {k: v[0] for k, v in md.SPECS.items()}
    assert caps[("cve", "check")] == "nvd-cve" and caps[("psirt", "check")] == "cisco-psirt-advisories"
    assert caps[("netbox", "drift")] == "netbox-reconcile" and caps[("pyats", "tests")] == "pyats-edge-aetest"
    assert md.VERDICT_ASK == rw.VERDICT_ASK


def test_the_members_answer_is_relayed_unchanged_with_a_status():
    d = md.Delegator({}, router=FakeRouter(text="2 advisories, 1 High.\nVERDICT: warn"), wait_s=5)
    r = d.run("psirt", "check", {"release": "17.15.1"}, {})
    assert r["text"] == "2 advisories, 1 High.\nVERDICT: warn" and r["status"] == "attention" and r["raw_verdict"] == "warn"
    assert r["verdict"] == "2 advisories, 1 High."


def test_no_verdict_is_unknown_never_healthy():
    r = md.Delegator({}, router=FakeRouter(text="looks fine"), wait_s=5).run("cve", "check", {"release": "1.1.1"}, {})
    assert r["ok"] and r["status"] == "unknown" and "no VERDICT" in r["message"]


@pytest.mark.parametrize("reply, code", [
    ({"stage": "warmer", "code": "warmer_unreachable", "message": "supervisor down"}, "warmer_unreachable"),
    ({"stage": "wake", "code": "wake_timeout", "message": "member cve could not be started: wake_timeout; the member authenticated but the Border will not route to it; skill nvd-cve not loadable on the member (missing_requirements; missing env: NVD_MCP_SCRIPT)"}, "wake_timeout"),
    ({"stage": "route", "code": "route_refused", "message": "route refused: no eligible member"}, "route_refused"),
    ({"stage": "task", "code": "task_timeout", "message": "task t did not finish within 300s"}, "task_timeout"),
    ({"stage": "task", "code": "task_failed", "message": "task failed: backend down"}, "task_failed"),
])
def test_clear_errors_carry_stage_code_and_the_borders_reason(reply, code):
    r = md.Delegator({}, router=FakeRouter(ok=False, **reply), wait_s=5).run("cve", "check", {"release": "1.1.1"}, {})
    assert r["ok"] is False and r["code"] == code and r["stage"] == reply["stage"] and r["message"] == reply["message"]


def test_a_cold_member_waking_answers_pending_then_the_same_job_completes():
    gate, started = threading.Event(), threading.Event()
    calls = []

    def slow(req, timeout):
        calls.append(req)
        started.set()
        gate.wait(5)
        return {"ok": True, "text": "VERDICT: pass", "task_id": "t9"}
    d = md.Delegator({}, router=slow, wait_s=0.05)
    first = d.run("cve", "check", {"release": "1.1.1"}, {})
    assert first["pending"] is True and first["code"] == "member_working" and "waking up or working" in first["message"]
    again = d.run("cve", "check", {"release": "1.1.1"}, {})
    assert again["pending"] is True and len(calls) == 1          # no second delegation while one is in flight
    gate.set()
    d.wait_s = 5
    done = d.run("cve", "check", {"release": "1.1.1"}, {})
    assert done["ok"] and done["status"] == "healthy" and len(calls) == 1


def test_successful_results_are_cached_and_force_asks_the_member_again():
    router = FakeRouter()
    d = md.Delegator({}, router=router, wait_s=5)
    d.run("cve", "check", {"release": "1.1.1"}, {})
    assert d.run("cve", "check", {"release": "1.1.1"}, {})["cached"] is True and len(router.calls) == 1
    d.run("cve", "check", {"release": "1.1.1"}, {}, force=True)
    assert len(router.calls) == 2


def test_errors_are_not_retried_by_every_refresh():
    router = FakeRouter(ok=False, stage="route", code="route_refused", message="no")
    d = md.Delegator({}, router=router, wait_s=5)
    d.run("cve", "check", {"release": "1.1.1"}, {})
    d.run("cve", "check", {"release": "1.1.1"}, {})
    assert len(router.calls) == 1


def test_a_fresh_scheduled_result_answers_without_a_new_run(tmp_path):
    (tmp_path / "heartbeat").mkdir()
    (tmp_path / "heartbeat" / "psirt.json").write_text(json.dumps(
        {"check": "psirt", "member": "psirt", "ran_at": time.time() - 60, "status": "warn", "detail": "3 advisories.\nVERDICT: warn"}))
    router = FakeRouter()
    d = md.Delegator({"NETCLAW_EDGE_DATA": str(tmp_path)}, router=router, wait_s=5)
    r = d.run("psirt", "check", {}, {"release": lambda: "17.15.1"})
    assert r["source"].startswith("member") and r["status"] == "attention" and r["cached"] and not router.calls
    assert d.run("psirt", "check", {}, {"release": lambda: "17.15.1"}, force=True)["cached"] is False and len(router.calls) == 1


def test_pyats_commands_are_read_only_and_tests_results_are_parsed_not_guessed():
    d = md.Delegator({}, router=FakeRouter(), wait_s=5)
    assert d.run("pyats", "parse", {"command": "configure terminal"}, {})["code"] == "bad_request"
    ok = {"cpu": {"status": "pass", "detail": "3%"}, "ntp": {"status": "warn", "detail": "unsynced"}}
    r = md.Delegator({}, router=FakeRouter(text="x\nRESULTS_JSON: " + json.dumps({"ok": True, "results": ok}) + "\nVERDICT: warn"),
                     wait_s=5).run("pyats", "tests", {}, {})
    assert r["results"] == ok and r["engine"] == md.ENGINE_PYATS_MEMBER == "pyATS AEtest (member)"
    r = md.Delegator({}, router=FakeRouter(text="no structured block\nVERDICT: pass"), wait_s=5).run("pyats", "tests", {}, {})
    assert r["results"] == {} and "RESULTS_JSON" in r["note"]


def test_drift_request_carries_the_borders_own_live_state_not_credentials():
    router = FakeRouter()
    md.Delegator({}, router=router, wait_s=5).run("netbox", "drift", {"name": "cat9300"},
                                                  {"live_interfaces": lambda: {"Gi1/0/1": {"admin": "if-state-up"}, "Gi1/0/2": {"admin": "if-state-down"}}})
    text = router.calls[0]["input"]
    assert '"Gi1/0/1": "up"' in text and '"Gi1/0/2": "down"' in text and "Do not change NetBox" in text


# ---- the warmer side: wake + route + poll, and the Border's reason when a member is unusable ---------------------------------
class FakeDelegator:
    def __init__(self, out):
        self.out, self.calls = out, []

    def __call__(self, capability, text, timeout):
        self.calls.append((capability, text, timeout))
        return self.out


def test_warmer_delegate_wakes_a_cold_member_then_routes_and_returns_the_text():
    e = Env()
    e.w.delegator = FakeDelegator({"ok": True, "stage": "task", "task_id": "t1", "state": "completed", "text": "answer VERDICT: pass"})
    out = e.w.delegate("cve", "nvd-cve", "look up", 30)
    assert out["ok"] and out["text"] == "answer VERDICT: pass" and out["member"] == "cve" and out["capability"] == "nvd-cve"
    assert e.w._running(e.w.st["cve"]) and e.w.delegator.calls[0][:2] == ("nvd-cve", "look up")


def test_warmer_delegate_reports_a_wake_failure_with_the_borders_reason():
    e = Env(auto_connect=False, wake_timeout_s=5)
    e.w.delegator = FakeDelegator({"ok": True})
    e.w.diagnose_fn = lambda n: {"live": True, "unroutable": ["nvd-cve"], "text": "the member authenticated but the Border will not route to it; skill nvd-cve not loadable on the member (missing_requirements; missing env: NVD_MCP_SCRIPT)"}
    out = e.w.delegate("cve", "nvd-cve", "x", 5)
    assert out["ok"] is False and out["stage"] == "wake" and out["code"] == "wake_timeout" and "NVD_MCP_SCRIPT" in out["message"]
    assert not e.w.delegator.calls
    assert "authenticated but the Border will not route" in e.w.st["cve"]["last_error"]    # the status error says why, not a bare timeout


def test_warmer_delegate_adds_the_reason_to_a_refused_route_and_handles_unknowns():
    e = Env()
    e.w.delegator = FakeDelegator({"ok": False, "stage": "route", "code": "route_refused", "message": "route refused: nothing eligible"})
    e.w.diagnose_fn = lambda n: {"live": True, "unroutable": ["netbox-reconcile"], "text": "skill netbox-reconcile not loadable on the member (missing_requirements; missing env: PYATS_TESTBED_PATH)"}
    out = e.w.delegate("netbox", "netbox-reconcile", "x", 5)
    assert out["stage"] == "route" and "route refused" in out["message"] and "PYATS_TESTBED_PATH" in out["message"]
    assert e.w.delegate("nope", "x", "y")["code"] == "unknown_member"
    e.w.delegator = None
    assert e.w.delegate("cve", "nvd-cve", "x")["code"] == "no_delegator"


def test_start_timeout_in_tick_names_the_border_reason():
    e = Env(auto_connect=False, wake_timeout_s=10)
    e.w.diagnose_fn = lambda n: {"live": False, "unroutable": [], "text": "not connected to the Border (member state active, 0 auth failure(s))"}
    e.w._spawn("pyats")
    e.age(30)
    e.w.tick()
    assert e.w.st["pyats"]["last_error"].startswith("start_timeout: not connected to the Border in time; not connected to the Border (member state active")


def test_scheduled_route_refusal_carries_the_reason():
    e = Env(schedule=[{"id": "cve", "member": "cve", "capability": "nvd-cve", "every_s": 60, "input": "x"}])
    e.result = ("unknown", "route refused: no eligible member")
    e.w.diagnose_fn = lambda n: {"text": "skill nvd-cve not loadable on the member (missing_requirements; missing env: NVD_MCP_SCRIPT)"}
    entry = e.w.sched.run_job(e.w.sched.jobs[0])
    assert entry["status"] == "unknown" and "NVD_MCP_SCRIPT" in entry["detail"]


def test_socket_delegate_op():
    e = Env()
    e.w.delegator = FakeDelegator({"ok": True, "stage": "task", "task_id": "t1", "state": "completed", "text": "hi"})
    sock = pathlib.Path(tempfile.mkdtemp(prefix="s")) / "w.sock"
    server = rw.serve_socket(e.w, sock)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        out = md.warmer_call(sock, {"op": "delegate", "member": "psirt", "capability": "cisco-psirt-advisories", "input": "q", "timeout": 20})
        assert out["ok"] and out["text"] == "hi"
    finally:
        server.shutdown()
        server.server_close()
    assert md.warmer_call(sock, {"op": "delegate", "member": "psirt"})["code"] == "warmer_unreachable"


class _Resp:
    def __init__(self, obj): self.obj = obj
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return json.dumps(self.obj).encode()


def test_daemon_diagnose_reads_the_borders_member_health(monkeypatch):
    rows = {"members": [{"member_id": "r/cve", "state": "active", "auth_failures": 0, "live": True,
                         "health": {"inventory": {"unavailable_skills": [{"name": "nvd-cve", "reason": "missing_requirements",
                                                                          "missing": {"env": ["NVD_MCP_SCRIPT"]}}]}}},
                        {"member_id": "r/psirt", "state": "active", "auth_failures": 2, "live": False, "health": {}},
                        {"member_id": "r/netbox", "state": "active", "auth_failures": 0, "live": True, "health": {}}]}
    monkeypatch.setattr(rw.urllib.request, "urlopen", lambda *a, **k: _Resp(rows))
    f = rw.daemon_diagnose("http://x", lambda n: f"r/{n}")
    d = f("cve")
    assert d["live"] and d["unroutable"] == ["nvd-cve"] and "authenticated but the Border will not route" in d["text"]
    assert "missing env: NVD_MCP_SCRIPT" in d["text"]
    assert "not connected" in f("psirt")["text"] and "2 auth failure" in f("psirt")["text"]
    assert f("netbox")["text"] == "" and "no enrolled member" in f("ghost")["text"]


def test_daemon_delegator_routes_then_polls_the_task(monkeypatch):
    seen = []

    def api_call(path, body=None):
        seen.append((path, body))
        if path == "/n2n/route":
            return {"task_id": "T1"}
        return {"tasks": [{"task_id": "T1", "state": "completed", "progress": "done", "result_ref": "VERDICT: pass"}]}
    monkeypatch.setattr(rw, "_api_call", lambda api: api_call)
    out = rw.daemon_delegator("http://x", poll_s=0)("nvd-cve", "ask", 10)
    assert out == {"ok": True, "stage": "task", "task_id": "T1", "state": "completed", "text": "done VERDICT: pass"}
    assert seen[0] == ("/n2n/route", {"capability": "nvd-cve", "request_text": "ask"})
    monkeypatch.setattr(rw, "_api_call", lambda api: (lambda p, b=None: {"error": "no_member", "message": "nothing eligible"}))
    refused = rw.daemon_delegator("http://x")("x", "y")
    assert refused["ok"] is False and refused["stage"] == "route" and "nothing eligible" in refused["message"]


# ---- a try that gets no answer never replaces the last real result ---------------------------------------------------------------
def test_a_failed_try_keeps_the_last_real_result_with_its_own_time_and_says_so():
    class Seq:
        def __init__(self):
            self.n = 0

        def __call__(self, req, timeout):
            self.n += 1
            if self.n == 1:
                return {"ok": True, "text": "No exposure found.\nVERDICT: pass", "task_id": "t1"}
            return {"ok": False, "code": "delegation_error", "message": "model link down: timed out"}
    clock = [1000.0]
    d = md.Delegator({}, router=Seq(), wait_s=5, clock=lambda: clock[0])
    first = d.run("cve", "check", {"release": "1.1.1"}, {}, True)
    assert first["raw_verdict"] == "pass" and first["checked_at"] == 1000.0
    clock[0] = 5000.0
    second = d.run("cve", "check", {"release": "1.1.1"}, {}, True)
    assert second["ok"] is True and second["raw_verdict"] == "pass" and second["checked_at"] == 1000.0       # the OLD result, with its OWN time
    assert second["latest_try"]["at"] == 5000.0 and "timed out" in second["latest_try"]["reason"]
    assert md.Delegator({}, router=Seq(), wait_s=1).run("cve", "check", {"release": "9"}, {}, True)["ok"] is True   # a first-ever success is unaffected


def test_a_real_finding_always_replaces_the_older_result():
    texts = iter(["fine\nVERDICT: pass", "CVE-1 hits this release\nVERDICT: fail"])
    d = md.Delegator({}, router=lambda req, t: {"ok": True, "text": next(texts), "task_id": "x"}, wait_s=5)
    assert d.run("cve", "check", {"release": "1"}, {}, True)["raw_verdict"] == "pass"
    r = d.run("cve", "check", {"release": "1"}, {}, True)
    assert r["raw_verdict"] == "fail" and "latest_try" not in r

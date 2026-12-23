"""pyATS member (spec 9000): checks, AEtest engine wiring, fallback labelling. Runs WITHOUT pyATS installed."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "deploy/catalyst-edge/pyats_tests"), str(Path(__file__).parent)]
import checks            # noqa: E402  (pure stdlib; the AEtest script is not imported here)
import pyats_engine      # noqa: E402
import pyats_fixtures as fx   # noqa: E402


def run(cid, mapping, ctx=None):
    return checks.run_check(checks.BY_ID[cid], lambda c: mapping.get(c, ""), ctx or {})


# ---- checks ---------------------------------------------------------------
@pytest.mark.parametrize("cid", [c.id for c in checks.CHECKS if c.id != "reachability"])
def test_every_check_passes_on_healthy_output(cid):
    r = run(cid, fx.GOOD, {"feeds": fx.FEEDS})
    assert r["status"] == "pass" and r["detail"], (cid, r)


def test_cpu_memory_thresholds():
    assert run("cpu", {"show processes cpu | include CPU utilization": "five minutes: 91%"})["status"] == "fail"
    assert run("memory", {"show processes memory | include Processor Pool": "Processor Pool Total: 100 Used: 90 Free: 10"})["status"] == "fail"
    # second candidate command is used when the first answers nothing usable
    plat = {"show processes memory platform | include System memory": "System memory: 1000K total, 100K used, 900K free,"}
    assert run("memory", plat)["detail"].startswith("memory 10.0%")


def test_temperature_states():
    base = "show environment temperature"
    assert run("temperature", {base: "Temperature State: YELLOW"})["status"] == "warn"
    assert run("temperature", {base: "Temperature State: RED"})["status"] == "fail"
    table = "Switch Temperature Value Temperature State\n 1      35 Degree in Celsius  Green  46 Degree\n"
    assert run("temperature", {base: table})["status"] == "pass"


def test_ntp_crash_aaa_findings():
    assert run("ntp", {"show ntp status": "Clock is unsynchronized, stratum 16"})["status"] == "fail"
    assert run("ntp", {"show ntp status": "%NTP is not enabled."})["status"] == "warn"
    crash = "Directory of crashinfo:/\n    12  -rw-  9000  Dec 1 2026 10:00:00 +00:00  cat9k_core.2026.gz\n"
    r = run("crashfiles", {"dir crashinfo:": crash})
    assert r["status"] == "fail" and "cat9k_core" in r["detail"]
    assert run("crashfiles", {"dir crashinfo:": "No files in directory"})["status"] == "pass"
    cmd = "show running-config | include ^aaa (new-model|authentication login)"
    assert run("aaa", {cmd: ""})["status"] == "warn"
    assert run("aaa", {cmd: "aaa new-model"})["status"] == "warn"


def test_unreadable_output_is_warn_never_pass():
    r = run("cpu", {"show processes cpu | include CPU utilization": "% Invalid input detected"})
    assert r["status"] == "warn" and "could not read" in r["detail"]


def test_a_dead_session_fails_and_a_thrown_error_is_reported():
    assert checks.run_check(checks.BY_ID["cpu"], None, {})["status"] == "fail"
    def boom(c): raise TimeoutError("slow")
    assert checks.run_check(checks.BY_ID["cpu"], boom, {})["status"] == "warn"


def test_reachability_and_feeds():
    up = lambda h, p: True
    assert checks.run_check(checks.BY_ID["reachability"], None, {"host": "h", "tcp": up})["status"] == "pass"
    r = checks.run_check(checks.BY_ID["reachability"], None, {"host": "h", "tcp": lambda h, p: p == 22})
    assert r["status"] == "fail" and "443 closed" in r["detail"]
    assert checks.run_check(checks.BY_ID["feeds"], None, {})["status"] == "warn"
    bad = {"syslog": {"status": "stale"}}
    assert checks.run_check(checks.BY_ID["feeds"], None, {"feeds": bad})["status"] == "fail"


def test_only_show_and_dir_ever_reach_the_device():
    for bad in ("configure terminal", "show version | redirect flash:x", "reload", "copy run start", "write memory", "show run; reload"):
        with pytest.raises(PermissionError):
            checks.assert_read_only(bad)
    seen = []
    for c in checks.CHECKS:
        for cmd in c.commands:
            seen.append(checks.assert_read_only(cmd))
    assert seen


def test_catalog_marks_extras():
    ids = {c["id"]: c["engine"] for c in checks.CATALOG}
    assert ids["cpu"] == "both" and ids["ntp"] == "pyats"
    assert {c["id"] for c in pyats_engine.EXTRA_CATALOG} == {k for k, v in ids.items() if v == "pyats"}


# ---- engine wiring --------------------------------------------------------
class Feeds:
    def status(self):
        return {"syslog": {"status": "ok"}}


class Rt:
    feeds = Feeds()

    def __init__(self, env):
        self.env = env


def venv_env(tmp_path, with_creds=True):
    py = tmp_path / "venv/bin/python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n")
    env = {"NETCLAW_PYATS_VENV": str(tmp_path / "venv"), "NETCLAW_EDGE_DATA": str(tmp_path), "PATH": "/usr/bin"}
    if with_creds:
        env.update(C9K_HOST="192.0.2.10", C9K_USERNAME="svc", C9K_PASSWORD="s3cret-pw")
    return env


def builtin(rt, which):
    return {"cpu": {"status": "pass", "detail": "built-in"}}


def test_without_the_venv_the_builtin_engine_runs_and_is_labelled(tmp_path):
    rt = Rt({"NETCLAW_EDGE_DATA": str(tmp_path)})
    assert not pyats_engine.available(rt.env)
    engine, res, note = pyats_engine.run(rt, None, builtin)
    assert engine == "built-in read-only checks" and note is None and res["cpu"]["detail"] == "built-in"
    base = [{"id": "cpu", "title": "x"}]
    assert pyats_engine.catalog(rt.env, base) == base


def test_with_the_venv_aetest_runs_and_credentials_never_touch_disk(tmp_path):
    env = venv_env(tmp_path)
    captured = {}

    def fake_runner(cmd, cwd, env, **kw):
        captured.update(cmd=cmd, cwd=cwd, env=env)
        tb = Path(cmd[cmd.index("--testbed-file") + 1])
        text = tb.read_text()
        captured["testbed"] = text
        captured["ctx"] = Path(env["EDGE_CONTEXT_FILE"]).read_text()
        Path(env["EDGE_RESULTS_FILE"]).write_text(json.dumps({"ntp": {"status": "pass", "detail": "ok", "title": "NTP"}}))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    rt = Rt(env)
    assert pyats_engine.available(env)
    res = pyats_engine.run_aetest(rt, ["ntp"], runner=fake_runner)
    assert res["ntp"]["status"] == "pass"
    assert captured["cmd"][1:3] == ["-m", "pyats_tests.edge_checks"] and captured["cwd"].endswith("deploy/catalyst-edge")
    # the testbed carries references only; the account travels in the child's environment
    assert "s3cret-pw" not in captured["testbed"] and "svc" not in captured["testbed"] and "%ENV{C9K_PASSWORD}" in captured["testbed"]
    assert captured["env"]["C9K_PASSWORD"] == "s3cret-pw" and captured["env"]["EDGE_TESTS"] == "ntp"
    assert "s3cret-pw" not in captured["ctx"] and "192.0.2.10" in captured["ctx"]
    assert not Path(captured["cmd"][captured["cmd"].index("--testbed-file") + 1]).exists()   # temp dir removed
    assert len(pyats_engine.catalog(env, [{"id": "cpu", "title": "x"}])) == 1 + len(pyats_engine.EXTRA_CATALOG)


def test_aetest_failure_falls_back_with_an_honest_label(tmp_path, monkeypatch):
    env = venv_env(tmp_path)
    def broken(rt, which, runner=None):
        raise pyats_engine.EngineUnavailable("boom")
    monkeypatch.setattr(pyats_engine, "run_aetest", broken)
    engine, res, note = pyats_engine.run(Rt(env), None, builtin)
    assert engine == "built-in read-only checks" and "boom" in note and "pyATS AEtest" in note


def test_aetest_success_is_labelled_pyats(tmp_path, monkeypatch):
    env = venv_env(tmp_path)
    monkeypatch.setattr(pyats_engine, "run_aetest", lambda rt, which, runner=None: {"cpu": {"status": "pass", "detail": "d"}})
    assert pyats_engine.run(Rt(env), None, builtin)[0] == "pyATS AEtest"


def test_missing_credentials_and_timeouts_are_engine_errors(tmp_path):
    with pytest.raises(pyats_engine.EngineUnavailable, match="not set"):
        pyats_engine.run_aetest(Rt(venv_env(tmp_path, with_creds=False)), None)
    def slow(cmd, **kw): raise subprocess.TimeoutExpired(cmd, 1)
    with pytest.raises(pyats_engine.EngineUnavailable, match="exceeded"):
        pyats_engine.run_aetest(Rt(venv_env(tmp_path / "b")), None, runner=slow)
    def silent(cmd, **kw): return subprocess.CompletedProcess(cmd, 1, "", "Traceback\nSchemaError: bad ip")
    with pytest.raises(pyats_engine.EngineUnavailable, match="SchemaError"):
        pyats_engine.run_aetest(Rt(venv_env(tmp_path / "c")), None, runner=silent)


def test_the_dashboard_endpoint_reports_the_engine(tmp_path):
    from test_edge_app import make, login
    c, rt = make(tmp_path, {"op": 15})
    login(c, "op")
    r = c.post("/edge/api/tests", json={"tests": ["feeds"]}).json()
    assert r["engine"] == "built-in read-only checks" and "note" not in r


# ---- packaging and binding ------------------------------------------------
def test_requirements_stay_lean():
    lines = [l.split("#")[0].strip() for l in (ROOT / "deploy/catalyst-edge/requirements-pyats.txt").read_text().splitlines()]
    reqs = [l for l in lines if l]
    assert [r.split(">")[0] for r in reqs] == ["pyats", "unicon"]
    assert not any("genie" in r or "[" in r for r in reqs)


def test_skill_is_bound_to_the_pyats_profile():
    skill = ROOT / "workspace/skills/pyats-edge-aetest/SKILL.md"
    assert skill.read_text().startswith("---\nname: pyats-edge-aetest\n")
    # scripts/in2n-profiles.py binds the pyATS member by the `pyats-` prefix, and the installer catalog lists it
    assert '"prefixes": ["pyats-"]' in (ROOT / "scripts/in2n-profiles.py").read_text()
    assert "pyats-edge-aetest" in json.loads((ROOT / "config/components/catalog.json").read_text()).__str__()


def test_bootstrap_has_an_opt_in_lean_pyats_step():
    text = (ROOT / "deploy/catalyst-edge/risk_bootstrap.py").read_text()
    assert "def step_pyats" in text and "'--with-pyats'" in text and "requirements-pyats.txt" in text


# ---- optional: the real AEtest script against a fake device in a real pyATS venv --------------------
@pytest.mark.skipif(not os.environ.get("EDGE_TEST_PYATS_PYTHON"), reason="set EDGE_TEST_PYATS_PYTHON to a lean pyATS venv's python")
def test_aetest_collects_and_runs_against_a_fake_device(tmp_path):
    out = tmp_path / "res.json"
    r = subprocess.run([os.environ["EDGE_TEST_PYATS_PYTHON"], str(Path(__file__).parent / "pyats_fake_run.py"), str(out)],
                       capture_output=True, text=True, timeout=180, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    res = json.loads(out.read_text())
    assert set(res) == {c.id for c in checks.CHECKS} and all(v["status"] == "pass" for v in res.values())

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy/catalyst-edge"))
import risk_warm as rw  # noqa: E402


def _psirt():
    """psirt.py imports its own sibling `auth`; the Edge app has an unrelated auth.py, so load it with its own directory first."""
    here = str(ROOT / "mcp-servers/cisco-psirt-mcp")
    saved = sys.modules.pop("auth", None)
    sys.path.insert(0, here)
    try:
        spec = importlib.util.spec_from_file_location("psirt_under_test", ROOT / "mcp-servers/cisco-psirt-mcp/psirt.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(here)
        sys.modules.pop("auth", None)
        if saved is not None:
            sys.modules["auth"] = saved


def test_psirt_advisory_carries_first_fixed_releases():
    m = _psirt()
    a = m._advisory({"advisoryId": "cisco-sa-x", "advisoryTitle": "t", "sir": "High", "cvssBaseScore": "7.8", "cves": ["CVE-1"],
                     "firstFixed": ["17.9.5", "NA", "17.12.3", ""]})
    assert a["first_fixed"] == ["17.9.5", "17.12.3"]
    assert m._advisory({"advisoryId": "y", "firstFixed": "17.3.8"})["first_fixed"] == ["17.3.8"]
    assert m._advisory({"advisoryId": "z"})["first_fixed"] == []


def test_cve_check_evaluates_version_ranges_and_does_not_hide_unresolved_entries():
    job = next(j for j in rw.DEFAULT_SCHEDULE if j["id"] == "cve")["input"]
    for needle in ("cves_for_release", "open-ended", "REVIEW NEEDED", "must not hide unresolved"):
        assert needle in job, needle
    assert "Do not use warn" not in job


def test_security_check_does_not_judge_the_release_or_fail_on_missing_tools():
    job = next(j for j in rw.DEFAULT_SCHEDULE if j["id"] == "pyats-security")["input"]
    assert "Do NOT judge the software release" in job and "unknown, never as fail" in job


def test_netbox_device_name_follows_the_live_hostname_and_onboarding_refuses_a_wrong_lookup():
    sys.path.insert(0, str(ROOT / "mcp-servers/catalyst-edge-mcp"))
    import netbox_sync as nb
    names = {"v": "cat9300"}
    sync = nb.NetBoxSync(audit=None, delegate=None, live_read=lambda: "", engine=lambda: None, device_name=lambda: names["v"],
                         version_read=lambda: "cat9300 uptime is 2 days\nModel Number : C9300-48T\nSystem Serial Number : FJC1\n")
    assert sync.device_name == "cat9300"
    names["v"] = "other"
    assert sync.device_name == "other"


def test_border_is_told_jev_is_federated_not_local():
    import sys
    sys.path.insert(0, str(ROOT / "deploy/catalyst-edge"))
    import catclaw_files as cf
    kw = dict(edge_server=ROOT / "mcp-servers/catalyst-edge-mcp/server.py", n2n_server=ROOT / "mcp-servers/n2n-mcp/server.py",
              memory_server=ROOT / "mcp-servers/memory-mcp/memory_mcp_server.py", rfc_registered=True, members=["pyats"],
              specs_file=ROOT / "mcp-servers/catalyst-edge-mcp/member_delegate.py", skills=["edge-overview"], member_servers={"pyats": ["pyats-mcp"]})
    with_jev = cf.build_tools_md(peers=["Jev (Itential)"], **kw)
    assert "Do **not** call `jev_status`" in with_jev and "federated claw" in with_jev
    assert "Remote, over federation" not in cf.build_tools_md(peers=[], **kw)       # nobody else's CatClaw has this peer


def test_old_builtin_check_results_are_shown_as_unknown_with_their_age():
    src = (ROOT / "mcp-servers/catalyst-edge-mcp/edge_app_main.py").read_text()
    assert "older than 2 hours is no longer evidence" in src and 'status="unknown", stale=True' in src


def _nvd_source():
    """The NVD server is a git-ignored clone, so a clean checkout has none."""
    path = ROOT / "mcp-servers/mcp-nvd/mcp_nvd/server.py"
    if not path.is_file():
        import pytest
        pytest.skip("mcp-servers/mcp-nvd is an installer-fetched clone and is not present")
    return path.read_text()


def test_nvd_tool_normalises_ios_xe_release_names():
    src = _nvd_source()
    assert "async def cves_for_release" in src and "cpeName=" in src and "isVulnerable" in src
    ns = {}
    exec("import re\n" + src[src.index("def nvd_release"):src.index("def _kev")], ns)
    assert ns["nvd_release"]("26.02.01") == "26.2.1" and ns["nvd_release"]("17.09.04a") == "17.9.4a" and ns["nvd_release"]("16.10.1") == "16.10.1"


def test_jev_card_shows_federated_jev_and_can_ask_him():
    import ext_jev
    assert "remoteJev" in ext_jev.JS and "/edge/api/jev/ask" in ext_jev.JS and "advisory only" in ext_jev.JS
    import members_api
    assert members_api._JEV_SKILL.fullmatch("jev-evidence-review") and not members_api._JEV_SKILL.fullmatch("admin-config")
    try:
        members_api.jev_ask({}, "p", "admin-config", "hello there")
        assert False
    except members_api.MemberError as e:
        assert e.code == "bad_skill"


def test_netbox_member_retries_only_a_tool_server_that_never_started_and_reports_the_tail(monkeypatch, tmp_path):
    import importlib.util
    import subprocess
    spec = importlib.util.spec_from_file_location("nbsync_member", ROOT / "workspace/skills/netbox-sync/netbox_sync_member.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setenv("MCP_CALL", "/x/mcp-call.py")
    monkeypatch.setenv("NETBOX_CRUD_MCP_SCRIPT", "/x/server.py")
    monkeypatch.setenv("NETBOX_URL", "http://nb")
    monkeypatch.setenv("NETBOX_TOKEN", "t")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m, "_guard", lambda: type("G", (), {"check_call": staticmethod(lambda t, a: None)})())
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if len(calls) < 3:
            return subprocess.CompletedProcess(cmd, 1, "", "Traceback...\nRuntimeError: Error: No response to initialize")
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"structuredContent": {"result": {"ok": 1}}}), "")
    import json
    monkeypatch.setattr(subprocess, "run", fake_run)
    assert m.mcp_runner()("netbox_get_objects", {}) == {"ok": 1} and len(calls) == 3
    calls.clear()

    def other_failure(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "line one\nline two\n1 validation error for Settings\nnetbox_url\n  Field required [type=missing]")
    monkeypatch.setattr(subprocess, "run", other_failure)
    try:
        m.mcp_runner()("netbox_create_object", {})
        assert False
    except RuntimeError as e:
        assert "Field required" in str(e) and len(calls) == 1          # not retried, and the useful last lines are kept


def test_guarded_netbox_server_starts_from_a_folder_whose_env_has_other_keys(tmp_path):
    """Regression: the vendored Settings class reads ./.env and rejects unknown keys; the launcher must not depend on the current folder."""
    import re
    src = (ROOT / "mcp-servers/netbox-crud-mcp-server/guarded_server.py").read_text()
    assert src.index('os.chdir("/")') < src.index("from netbox_mcp_server import server as upstream")
    member = (ROOT / "workspace/skills/netbox-sync/netbox_sync_member.py").read_text()
    assert 'cwd="/"' in member
    import importlib.util
    spec = importlib.util.spec_from_file_location("nbm2", ROOT / "workspace/skills/netbox-sync/netbox_sync_member.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    msg = m._tool_error_tail("x\n1 validation error for Settings\nmcp_call\n  Extra inputs are not permitted [type=extra_forbidden, input_value='sk-ant-SECRETVALUE123', input_type=str]")
    assert "SECRETVALUE123" not in msg and "<hidden>" in msg and "Extra inputs are not permitted" in msg


def test_card_shows_the_newest_of_the_scheduled_and_the_cached_result():
    src = (ROOT / "mcp-servers/catalyst-edge-mcp/member_delegate.py").read_text()
    assert "NEWEST of the scheduled result and a cached Check-now answer" in src


def test_a_check_that_could_not_run_is_unknown_not_a_red_fail():
    import security_checks as sc
    w = sc.SecurityWatch.__new__(sc.SecurityWatch)
    w.clock = lambda: 1000.0
    base = {"checked_at": 990.0, "status": "attention", "raw_verdict": "fail"}
    w.members = lambda: (None, {**base, "verdict": "The NVD lookup could not run: tool failed to start"})
    assert w._member_check("cve")["status"] == "unknown"
    w.members = lambda: (None, {**base, "verdict": "CVE-2025-1 is known-exploited and affects 26.2.1"})
    assert w._member_check("cve")["status"] == "fail"


def test_netbox_card_collapses_failed_apply_and_keeps_scroll():
    page = (ROOT / "mcp-servers/catalyst-edge-mcp/hud_page.py").read_text()
    assert "Nothing was written to NetBox." in page and "same reason for all" in page
    assert "apply failed, nothing written" in page
    assert "window.scrollTo(0,y)" in page and "NB.seenDevice" in page
    sync = (ROOT / "mcp-servers/catalyst-edge-mcp/netbox_sync.py").read_text()
    assert 'p["outcome"] = "nothing_written"' in sync


def test_vrf_route_summary_counts_the_internal_row():
    import protocols as P
    t = ("static          1           0           0           112         312\n"
         "connected       0           2           0           224         624\n"
         "internal        1                                               632\n"
         "Total           2           2           0           336         1568\n")
    r = P.parse_route_summary(t)
    assert r["internal"] == 1 and r["total"] == 4 and sum(v for k, v in r.items() if k != "total") == 4


def test_netbox_badge_follows_the_newest_comparison_without_recursion():
    page = (ROOT / "mcp-servers/catalyst-edge-mcp/hud_page.py").read_text()
    assert "The badge follows the NEWEST comparison" in page
    assert "NB._re=1" in page and "finally{NB._re=0}" in page      # nbGet -> netbox -> nbSync -> nbGet must not loop


def test_recommended_never_means_mark_offline_and_markdown_is_rendered():
    import netbox_sync as nb
    live = {"Lo9": {"name": "Loopback9", "admin_up": True, "description": "", "ips": [], "masks": {}}}
    nbd = {"device": {"id": 1, "name": "cat9300"}, "interfaces": [{"id": 5, "name": "Loopback250", "enabled": True, "description": ""}], "ips": []}
    items = nb.compute_items({}, nbd)
    gone = [i for i in items if i["kind"] == "missing_on_switch"][0]
    assert gone["push"]["second_confirm"] and gone["recommended"] is None
    page = (ROOT / "mcp-servers/catalyst-edge-mcp/hud_page.py").read_text()
    assert "function mdLite" in page and "mdLite(String(d.text)" in page
    assert "device_in_netbox){r.hidden=true" in page


def test_pyats_engine_accepts_flat_feed_statuses_from_the_member_runner(monkeypatch):
    import pyats_engine as pe
    seen = {}

    class Feeds:
        def status(self): return {"syslog": "ok", "netflow": {"status": "stalled"}}

    class Rt:
        env = {"C9K_HOST": "h", "C9K_USERNAME": "u", "C9K_PASSWORD": "p"}
        feeds = Feeds()

    monkeypatch.setattr(pe, "venv_python", lambda env: "/bin/true")
    monkeypatch.setattr(pe, "tests_dir", lambda env: "/tmp")

    def runner(*a, **k):
        import json, pathlib
        ctx = pathlib.Path(k["env"]["EDGE_CONTEXT_FILE"]); seen["ctx"] = json.loads(ctx.read_text())
        pathlib.Path(k["env"]["EDGE_RESULTS_FILE"]).write_text("{}")
        class R: returncode = 0; stdout = ""; stderr = ""
        return R()
    try:
        pe.run_aetest(Rt(), None, runner=runner)
    except Exception:
        pass
    assert seen["ctx"]["feeds"] == {"syslog": {"status": "ok"}, "netflow": {"status": "stalled"}}


def test_tunnel_tolerates_a_busy_box_and_cve_answer_comes_first():
    t = (ROOT / "mcp-servers/catalyst-edge-mcp/tunnel.py").read_text()
    assert "ping_timeout=60" in t          # a 23:15 drop was 'keepalive ping timeout' while the box was busy applying a change
    w = (ROOT / "deploy/catalyst-edge/risk_warm.py").read_text()
    assert "Your FIRST line must be the answer" in w


def test_cve_review_count_excludes_duplicates():
    n = _nvd_source()
    assert "total = max(0, total - dup)" in n and "not proof the switch is exploitable" in n


def test_dashboard_cve_request_asks_for_the_answer_first():
    import member_delegate as md
    cap, text = md.build_request("cve", "check", {"release": "26.2.1"}, {"release": lambda: "26.2.1"})
    assert "FIRST line must be the answer" in text and "cves_for_release" in text and "never 'vulnerable'" in text


def test_netbox_plans_survive_a_restart(tmp_path):
    import netbox_sync as nb
    a = nb.NetBoxSync(None, None, None, None, store=tmp_path)
    a._p["nbs-1"] = {"id": "nbs-1", "state": "applied", "rollback_available": True, "rb_ops": [{"op": "update"}], "results": []}
    a._p["nbs-2"] = {"id": "nbs-2", "state": "applying", "results": None}
    a._save()
    b = nb.NetBoxSync(None, None, None, None, store=tmp_path)
    assert b._p["nbs-1"]["rollback_available"] is True and b._p["nbs-1"]["rb_ops"]
    assert b._p["nbs-2"]["state"] == "failed" and b._p["nbs-2"]["results"][0]["status"] == "unknown"     # never reported as success


def test_catclaw_names_failed_checks_in_plain_words_and_counts_the_border_posture():
    import catclaw_health as ch
    report = ("Security posture audit: cat9300\n| # | Check | Result | Evidence |\n|---|---|---|---|\n| 1 | SSH version 2 | PASS | show ip ssh |\n"
              "| 2 | Telnet disabled | FAIL | show run |\n| 3 | HTTP server off | **FAIL** | show run |\n| 4 | AAA configured | WARN | show run |\n")
    v = ch.build({"heartbeat": {"pyats-security": {"status": "fail", "ran_at": 1000.0, "detail": report}}}, now=1100.0)
    assert "failed: Telnet disabled; HTTP server off" in v["reason"] and "Evidence" not in v["reason"] and "SSH version 2" not in v["reason"]
    w = ch.build({"security": [{"id": "http", "title": "HTTP server", "status": "fail", "evidence": "ip http server is on"}]}, now=1.0)
    assert w["status"] == "red" and "Security posture" in w["reason"]


def test_blank_model_turns_are_labelled_inferred_and_never_priced(tmp_path):
    import json as _j, time as _t
    import usage
    d = tmp_path / "usage"
    d.mkdir()
    now = _t.time()
    (tmp_path / "model-settings.json").write_text(_j.dumps({"border": "anthropic/claude-opus-5-6", "member_default": "anthropic/claude-sonnet-5-5"}))
    ev = {"ts": now - 60, "role": "member:cve", "provider": "", "model": "", "in": 100, "out": 50, "cached": 0, "ms": None, "ok": True, "src": "session", "known": True}
    (d / "raw.jsonl").write_text(_j.dumps(ev) + "\n")
    out = usage.summary({"NETCLAW_EDGE_DATA": str(tmp_path)}, now=now, prices={"anthropic/claude-sonnet-5-5": {"input": 3, "output": 15}})
    names = [m["name"] for m in out["models"]]
    assert "anthropic/claude-sonnet-5-5 (inferred)" in names
    m = [m for m in out["models"] if "inferred" in m["name"]][0]
    assert m["cost_known"] is False and out["today"]["cost_partial"] in (True, False) and out["today"]["cost"] in (None, 0.0)


def test_a_check_that_could_not_run_is_unknown_in_the_timeline_and_resolved_findings_are_named():
    import timeline, types
    sec = types.SimpleNamespace(state_for=lambda rt: {"checks": [
        {"id": "kev", "title": "Known-exploited CVEs", "status": "fail", "evidence": "task failed: network error reaching the model provider"},
        {"id": "http", "title": "HTTP server", "status": "fail", "evidence": "ip http server is on"}]})
    import sys
    import security_checks as real
    orig = real.state_for
    real.state_for = sec.state_for
    try:
        rt = types.SimpleNamespace(env={}, _tl_findings={"finding:a": "Port Gi1/0/3 errors", "finding:b": "NTP drift"})
        st = timeline.sample_states(rt)
    finally:
        real.state_for = orig
    if True:
        assert st["sec:kev"]["status"] == "unknown" and "could not run" in st["sec:kev"]["title"]
        assert st["sec:http"]["status"] == "fail" and "is now fail" in st["sec:http"]["title"]
        assert st["finding:a"]["title"] == "Resolved: Port Gi1/0/3 errors"


def test_capture_ospf_summary_and_own_port_guard():
    import capture, pytest
    from policy import PolicyError
    out = {}

    def run(path, args):
        if "ospf" in args:
            return "".join(f"{t}\t10.0.0.1\t224.0.0.5\t1\n" for t in (0.0, 10.0, 20.0, 30.0)) + "31.0\t10.0.0.2\t10.0.0.1\t2\n"
        return ""
    o = capture._ospf("x.pcap", run)
    assert o["packets"] == 5 and o["by_type"]["hello"] == 4 and o["hello_senders"][0]["interval_s"] == 10.0
    s = capture._plain_summary({"packets": 5, "ospf": o})
    assert "10.0.0.1 sent 4 hello" in s and "every 10 s" in s
    with pytest.raises(PolicyError) as ei:
        capture.validate({"interface": "AppGigabitEthernet1/0/1", "dst": "224.0.0.5", "protocol": "89"})
    assert ei.value.code == "own_interface"
    v = capture.validate({"interface": "AppGigabitEthernet1/0/1", "dst": "224.0.0.5", "protocol": "89", "allow_own_interface": True})
    assert v["protocol"] == "89" and "protocol 89" in v["match"]
    with pytest.raises(PolicyError) as ei:
        capture.validate({"interface": "AppGigabitEthernet1/0/1", "protocol": "89", "allow_own_interface": True})
    assert ei.value.code == "filter_required"          # the tick box never removes the narrow-filter requirement


def test_newer_member_answer_replaces_older_scheduled_heartbeat_with_a_suffixed_id():
    import catclaw_health as ch
    src = {"heartbeat": {"pyats-aetest": {"status": "fail", "ran_at": 100.0, "detail": "network error reaching the model provider"}},
           "members": {"pyats": {"status": "ok", "ran_at": 500.0, "summary": "13 of 13 pass"}}}
    v = ch.build(src, now=600.0)
    assert v["status"] == "green" and not any(c["id"].startswith("hb:") for c in v["checks"])

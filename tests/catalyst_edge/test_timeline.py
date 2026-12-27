"""Timeline and explanations: merge / order / episodes / severity filter / explain shape / escaping / no secrets / routes / recorder."""
import json
import os
import re
import stat
import sys
import types

import pytest

import catclaw_health as ch
import hud_page
import card_ext
import timeline as tl
from test_chat import setup
from test_edge_app import login

NOW = 1_800_000_000.0
SECRET = "sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdef"


def ev(dt, msg, sev=5, feed="syslog"):
    return {"received_at": NOW - dt, "source_feed": feed, "severity": sev, "severity_name": "notice", "message": msg}


def au(dt, action, outcome="ok", actor="admin", **kw):
    return {"ts": NOW - dt, "action": action, "outcome": outcome, "actor": actor, "approver": kw.pop("approver", None), "target": kw.pop("target", "Loopback9000"),
            "proposal_id": kw.pop("proposal_id", None), "extra": kw.pop("extra", {})}


def vr(dt, key, frm, to, title, group="check", detail=""):
    return {"t": NOW - dt, "key": key, "group": group, "from": frm, "to": to, "title": title, "detail": detail, "link": "#routing", "evidence": []}


def b(src, **kw):
    return tl.build(src, now=NOW, **kw)


def flat(out):
    return [i for e in out["entries"] for i in (e["items"] if e["type"] == "episode" else [e["item"]])]


# ---- merge, order, kinds --------------------------------------------------------------------------------------------------------------
def test_merges_all_sources_newest_first():
    out = b({"events": [ev(3000, "%LINK-3-UPDOWN: Interface GigabitEthernet1/0/3, changed state to down", 3)],
             "audit": [au(1000, "apply", approver="boss")],
             "verdicts": [vr(2000, "check:cpu", "ok", "warn", "Switch CPU is high", detail="85% busy")]}, window="6h")
    its = flat(out)
    assert [i["kind"] for i in its] == ["change", "verdict", "interface"]
    assert [i["t"] for i in its] == sorted((i["t"] for i in its), reverse=True)
    for i in its:
        assert set(i) >= {"id", "t", "kind", "severity", "title", "detail", "evidence", "source", "link"}
    assert its[2]["title"] == "Interface GigabitEthernet1/0/3 went down" and its[2]["severity"] == "warning"


def test_baseline_records_are_never_shown():
    assert flat(b({"verdicts": [vr(10, "check:cpu", None, "ok", "Switch CPU is normal")]})) == []


def test_audit_actions_and_gateway_and_model():
    out = b({"audit": [au(50, "propose"), au(40, "approve", approver="boss"), au(30, "apply", "failed"), au(20, "rollback", "rolled_back"),
                       au(10, "model.apply", target="border"), au(5, "gateway.wake"), au(4, "login")]}, window="1h")
    titles = [i["title"] for i in flat(out)]
    assert any("model change was applied" in t for t in titles) and any("woke the agent gateway" in t for t in titles)
    assert any("rolled back" in t for t in titles) and any("failed" in t for t in titles)
    assert len(titles) == 6                       # a login is not a change


def test_routing_syslog_and_poll_duplicate_is_dropped():
    src = {"events": [ev(100, "%OSPF-5-ADJCHG: Process 1, Nbr 10.0.0.2 on Gi1/0/1 from FULL to DOWN, Neighbor Down: Dead timer expired")],
           "verdicts": [vr(80, "nbr:ospf:10.0.0.2", "up", "down", "OSPF neighbour 10.0.0.2 went down", group="neighbour")]}
    its = flat(b(src))
    assert len(its) == 1 and its[0]["source"] == "syslog event"


def test_reload_crash_and_generic_events():
    its = flat(b({"events": [ev(300, "%SYS-5-RELOAD: Reload requested by console", 5), ev(200, "Traceback: foo", 3), ev(100, "%PM-4-ERR: something", 4), ev(50, "routine", 6),
                            ev(40, "%NETCLAW_SEC-3-VERDICT: x", 3, feed="security")]}))
    assert sorted(i["kind"] for i in its) == ["crash", "event", "reload"]
    assert next(i for i in its if i["kind"] == "crash")["severity"] == "critical"


# ---- episodes ---------------------------------------------------------------------------------------------------------------------------
def test_episode_groups_within_120s_and_summarises_in_one_sentence():
    src = {"events": [ev(1000, "%LINK-3-UPDOWN: Interface GigabitEthernet1/0/3, changed state to down", 3),
                      ev(995, "%OSPF-5-ADJCHG: Process 1, Nbr 10.0.0.2 on Gi1/0/3 from FULL to DOWN, Neighbor Down")],
           "verdicts": [vr(955, "check:cpu", "ok", "warn", "Switch CPU is high", detail="71% busy"), vr(5, "check:memory", "ok", "warn", "Switch memory is high")]}
    out = b(src)
    eps = [e for e in out["entries"] if e["type"] == "episode"]
    assert len(eps) == 1 and out["counts"]["episodes"] == 1
    assert eps[0]["summary"] == "Interface GigabitEthernet1/0/3 went down, then OSPF neighbour 10.0.0.2 went down on Gi1/0/3, 40 s later switch CPU is high."
    assert eps[0]["severity"] == "warning" and len(eps[0]["items"]) == 3
    assert out["entries"][0]["type"] == "item" and out["entries"][0]["item"]["title"] == "Switch memory is high"    # newest first; 950 s gap = new entry


def test_episode_chain_gap_boundary():
    mk = lambda *ts: {"verdicts": [vr(t, f"k{t}", "ok", "warn", f"T{t} is high") for t in ts]}
    assert [e["type"] for e in b(mk(300, 181, 81))["entries"]] == ["episode"]        # 119 s then 100 s: one chain
    assert [e["type"] for e in b(mk(300, 181, 60))["entries"]] == ["item", "episode"]  # 119 s then 121 s: the last one splits off


def test_episode_many_items_summary_is_capped():
    s = tl.episode_summary([{"t": i * 5, "title": f"Thing {i} happened"} for i in range(7)])
    assert s.endswith("and 3 more.") and s.count(",") == 4


# ---- severity filter, window, sort, header -----------------------------------------------------------------------------------------------
def test_min_severity_and_window_filters():
    src = {"verdicts": [vr(500, "a", "ok", "critical", "Bad thing"), vr(4000, "b", "ok", "warn", "Mid thing"), vr(100000, "c", "warn", "ok", "Old thing")],
           "audit": [au(900, "propose")]}
    assert {i["title"] for i in flat(b(src, window="1h"))} == {"Bad thing", "admin proposed a change to Loopback9000"}
    assert {i["severity"] for i in flat(b(src, window="1h", min_severity="warning"))} == {"critical"}
    assert flat(b(src, window="6h", min_severity="critical"))[0]["title"] == "Bad thing" and len(flat(b(src, window="6h", min_severity="critical"))) == 1
    assert "Old thing" not in {i["title"] for i in flat(b(src, window="24h"))} and "Old thing" in {i["title"] for i in flat(b(src, window="7d"))}
    assert b(src, window="7d")["notes"] and not b(src, window="6h")["notes"]


def test_sort_by_severity_and_headline_sentence():
    src = {"verdicts": [vr(5000, "a", "ok", "critical", "Disk is failing"), vr(10, "b", "ok", "warn", "Fan is slow")]}
    out = b(src, window="6h", sort="severity")
    assert out["entries"][0]["item"]["title"] == "Disk is failing"
    assert out["headline"] == "In the last 6 hours: 2 changes, 2 warnings (1 critical); the most important thing is: Disk is failing."
    quiet = b({}, window="1h")
    assert quiet["headline"].startswith("In the last hour: nothing changed") and quiet["entries"] == []


def test_recovery_is_info_not_important():
    out = b({"verdicts": [vr(100, "a", "warn", "ok", "Switch CPU is normal"), vr(50, "b", "ok", "warn", "Fan is slow")]})
    assert [i["severity"] for i in flat(out)] == ["warning", "info"]
    assert flat(out)[1]["recovered"] is True and out["headline"].endswith("Fan is slow.")


# ---- privacy -------------------------------------------------------------------------------------------------------------------------
def test_no_secrets_or_control_chars_leak():
    out = b({"events": [ev(10, "%SYS-3-X: bad token " + SECRET + "\x1b[31m", 3)],
             "audit": [au(5, "propose", extra={"password": "hunter2", "reason": "token " + SECRET})]})
    blob = json.dumps(out)
    assert SECRET not in blob and "hunter2" not in blob and "\\u001b" not in blob and "[redacted]" in blob


# ---- recorder ---------------------------------------------------------------------------------------------------------------------------
def test_recorder_baseline_transition_restart_mode_and_bound(tmp_path):
    p = tmp_path / "timeline" / "verdicts.jsonl"
    r = tl.Recorder(p, clock=lambda: NOW)
    st = {"check:cpu": {"status": "ok", "title": "Switch CPU is normal", "group": "check"}}
    assert [x["from"] for x in r.observe(st)] == [None]                                    # baseline
    assert r.observe(st) == []                                                              # no change, no line
    st["check:cpu"] = {"status": "warn", "title": "Switch CPU is high", "detail": "85%", "group": "check"}
    assert r.observe(st, NOW + 30)[0]["to"] == "warn"
    assert stat.S_IMODE(p.stat().st_mode) == 0o600 and stat.S_IMODE(p.parent.stat().st_mode) == 0o700
    r2 = tl.Recorder(p)                                                                     # a restart remembers the last state
    assert r2.observe(st) == []
    items = flat(tl.build({"verdicts": tl.read_jsonl(p)}, now=NOW + 60))
    assert [i["title"] for i in items] == ["Switch CPU is high"]
    small = tl.Recorder(tmp_path / "b" / "v.jsonl", max_lines=50)
    for n in range(80):
        small.observe({"k": {"status": "warn" if n % 2 else "ok", "title": f"t{n}"}}, NOW + n)
    rows = tl.read_jsonl(small.path)
    assert len(rows) == 50 and rows[-1]["title"] == "t79"


# ---- explain ---------------------------------------------------------------------------------------------------------------------------
def ctx(now=NOW):
    src = {"heartbeat": {"cve": {"status": "fail", "ran_at": now - 120, "detail": "2 exploited CVEs"}, "psirt": {"status": "pass", "ran_at": now - 60, "detail": "ok"}},
           "members": {"netbox": {"status": "warn", "ran_at": now - 90, "summary": "3 drifts"}},
           "restconf": {"at": now - 10, "cpu": {"five-minutes": 83}, "memory": {"used_pct": 40}, "temperature": [{"name": "Inlet", "reading": 33, "state": "Norm"}]},
           "feeds": {"syslog": {"status": "stalled", "last_received": now - 4000, "gaps": 1}, "snmp-trap": {"status": "ok", "last_received": now - 5, "gaps": 0}},
           "routing": {"ospf": {"verdict": "warning", "reason": "views disagree", "checked_at": now - 20,
                                "internal_view": {"available": True, "neighbours": [{"id": "10.0.0.2", "up": False, "state": "DOWN"}]},
                                "neighbour_view": {"available": True, "neighbours": []},
                                "findings": [{"severity": "warning", "summary": "10.0.0.2 is down", "detail": "Gi1/0/1"}]}}}
    sec = {"chip": "amber", "last_run": now - 30, "checks": [{"id": "ssh", "title": "SSH version 2 only", "status": "pass", "evidence": "v2"},
                                                                {"id": "ntp", "title": "NTP synchronized", "status": "fail", "evidence": "unsynchronized"}]}
    return {"src": src, "verdict": ch.build(src, now), "routing": src["routing"], "feeds": src["feeds"], "security": sec}


SHAPE = {"ok", "card", "title", "verdict", "tone", "reason", "checks", "commands", "measured_at", "measured_ago_s", "measured", "would_change"}


@pytest.mark.parametrize("card", ["catclaw", "security", "security:ntp", "routing", "ospf", "routing:ospf", "cve", "psirt", "netbox", "cpu", "memory", "temperature", "feeds", "feed:syslog"])
def test_explain_shape(card):
    d = tl.explain_from(card, ctx(), NOW)
    assert d["ok"] and SHAPE <= set(d), card
    assert d["reason"] and d["would_change"] and d["tone"] in ("ok", "warn", "bad", "mut")
    for c in d["checks"]:
        assert {"id", "status", "tone", "headline", "value", "how"} <= set(c)
    assert d["measured_at"] is None or d["measured_ago_s"] >= 0


def test_explain_catclaw_uses_catclaw_health_colour_rule():
    c = ctx()
    d = tl.explain_from("catclaw", c, NOW)
    assert d["verdict"] == ch.build(c["src"], NOW)["status"] == "red" and d["reason"] == c["verdict"]["reason"]
    assert d["checks"][0]["status"] == "critical"                                         # worst first
    assert any("Fix" in w for w in d["would_change"]) and "Colour rule" in d["would_change"][0]
    assert any(x.startswith("show ") or x.startswith("RESTCONF") or "scheduled check" in x for x in d["commands"])


def test_explain_names_real_commands_and_values():
    sec = tl.explain_from("security", ctx(), NOW)
    assert sec["verdict"] == "amber" and "show ntp status" in sec["commands"] and "show ip ssh" in sec["commands"]
    assert any(c["id"] == "ntp" and c["value"] == "unsynchronized" for c in sec["checks"])
    rt_ = tl.explain_from("ospf", ctx(), NOW)
    assert "show ip ospf neighbor" in rt_["commands"] and rt_["verdict"] == "warning" and any("10.0.0.2" in w for w in rt_["would_change"])
    g = tl.explain_from("cpu", ctx(), NOW)
    assert g["verdict"] == "warn" and any("83" in c["value"] for c in g["checks"]) and any("process-cpu-oper" in x for x in g["commands"])
    assert g["measured_ago_s"] == 10
    f = tl.explain_from("feeds", ctx(), NOW)
    assert f["verdict"] == "warn" and "syslog" in f["reason"]


def test_explain_unknown_card_and_empty_states():
    assert tl.explain_from("nonsense", ctx(), NOW)["ok"] is False
    e = tl.explain_from("routing", {"verdict": {}, "src": {}}, NOW)
    assert e["ok"] and e["verdict"] == "unknown" and "No routing protocol" in e["reason"]
    assert tl.explain_from("security", {}, NOW)["verdict"] == "unknown"


def test_explain_carries_no_secrets():
    c = ctx()
    c["src"]["heartbeat"]["cve"]["detail"] = "leak " + SECRET
    c["verdict"] = ch.build(c["src"], NOW)
    assert SECRET not in json.dumps(tl.explain_from("catclaw", c, NOW)) and SECRET not in json.dumps(tl.explain_from("cve", c, NOW))


# ---- findings.py is optional ------------------------------------------------------------------------------------------------------------
def test_findings_optional_and_consumed(monkeypatch):
    monkeypatch.delitem(sys.modules, "findings", raising=False)
    monkeypatch.setitem(sys.modules, "findings", None)           # import raises: the timeline still works
    assert tl._findings(types.SimpleNamespace(env={})) == []
    fake = types.ModuleType("findings")
    fake.all_findings = lambda rt: [{"severity": "critical", "text": "Telnet is enabled", "evidence": "line vty 0 4"}, {"nope": 1}]
    monkeypatch.setitem(sys.modules, "findings", fake)
    rt = types.SimpleNamespace(env={})
    assert tl._findings(rt) == [{"severity": "critical", "text": "Telnet is enabled", "evidence": "line vty 0 4"}]
    st = tl.sample_states(rt, NOW)
    f = [v for k, v in st.items() if k.startswith("finding:")]
    assert len(f) == 1 and f[0]["status"] == "critical" and f[0]["title"] == "Finding: Telnet is enabled"
    fake.all_findings = lambda rt: []
    assert [v["status"] for k, v in tl.sample_states(rt, NOW).items() if k.startswith("finding:")] == ["ok"]      # gone -> resolved


# ---- routes ------------------------------------------------------------------------------------------------------------------------------
def test_routes_guard_validate_and_serve(tmp_path):
    c, rt, _ = setup(tmp_path)
    assert c.get("/edge/api/timeline").status_code == 401 and c.get("/edge/api/explain?card=catclaw").status_code == 401
    assert login(c, "admin").status_code == 303
    r = c.get("/edge/api/timeline?window=1h")
    assert r.status_code == 200 and r.json()["ok"] and r.json()["window"] == "1h" and r.json()["headline"].startswith("In the last hour")
    assert c.get("/edge/api/timeline?window=9y").status_code == 400
    assert c.get("/edge/api/timeline?min_severity=loud").status_code == 400
    e = c.get("/edge/api/explain?card=catclaw").json()
    assert e["ok"] and e["verdict"] in ("red", "yellow", "green") and SHAPE <= set(e)
    assert c.get("/edge/api/explain?card=nonsense").status_code == 404
    assert c.get("/edge/api/explain?card=%3Cscript%3E").status_code == 400
    assert c.post("/edge/api/timeline").status_code == 405
    assert c.get("/edge/api/state").json()["capabilities"]["timeline"] is True


def test_live_runtime_merges_audit_events_and_recorder(tmp_path):
    c, rt, _ = setup(tmp_path)
    assert login(c, "admin").status_code == 303
    rt.audit.record("propose", "ok", actor="admin", target="Loopback9", proposal_id="p1")
    from events import normalize_syslog
    rt.events.add(normalize_syslog("%LINK-3-UPDOWN: Interface GigabitEthernet1/0/9, changed state to down", "syslog"))
    rec = tl.Recorder(tl.verdicts_path(rt.env))
    rec.observe({"check:cpu": {"status": "ok", "title": "Switch CPU is normal"}})
    rec.observe({"check:cpu": {"status": "critical", "title": "Switch CPU is very high", "detail": "95% busy"}})
    d = c.get("/edge/api/timeline?window=1h").json()
    titles = [i["title"] for e in d["entries"] for i in (e["items"] if e["type"] == "episode" else [e["item"]])]
    assert "Interface GigabitEthernet1/0/9 went down" in titles and "Switch CPU is very high" in titles and any("proposed a change" in t for t in titles)
    assert d["counts"]["critical"] == 1 and "most important thing is: Switch CPU is very high" in d["headline"]
    assert tl.start(rt) is tl.start(rt)                                                    # idempotent
    rt._timeline_thread.stop()


# ---- the page ------------------------------------------------------------------------------------------------------------------------------
def page():
    return hud_page.PAGE.replace("<!--EXT_CARDS-->", card_ext.page_html()).replace("/*EXT_JS*/", card_ext.page_js())


def test_page_has_section_panel_filters_and_drawer():
    p = page()
    assert '<a href="#timeline" data-nav=timeline>' in p and "body[data-sec=timeline] main .card:not([data-sec~=timeline])" in p
    assert re.search(r'<div class="card c12" data-sec=timeline id=tlcard data-cap=timeline>', p)
    for needle in ("'timeline'", "CAP_LOADERS.timeline=", "aria-pressed", "/edge/api/timeline?window=", "/edge/api/explain?card=", 'role=dialog aria-modal=true', "id=tlwin", "id=tlsort",
                   "e.key=='Escape'", "data-why=catclaw", "data-why=security", "data-why=cpu", 'data-why="routing:'):
        assert needle in p, needle
    assert p.count("data-why=") >= 8


def test_timeline_script_builds_dom_with_text_only():
    p = page()
    seg = p[p.index("/* ---- Timeline and explanations: built"):p.index("/* gateway chip")]
    assert ".innerHTML" not in seg and "insertAdjacentHTML" not in seg and "outerHTML" not in seg
    for bad in (r"\beval\s*\(", r"new\s+Function", r"document\.write", r"https?://", r"setTimeout\s*\(\s*[\"']", r"setInterval\s*\(\s*[\"']"):
        assert not re.search(bad, seg), bad
    assert "textContent" in seg and "tlLink(" in seg                      # links are only same-page hashes
    # every NEW innerHTML line elsewhere that carries a Why? button still escapes what it writes
    for line in p.splitlines():
        if ".innerHTML" in line and "data-why" in line:
            assert "esc(" in line


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="node not installed")
def test_page_script_parses_with_node(tmp_path):
    import subprocess
    p = page()
    js = p[p.index("<script>") + 8:p.rindex("</script>")]
    f = tmp_path / "page.js"
    f.write_text(js)
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

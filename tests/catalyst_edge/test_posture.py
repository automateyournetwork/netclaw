"""posture.build: one ranked picture for the chat and peers. Pure data in, ranked issues and a short header out."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"))
import posture  # noqa: E402

SRC = {
    "hostname": "cat9300", "release": "26.02.01", "tunnel_up": True, "mode": "lab",
    "tests": [{"id": "ntp", "title": "NTP synchronized", "last": {"status": "warn", "detail": "NTP is not enabled", "at": 1}},
              {"id": "cpu", "title": "CPU under 70% (5 min)", "last": {"status": "pass", "detail": "3%", "at": 1}},
              {"id": "aaa", "title": "AAA configured", "last": None}],
    "heartbeat": {"cve": {"status": "pass", "detail": "no known exploited", "ran_at": 1},
                  "psirt": {"status": "fail", "detail": "2 advisories, fixed in 26.02.02", "ran_at": 1},
                  "netbox-drift": {"status": "warn", "detail": "device not in NetBox", "ran_at": 1}},
    "feeds": {"syslog": {"status": "ok"}, "snmp-trap": {"status": "stalled", "note": "no traps for 10 min"}},
    "protocols": {"bgp": {"configured": True, "up": 1, "total": 2}},
    "routing": {"bgp": {"verdict": "warning", "reason": "one neighbour idle", "findings": []}},
    "changes": [{"id": "chg-1", "state": "proposed", "target": "Gi1/0/48 description"}],
    "events": {"stats": {"stored": 10, "shed_count": 0}, "recent_severe": []},
}


def test_issues_are_ranked_most_severe_first_and_cover_every_area():
    p = posture.build(SRC, now=1000)
    sev = [i["severity"] for i in p["issues"]]
    assert sev == sorted(sev, key=lambda s: posture.SEV_ORDER[s])
    areas = {i["area"] for i in p["issues"]}
    assert {"tests", "vulnerabilities", "netbox", "feeds", "protocols", "routing", "changes"} <= areas
    assert p["issues"][0]["severity"] == "high" and [i["rank"] for i in p["issues"]] == list(range(1, len(p["issues"]) + 1))
    assert p["summary"]["high"] >= 2 and p["sections"]["tests"]["warn"] == 1 and p["sections"]["tests"]["not_run"] == 1


def test_header_is_short_factual_and_points_at_the_tool():
    h = posture.build(SRC, now=1000)["header"]
    assert "cat9300" in h and "26.02.01" in h and "Top issues:" in h and "NTP" in h and "edge_posture" in h
    assert len(h) < 2400 and "PSIRT: fail" in h


def test_a_dead_tunnel_is_critical_and_first():
    p = posture.build(dict(SRC, tunnel_up=False), now=1000)
    assert p["issues"][0]["severity"] == "critical" and p["issues"][0]["area"] == "egress"


def test_nothing_known_is_never_reported_as_all_good():
    p = posture.build({"tests": [{"id": "cpu", "title": "CPU", "last": None}]}, now=1000)
    assert any(i["title"] == "No tests have run yet" for i in p["issues"])
    assert "No critical" in p["header"] or p["summary"]["info"] >= 1


def test_a_healthy_switch_has_no_attention_issues():
    healthy = {"hostname": "x", "tunnel_up": True, "tests": [{"id": "cpu", "title": "CPU", "last": {"status": "pass", "detail": "3%"}}],
               "heartbeat": {"cve": {"status": "pass"}, "psirt": {"status": "pass"}, "netbox-drift": {"status": "pass"}},
               "feeds": {"syslog": {"status": "ok"}}, "protocols": {}, "routing": {}, "changes": []}
    p = posture.build(healthy, now=1000)
    assert p["summary"] == {"critical": 0, "high": 0, "attention": 0, "info": 0}
    assert "No critical, high or attention issues" in p["header"]


def test_card_issues_unread_cards_and_hints_flow_into_posture_and_header():
    src = dict(SRC, ext_issues=[{"card": "stp", "area": "stp", "severity": "high", "title": "Topology change 2 min ago", "detail": "VLAN 10"}],
               ext_unread=[{"card": "hardware", "title": "Hardware", "why": "not read in time"}], hints=["Protocols: bgp, ospf. Use bgp_get_peers."])
    p = posture.build(src, now=1000)
    assert any(i["area"] == "stp" and i["severity"] == "high" for i in p["issues"])
    assert any(i["title"] == "Could not read: Hardware" and i["severity"] == "info" for i in p["issues"])
    assert "Data and tools: Protocols: bgp, ospf" in p["header"] and len(p["header"]) < 2400
    assert p["sections"]["cards"] == {"issues": 1, "unread": ["hardware"]}


def test_gather_issues_uses_fresh_cache_reports_unread_and_never_raises(tmp_path, monkeypatch):
    import card_ext, time, types
    good = types.SimpleNamespace(ID="g", TITLE="Good", JS="d=>d", CHAT_HINT="hint-g", collect=lambda rt: {"available": True, "n": 3},
                                 ISSUES=lambda d: [{"severity": "attention", "title": f"n={d['n']}", "detail": ""}])
    down = types.SimpleNamespace(ID="d", TITLE="Down", JS="d=>d", collect=lambda rt: {"available": False, "error": "switch unreachable"}, ISSUES=lambda d: [])
    slow = types.SimpleNamespace(ID="s", TITLE="Slow", JS="d=>d", collect=lambda rt: (time.sleep(2), {"available": True})[1], ISSUES=lambda d: [])
    monkeypatch.setattr(card_ext, "_REG", {"g": good, "d": down, "s": slow})
    card_ext._CACHE.clear()
    out = card_ext.gather_issues(None, budget_s=0.3)
    assert [i["title"] for i in out["issues"]] == ["n=3"] and out["hints"] == ["hint-g"]
    why = {u["card"]: u["why"] for u in out["unread"]}
    assert why["d"] == "switch unreachable" and why["s"] == "not read in time"
    card_ext._CACHE.clear()

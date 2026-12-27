"""CatClaw health verdict: the colour rule table, evidence wording, privacy and the atomic writer."""
import json, os, stat, time
import pytest
import catclaw_health as ch

NOW = 1_800_000_000.0


def hb(status, ago=60, detail="d"):
    return {"status": status, "ran_at": NOW - ago, "detail": detail}


def b(**src):
    return ch.build(src, now=NOW)


# (name, sources, expected colour) -- the documented colour rule
TABLE = [
    ("nothing read yet is never green", {}, "yellow"),
    ("all pass", {"heartbeat": {"cve": hb("pass")}}, "green"),
    ("one warn", {"heartbeat": {"cve": hb("pass"), "psirt": hb("warn")}}, "yellow"),
    ("one fail", {"heartbeat": {"cve": hb("pass"), "psirt": hb("fail")}}, "red"),
    ("critical beats warn", {"heartbeat": {"a": hb("warn"), "b": hb("fail")}}, "red"),
    ("unknown with evidence", {"heartbeat": {"a": hb("weird", detail="x")}}, "yellow"),
    ("stale result is unknown with evidence", {"heartbeat": {"a": hb("pass", ago=ch.STALE_RESULT_S + 5)}}, "yellow"),
    ("routing warning", {"routing": {"bgp": {"verdict": "warning", "reason": "r"}}}, "yellow"),
    ("routing critical", {"routing": {"ospf": {"verdict": "critical", "reason": "r"}}}, "red"),
    ("routing healthy", {"routing": {"bgp": {"verdict": "healthy"}}}, "green"),
    ("cpu 79 ok", {"restconf": {"at": NOW, "cpu": {"five-minutes": 79}}}, "green"),
    ("cpu 80 warn", {"restconf": {"at": NOW, "cpu": {"five-minutes": 80}}}, "yellow"),
    ("cpu 90 critical", {"restconf": {"at": NOW, "cpu": {"five-minutes": 90}}}, "red"),
    ("mem 85 warn", {"restconf": {"at": NOW, "memory": {"used_pct": 85}}}, "yellow"),
    ("mem 90 critical", {"restconf": {"at": NOW, "memory": {"used_pct": 90}}}, "red"),
    ("temp warn", {"restconf": {"at": NOW, "temperature": [{"name": "s1", "reading": 70, "state": "Yellow"}]}}, "yellow"),
    ("temp critical", {"restconf": {"at": NOW, "temperature": [{"name": "s1", "reading": 99, "state": "Critical"}]}}, "red"),
    ("telemetry stale", {"restconf": {"at": NOW - 500}}, "yellow"),
    ("interface down that looks in use (description)", {"restconf": {"at": NOW, "interfaces": {"Te1/0/1": {"oper": "if-oper-state-no-pass", "admin": "if-state-up", "description": "uplink to core"}}}}, "yellow"),
    ("unused port down is normal", {"restconf": {"at": NOW, "interfaces": {"Te1/0/1": {"oper": "if-oper-state-no-pass", "admin": "if-state-up"}}}}, "green"),
    ("interface admin-down is fine", {"restconf": {"at": NOW, "interfaces": {"Te1/0/2": {"oper": "if-oper-state-no-pass", "admin": "if-state-down"}}}}, "green"),
    ("feed not ok", {"feeds": {"syslog": {"status": "silent"}}}, "yellow"),
    ("feed ok", {"feeds": {"syslog": {"status": "ok"}}}, "green"),
    ("tunnel down", {"tunnel_up": False}, "red"),
    ("member fail", {"members": {"pyats": {"status": "fail", "ran_at": NOW - 5, "summary": "boom"}}}, "red"),
]


@pytest.mark.parametrize("name,src,want", TABLE, ids=[t[0] for t in TABLE])
def test_colour_rule_table(name, src, want):
    assert b(**src)["status"] == want


def test_unknown_without_evidence_is_ignored():
    assert ch.colour([{"id": "x", "status": "unknown", "evidence": ""}]) == "green"


def test_reason_names_worst_finding_with_evidence():
    v = b(heartbeat={"cve": hb("warn", detail="2 new CVEs"), "psirt": hb("fail", detail="advisory SA-1 affects this release")})
    assert v["status"] == "red"
    assert "psirt" in v["reason"] and "advisory SA-1" in v["reason"] and "1 other finding." in v["reason"]
    assert v["reason"].count(". ") == 0 or v["reason"].endswith(".")


def test_green_reason_and_shape():
    v = b(heartbeat={"cve": hb("pass", ago=120)}, name="lab", hostname="c9300", edge_url="https://h:8443/edge",
          restconf={"at": NOW, "cpu": {"five-minutes": 5}, "memory": {"used_pct": 40}, "temperature": [{"name": "a", "reading": 41, "state": "Norm"}]})
    assert v["status"] == "green" and v["reason"].startswith("All ") and v["gauges"] == {"cpu_pct": 5.0, "mem_pct": 40.0, "temp_c": 41.0}
    assert set(v) == {"status", "reason", "checks", "gauges", "updated_at", "edge_url", "name", "device"}
    assert all(set(c) == {"id", "status", "headline", "evidence", "ran_ago_s"} for c in v["checks"])
    assert v["edge_url"] == "https://h:8443/edge" and v["updated_at"] == NOW


def test_never_carries_token_shaped_strings():
    tok = "sk-" + "a" * 40
    v = b(heartbeat={"x": hb("warn", detail=f"key {tok} leaked\x00")})
    assert tok not in json.dumps(v) and "[redacted]" in json.dumps(v)


def test_edge_url():
    assert ch.edge_url({"NETCLAW_EDGE_HOSTNAME": "a.example.com"}) == "https://a.example.com:8443/edge"
    assert ch.edge_url({"NETCLAW_EDGE_HOSTNAME": "a.example.com", "NETCLAW_EDGE_PORT": "443"}) == "https://a.example.com/edge"
    assert ch.edge_url({"NETCLAW_EDGE_HOSTNAME": "bad host/x"}) is None and ch.edge_url({}) is None


def test_write_is_atomic_0600(tmp_path):
    env = {"NETCLAW_EDGE_DATA": str(tmp_path)}
    p = ch.write(env, b(heartbeat={"cve": hb("pass")}))
    assert p == tmp_path / "run" / "catclaw-health.json" and stat.S_IMODE(p.stat().st_mode) == 0o600
    assert json.loads(p.read_text())["status"] == "green" and not list(p.parent.glob("*.tmp"))


class _Feeds:
    def status(self): return {"syslog": {"status": "ok"}}


class _RT:
    def __init__(self, d):
        self.env = {"NETCLAW_EDGE_DATA": str(d), "NETCLAW_EDGE_HOSTNAME": "edge.example.com"}
        self.feeds = _Feeds()


def test_collect_and_thread(tmp_path):
    (tmp_path / "heartbeat").mkdir()
    (tmp_path / "heartbeat" / "cve.json").write_text(json.dumps({"status": "pass", "ran_at": time.time() - 30, "detail": "ok"}))
    (tmp_path / "heartbeat" / "index.json").write_text("{}")
    (tmp_path / "member-results").mkdir()
    (tmp_path / "member-results" / "netbox.json").write_text(json.dumps({"status": "warn", "ran_at": time.time(), "summary": "3 drifts"}))
    rt = _RT(tmp_path)
    v = ch.health_now(rt)
    assert v["status"] == "yellow" and v["edge_url"] == "https://edge.example.com:8443/edge"
    assert {c["id"] for c in v["checks"]} == {"hb:cve", "member:netbox", "feed:syslog"}
    t = ch.start(rt, interval=0.05)
    assert ch.start(rt) is t
    for _ in range(100):
        if ch.health_path(rt.env).exists():
            break
        time.sleep(0.05)
    t.stop()
    assert json.loads(ch.health_path(rt.env).read_text())["status"] == "yellow"


def test_member_evidence_leads_with_the_finding_not_the_preamble():
    ch = __import__("catclaw_health")
    raw = ("**Device:** cat9300 (Catalyst 9300, IOS-XE 26.02.01) Audit date: 2026-12-26 All checks were read-only. They used the running config, "
           "show aaa servers and show ip http server status. The default privilege-15 account 'cisco' still exists. The HTTP server is enabled with no access class.")
    got = ch._check("hb:x", "critical", "h", raw)["evidence"]
    assert got.startswith("The default privilege-15 account") and "**" not in got and "read-only" not in got.split(".")[0]
    assert ch._check("hb:x", "ok", "h", "all good")["evidence"] == "all good"       # short text is untouched

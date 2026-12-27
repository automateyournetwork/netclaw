import json
from starlette.testclient import TestClient
from edge_app import build_app
from runtime import Runtime
from auth import AuthError


def make(tmp_path, privs):
    env = {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_TLS": "0", "C9K_HOST": "", "SYSLOG_PORT": "0", "SNMPTRAP_PORT": "0"}
    rt = Runtime(env)
    def checker(u, p):
        if u == "down": raise AuthError("device_unreachable", "x")
        return privs.get(u) if p == "pw" else None
    rt.auth.check = checker
    return TestClient(build_app(rt), follow_redirects=False), rt


def login(c, u, p="pw"):
    return c.post("/auth/login", data={"username": u, "password": p})


def test_health_is_open_and_has_no_device_data(tmp_path):
    c, _ = make(tmp_path, {})
    r = c.get("/healthz").json()
    assert r["ok"] and "device" not in r and "user" not in json.dumps(r)


def test_everything_else_needs_sign_in(tmp_path):
    c, _ = make(tmp_path, {})
    assert c.get("/edge").status_code == 303
    assert c.get("/edge/api/events").status_code == 401
    assert c.post("/edge/api/change/propose", json={}).status_code == 401
    assert c.get("/hud/").status_code == 303


def test_signin_roles_and_write_gate(tmp_path):
    c, _ = make(tmp_path, {"admin": 15, "viewer": 3, "zero": 0})
    assert login(c, "admin", "bad").headers["location"].startswith("/?e=")
    assert login(c, "zero").headers["location"].startswith("/?e=")
    assert login(c, "viewer").headers["location"] == "/edge"
    assert c.get("/edge/api/events").status_code == 200
    r = c.post("/edge/api/change/propose", json={"operation": "create", "target": "vlan 9", "cli": ["vlan 9"]})
    assert r.status_code == 403 and r.json()["code"] == "privilege"


def test_unreachable_device_fails_closed(tmp_path):
    c, _ = make(tmp_path, {})
    assert login(c, "down").status_code == 503
    assert c.get("/edge").status_code == 303


def test_lockout_after_failures(tmp_path):
    c, _ = make(tmp_path, {"admin": 15})
    for _ in range(5):
        login(c, "admin", "bad")
    assert login(c, "admin", "pw").headers["location"] == "/?e=2"


def test_logout_summarizes_session(tmp_path):
    c, rt = make(tmp_path, {"admin": 15})
    login(c, "admin")
    c.get("/auth/logout")
    assert "session_summary" in (tmp_path / "audit" / "audit.jsonl").read_text()
    assert c.get("/edge").status_code == 303


def test_hud_page_and_state(tmp_path):
    c, _ = make(tmp_path, {"op": 15, "viewer": 3})
    assert c.get("/edge").status_code == 303 and c.get("/edge/api/state").status_code == 401
    login(c, "op")
    page = c.get("/edge")
    assert page.status_code == 200 and "NetClaw Edge" in page.text and "Change workflow" in page.text
    st = c.get("/edge/api/state").json()
    assert st["user"] == "op" and st["role"] == "approver" and "feeds" in st and st["egress"] == "off"
    c2, _ = make(tmp_path / "b", {"viewer": 3}) if (tmp_path / "b").mkdir() is None else (None, None)
    login(c2, "viewer")
    assert c2.get("/edge/api/state").json()["role"] == "read-only"
    assert c2.post("/edge/api/change/propose", json={"operation": "create", "target": "x", "diff": "x", "netconf": "<a/>"}).status_code == 403


class FakeRouter:
    """Stands in for the warmer socket: records each delegation and answers like the warmer would."""
    def __init__(self, text="CVE look-up done. VERDICT: pass", ok=True, **extra):
        self.calls, self.text, self.ok, self.extra = [], text, ok, extra

    def __call__(self, req, timeout):
        self.calls.append(req)
        if not self.ok:
            return {"ok": False, **self.extra}
        return {"ok": True, "member": req["member"], "task_id": "t1", "state": "completed", "text": self.text, **self.extra}


def delegating(rt, router, wait_s=5):
    import member_delegate
    rt._delegator = member_delegate.Delegator(rt.env, router=router, wait_s=wait_s)
    rt.device = lambda: type("D", (), {"t": type("T", (), {"run": staticmethod(lambda c: "Cisco IOS XE Software, Version 26.02.01\n")})()})()
    return router


def test_member_api_delegates_to_the_member(tmp_path):
    c, rt = make(tmp_path, {"op": 15})
    router = delegating(rt, FakeRouter())
    assert c.post("/edge/api/member/cve/check", json={}).status_code == 401
    login(c, "op")
    r = c.post("/edge/api/member/cve/check", json={"release": "26.2.1"}).json()
    assert r["ok"] and r["member"] == "cve" and r["status"] == "healthy" and r["source"] == "member" and "VERDICT: pass" in r["text"]
    call = router.calls[0]
    assert call["op"] == "delegate" and call["member"] == "cve" and call["capability"] == "nvd-cve" and "26.2.1" in call["input"]
    r = c.post("/edge/api/member/netbox/device", json={"name": "cat9300"}).json()
    assert r["ok"] and router.calls[1]["capability"] == "netbox-reconcile" and "cat9300" in router.calls[1]["input"]
    assert c.post("/edge/api/member/nope/x", json={}).status_code == 404


def test_state_has_protocol_cards_and_tests_run_in_the_pyats_member(tmp_path):
    c, rt = make(tmp_path, {"op": 15})
    login(c, "op")
    import protocols
    rt._pw = protocols.ProtocolWatch(lambda cmd: "router bgp 65010\n" if "running-config" in cmd else "", ttl=0)
    st = c.get("/edge/api/state").json()
    assert "bgp" in st["protocols"] and st["tests"] and st["hostname"]
    results = {"feeds": {"status": "pass", "detail": "all four feeds"}}
    router = delegating(rt, FakeRouter(text="ran\nRESULTS_JSON: " + json.dumps(results) + "\nVERDICT: pass"))
    r = c.post("/edge/api/tests", json={"tests": ["feeds"]}).json()
    assert r["ok"] and r["results"] == results and r["engine"] == "pyATS AEtest (member)" and r["ran_at"]
    call = router.calls[0]
    assert call["member"] == "pyats" and call["capability"] == "pyats-edge-aetest" and "--tests feeds" in call["input"]


# ---- capabilities / adaptive dashboard -------------------------------------------------------------------------------
def _caps_client(tmp_path, extra=None, risk=False, bgp=False):
    import protocols
    env = {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_TLS": "0", "C9K_HOST": "", "SYSLOG_PORT": "0", "SNMPTRAP_PORT": "0", **(extra or {})}
    rt = Runtime(env)
    rt.auth.check = lambda u, p: 15 if p == "pw" else None
    rt._pw = protocols.ProtocolWatch(lambda cmd: ("router bgp 65010\n" if bgp else "") if "running-config" in cmd else "", ttl=0)
    if risk:
        (tmp_path / "risk-enabled").write_text("1")
    c = TestClient(build_app(rt), follow_redirects=False)
    c.post("/auth/login", data={"username": "op", "password": "pw"})
    return c, rt


def test_capabilities_minimal_config(tmp_path):
    c, _ = _caps_client(tmp_path)
    cap = c.get("/edge/api/state").json()["capabilities"]
    assert cap["feeds"] and cap["interfaces"] and cap["events"] and cap["change_workflow"]
    assert not any(cap["protocols"].values())
    assert not (cap["netbox"] or cap["psirt"] or cap["cve"] or cap["pyats"] or cap["security"] or cap["tunnel"] or cap["snmpv3"] or cap["cr_hook"])
    assert cap["members"] == [] and cap["schedules"] == {} and cap["tests_engine"] is None and cap["tests"] is False and cap["auth"] is None
    assert cap["vitals"] == {"cpu": False, "memory": False, "temperature": False}


def test_capabilities_full_config_and_member_status(tmp_path):
    (tmp_path / "member-results").mkdir()
    ran = __import__("time").time() - 120
    (tmp_path / "member-results" / "netbox.json").write_text(json.dumps({"ran_at": ran, "status": "healthy", "summary": "in sync"}))
    (tmp_path / "members-status.json").write_text(json.dumps({"members": {"netbox": {"mode": "warm", "state": "ready", "last_result": "in sync", "rss_mb": 40},
                                                                          "pyats": {"mode": "cold", "state": "stopped"},
                                                                          "psirt": {"state": "failed"}}}))
    c, rt = _caps_client(tmp_path, {"NETCLAW_EDGE_NO_CREDENTIALS_HERE": "1", "NETCLAW_EDGE_TUNNEL_SECRET": "x", "NETCLAW_EDGE_AUTH": "tacacs",
                                     "NETCLAW_EDGE_TACACS_SERVERS": "10.0.0.5", "NETCLAW_EDGE_TACACS_SECRET": "s"}, risk=True, bgp=True)
    cap = c.get("/edge/api/state").json()["capabilities"]
    assert cap["protocols"] == {"bgp": True, "ospf": False, "isis": False, "eigrp": False, "evpn": False} and cap["routing"] is True
    assert cap["netbox"] and cap["pyats"] and cap["tests"] and cap["tests_engine"] == "pyats-member" and cap["psirt"]   # known to the RISK
    assert not cap["cve"]                                                                                                # no cve member
    assert cap["tunnel"] and cap["risk"] and cap["auth"] == "tacacs"
    ms = {m["name"]: m for m in cap["members"]}
    assert ms["netbox"]["mode"] == "warm" and ms["pyats"]["mode"] == "cold" and ms["psirt"]["state"] == "failed" and "cve" not in ms
    s = cap["schedules"]["netbox"]
    assert s["interval_s"] == 1800 and not s["stale"] and 100 < s["age_s"] < 200 and s["summary"] == "in sync"
    assert cap["schedules"]["psirt"]["stale"] and cap["schedules"]["psirt"]["last_run_at"] is None and "cve" not in cap["schedules"]


def test_credentials_in_the_edge_environment_never_make_a_member_available(tmp_path):
    """A secret or URL in the Border/Edge env is not a member: availability comes from the RISK's own state."""
    (tmp_path / "members-status.json").write_text("{not json")
    env = {"NETBOX_URL": "http://nb", "NETBOX_TOKEN": "t", "CISCO_PSIRT_OPENVULN_API_KEY": "k", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET": "s",
           "NVD_API_KEY": "n", "HTTPS_PROXY": "http://127.0.0.1:3128", "NETCLAW_PYATS_URL": "http://127.0.0.1:8770", "NETCLAW_NETBOX_URL": "http://nb"}
    c, rt = _caps_client(tmp_path, env, risk=True)
    cap = c.get("/edge/api/state").json()["capabilities"]
    assert not (cap["netbox"] or cap["psirt"] or cap["cve"] or cap["pyats"] or cap["tests"]) and cap["members"] == []
    class T: up = True; allow = ("api.anthropic.com", "services.nvd.nist.gov")
    rt.tunnel = T()
    rt._caps_cache = None
    assert c.get("/edge/api/state").json()["capabilities"]["cve"] is False


def test_unroutable_member_is_reported_from_the_border_health(tmp_path, monkeypatch):
    import capabilities
    (tmp_path / "members-status.json").write_text(json.dumps({"members": {"cve": {"mode": "cold", "state": "ready"}}}))
    monkeypatch.setattr(capabilities, "border_members", lambda env, timeout=1.5: {"cve": {"live": True, "routable": False,
                        "reason": "skill nvd-cve not loadable (missing_requirements; missing env: NVD_MCP_SCRIPT)"}})
    c, rt = _caps_client(tmp_path, risk=True)
    m = c.get("/edge/api/state").json()["capabilities"]["members"][0]
    assert m["routable"] is False and "NVD_MCP_SCRIPT" in m["unroutable_reason"]


def test_protocol_capability_survives_a_failed_read(tmp_path):
    import capabilities
    class R: env = {"NETCLAW_EDGE_DATA": str(tmp_path)}
    r = R()
    assert capabilities.compute(r, {"ospf": {"configured": True}})["protocols"]["ospf"]
    assert capabilities.compute(r, {"_error": "x"})["protocols"]["ospf"]


def test_hud_html_gates_every_card_on_capabilities(tmp_path):
    import re
    from hud_page import PAGE
    cards = re.findall(r'<div class="card[^>]*>', PAGE)
    assert cards and all("data-cap=" in t for t in cards), [t for t in cards if "data-cap=" not in t]
    for needle in ("function applyCaps", "e.hidden=!on", "capOn('protocols.'", "CAP_LOADERS", "id=memcard", "gohud", "Go to the NetClaw HUD"):
        assert needle in PAGE
    assert ".card[hidden]" in PAGE and "display:flex;flex-wrap:wrap" in PAGE and "grid-template-columns" not in PAGE   # reflow, no grid gaps
    assert "data-cap=vitals.cpu" in PAGE and "data-cap=psirt" in PAGE and "data-cap=netbox" in PAGE and "data-cap=cve" in PAGE
    assert "data-cap=tunnel" in PAGE and "data-sched=pyats" in PAGE
    assert "psirt().then(cve" not in PAGE and "setTimeout(netbox" not in PAGE                    # no unconditional member loads
    c, _ = _caps_client(tmp_path)
    assert "applyCaps" in c.get("/edge").text

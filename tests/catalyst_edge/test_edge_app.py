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


def test_member_api_runs(tmp_path, monkeypatch):
    import members
    monkeypatch.setattr(members, "netbox_device", lambda env, name: {"member": "netbox", "ok": True, "found": True, "device": {"name": name}})
    monkeypatch.setattr(members, "cve_check", lambda env, rel, limit=15: {"member": "cve", "ok": True, "release": rel})
    c, rt = make(tmp_path, {"op": 15})
    assert c.post("/edge/api/member/cve/check", json={}).status_code == 401
    login(c, "op")
    r = c.post("/edge/api/member/netbox/device", json={"name": "cat9300"})
    assert r.status_code == 200 and r.json()["found"]
    assert c.post("/edge/api/member/cve/check", json={"release": "26.2.1"}).json()["release"] == "26.2.1"
    assert c.post("/edge/api/member/nope/x", json={}).status_code == 404


def test_state_has_protocol_cards_and_tests_run(tmp_path):
    c, rt = make(tmp_path, {"op": 15})
    login(c, "op")
    import protocols
    rt._pw = protocols.ProtocolWatch(lambda cmd: "router bgp 65010\n" if "running-config" in cmd else "", ttl=0)
    st = c.get("/edge/api/state").json()
    assert "bgp" in st["protocols"] and st["tests"] and st["hostname"]
    r = c.post("/edge/api/tests", json={"tests": ["feeds"]}).json()
    assert r["ok"] and "feeds" in r["results"] and r["results"]["feeds"]["status"] in ("pass", "fail", "warn")
    assert c.post("/edge/api/tests", json={}).status_code == 200

from pathlib import Path

from starlette.testclient import TestClient
from edge_app_main import build_app
from runtime import Runtime

URL = "https://switch.example"
SESSION = "/api/hud/owner/session"
EDGE = "/api/hud/edge/"


def client(env):
    rt = Runtime(env)
    app = build_app(rt)
    rt.auth.login = lambda user, password, src: (rt.sessions.create(user, 15, "approver", src), {})
    return rt, TestClient(app, base_url=URL, follow_redirects=False)


def test_no_discovery_by_default(env):
    rt, c = client(env)
    assert c.get("/api/runtime").status_code == 401
    assert c.get(SESSION).status_code == 404
    assert c.get(EDGE + "status").status_code == 404


def test_native_reads_are_bound_to_switch_and_separate_from_browser(env):
    rt, c = client(dict(env, NETCLAW_NXOS_CLIENTS="1"))
    discovery = c.get("/api/runtime").json()
    p = discovery["capabilities"]["edgeProfile"]
    assert p["platform"] == "nxos" and p["writes"] is False and "refconfig" not in p["features"]
    assert env["NETCLAW_NXOS_DEVICE"] not in str(discovery)
    assert c.get(EDGE + "cards").status_code == 401
    native = discovery["installationId"]
    hdr = {"Origin": URL, "X-NetClaw-Owner-Bootstrap": "1", "X-NetClaw-Installation": native}
    body = {"username": "alice", "password": "example-only"}
    for origin in ("https://other.example", "http://switch.example"):
        assert c.post(SESSION, headers={**hdr, "Origin": origin}, json=body).status_code == 403
    assert c.post(SESSION, headers={**hdr, "X-NetClaw-Installation": "other"}, json=body).status_code == 409
    login = c.post(SESSION, headers=hdr, json=body)
    assert login.status_code == 200 and login.json()["principal"]["subject"] == "alice"
    assert "Secure" in login.headers["set-cookie"] and "HttpOnly" in login.headers["set-cookie"]
    assert c.get(SESSION).json()["installation_id"] == native
    assert c.get("/edge/api/nexus").status_code == 401
    assert c.get(EDGE + "status", headers={"X-NetClaw-Installation": "wrong"}).status_code == 409
    for route, key in (
        ("status", "catclaw"),
        ("cards", "cards"),
        ("cards/evpn", "data"),
        ("findings", "findings"),
        ("explain?card=evpn", "reason"),
        ("members", "members"),
        ("neighbours", "routing"),
        ("timeline", "entries"),
    ):
        r = c.get(EDGE + route, headers=hdr)
        assert r.status_code == 200 and key in r.json(), (route, r.text)
    assert c.get(EDGE + "status").json()["catclaw"]["status"] == "unknown"
    assert c.get(EDGE + "refconfig/running").status_code == 404
    assert c.post(EDGE + "handoff").status_code == 404
    assert c.post(EDGE + "cards/evpn").status_code == 405
    assert c.get(EDGE + "cards/anything").status_code == 404
    assert c.delete(SESSION, headers=hdr).status_code == 403
    c.cookies.set(rt.nexus_cookie, rt.sessions.create("bob", 1, "viewer", "browser"))
    assert c.get("/api/runtime").json()["installationId"] != native
    assert c.get(SESSION).json()["principal"]["subject"] == "alice"
    assert c.delete(SESSION, headers={**hdr, "X-NetClaw-CSRF": login.json()["csrf_token"]}).status_code == 200
    assert c.get(EDGE + "status").status_code == 401
    assert c.get("/edge/api/nexus").json()["user"] == "bob"


def test_canvas_identity_probe_discloses_no_switch_user(env):
    rt, c = client(env)
    who = "/api/hud/whoami"
    assert c.get(who).status_code == 401
    c.cookies.set(rt.nexus_cookie, rt.sessions.create("alice", 1, "viewer", "browser"))
    response = c.get(who)
    assert response.json() == {"signIn": "switch", "identity": None}
    assert "no-store" in response.headers["cache-control"]


def test_authenticated_chat_and_canvas_load_the_installed_script_bytes(env):
    root = Path(__file__).resolve().parents[2]
    dist = root / "deploy" / "catalyst-edge" / "chat-dist"
    edge = root / "mcp-servers" / "catalyst-edge-mcp"
    rt, c = client(dict(env, NETCLAW_EDGE_CHAT_DIST=str(dist)))
    scripts = {
        "/chat/ext.js": edge / "chat_ext.js",
        "/chat/wake.js": edge / "chat_wake.js",
        "/edge/nexus/chat.js": edge / "nxos/static/chat.js",
    }
    for path in ("/chat/ext.js", "/chat/wake.js"):
        assert c.get(path).status_code == 401
    c.cookies.set(rt.nexus_cookie, rt.sessions.create("alice", 1, "viewer", "browser"))
    for path in ("/chat", "/chat/canvas"):
        page = c.get(path)
        assert page.status_code == 200
        assert 'src="/chat/ext.js"' in page.text and 'src="/edge/nexus/chat.js"' in page.text
        assert 'src="/chat/wake.js"' not in page.text
    for path, src in scripts.items():
        response = c.get(path)
        assert response.status_code == 200 and response.content == src.read_bytes()
        assert "javascript" in response.headers["content-type"]
        assert "no-store" in response.headers["cache-control"]

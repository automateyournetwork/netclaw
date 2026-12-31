import re

from edge_app_main import build_app
from runtime import Runtime
from starlette.testclient import TestClient


def test_browser_holds_two_distinct_switches_and_layout_scopes(env, tmp_path):
    def app(device):
        rt = Runtime(dict(env, NETCLAW_EDGE_DATA=str(tmp_path / device), NETCLAW_NXOS_DEVICE=device))
        c = TestClient(build_app(rt), base_url="https://example.test", follow_redirects=False)
        c.cookies.set(rt.nexus_cookie, rt.sessions.create("owner", 15, "approver", "client"))
        return rt, c

    a, c = app("A")
    b, d = app("B")
    assert a.nexus_cookie != b.nexus_cookie
    d.cookies.update(c.cookies)
    c.cookies.update(d.cookies)
    old = c.get("/edge/api/nexus").json()
    other = d.get("/edge/api/nexus").json()
    assert old["user"] == other["user"] == "owner" and old["scope"] != other["scope"]
    assert old["scope"] == c.get("/api/runtime").json()["installationId"]
    chat = c.get("/chat")
    assert chat.status_code == 200 and f'data-scope="{old["scope"]}"' in chat.text
    assert c.get("/edge").headers["set-cookie"].startswith(a.nexus_cookie + "=")
    assert c.get("/auth/logout").headers["set-cookie"].startswith(a.nexus_cookie + "=")
    assert c.get("/edge/api/nexus").status_code == 401
    assert d.get("/edge/api/nexus").status_code == 200
    c.cookies.set(a.nexus_cookie, a.sessions.create("viewer", 1, "viewer", "client"))
    data = c.get("/edge/api/nexus").json()
    assert data["scope"] != old["scope"]
    assert re.fullmatch(r"[0-9a-f-]{36}", data["scope"])


def test_chat_count_is_session_local_and_only_counts_success(env):
    rt = Runtime(env)
    client = TestClient(build_app(rt), base_url="https://example.test", follow_redirects=False)
    api = "/edge/api/nexus"
    viz = "/edge/viz/api/snapshot"
    assert client.get(viz).status_code == 401
    for _ in range(2):
        client.cookies.set(rt.nexus_cookie, rt.sessions.create("viewer", 1, "viewer", "client"))
        info = client.get(api).json()
        assert info["chat_usage"] == {"answers": 0, "last": None}
        assert info["chat"] == "local"
        headers = {"X-NetClaw-Installation": info["scope"]}
        assert client.post("/api/chat", headers=headers, json={}).status_code == 401
        assert client.get(viz).json()["chat_usage"] == info["chat_usage"]
        turn = {"message": "How is EVPN?", "hudThread": "chat-5467fb96-7a00-4d5d-808a-046bb5980f15"}
        response = client.post("/api/chat", headers=headers, json=turn)
        assert response.status_code == 200 and not response.json()["fromGateway"]
        usage = client.get(api).json()["chat_usage"]
        assert set(usage) == {"answers", "last"} and usage["answers"] == 1 and usage["last"] > 0
        assert client.get(viz).json()["chat_usage"] == usage
        client.get("/auth/logout")
        assert client.get(api).status_code == 401


def test_viz_login_target_is_fixed_and_uses_switch_session(env, monkeypatch):
    rt = Runtime(env)
    c = TestClient(build_app(rt), base_url="https://example.test", follow_redirects=False)
    assert c.get("/viz").headers["location"] == "/?view=viz"
    assert c.get("/edge/viz").headers["location"] == "/?view=viz"
    assert c.get("/edge").headers["location"] == "/"
    monkeypatch.setattr(
        rt.auth, "login", lambda *args: (rt.sessions.create("viewer", 1, "viewer", "client"), {})
    )
    signed_in = c.post("/auth/login?view=viz", data={"username": "viewer"})
    assert signed_in.status_code == 303 and signed_in.headers["location"] == "/viz"
    assert c.get("/?view=viz").headers["location"] == "/viz"
    assert c.get("/viz").status_code == 200
    assert c.get("/?view=//elsewhere").headers["location"] == "/edge"
    assert c.post("/auth/login?view=https://elsewhere").headers["location"] == "/edge"
    assert c.post("/auth/login?view=viz", headers={"origin": "https://elsewhere"}).status_code == 403


def test_only_the_local_hud_alias_routes_to_the_authenticated_dashboard(env, monkeypatch):
    rt = Runtime(env)
    c = TestClient(build_app(rt), base_url="https://example.test", follow_redirects=False)
    alias = "/edge/nexus/leaf-a"
    response = c.get(alias + "?next=https://elsewhere.example")
    assert response.status_code == 303 and response.headers["location"] == "/edge"
    assert response.headers["cache-control"] == "no-store"
    assert c.get("/edge").headers["location"] == "/"
    assert c.get("/edge/api/nexus").status_code == 401
    for path in ("/edge/nexus/leaf-b", "/edge/nexus/.env", alias + "/next"):
        assert c.get(path).status_code == 404
    assert c.get("/edge/nexus/fabric.js").status_code == 200
    monkeypatch.setattr(
        rt.auth, "login", lambda *args: (rt.sessions.create("viewer", 1, "viewer", "client"), {})
    )
    assert c.post("/auth/login", data={"username": "viewer"}).headers["location"] == "/edge"
    assert c.get(alias, follow_redirects=True).url.path == "/edge"
    assert c.get("/edge").status_code == 200
    c.get("/auth/logout")
    assert c.get(alias, follow_redirects=True).url.path == "/"

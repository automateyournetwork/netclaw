import re
from starlette.testclient import TestClient
from edge_app_main import build_app
from runtime import Runtime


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

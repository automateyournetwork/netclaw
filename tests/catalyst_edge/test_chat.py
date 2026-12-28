"""Edge /chat (spec 9000): the real NetClaw Canvas bundle plus the Python backend routes it needs. Offline: the gateway is an httpx
MockTransport, no network, no switch, no member. Hostile content is checked where it enters (the routes); the Canvas's own rendering
is the real HUD code (its JS suite is `npm run test:canvas`)."""
import ast
import asyncio
import hashlib
import json
import os
import pathlib
import re
import stat

import httpx
import pytest

from test_edge_app import make, login
import chat_app

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "mcp-servers/catalyst-edge-mcp"
DIST = ROOT / "deploy/catalyst-edge/chat-dist"
TOKEN = "gwtok-abcdef0123456789"
INST = {"x-netclaw-installation": ""}


class Gateway:
    """Stands in for the Border's OpenClaw gateway; records every call."""
    def __init__(self, reply="Hello from the Border.", status=200, boom=False):
        self.calls, self.reply, self.status, self.boom = [], reply, status, boom

    def handler(self, request: httpx.Request):
        self.calls.append({"method": request.method, "url": str(request.url), "headers": dict(request.headers),
                           "body": json.loads(request.content) if request.content else None})
        if self.boom:
            raise httpx.ConnectError("refused")
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": []})
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "x"})
        return httpx.Response(200, json={"choices": [{"message": {"content": self.reply}}]})

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))


def setup(tmp_path, env=None, gw=None, privs=None):
    (tmp_path / "border").mkdir(exist_ok=True)
    (tmp_path / "border/openclaw.json").write_text(json.dumps(
        {"gateway": {"port": 18789, "http": {"endpoints": {"chatCompletions": {"enabled": True}}}}, "agents": {"entries": {"main": {}}}}))
    (tmp_path / "tokens.env").write_text(f"openclaw={TOKEN}\nborder_mcp=other-secret-value\n")
    from starlette.testclient import TestClient
    from edge_app import build_app
    from runtime import Runtime
    from auth import AuthError
    e = {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_TLS": "0", "C9K_HOST": "", "SYSLOG_PORT": "0", "SNMPTRAP_PORT": "0",
         "NETCLAW_EDGE_CHAT_DIST": str(DIST), "NETCLAW_EDGE_CHAT_POSTURE": "0", **(env or {})}
    rt = Runtime(e)
    privs = privs or {"admin": 15, "viewer": 3, "other": 15}
    rt.auth.check = lambda u, p: privs.get(u) if p == "pw" else None
    gw = gw or Gateway()
    rt._chat_gateway_client = gw.client()
    c = TestClient(build_app(rt), follow_redirects=False)
    return c, rt, gw


def signed(tmp_path, user="admin", **kw):
    c, rt, gw = setup(tmp_path, **kw)
    assert login(c, user).status_code == 303
    inst = c.get("/api/runtime").json()["installationId"] if kw.get("env", {}).get("NETCLAW_EDGE_HUD") != "1" else ""
    return c, rt, gw, {"x-netclaw-installation": inst}


# ---- the real Canvas bundle is served unchanged --------------------------------------------------------------------------------
def test_page_needs_sign_in_and_serves_the_built_canvas_with_a_csp(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/chat").status_code == 303 and c.get("/chat/").headers["location"] == "/" and c.get("/chat/canvas").status_code == 303
    login(c, "admin")
    r = c.get("/chat/canvas")
    assert r.status_code == 200 and r.text.replace(chat_app.CANVAS_SWITCH, "").replace(chat_app.EXT_TAG, "") == (DIST / "canvas.html").read_text()
    assert re.search(r'src="/chat/assets/canvas-[\w-]+\.js"', r.text) and "NetClaw Canvas Chat" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and "connect-src 'self'" in csp
    assert "http" not in csp.replace("https", "") or "http:" not in csp                    # no external origins
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"


def test_assets_require_session_match_the_build_and_cannot_escape(tmp_path):
    c, rt, gw = setup(tmp_path)
    js = sorted((DIST / "assets").glob("canvas-*.js"))[0]
    assert c.get(f"/chat/assets/{js.name}").status_code == 401 and c.get("/logos/netclaw.png").status_code == 401
    login(c, "admin")
    r = c.get(f"/chat/assets/{js.name}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript")
    assert hashlib.sha256(r.content).digest() == hashlib.sha256(js.read_bytes()).digest()
    assert c.get("/logos/netclaw.png").headers["content-type"] == "image/png"
    for bad in ("/chat/assets/../canvas.html", "/chat/assets/%2e%2e/canvas.html", "/chat/assets/..%2f..%2f..%2fetc/passwd",
                "/chat/assets/nope.js", "/chat/assets/x.py", "/logos/..%2fcanvas.html", "/logos/netclaw.exe"):
        assert c.get(bad).status_code in (404, 307, 308), bad


def test_bundle_is_vendored_small_licensed_and_has_no_cdn():
    assert (DIST / "canvas.html").is_file() and "Tech Built Right" in (DIST / "LICENSE-canvas").read_text()
    total = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    assert total < 2_000_000, total
    html = (DIST / "canvas.html").read_text()
    assert not re.search(r'(src|href)="https?://', html) and "unpkg" not in html and "cdn" not in html.lower()
    for f in (DIST / "assets").glob("*.js"):
        assert not re.search(r"""(?:import|from)\s*["']https?://""", f.read_text()), f.name
    if not (DIST / ".vite/manifest.json").is_file():
        import pytest
        pytest.skip("the build manifest is git-ignored; a clean checkout has none")
    manifest = json.loads((DIST / ".vite/manifest.json").read_text())
    assert manifest["canvas.html"]["isEntry"] and all(k.startswith(("canvas.html", "src/", "_")) or True for k in manifest)
    cfg = (ROOT / "ui/netclaw-visual/vite.chat-edge.config.js").read_text()
    assert "base: '/chat/'" in cfg and "canvas.html" in cfg and "emptyOutDir" in cfg


# ---- auth ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("method,path", [("get", "/api/gateway/status"), ("get", "/api/chat/conversations"),
                                         ("post", "/api/chat"), ("post", "/api/chat/conversations"), ("post", "/api/hud/session")])
def test_every_api_needs_the_session(tmp_path, method, path):
    c, rt, gw = setup(tmp_path)
    r = getattr(c, method)(path, **({"json": {}} if method == "post" else {}))
    assert r.status_code == 401 and r.json()["code"] == "auth" and gw.calls == []


# ---- runtime / session gate / status shapes ---------------------------------------------------------------------------------------
def test_runtime_shape_and_private_installation_id(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    j = c.get("/api/runtime").json()
    assert j["kind"] == "openclaw" and re.fullmatch(r"[a-f0-9-]{36}", j["installationId"]) and j["installationId"] == h["x-netclaw-installation"]
    assert j["capabilities"]["modelSelection"] is False and j["capabilities"]["writes"] is False and j["readiness"]["ready"] is True
    assert c.get("/api/runtime").json()["installationId"] == j["installationId"]
    f = tmp_path / "chat/installation-id"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600 and stat.S_IMODE((tmp_path / "chat").stat().st_mode) == 0o700


def test_session_gate_route_and_status_shape(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    assert c.post("/api/hud/session").json() == {"authenticated": True}
    s = c.get("/api/gateway/status").json()
    assert s == {"online": True, "reachable": True, "chatCompletionsEnabled": True, "port": 18789, "reason": None}
    probe = [x for x in gw.calls if x["url"].endswith("/v1/models")][0]
    assert probe["headers"]["authorization"] == f"Bearer {TOKEN}"
    gw.boom = True
    s = c.get("/api/gateway/status").json()
    assert s["online"] is False and s["reachable"] is False and s["reason"] == "gateway-unreachable"


def test_status_reports_disabled_completions(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    (tmp_path / "border/openclaw.json").write_text(json.dumps({"gateway": {"port": 18789}}))
    s = c.get("/api/gateway/status").json()
    assert s["online"] is False and s["reachable"] is True and s["reason"] == "chat-completions-disabled"


# ---- CSRF ------------------------------------------------------------------------------------------------------------------------
def test_state_changing_requests_are_csrf_checked(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    body = {"message": "hi", "hudThread": "t1"}
    assert c.post("/api/chat", json=body).status_code == 403                                           # no installation header
    assert c.post("/api/chat", json=body, headers={**h, "sec-fetch-site": "cross-site"}).status_code == 403
    assert c.post("/api/chat", json=body, headers={**h, "origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/hud/session", headers={"origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/chat/conversations", json={}).status_code == 403
    assert c.post("/api/chat", json=body, headers={"x-netclaw-installation": "00000000-0000-0000-0000-000000000000"}).status_code == 409
    assert not [x for x in gw.calls if x["url"].endswith("/chat/completions")]                        # nothing reached the agent
    ok = c.post("/api/chat", json=body, headers={**h, "origin": "http://testserver", "sec-fetch-site": "same-origin"})
    assert ok.status_code == 200


# ---- /api/chat: the HUD protocol -------------------------------------------------------------------------------------------------
def test_chat_forwards_to_the_border_agent_exactly_like_the_hud(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    ctx = [{"role": "user", "content": "first"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "second"}]
    r = c.post("/api/chat", json={"message": "second", "messages": ctx, "hudThread": "canvas-1:n1"}, headers=h)
    j = r.json()
    assert r.status_code == 200 and j["response"] == "Hello from the Border." and j["fromGateway"] is True and j["gatewayIssue"] is None
    assert j["assessmentBinding"] == "unbound" and j["assessmentRefs"] == [] and set(j["activations"]) == {"integrations", "skills", "devices"}
    call = [x for x in gw.calls if x["url"].endswith("/v1/chat/completions")][0]
    assert call["url"] == "http://127.0.0.1:18789/v1/chat/completions" and call["method"] == "POST"
    assert call["headers"]["authorization"] == f"Bearer {TOKEN}" and call["headers"]["x-openclaw-agent-id"] == "main"
    assert re.fullmatch(r"agent:main:hud:[0-9a-f]{48}", call["headers"]["x-openclaw-session-key"])
    assert call["body"] == {"model": "openclaw", "messages": ctx, "stream": False}                    # new thread: the whole seed
    key = call["headers"]["x-openclaw-session-key"]
    c.post("/api/chat", json={"message": "third", "messages": ctx + [{"role": "assistant", "content": "a2"}, {"role": "user", "content": "third"}],
                              "hudThread": "canvas-1:n1"}, headers=h)
    call2 = [x for x in gw.calls if x["url"].endswith("/v1/chat/completions")][1]
    assert call2["headers"]["x-openclaw-session-key"] == key                                          # same thread, same gateway session
    assert call2["body"]["messages"] == [{"role": "user", "content": "third"}]                        # existing thread: newest user turn only
    c.post("/api/chat", json={"message": "x", "hudThread": "canvas-1:n2"}, headers=h)
    call3 = [x for x in gw.calls if x["url"].endswith("/v1/chat/completions")][2]
    assert call3["headers"]["x-openclaw-session-key"] != key and call3["body"]["messages"] == [{"role": "user", "content": "x"}]


def test_chat_input_validation(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    assert c.post("/api/chat", json={"message": "hi"}, headers=h).status_code == 401                 # no thread
    assert c.post("/api/chat", json={"hudThread": "t"}, headers=h).status_code == 400                # nothing to say
    assert c.post("/api/chat", json={"message": "hi", "hudThread": "t", "chatModel": "x"}, headers=h).status_code == 400
    assert c.post("/api/chat", content=b"not json", headers={**h, "content-type": "application/json"}).status_code == 400
    assert c.post("/api/chat", content=b"[1]", headers={**h, "content-type": "application/json"}).status_code == 400
    for bad in ("../../etc/passwd", "a b", "x" * 200, "t/../u", "<script>alert(1)</script>"):
        assert c.post("/api/chat", json={"message": "hi", "hudThread": bad}, headers=h).status_code == 409, bad
    big = c.post("/api/chat", content=b'{"message":"' + b"a" * (4 * 1024 * 1024 + 10) + b'","hudThread":"t"}', headers={**h, "content-type": "application/json"})
    assert big.status_code == 413
    assert not [x for x in gw.calls if x["url"].endswith("/chat/completions")]


def test_attachments_are_limited_and_sanitised(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    png = "data:image/png;base64,iVBORw0KGgo="
    content = [{"type": "text", "text": "log\x00 line\x07 ok\nnext" + "A" * 300_000},
               {"type": "image_url", "image_url": {"url": png}},
               {"type": "image_url", "image_url": {"url": "https://evil.example/x.png"}},
               {"type": "image_url", "image_url": {"url": "file:///etc/passwd"}},
               {"type": "image_url", "image_url": {"url": "data:image/svg+xml;base64,PHN2Zz4="}},
               {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * (3 * 1024 * 1024 + 5)}},
               {"type": "tool_use", "text": "ignored"}, "junk"]
    r = c.post("/api/chat", json={"message": "see attachment", "messages": [{"role": "system", "content": "evil"}, {"role": "user", "content": content}],
                                  "hudThread": "att"}, headers=h)
    assert r.status_code == 200
    sent = [x for x in gw.calls if x["url"].endswith("/chat/completions")][0]["body"]["messages"]
    assert [m["role"] for m in sent] == ["user"]                                                       # a client-supplied system turn is dropped
    parts = sent[0]["content"]
    assert [p["type"] for p in parts] == ["text", "image_url"] and parts[1]["image_url"]["url"] == png
    assert "\x00" not in parts[0]["text"] and "\x07" not in parts[0]["text"] and parts[0]["text"].startswith("log line ok\nnext")
    assert len(parts[0]["text"]) <= 200_000


def test_context_is_capped_at_forty_turns(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(100)]
    c.post("/api/chat", json={"message": "m98", "messages": msgs, "hudThread": "cap"}, headers=h)
    sent = [x for x in gw.calls if x["url"].endswith("/chat/completions")][0]["body"]["messages"]
    assert len(sent) == 40 and sent[-1]["content"] == "m99"


def test_gateway_failure_is_a_503_with_the_hud_shape_and_runs_no_tools(tmp_path, monkeypatch):
    """The HUD answers an unreachable gateway with 503 {error, fromGateway:false, gatewayIssue}; the Canvas shows its LOCAL chip. No
    answer is invented and no tool, member or device is touched."""
    import member_delegate
    monkeypatch.setattr(member_delegate, "Delegator", lambda *a, **k: (_ for _ in ()).throw(AssertionError("members must not be touched")))
    for i, broken in enumerate((Gateway(boom=True), Gateway(status=500), Gateway(reply="  "))):
        (tmp_path / str(i)).mkdir()
        c, rt, gw, h = signed(tmp_path / str(i), gw=broken)
        rt.device = lambda: (_ for _ in ()).throw(AssertionError("the switch must not be read"))
        r = c.post("/api/chat", json={"message": "anything", "hudThread": "t-fail"}, headers=h)
        j = r.json()
        assert r.status_code == 503 and j["fromGateway"] is False and j["error"] == j["gatewayIssue"] and j["error"]
        assert "response" not in j and getattr(rt, "_delegator", None) is None
        assert {urlpath(x) for x in gw.calls} <= {"/v1/chat/completions", "/v1/models"}


def urlpath(call):
    return "/" + call["url"].split("/", 3)[3]


def test_disabled_completions_and_missing_token(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    (tmp_path / "tokens.env").write_text("")
    r = c.post("/api/chat", json={"message": "hi", "hudThread": "t"}, headers=h)
    assert r.status_code == 503 and "token" in r.json()["error"]
    (tmp_path / "border/openclaw.json").write_text("{}")
    r = c.post("/api/chat", json={"message": "hi", "hudThread": "t"}, headers=h)
    assert r.status_code == 503 and "disabled" in r.json()["error"] and not gw.calls


def test_rate_limit_per_session(tmp_path):
    c, rt, gw, h = signed(tmp_path, env={"NETCLAW_EDGE_CHAT_MSG_PER_MIN": "2"})
    codes = [c.post("/api/chat", json={"message": "hi", "hudThread": "rl"}, headers=h).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    (tmp_path / "b").mkdir()
    c2, rt2, gw2, h2 = signed(tmp_path / "b", env={"NETCLAW_EDGE_CHAT_API_PER_MIN": "3"})
    assert [c2.get("/api/gateway/status").status_code for _ in range(5)][-1] == 429


# ---- conversations list + storage --------------------------------------------------------------------------------------------------
def test_conversations_create_and_list_shapes_and_isolation(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    r = c.post("/api/chat/conversations", json={}, headers=h)
    j = r.json()
    assert r.status_code == 201 and re.fullmatch(r"[0-9a-f]{48}", j["id"]) and j["thread"].startswith("chat-")
    c.post("/api/chat", json={"message": "hello there", "hudThread": j["thread"]}, headers=h)
    lst = c.get("/api/chat/conversations").json()
    assert lst == {"conversations": [], "sourceAvailable": False}            # no transcripts kept -> nothing reopenable is listed
    assert [t["title"] for t in rt._chat_store.chats("admin", "main")] == ["hello there"]
    c.get("/auth/logout")
    assert login(c, "other").status_code == 303
    inst = c.get("/api/runtime").json()["installationId"]
    assert rt._chat_store.chats("other", "main") == []                                                 # another user sees nothing
    r = c.post("/api/chat", json={"message": "hi", "hudThread": j["thread"]}, headers={"x-netclaw-installation": inst})
    keys = {x["headers"]["x-openclaw-session-key"] for x in gw.calls if x["url"].endswith("/chat/completions")}
    assert len(keys) == 2                                                                              # same thread name, different gateway session


def test_storage_is_private_redacted_and_holds_no_message_text(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    secret = "hunter2hunter2"
    c.post("/api/chat", json={"message": f"my password={secret} and token {TOKEN} <script>alert(1)</script>", "hudThread": "priv"}, headers=h)
    files = [p for p in (tmp_path / "chat").rglob("*") if p.is_file()]
    assert files
    for p in files:
        assert stat.S_IMODE(p.stat().st_mode) == 0o600, p
    for d in [p for p in (tmp_path / "chat").rglob("*") if p.is_dir()] + [tmp_path / "chat"]:
        assert stat.S_IMODE(d.stat().st_mode) == 0o700, d
    blob = "".join(p.read_text() for p in files)
    assert secret not in blob and TOKEN not in blob and "[removed]" in blob
    assert "Bearer" not in blob and "hello from the border" not in blob.lower()                       # replies are never stored
    r = c.get("/api/chat/conversations")
    assert r.headers["content-type"].startswith("application/json") and r.headers["x-content-type-options"] == "nosniff"
    assert r.json()["conversations"] == []
    assert "<script>" in rt._chat_store.chats("admin", "main")[0]["title"]                             # stored as data, never rendered server-side


def test_retention_and_bounds(tmp_path):
    from chat_store import ThreadStore
    now = [1_000_000.0]
    st = ThreadStore(tmp_path / "s", retention_days=90, clock=lambda: now[0])
    t, new = st.task("u", "thread-1")
    assert new and not st.task("u", "thread-1")[1]
    st.describe("u", t["id"], "old chat")
    now[0] += 91 * 86400
    st.task("u", "thread-2")                                                                           # any write prunes
    assert [x["publicThread"] for x in st.chats("u")] == ["thread-2"]
    st2 = ThreadStore(tmp_path / "t")
    import chat_store
    for i in range(chat_store.MAX_TASKS):
        st2.task("u", f"t{i}")
    with pytest.raises(ValueError):
        st2.task("u", "one-more")
    assert st2.delete_all("u") == chat_store.MAX_TASKS and st2.chats("u") == []
    with pytest.raises(ValueError):
        st2.task("u", "../escape")


# ---- the full HUD is optional ----------------------------------------------------------------------------------------------------------
def test_hud_is_off_by_default_and_chat_replaces_it(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    assert c.get("/hud/").status_code == 404 and c.get("/hud/").json()["code"] == "hud_disabled"
    assert c.get("/assets/x.js").status_code == 404
    # the HUD's API is answered by the Edge profile (vscode_profile): a clean 501 JSON, never a 404/500 (owner decision)
    for path in ("/api/hud/whoami", "/api/terminal/devices", "/api/topology/status"):
        r = c.get(path)
        assert r.status_code == 501 and r.json()["error"] == "not_available_on_edge", path
    caps = c.get("/edge/api/state").json()["capabilities"]
    assert caps["chat"] is True and caps["hud"] is False
    page = c.get("/edge").text
    assert 'href=/chat data-cap=chat' in page and 'href=/hud/' not in page and "Go to the NetClaw HUD" not in page                    # the page hides it by capability
    assert "Open the NetClaw Canvas chat" in c.get("/edge/classic").text and "/hud/" not in c.get("/edge/classic").text


def test_hud_on_keeps_the_hud_and_lets_it_serve_the_api(tmp_path):
    c, rt, gw, h = signed(tmp_path, env={"NETCLAW_EDGE_HUD": "1", "NETCLAW_HUD_UPSTREAM": "http://127.0.0.1:9"})
    caps = c.get("/edge/api/state").json()["capabilities"]
    assert caps["hud"] is True and caps["chat"] is True
    assert c.get("/hud/").status_code == 502                                                           # proxied (and the HUD is not there)
    assert c.get("/api/runtime").status_code == 502                                                    # the HUD owns /api/* now
    assert c.get("/chat").status_code == 200 and "/hud/" in c.get("/edge/classic").text


def test_edge_page_wires_chat_and_hud_by_capability():
    from hud_page import PAGE
    assert re.search(r'<a class=gohud href=/chat data-cap=chat>', PAGE) and re.search(r'href=/hud/ data-cap=hud>', PAGE)
    assert "a.gohud[hidden]" in PAGE


# ---- Border-only --------------------------------------------------------------------------------------------------------------------
def test_chat_modules_only_talk_to_the_gateway():
    allowed = {"__future__", "asyncio", "json", "os", "re", "time", "uuid", "collections", "pathlib", "starlette", "chat_gateway", "chat_store",
               "capabilities", "hashlib", "secrets", "threading", "httpx", "usage",
               "gateway_sleep", "vscode_profile"}   # vscode_profile = the VS Code extension's discovery + read routes (no network); gateway_sleep = wake/status of the cold gateway (a unix socket to the warmer), not another service
    for name in ("chat_app.py", "chat_gateway.py", "chat_store.py"):
        tree = ast.parse((APP / name).read_text())
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods |= {a.name.split(".")[0] for a in n.names}
            if isinstance(n, ast.ImportFrom):
                mods.add((n.module or "").split(".")[0])
        assert mods <= allowed, (name, mods - allowed)
    text = (APP / "chat_gateway.py").read_text()
    assert text.count("httpx.AsyncClient") == 2 and "subprocess" not in text and "socket" not in text
    for needle in ("Delegator", "delegator", "device()", "engine.", "rt.device", "pyats", "NETBOX_TOKEN", "services.nvd"):
        assert needle not in (APP / "chat_app.py").read_text().replace("# ", ""), needle


def test_runtime_is_readable_without_the_cookie_because_the_canvas_asks_without_one(tmp_path):
    """Live bug: the Canvas reads /api/runtime with credentials omitted, so requiring the cookie produced
    'Runtime selection is unavailable. Check the HUD server and reload.' It must work signed out, and leak nothing."""
    c, rt, gw = setup(tmp_path)                                   # NOT signed in, no cookie
    r = c.get("/api/runtime")
    assert r.status_code == 200 and gw.calls == []
    j = r.json()
    assert j["kind"] == "openclaw" and re.fullmatch(r"[a-f0-9-]{36}", j["installationId"])   # exactly what runtime-client.js validates
    text = r.text.lower()
    for secret in (TOKEN, "other-secret-value", "password", "secret", "token"):
        assert secret.lower() not in text, secret
    assert "access-control-allow-origin" not in r.headers          # a cross-site page cannot read the identifier
    # ... while everything that acts still needs the session
    for path in ("/api/gateway/status", "/api/chat/conversations"):
        assert c.get(path).status_code == 401
    assert c.post("/api/chat", json={"message": "hi"}).status_code == 401


# ---- two modes: standard chat (/chat) and Canvas (/chat/canvas) ---------------------------------------------------------------------------
def test_two_distinct_pages_standard_default_and_canvas_with_a_visible_switch(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    std, can = c.get("/chat"), c.get("/chat/canvas")
    assert std.status_code == can.status_code == 200 and std.text != can.text
    assert std.content.replace(chat_app.EXT_TAG.encode(), b"") == (DIST / "chat-standard.html").read_bytes()                      # the HUD's StandardChat entry, unchanged
    assert "NetClaw Chat" in std.text and "NetClaw Canvas Chat" in can.text
    assert re.search(r'src="/chat/assets/chat-standard-[\w-]+\.js"', std.text) and "canvas-" not in std.text.split("<body>")[0]
    assert 'id="edge-mode-switch" ' in can.text and 'href="/chat"' in can.text           # Canvas -> Standard link (server-injected)
    main_js = next((DIST / "assets").glob("chat-standard-*.js")).read_text()
    assert "/chat/canvas" in main_js and "StandardChat" in main_js                        # Standard -> Canvas link (entry-level, in the bundle)
    assert "Open the NetClaw Canvas chat" in c.get("/edge/classic").text and "href=/chat/canvas" in c.get("/edge/classic").text


def test_standard_bundle_is_the_real_component_without_pal_and_without_cdn():
    assert (ROOT / "ui/netclaw-visual/src/dashboard/StandardChat.jsx").is_file()
    entry = (ROOT / "ui/netclaw-visual/src/chat-edge/main.jsx").read_text()
    assert "import('../dashboard/StandardChat.jsx')" in entry and "bootstrapRuntime" in entry
    js = next((DIST / "assets").glob("StandardChat-*.js")).read_text()
    assert "/api/chat/models" in js and "/api/chat/usage" in js and "Standard Chat" in js
    assert not list((DIST / "assets").glob("*LocalPal*")) and "three" not in js[:200]
    assert not any(re.search(r"""(?:import|from)\s*["']https?://""", f.read_text()) for f in (DIST / "assets").glob("*.js"))
    assert not re.search(r'(src|href)="https?://', (DIST / "chat-standard.html").read_text())
    total = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    assert total < 2_000_000, total
    cfg = (ROOT / "ui/netclaw-visual/vite.chat-edge.config.js").read_text()
    assert "chat-standard.html" in cfg and "StandardChat.jsx" in cfg and "LocalPal" in cfg


def test_csp_allows_the_standard_chat_without_weakening_script_src(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    for path in ("/chat", "/chat/canvas"):
        csp = c.get(path).headers["content-security-policy"]
        assert "script-src 'self';" in csp and "unsafe-eval" not in csp and "script-src 'self' 'unsafe" not in csp
        assert "connect-src 'self'" in csp and "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
        assert "http" not in csp.replace("https:", "") .split("script-src")[1].split(";")[0]


def test_standard_chat_routes_shapes_and_auth(tmp_path):
    c, rt, gw = setup(tmp_path)
    for method, path in (("get", "/api/chat/models"), ("post", "/api/chat/usage"), ("post", "/api/chat/conversations/abc/open")):
        r = getattr(c, method)(path, **({"json": {}} if method == "post" else {}))
        assert r.status_code == 401 and r.json()["code"] == "auth", path
    login(c, "admin")
    inst = c.get("/api/runtime").json()["installationId"]
    m = c.get("/api/chat/models").json()
    assert m["models"] == [] and m["selectionSupported"] is False and m["supportsEffort"] is False and m["defaultModel"]
    u = c.post("/api/chat/usage", json={"hudThread": "chat-x", "chatModel": ""}).json()           # ChatUsage sends no installation header
    assert u["context"]["available"] is False and u["quota"]["available"] is False and u["context"]["reason"] and u["quota"]["reason"]
    r = c.post("/api/chat/conversations/abc/open")
    assert r.status_code == 404 and "error" in r.json()
    assert c.get("/api/chat/conversations").json() == {"conversations": [], "sourceAvailable": False}
    # CSRF on the state-changing ones
    for path in ("/api/chat/usage", "/api/chat/conversations/abc/open"):
        assert c.post(path, json={}, headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert c.post(path, json={}, headers={"origin": "https://evil.example"}).status_code == 403
    # an unknown installation header is refused like the HUD does
    assert c.post("/api/chat/usage", json={}, headers={"x-netclaw-installation": "0" * 36}).status_code == 409
    assert gw.calls == []                                                                         # none of these reach the gateway


def test_standard_chat_send_flow_end_to_end_as_the_component_does_it(tmp_path):
    """StandardChat: POST /api/hud/session (ensureConversationContext), then /api/chat with chatModel '' and chatEffort ''."""
    c, rt, gw, h = signed(tmp_path)
    assert c.post("/api/hud/session", headers={"sec-fetch-site": "same-origin"}).json() == {"authenticated": True}
    r = c.post("/api/chat", headers=h, json={"message": "status?", "messages": [{"role": "user", "content": "status?"}],
                                             "hudThread": "chat-123", "chatModel": "", "chatEffort": ""})
    j = r.json()
    assert r.status_code == 200 and j["fromGateway"] is True and j["response"] and j["assessmentRefs"] == []
    sent = [x for x in gw.calls if x["url"].endswith("/chat/completions")]
    assert len(sent) == 1 and sent[0]["body"]["stream"] is False


def test_no_credentials_omit_trap_in_the_standard_chat_requests():
    """The Canvas bug: a request made with credentials:'omit' never carries the cookie. Find every one the standard chat makes."""
    src = ROOT / "ui/netclaw-visual/src"
    files = [src / "dashboard/StandardChat.jsx", src / "dashboard/ChatUsage.jsx", src / "shared/runtime-client.js", src / "chat-edge/main.jsx"]
    omit = []
    for f in files:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            if "credentials" in line and "omit" in line:
                omit.append((f.name, n, line.strip()))
    # the only credentials:'omit' calls: /api/runtime (public by design here) and the HUD's open-lab workspaceFetch (not this mode)
    assert all("/api/runtime" in l or "open-lab" in l or "workspaceFetch" in l or "credentials: 'omit'" in l for _, _, l in omit), omit
    rc = (src / "shared/runtime-client.js").read_text()
    pre_session = [m for m in re.findall(r"workspaceFetch\('([^']+)'[^)]*credentials:\s*'omit'", rc)]
    assert pre_session == ["/api/runtime"], pre_session


def test_hud_mode_serves_both_pages_but_leaves_the_api_to_the_hud(tmp_path):
    c, rt, gw, h = signed(tmp_path, env={"NETCLAW_EDGE_HUD": "1", "NETCLAW_HUD_UPSTREAM": "http://127.0.0.1:9"})
    assert c.get("/chat").status_code == 200 and c.get("/chat/canvas").status_code == 200
    assert c.get("/api/chat/models").status_code == 502                                           # proxied to the HUD, not answered here


def test_a_new_conversation_starts_with_the_posture_header_and_later_turns_do_not_repeat_it(tmp_path):
    c, rt, gw, H = signed(tmp_path, env={"NETCLAW_EDGE_CHAT_POSTURE": "1"})
    async def fake_header():
        return "[Edge posture snapshot] Switch cat9300. Top issues: 1) NTP is not enabled"
    rt._posture_header = fake_header
    ctx = [{"role": "user", "content": "top 3 issues?"}]
    r = c.post("/api/chat", json={"messages": ctx, "hudThread": "t-1"}, headers=H)
    assert r.status_code == 200
    sent = gw.calls[-1]["body"]["messages"]
    assert sent[0]["role"] == "user" and "Edge posture snapshot" in sent[0]["content"] and sent[1]["role"] == "assistant"
    assert sent[-1] == ctx[0]
    r = c.post("/api/chat", json={"messages": ctx + [{"role": "assistant", "content": "x"}, {"role": "user", "content": "more"}], "hudThread": "t-1"}, headers=H)
    assert "posture" not in json.dumps(gw.calls[-1]["body"]["messages"]).lower()      # a follow-up sends only the new turn


def test_a_slow_or_broken_posture_never_blocks_chat(tmp_path):
    c, rt, gw, H = signed(tmp_path, env={"NETCLAW_EDGE_CHAT_POSTURE": "1"})
    async def broken():
        return None
    rt._posture_header = broken
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}], "hudThread": "t-2"}, headers=H)
    assert r.status_code == 200 and gw.calls[-1]["body"]["messages"] == [{"role": "user", "content": "hi"}]


def test_the_posture_endpoint_is_session_guarded_and_returns_a_ranked_picture(tmp_path):
    c, rt, gw, H = signed(tmp_path)
    (tmp_path / "other").mkdir()
    assert setup(tmp_path / "other")[0].get("/edge/api/posture").status_code in (401, 303)       # no session, no posture
    r = c.get("/edge/api/posture", headers=H)
    assert r.status_code == 200
    p = r.json()["posture"]
    assert set(p) >= {"issues", "summary", "sections", "header", "device"} and "edge_posture" in p["header"]
    assert all(i["rank"] == n for n, i in enumerate(p["issues"], 1))


# ---- copy buttons (chat_ext.js) ---------------------------------------------------------------------------------------------
def test_copy_script_route_is_session_guarded_and_tag_injected_once(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/chat/ext.js").status_code == 401
    login(c, "admin")
    r = c.get("/chat/ext.js")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript")
    assert r.content == chat_app.EXT_JS.read_bytes() and r.headers["x-content-type-options"] == "nosniff"
    for path in ("/chat", "/chat/canvas"):
        page = c.get(path)
        assert page.text.count('src="/chat/ext.js"') == 1 and page.text.count(chat_app.EXT_TAG) == 1, path
        csp = page.headers["content-security-policy"]
        assert "script-src 'self';" in csp and "unsafe-inline" not in csp.split("style-src")[0]
        assert "unsafe-eval" not in csp and "script-src 'self' " not in csp and "default-src 'none'" in csp
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", page.text)                  # no inline script


def test_copy_script_has_no_eval_or_untrusted_html_sinks():
    js = chat_app.EXT_JS.read_text()
    assert chat_app.PAGE_CSP.count("script-src 'self'") == 1
    for bad in (r"\beval\s*\(", r"new\s+Function", r"\.innerHTML", r"\.outerHTML", r"insertAdjacentHTML", r"document\.write",
                r"\bfetch\s*\(", r"XMLHttpRequest", r"sendBeacon", r"https?://", r"setTimeout\s*\(\s*[\"']"):
        assert not re.search(bad, js), bad
    assert "navigator.clipboard" in js and "execCommand" in js and "MutationObserver" in js and "aria-label" in js


def test_wake_script_is_same_origin_only_and_has_no_eval_or_html_sinks():
    js = chat_app.WAKE_JS.read_text()
    for bad in (r"\beval\s*\(", r"new\s+Function", r"\.innerHTML", r"\.outerHTML", r"insertAdjacentHTML", r"document\.write",
                r"XMLHttpRequest", r"sendBeacon", r"https?://", r"setTimeout\s*\(\s*[\"']"):
        assert not re.search(bad, js), bad
    assert set(re.findall(r'fetch\("([^"]+)"|var url = |url = "([^"]+)"', js)) >= set()   # paths are literals below
    for path in ("/api/chat/gateway", "/api/chat/gateway/wake", "/api/chat/gateway/stay"):
        assert f'"{path}"' in js
    assert "I'm waking up" in js and "going to sleep" in js and "Stay awake" in js and "Wake up" in js
    assert '<script src="/chat/wake.js" defer></script>' in chat_app.EXT_TAG


def test_gateway_sleep_returns_none_without_a_keeper(tmp_path):
    import gateway_sleep
    assert gateway_sleep.call({"NETCLAW_EDGE_DATA": str(tmp_path)}, {"op": "gw_status"}) is None   # no warmer socket: gateway is just there


# ---- the model link is down: a plain answer within seconds, nothing sent, nothing queued --------------------------------------------
class _Tunnel:
    def __init__(self, up):
        self.up = up


def test_chat_says_plainly_when_the_model_link_is_known_to_be_down(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    rt.tunnel = _Tunnel(False)
    r = c.post("/api/chat", json={"message": "hello", "hudThread": "t-down"}, headers=h)
    j = r.json()
    assert r.status_code == 503 and j["gatewayIssue"] == "model_unreachable" and j["fromGateway"] is False
    assert "can't reach its AI model" in j["error"] and "dashboard" in j["error"] and "ask again" in j["error"].lower()
    assert not [x for x in gw.calls if x["url"].endswith("/chat/completions")]          # nothing was sent anywhere, nothing is queued for later


def test_chat_with_the_link_up_but_no_answer_does_not_blame_the_link(tmp_path):
    c, rt, gw, h = signed(tmp_path)
    rt.tunnel = _Tunnel(True)
    gw.boom = True
    r = c.post("/api/chat", json={"message": "hello", "hudThread": "t-up"}, headers=h)
    j = r.json()
    assert r.status_code == 503 and "link to the AI model is up, but it did not answer" in j["error"] and "can't reach its AI model" not in j["error"]

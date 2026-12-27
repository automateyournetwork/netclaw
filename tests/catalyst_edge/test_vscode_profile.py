"""The Edge profile for the VS Code extension (vscode_profile.py): the discovery document, switch sign-in with the extension's owner cookie,
the CatClaw read routes, the 501 fallback, the one-use browser ticket, and (when node and the extension's modules are present) the REAL
TypeScript discoverCloudBorder + OwnerClient run against a LIVE Edge app on loopback. Offline: fake switch checker, no network, no device."""
import json
import pathlib
import re
import shutil
import subprocess
import threading
import types

import pytest

from test_chat import setup, Gateway
import vscode_profile as vp

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXT = ROOT / "extensions/netclaw-vscode"
UUID = re.compile(r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")
TOKEN43 = re.compile(r"^[A-Za-z0-9_-]{43}$")
HOST = {"host": "edge.test"}


def hdr(c, extra=None):
    return {"host": "edge.test", "origin": "https://edge.test", **(extra or {})}


def runtime(c):
    r = c.get("/api/runtime", headers=HOST)
    assert r.status_code == 200
    return r


def mirror_discover(doc):
    """A Python mirror of owner.ts discoverCloudBorder + cloudRuntime + cloudExecutionMode + identityAdministration + borderVersionGate."""
    assert isinstance(doc, dict) and UUID.match(doc["installationId"])
    caps = doc.get("capabilities") or {}
    assert doc["kind"] == "openclaw" and doc["role"] == "border"
    info = doc.get("netclaw") or {}
    for k in ("version", "minimumClient"):
        assert re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", info[k])
    assert tuple(map(int, info["minimumClient"].split("."))) <= (2, 0, 0)        # the packaged extension is 2.0.0 or newer
    keys = ("protectedProfile", "protectedOperations", "protectedProduction")
    assert "externalFederation" not in caps and all(caps.get(k) is True for k in keys)        # -> cloudExecutionMode 'protected'
    assert "cluster" not in doc and "access" not in doc                                        # identityAdministration: !cluster && access undefined
    ia = caps["identityAdministration"]
    assert ia == {"schema": 1}                                                                 # -> access mode 'named-local': no labAccess check


# ---- discovery -------------------------------------------------------------------------------------------------------------------------
def test_runtime_satisfies_the_extension_checks_and_is_honest_about_the_profile(tmp_path):
    c, rt, gw = setup(tmp_path)
    r = runtime(c)
    assert r.headers["content-type"].startswith("application/json") and "set-cookie" not in r.headers and len(r.content) < 4 * 1024 * 1024
    assert r.history == [] and "access-control-allow-origin" not in r.headers
    doc = r.json()
    mirror_discover(doc)
    ep = doc["capabilities"]["edgeProfile"]
    assert ep["schema"] == 1 and ep["writes"] is False and ep["protectedOperations"] is False and ep["compatibilityFlags"] is True
    assert {"connect", "sign-in", "status", "findings", "timeline", "why", "chat"} <= set(ep["features"])
    assert doc["netclaw"]["version"] == (ROOT / "VERSION").read_text().strip()
    text = r.text.lower()
    for word in ("password", "secret", "token", "gwtok", "other-secret-value"):
        assert word not in text, word
    assert runtime(c).json() == doc                                   # stable identity


def test_the_real_discovery_code_accepts_the_real_handler_and_signs_in_with_the_switch_login(tmp_path):
    node = shutil.which("node")
    if not node or not (EXT / "node_modules/esbuild").exists():
        pytest.skip("node or the extension's node_modules are not installed")
    import uvicorn
    from edge_app import build_app
    c, rt, gw = setup(tmp_path)
    server = uvicorn.Server(uvicorn.Config(build_app(rt), host="127.0.0.1", port=0, log_level="error", lifespan="off"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    import time
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    try:
        port = server.servers[0].sockets[0].getsockname()[1]
        p = subprocess.run([node, str(ROOT / "tests/catalyst_edge/vscode_harness.mjs"), str(port), str(EXT), "admin", "pw"], capture_output=True, text=True, timeout=120)
        assert p.returncode == 0, p.stderr[-1500:]
        out = json.loads(p.stdout.strip().splitlines()[-1])
    finally:
        server.should_exit = True
        t.join(5)
    assert out["discovered"]["role"] == "border" and out["discovered"]["access"] == "named-local" and out["discovered"]["exec"] == "protected" and out["discovered"]["edge"] is True
    assert "Sign-in failed" in out["badLogin"] or "refused" in out["badLogin"].lower() or "HTTP 401" in out["badLogin"] or out["badLogin"] != "accepted"
    assert out["session"] == {"subject": "admin", "role": "owner", "hasCsrf": True} and out["reread"] == "admin"
    assert "catclaw" in out["status"] and out["findings"] is True and out["cards"] >= 1 and out["chatThread"] is True
    assert out["refused"] == "This Edge route is not part of the VS Code profile." and out["logout"] is True and out["afterLogout"] == "refused"


# ---- sign-in with the switch credential ---------------------------------------------------------------------------------------------
def signin(c, user="admin", pw="pw", **kw):
    return c.post("/api/hud/owner/session", json={"username": user, "password": pw},
                  headers=hdr(c, {"x-netclaw-owner-bootstrap": "1", **kw}))


PROFILE_PASSWORD = "synthetic-profile-password-9f073"


def owner_signed(tmp_path, user="admin"):
    c, rt, gw = setup(tmp_path)
    inst = runtime(c).json()["installationId"]
    check = rt.auth.check
    rt.auth.check = lambda u, p: check(u, "pw" if p == PROFILE_PASSWORD else p)
    r = signin(c, user, PROFILE_PASSWORD)
    assert r.status_code == 200, r.text
    name = vp.OWNER_PREFIX + inst
    raw = r.headers["set-cookie"]
    value = raw.split(";")[0].split("=", 1)[1]
    c.cookies.clear()
    return c, rt, inst, name, value, r.json()


def test_signin_returns_the_session_the_extension_accepts_and_a_strict_host_cookie(tmp_path):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    r = signin(c)
    raw = r.headers["set-cookie"]
    attrs = [a.strip().lower() for a in raw.split(";")[1:]]
    assert raw.startswith(name + "=") and TOKEN43.match(value)
    assert {"secure", "httponly", "path=/", "samesite=strict"} <= set(attrs) and not any(a.startswith("domain=") for a in attrs)
    assert len(r.headers.get_list("set-cookie")) == 1
    # owner.ts acceptSession
    assert doc["authenticated"] is True and doc["installation_id"] == inst and TOKEN43.match(doc["csrf_token"])
    assert isinstance(doc["expires_ms"], int)
    p = doc["principal"]
    assert sorted(p) == ["display_name", "issuer", "roles", "subject"] and p["issuer"] == "local" and p["roles"] == ["owner"]
    assert re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", p["subject"])
    assert value not in json.dumps(doc) and PROFILE_PASSWORD not in json.dumps(doc)
    # the cookie is NOT the Edge session token
    assert "." not in value and value not in rt.sessions._sessions


def test_viewer_is_an_operator_wrong_password_and_bad_input_fail_cleanly(tmp_path):
    c, rt, gw = setup(tmp_path)
    v = signin(c, "viewer")
    assert v.status_code in (200, 401)            # privilege 3 may be refused by the Edge's own role rules; if accepted it is only an operator
    if v.status_code == 200:
        assert v.json()["principal"]["roles"] == ["operator"]
    bad = signin(c, "admin", "wrong")
    assert bad.status_code == 401 and "set-cookie" not in bad.headers and "wrong" not in bad.text
    assert signin(c, "admin", "").status_code in (400, 401)
    assert c.post("/api/hud/owner/session", json={"username": "admin", "password": "pw"}, headers=hdr(c)).status_code == 403            # no bootstrap header
    assert c.post("/api/hud/owner/session", json={"username": "admin", "password": "pw"},
                  headers={"host": "edge.test", "origin": "https://evil.test", "x-netclaw-owner-bootstrap": "1"}).status_code == 403
    assert c.post("/api/hud/owner/session", content=b"not json", headers=hdr(c, {"x-netclaw-owner-bootstrap": "1", "content-type": "application/json"})).status_code == 400


def test_owner_cookie_opens_the_chat_and_profile_routes_and_logout_ends_it(tmp_path):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    cookie = {"cookie": f"{name}={value}"}
    csrf = {"x-netclaw-csrf": doc["csrf_token"]}
    assert c.get("/api/hud/owner/session", headers={**HOST, **cookie}).json()["principal"]["subject"] == "admin"
    assert c.get("/api/hud/edge/status", headers={**HOST, **cookie, "x-netclaw-installation": inst}).status_code == 200
    assert c.get("/api/chat/gateway", headers={**HOST, **cookie}).status_code in (200, 502, 503)
    assert c.post("/api/chat/conversations", json={}, headers=hdr(c, {**cookie, "x-netclaw-installation": inst})).status_code == 201
    # no cookie / a forged cookie
    assert c.get("/api/hud/edge/status", headers=HOST).status_code == 401
    assert c.get("/api/hud/edge/status", headers={**HOST, "cookie": f"{name}={'a' * 43}"}).status_code == 401
    # DELETE needs the csrf token
    assert c.request("DELETE", "/api/hud/owner/session", headers=hdr(c, cookie)).status_code == 403
    r = c.request("DELETE", "/api/hud/owner/session", headers=hdr(c, {**cookie, **csrf}))
    assert r.status_code == 200 and r.headers["set-cookie"].startswith(name + "=;")
    assert c.get("/api/hud/edge/status", headers={**HOST, **cookie}).status_code == 401
    assert rt.sessions._sessions == {}


def test_a_browser_signed_in_session_also_works_for_the_profile_but_is_not_an_owner_session(tmp_path):
    c, rt, gw = setup(tmp_path)
    from test_edge_app import login
    assert login(c, "admin").status_code == 303
    assert c.get("/api/hud/edge/status").status_code == 200
    assert c.get("/api/hud/owner/session").status_code == 200       # same session, shown to the extension if it asks with that cookie


# ---- the profile's data routes ------------------------------------------------------------------------------------------------------
def test_data_routes_need_a_session_and_return_the_edge_data(tmp_path, monkeypatch):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    h = {**HOST, "cookie": f"{name}={value}", "x-netclaw-installation": inst}
    for path in ("status", "findings", "cards", "timeline", "members", "neighbours", "refconfig"):
        assert c.get("/api/hud/edge/" + path, headers=HOST).status_code == 401, path
    st = c.get("/api/hud/edge/status", headers=h).json()
    assert st["ok"] and st["user"] == "admin" and st["edgePath"] == "/edge"
    import findings
    monkeypatch.setattr(findings, "all_findings", lambda rt_, ids=None: [{"severity": "critical", "text": "x", "evidence": "y", "card": "ioxapp", "card_title": "IOx"}])
    f = c.get("/api/hud/edge/findings", headers=h).json()
    assert f["worst"] == "critical" and f["findings"][0]["card"] == "ioxapp"
    cards = c.get("/api/hud/edge/cards", headers=h).json()["cards"]
    assert cards and all(re.fullmatch(r"[A-Za-z0-9:_.-]{1,60}", x["id"]) and x["title"] and x["section"] for x in cards)
    assert c.get("/api/hud/edge/cards/not-a-card", headers=h).status_code == 404
    assert c.get("/api/hud/edge/cards/..%2f..", headers=h).status_code in (400, 404, 501)
    tl = c.get("/api/hud/edge/timeline?window=1h", headers=h)
    assert tl.status_code == 200 and tl.json()["ok"] and c.get("/api/hud/edge/timeline?window=zzz", headers=h).status_code == 400
    assert c.get("/api/hud/edge/explain?card=%00", headers=h).status_code == 400
    assert c.get("/api/hud/edge/explain?card=cpu", headers=h).status_code in (200, 404)
    assert c.get("/api/hud/edge/neighbours", headers=h).json()["ok"] is True
    assert c.get("/api/hud/edge/status", headers={**h, "x-netclaw-installation": "other"}).status_code == 409


def test_reference_config_and_the_sanitized_running_diff_use_the_policy_gated_show(tmp_path):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    h = {**HOST, "cookie": f"{name}={value}", "x-netclaw-installation": inst}
    ref = c.get("/api/hud/edge/refconfig", headers=h).json()
    assert ref["ok"] and "NetClaw Edge Border: parent-switch reference configuration" in ref["text"]
    calls = []

    class T:
        def run(self, cmd):
            calls.append(cmd)
            return "username netclaw privilege 15 secret 9 $9$abc\nsnmp-server community PUBLIC RO\nntp server 10.0.0.1\n"
    rt.device = lambda: types.SimpleNamespace(t=T())
    run = c.get("/api/hud/edge/refconfig/running", headers=h).json()
    mine = [x for x in calls if x.startswith("show running-config | section ")]     # other pollers may share the device object
    assert run["ok"] and mine and "?" not in "".join(mine)
    blob = json.dumps(run)
    assert "$9$abc" not in blob and "PUBLIC" not in blob and "ntp server 10.0.0.1" in blob and "line withheld" in blob
    secs = vp.ref_sections(ref["text"])
    assert {f"show running-config | section {x}" for x in secs} <= set(calls)
    assert secs and all(re.fullmatch(r"[a-z][a-z0-9-]{1,30}", s) for s in secs) and set(run["sections"]) == set(secs)


def test_sanitize_and_sections_units():
    out = vp.sanitize_running("enable secret 5 x1y2\n key-string 7 abc\nhostname a\n  password foo\n")
    assert out.count("line withheld") == 3 and "hostname a" in out and "abc" not in out and "foo" not in out and "x1y2" not in out
    assert vp.ref_sections("! c\nrouter ospf 1\n network x\nrouter bgp 1\ninterface Gi1\nno ip x\nend\n") == ["router", "interface"]


# ---- 501 fallback -------------------------------------------------------------------------------------------------------------------
def test_everything_else_the_extension_may_probe_is_a_clean_501(tmp_path):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    for h in ({**HOST, "cookie": f"{name}={value}"}, HOST):                  # signed in or not: no 404 and no 500
        for method, path in [("GET", "/api/hud/operations/catalog"), ("POST", "/api/hud/operations"), ("GET", "/api/hud/owner/accounts"), ("GET", "/api/hud/sso/providers"),
                             ("GET", "/api/hud/workspace"), ("GET", "/api/n2n"), ("GET", "/api/graph"), ("GET", "/api/terminal/devices"), ("POST", "/api/terminal/intent/runs"),
                             ("GET", "/api/testbed/document"), ("GET", "/api/mcp/configuration"), ("GET", "/api/rag/stats"), ("GET", "/api/hud/runtime"), ("PUT", "/api/budget/config"),
                             ("GET", "/api/hud/documentation/x"), ("GET", "/api/hud/mobile/enrollment")]:
            r = c.request(method, path, headers=h, json={} if method != "GET" else None)
            assert r.status_code == 501, (method, path, r.status_code)
            assert r.json() == {"error": "not_available_on_edge", "message": "This feature is not available on an Edge Border. Use /edge or /chat."}
            assert "set-cookie" not in r.headers and r.headers["content-type"].startswith("application/json")
    # the Canvas' own session route is not shadowed by the fallback
    assert c.post("/api/hud/session", json={}, headers=hdr(c, {"cookie": f"{name}={value}", "x-netclaw-installation": inst})).status_code == 200


def test_with_the_real_hud_on_the_profile_stays_out_of_the_way(tmp_path):
    c, rt, gw = setup(tmp_path, env={"NETCLAW_EDGE_HUD": "1", "NETCLAW_HUD_UPSTREAM": "http://127.0.0.1:9"})
    from test_edge_app import login
    login(c, "admin")
    assert c.get("/api/runtime").status_code == 502                        # the HUD owns /api/* now (unchanged behaviour)


# ---- browser handoff ----------------------------------------------------------------------------------------------------------------
def test_handoff_ticket_is_session_bound_one_use_short_lived_and_never_carries_a_password(tmp_path):
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    ck = {"cookie": f"{name}={value}"}
    base = {"x-netclaw-installation": inst, "x-netclaw-csrf": doc["csrf_token"], **ck}
    assert c.post("/api/hud/edge/handoff", json={"next": "/edge"}, headers=hdr(c, {**base, "x-netclaw-csrf": "x" * 43})).status_code == 403
    assert c.post("/api/hud/edge/handoff", json={"next": "https://evil.test/"}, headers=hdr(c, base)).status_code == 400
    assert c.post("/api/hud/edge/handoff", json={"next": "/edge"}, headers=hdr(c, {k: v for k, v in base.items() if k != "cookie"})).status_code == 401
    r = c.post("/api/hud/edge/handoff", json={"next": "/edge/viz"}, headers=hdr(c, base))
    path = r.json()["path"]
    assert r.status_code == 200 and re.fullmatch(r"/edge-profile/open\?ticket=[A-Za-z0-9_-]{43}", path) and PROFILE_PASSWORD not in path and "admin" not in path and value not in path
    c.cookies.clear()
    page = c.get(path, headers=HOST)
    assert page.status_code == 200 and "location.replace('/edge/viz')" in page.text and page.headers["referrer-policy"] == "no-referrer"
    sc = page.headers["set-cookie"]
    assert sc.startswith("nc_edge=") and "HttpOnly" in sc and "samesite=strict" in sc.lower()
    assert c.get("/edge/api/state", headers=HOST).status_code in (200, 502)          # the browser cookie works on /edge
    assert c.get(path, headers=HOST).status_code == 403                              # one use
    t = vp.owner_sessions(rt)
    t.clock = lambda: 10 ** 12
    old = t.ticket("x")
    t.clock = lambda: 10 ** 12 + 61
    assert t.redeem(old) is None                                                     # 60 s


def test_owner_sessions_unit(tmp_path):
    o = vp.OwnerSessions()
    tok = o.mint("sid.sig")
    assert TOKEN43.match(tok) and o.real(tok) == "sid.sig" and o.real("short") is None and o.real(None) is None
    assert TOKEN43.match(o.csrf("abc")) and o.csrf("abc") != o.csrf("abd")
    o.drop(tok)
    assert o.real(tok) is None


# ---- core cards and cold/warm/hot members ---------------------------------------------------------------------------------------------
def test_cards_list_includes_the_core_catalogue_and_core_cards_describe_themselves(tmp_path):
    import explain_cards
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    h = {**HOST, "cookie": f"{name}={value}", "x-netclaw-installation": inst}
    rows = c.get("/api/hud/edge/cards", headers=h).json()["cards"]
    ids = {r["id"]: r for r in rows}
    assert set(explain_cards.CORE) <= set(ids) and all(ids[k]["kind"] in ("core", "ext") for k in ids)
    assert all(re.fullmatch(r"[A-Za-z0-9:_.-]{1,60}", r["id"]) and r["title"] and r["section"] for r in rows)
    assert any(r["kind"] == "ext" for r in rows) and ids["rhcard"]["kind"] == "core" and ids["rhcard"]["section"] == "core"
    d = c.get("/api/hud/edge/cards/rhcard", headers=h)
    assert d.status_code == 200 and d.json()["core"] is True and d.json()["title"] == "Routing health" and d.json()["what"]
    assert c.get("/api/hud/edge/cards/rhcard", headers=HOST).status_code == 401


def test_members_carry_cold_warm_hot_from_the_supervisor_status_file(tmp_path, monkeypatch):
    import capabilities
    import members_api
    c, rt, inst, name, value, doc = owner_signed(tmp_path)
    h = {**HOST, "cookie": f"{name}={value}", "x-netclaw-installation": inst}
    monkeypatch.setattr(members_api, "remote_members", lambda env: {"ok": True, "members": [
        {"member_id": "risk/jev", "name": "jev", "profile": "lite", "state": "active", "where": "remote", "live": True, "last_seen_s": 3, "skills": []}]})
    monkeypatch.setattr(capabilities, "read_member_status", lambda env: {
        "jev": {"name": "jev", "mode": "hot", "state": "ready", "last_result": None},
        "netbox": {"name": "netbox", "mode": "cold", "state": "stopped", "last_result": "in sync"},
        "pyats": {"name": "pyats", "mode": None, "state": "unreported", "last_result": None}})
    out = c.get("/api/hud/edge/members", headers=h).json()
    by = {m["name"]: m for m in out["members"]}
    assert by["jev"]["mode"] == "hot" and by["jev"]["where"] == "remote"
    assert by["netbox"]["mode"] == "cold" and by["netbox"]["where"] == "on_box" and by["netbox"]["supervised"] is True
    assert by["pyats"]["mode"] is None
    monkeypatch.setattr(capabilities, "read_member_status", lambda env: (_ for _ in ()).throw(OSError("x")))
    assert c.get("/api/hud/edge/members", headers=h).json()["members"][0]["mode"] is None

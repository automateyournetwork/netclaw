"""/edge/mobile (mobile_enroll.py): mint a host-login enrollment code, list/revoke phones, phone web sessions. Offline: a fake Border daemon."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

import mobile_enroll
from auth import SessionStore
from audit import Audit
from policy import APPROVER, READ_ONLY, PolicyError

TOKEN = "in2n_TOKEN-SECRET-abcdefghijklmnopqrstuvwx"
KEY = "daemon-key"
H = {"x-edge-action": "mobile", "content-type": "application/json"}
SIGN_PROOF_OK = "aa" * 64


class Daemon:
    def __init__(self):
        self.calls, outer = [], self
        self.members = [{"member_id": "edge/p1", "display_name": "iPhone", "node_type": "edge", "state": "active", "host_login_user": "admin",
                         "host_login_privilege": 15, "live": True, "heartbeat_age_s": 5, "skills": [], "enrolled_at": "2026-12-25T10:00:00Z"},
                        {"member_id": "edge/p2", "display_name": "Pixel", "node_type": "edge", "state": "enrolled", "host_login_user": "viewer",
                         "host_login_privilege": 5, "heartbeat_age_s": 900},
                        {"member_id": "edge/cve", "node_type": "agent", "state": "active"}]
        self.proof = {"ok": True, "member_id": "edge/p1", "display_name": "iPhone", "host_login_user": "admin", "host_login_privilege": 15}
        self.refuse_listener = False

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _send(self, code, body):
                b = json.dumps(body).encode()
                self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                outer.calls.append((self.path, body, self.headers.get("X-NetClaw-Daemon-Key")))
                if self.path == "/n2n/mobile/enrollment/host-login":
                    if outer.refuse_listener:
                        return self._send(503, {"code": "mobile_listener_unavailable"})
                    p = {"border_host": "catclaw.example.org", "border_port": 8443, "claw_domain": "catclaw.example.org", "ws_path": "/",
                         "installation_id": "00000000-0000-4000-8000-000000000001", "enrollment_token": TOKEN, "host_login": True,
                         "catclaw": True, "host_name": body.get("host_name"), "edge_origin": body.get("edge_origin")}
                    return self._send(200, {"status": "issued", "expires_ms": int(time.time() * 1000) + 300_000, "payload": p,
                                            "qr_matrix": [[True, False, True], [False, True, False], [True, False, True]]})
                if self.path == "/n2n/members/remove":
                    outer.members = [m for m in outer.members if m["member_id"] != body["member_id"]]
                    return self._send(200, {"removed": True})
                if self.path == "/n2n/mobile/device-proof":
                    return self._send(200 if outer.proof else 403, outer.proof or {"code": "mobile_device_proof_failed"})
                self._send(404, {})

            def do_GET(self):
                outer.calls.append((self.path, None, self.headers.get("X-NetClaw-Daemon-Key")))
                if self.path == "/n2n/members":
                    return self._send(200, {"members": outer.members})
                self._send(404, {})

        self.srv = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class RT:
    def __init__(self, tmp_path, url):
        kf = tmp_path / "k.env"; kf.write_text(f"NETCLAW_DAEMON_API_KEY={KEY}\n")
        self.env = {"NETCLAW_BGP_API": url, "NETCLAW_DAEMON_API_KEY_FILE": str(kf), "NETCLAW_EDGE_SWITCH_NAME": "cat9k-lab"}
        self.sessions = SessionStore()
        self.audit = Audit(tmp_path / "audit", border_id="t")


@pytest.fixture
def env(tmp_path):
    d = Daemon()
    rt = RT(tmp_path, d.url)

    def need(request, write=False):
        tok = request.cookies.get("nc_edge")
        s = rt.sessions.get(tok) if tok else None
        if not s:
            raise PermissionError
        if write and s["role"] != APPROVER:
            raise PolicyError("privilege", "Your device privilege does not allow changes.")
        return s

    app = Starlette(routes=mobile_enroll.routes(rt, need))
    c = TestClient(app, base_url="https://edge.example.org:8443")
    yield c, rt, d
    d.srv.shutdown()


def login(c, rt, priv=15):
    from policy import role_for_privilege
    c.cookies.set("nc_edge", rt.sessions.create("admin", priv, role_for_privilege(priv), "1.2.3.4"))


def test_page_and_assets_need_sign_in_and_use_no_inline_script(env):
    c, rt, d = env
    r = c.get("/edge/mobile", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    login(c, rt)
    r = c.get("/edge/mobile")
    assert r.status_code == 200 and "script-src 'self'" in r.headers["content-security-policy"] and "style-src 'self'" in r.headers["content-security-policy"]
    assert not re.search(r"<script(?![^>]*\bsrc=)", r.text) and "onclick" not in r.text and " style=" not in r.text
    assert "privilege 15" in r.text and "switch account" in r.text            # plain-words explanation of what enrolling grants
    assert c.get("/edge/mobile/mobile.js").headers["content-type"].startswith("application/javascript")
    assert c.get("/edge/mobile/mobile.css").status_code == 200


def test_page_js_builds_the_dom_with_textcontent_only(env):
    js = mobile_enroll.JS
    assert "innerHTML" not in js and "document.write" not in js and "eval(" not in js and "insertAdjacentHTML" not in js
    assert js.count("textContent") >= 8


def test_mint_needs_privilege_15_and_csrf_header_and_returns_token_once(env):
    c, rt, d = env
    assert c.post("/edge/api/mobile/token", headers=H, json={}).status_code == 401
    login(c, rt, priv=5)
    assert c.post("/edge/api/mobile/token", headers=H, json={}).status_code == 403          # read-only
    login(c, rt, priv=15)
    assert c.post("/edge/api/mobile/token", json={}, headers={"content-type": "application/json"}).status_code == 403   # no X-Edge-Action
    r = c.post("/edge/api/mobile/token", headers=H, json={})
    j = r.json()
    assert r.status_code == 200 and j["ok"] and 290 <= j["expires_in_s"] <= 300 and r.headers["cache-control"] == "no-store"
    assert j["qr"] == ["101", "010", "101"] and j["host_name"] == "cat9k-lab"
    payload = json.loads(j["manual"])                                                       # QR payload content
    assert payload["host_login"] is True and payload["catclaw"] is True and payload["enrollment_token"] == TOKEN
    assert payload["edge_origin"] == "https://edge.example.org:8443"
    path, body, key = [x for x in d.calls if x[0].endswith("host-login")][0]
    assert key == KEY and body["host_name"] == "cat9k-lab" and "enrollment_token" not in body
    # the token is in the response only: not in the audit trail, not in the device list
    assert TOKEN not in json.dumps(c.get("/edge/api/mobile/devices").json())
    log = rt.audit.path.read_text()
    assert "mobile.token" in log and TOKEN not in log and "in2n_" not in log                  # audited as an event, never the code


def test_mint_rate_limited_and_listener_down_is_plain_words(env):
    c, rt, d = env
    login(c, rt)
    for _ in range(mobile_enroll.MAX_MINTS):
        assert c.post("/edge/api/mobile/token", headers=H, json={}).status_code == 200
    assert c.post("/edge/api/mobile/token", headers=H, json={}).status_code == 429
    c2_rt_session = rt.sessions.create("other", 15, APPROVER, "x")
    c.cookies.set("nc_edge", c2_rt_session)
    d.refuse_listener = True
    r = c.post("/edge/api/mobile/token", headers=H, json={})
    assert r.status_code == 503 and "mobile listener is not up" in r.json()["message"]


def test_devices_list_shows_enrolled_by_privilege_and_can_approve(env):
    c, rt, d = env
    login(c, rt, priv=5)
    j = c.get("/edge/api/mobile/devices").json()
    assert j["can_write"] is False and [x["member_id"] for x in j["devices"]] == ["edge/p1", "edge/p2"]     # agents are not phones
    p1, p2 = j["devices"]
    assert (p1["enrolled_by"], p1["privilege"], p1["can_approve"]) == ("admin", 15, True)
    assert (p2["enrolled_by"], p2["privilege"], p2["can_approve"]) == ("viewer", 5, False)


def test_revoke_needs_15_csrf_and_only_phones(env):
    c, rt, d = env
    login(c, rt, priv=5)
    assert c.post("/edge/api/mobile/revoke", headers=H, json={"member_id": "edge/p1"}).status_code == 403
    login(c, rt, priv=15)
    assert c.post("/edge/api/mobile/revoke", json={"member_id": "edge/p1"}, headers={"content-type": "application/json"}).status_code == 403
    assert c.post("/edge/api/mobile/revoke", headers=H, json={"member_id": "edge/cve"}).status_code == 404       # an agent member is not a phone
    assert c.post("/edge/api/mobile/revoke", headers=H, json={}).status_code == 400
    assert c.post("/edge/api/mobile/revoke", headers=H, json={"member_id": "edge/p1"}).json() == {"ok": True}
    assert [m["member_id"] for m in d.members] == ["edge/p2", "edge/cve"]


def sign_in_phone(c, scope="read", member="edge/p1"):
    ch = c.post("/edge/api/mobile/session/challenge", json={"member_id": member}).json()
    return c.post("/edge/api/mobile/session", json={"member_id": member, "nonce": ch["nonce"], "signature": SIGN_PROOF_OK, "scope": scope}), ch


def test_phone_web_session_single_use_challenge_scope_and_expiry(env):
    c, rt, d = env
    r, ch = sign_in_phone(c, "read")
    j = r.json()
    assert r.status_code == 200 and j["scope"] == "read" and j["user"] == "admin" and j["expires_in_s"] == mobile_enroll.SESSION_TTL_S
    s = rt.sessions.get(j["cookie_value"])
    assert s["role"] == READ_ONLY and s["until"] > time.time()
    proof_call = [x for x in d.calls if x[0] == "/n2n/mobile/device-proof"][0]
    assert proof_call[1]["nonce_hex"] == ch["nonce"] and proof_call[1]["member_id"] == "edge/p1"
    # challenge is single use
    again = c.post("/edge/api/mobile/session", json={"member_id": "edge/p1", "nonce": ch["nonce"], "signature": SIGN_PROOF_OK})
    assert again.status_code == 403
    # write scope for a privilege-15 phone; the cookie is an approver session that hard-expires
    j = sign_in_phone(c, "write")[0].json()
    assert j["scope"] == "write" and rt.sessions.get(j["cookie_value"])["role"] == APPROVER
    rt.sessions._sessions[j["cookie_value"].split(".")[0]]["until"] = time.time() - 1
    assert rt.sessions.get(j["cookie_value"]) is None
    # a phone enrolled below 15 can never get write
    d.proof = dict(d.proof, host_login_privilege=5, host_login_user="viewer")
    r, _ = sign_in_phone(c, "write")
    assert r.status_code == 403 and r.json()["code"] == "privilege"
    assert sign_in_phone(c, "read")[0].json()["scope"] == "read"
    # nobody can mint a session for another member id: the challenge is bound to the id it was issued for
    ch = c.post("/edge/api/mobile/session/challenge", json={"member_id": "edge/p1"}).json()
    assert c.post("/edge/api/mobile/session", json={"member_id": "edge/p2", "nonce": ch["nonce"], "signature": SIGN_PROOF_OK}).status_code == 403
    # daemon refuses the proof (wrong key / revoked)
    d.proof = None
    assert sign_in_phone(c)[0].status_code == 403


def test_revoking_a_phone_ends_its_web_sessions_at_once(env):
    c, rt, d = env
    tok = sign_in_phone(c)[0].json()["cookie_value"]
    assert rt.sessions.get(tok)
    login(c, rt, 15)
    assert c.post("/edge/api/mobile/revoke", headers=H, json={"member_id": "edge/p1"}).status_code == 200
    assert rt.sessions.get(tok) is None


def test_catclaw_bundle_reads_the_verdict_file_and_tolerates_absence(env, tmp_path):
    c, rt, d = env
    login(c, rt, 5)
    rt.env["NETCLAW_EDGE_DATA"] = str(tmp_path)
    assert c.get("/edge/api/mobile/catclaw").json()["verdict"]["status"] is None            # no verdict yet: no crash
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "catclaw-health.json").write_text(json.dumps({"status": "red", "reason": "CPU is 95%", "updated_at": 1, "checks": [{"id": "cpu", "status": "critical"}]}))
    v = c.get("/edge/api/mobile/catclaw").json()["verdict"]
    assert v["status"] == "red" and v["reason"] == "CPU is 95%" and v["checks"][0]["id"] == "cpu"
    c.cookies.clear()
    assert c.get("/edge/api/mobile/catclaw").status_code == 401


def test_edge_origin_only_https_names(env):
    class R:
        headers = {"host": "Edge.Example.org:8443"}
    assert mobile_enroll._edge_origin({}, R) == "https://edge.example.org:8443"
    assert mobile_enroll._edge_origin({"NETCLAW_EDGE_PUBLIC_ORIGIN": "http://x"}, R) == ""
    R.headers = {"host": "evil.com/x"}
    assert mobile_enroll._edge_origin({}, R) == ""


def test_matrix_rows_and_manual_text():
    assert mobile_enroll.matrix_rows([[True, False]]) == ["10"] and mobile_enroll.matrix_rows(None) is None
    assert json.loads(mobile_enroll.manual_text({"b": 1, "a": 2})) == {"a": 2, "b": 1}


def test_session_rollover_ends_old_tokens_and_checks_daemon_identity(env):
    c, rt, d = env
    tokens = [sign_in_phone(c)[0].json()["cookie_value"] for _ in range(9)]
    assert rt.sessions.get(tokens[0]) is None and rt.sessions.get(tokens[-1])
    d.proof["member_id"] = "edge/p2"
    assert sign_in_phone(c)[0].status_code == 403

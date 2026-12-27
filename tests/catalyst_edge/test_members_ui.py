"""The /edge side menu, the Members tab (enrollment through the Border daemon) and the gateway chip (spec 9000 UX).
Offline: the Border daemon and the warmer's gateway keeper are small fakes on localhost / a unix socket."""
import json
import re
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import card_ext
import hud_page
import members_api
from test_chat import setup
from test_edge_app import login

H = {"x-edge-action": "members"}
TOKEN = "TOK-SECRET-0123456789"
KEY = "daemon-key-xyz"
SIX_JEV = ["jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice", "jev-answer-review", "jev-evidence-review"]


class FakeDaemon:
    """Just enough of the Border daemon: /n2n/members/add, /n2n/members, /n2n/members/health. Records what it was asked."""

    def __init__(self):
        self.calls, outer = [], self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body):
                b = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                outer.calls.append(("POST", self.path, dict(self.headers), body))
                if self.path != "/n2n/members/add":
                    return self._send(404, {})
                if body.get("name") == "dup":
                    return self._send(400, {"error": "member 'edge/dup' already exists"})
                self._send(200, {"member_id": "edge/" + body["name"], "profile": body.get("profile"), "scope": body.get("specialty") or ["base"],
                                 "enrollment_token": TOKEN, "join": {}})

            def do_GET(self):
                outer.calls.append(("GET", self.path, dict(self.headers), None))
                if self.path == "/n2n/members":
                    return self._send(200, {"members": [
                        {"member_id": "edge/cve", "profile": "nvd", "state": "enrolled", "transport_binding": "loopback", "node_type": "agent", "skills": ["a"]},
                        {"member_id": "edge/jev", "profile": "custom", "state": "enrolled", "transport_binding": "distributed", "node_type": "agent", "skills": SIX_JEV},
                        {"member_id": "edge/phone", "profile": "edge", "state": "enrolled", "transport_binding": "edge-ws", "node_type": "edge", "skills": []}]})
                if self.path == "/n2n/members/health":
                    return self._send(200, {"members": [
                        {"member_id": "edge/cve", "live": True, "heartbeat_age_s": 12.0, "auth_failures": 0},
                        {"member_id": "edge/jev", "live": False, "heartbeat_age_s": 4000, "auth_failures": 2}]})
                self._send(404, {})

        self.srv = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


@pytest.fixture
def daemon():
    d = FakeDaemon()
    yield d
    d.close()


def env_for(tmp_path, daemon_url):
    keyf = tmp_path / "daemon-api.env"
    keyf.write_text(f"NETCLAW_DAEMON_API_KEY={KEY}\n")
    return {"NETCLAW_BGP_API": daemon_url, "NETCLAW_DAEMON_API_KEY_FILE": str(keyf)}


# ---- members_api (unit) ------------------------------------------------------------------------------------------------------------
def test_clean_host_accepts_names_ips_and_strips_ports_and_refuses_junk():
    assert members_api.clean_host("netclawoncatalyst.example.com:8443") == "netclawoncatalyst.example.com"
    assert members_api.clean_host("10.10.20.182") == "10.10.20.182"
    assert members_api.clean_host("[2001:db8::1]:8443") == "2001:db8::1"
    for bad in ("", "evil host", "a/b", "x;rm -rf", "http://x"):
        with pytest.raises(members_api.MemberError):
            members_api.clean_host(bad)


def test_enroll_builds_the_off_box_join_command_and_sends_the_daemon_key(tmp_path, daemon):
    env = env_for(tmp_path, daemon.url)
    out = members_api.enroll(env, "jev", "jev", "edge.example.com:8443")
    assert out["member_id"] == "edge/jev" and out["token"] == TOKEN and out["endpoint"] == "edge.example.com:5443"
    j = out["join"]
    assert (j["N2N_ROLE"], j["N2N_RISK_NAME"], j["N2N_MEMBER_ID"], j["N2N_BORDER_ENDPOINT"], j["N2N_ENROLLMENT_TOKEN"]) == \
        ("member", "edge", "edge/jev", "edge.example.com:5443", TOKEN)
    assert out["command"].endswith("python3 scripts/in2n-member.py") and f"N2N_ENROLLMENT_TOKEN={TOKEN}" in out["command"]
    method, path, headers, body = daemon.calls[-1]
    headers = {k.lower(): v for k, v in headers.items()}                   # header names are case-insensitive on the wire
    assert (method, path) == ("POST", "/n2n/members/add") and headers.get("x-netclaw-daemon-key") == KEY
    assert body["specialty"] == SIX_JEV and body["profile"] == "custom"      # Jev is decision-only: its scope is fixed to the six jev-* skills


def test_enroll_maps_profiles_and_honours_a_custom_remote_port(tmp_path, daemon):
    env = {**env_for(tmp_path, daemon.url), "NETCLAW_IN2N_REMOTE_PORT": "6000"}
    out = members_api.enroll(env, "cve", "cve", "h.example.com")
    assert daemon.calls[-1][3]["profile"] == "nvd" and "specialty" not in daemon.calls[-1][3] and out["endpoint"] == "h.example.com:6000"
    members_api.enroll(env, "lab-bot", "custom", "h.example.com")
    assert daemon.calls[-1][3]["profile"] == "custom" and daemon.calls[-1][3]["name"] == "lab-bot"


@pytest.mark.parametrize("name,profile,code", [("Bad Name", "custom", "bad_name"), ("a", "custom", "bad_name"), ("x" * 40, "custom", "bad_name"),
                                               ("9lives", "custom", "bad_name"), ("jev", "nope", "bad_profile")])
def test_enroll_validates_before_it_talks_to_the_daemon(tmp_path, daemon, name, profile, code):
    with pytest.raises(members_api.MemberError) as e:
        members_api.enroll(env_for(tmp_path, daemon.url), name, profile, "h.example.com")
    assert e.value.code == code and daemon.calls == []


def test_daemon_refusal_and_outage_are_readable_errors(tmp_path, daemon):
    with pytest.raises(members_api.MemberError) as e:
        members_api.enroll(env_for(tmp_path, daemon.url), "dup", "custom", "h.example.com")
    assert e.value.code == "enroll_refused" and "already exists" in e.value.message and e.value.status == 409
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dead = f"http://127.0.0.1:{s.getsockname()[1]}"
    s.close()
    with pytest.raises(members_api.MemberError) as e2:
        members_api.enroll(env_for(tmp_path, dead), "jev", "jev", "h.example.com")
    assert e2.value.code == "daemon_unreachable" and e2.value.status == 502 and "RISK" in e2.value.message


def test_remote_members_say_where_each_one_runs_and_whether_it_is_live(tmp_path, daemon):
    rows = {m["name"]: m for m in members_api.remote_members(env_for(tmp_path, daemon.url))["members"]}
    assert rows["cve"]["where"] == "on_box" and rows["cve"]["live"] is True and rows["cve"]["last_seen_s"] == 12.0
    assert rows["jev"]["where"] == "remote" and rows["jev"]["live"] is False and rows["jev"]["auth_failures"] == 2 and len(rows["jev"]["skills"]) == 6
    assert rows["phone"]["where"] == "edge"


# ---- HTTP: guards, CSRF, audit, secrets --------------------------------------------------------------------------------------------
def test_enroll_endpoint_guards_csrf_and_roles(tmp_path, daemon):
    c, rt, gw = setup(tmp_path, env=env_for(tmp_path, daemon.url))
    body = {"name": "jev", "profile": "jev"}
    assert c.post("/edge/api/members/enroll", headers=H, json=body).status_code == 401            # signed out
    assert c.get("/edge/api/members/remote", headers=H).status_code == 401
    login(c, "viewer")
    assert c.post("/edge/api/members/enroll", headers=H, json=body).status_code == 403            # enrolling is a privilege-15 trust change
    assert c.get("/edge/api/members/remote", headers=H).status_code == 200                        # looking is allowed
    c.cookies.clear()
    login(c, "admin")
    assert c.post("/edge/api/members/enroll", json=body).status_code == 403                       # no CSRF header
    assert c.post("/edge/api/members/enroll", headers={**H, "origin": "https://evil.example"}, json=body).status_code == 403
    assert c.post("/edge/api/members/enroll", headers=H, data="name=jev").status_code == 403      # not JSON
    assert c.get("/edge/api/members/remote").status_code == 403
    assert not [x for x in daemon.calls if x[0] == "POST"]                                        # nothing reached the daemon


def test_enroll_endpoint_returns_the_token_once_and_never_logs_it(tmp_path, daemon, capsys):
    c, rt, gw = setup(tmp_path, env=env_for(tmp_path, daemon.url))
    login(c, "admin")
    r = c.post("/edge/api/members/enroll", headers={**H, "host": "edge.example.com:8443"}, json={"name": "jev", "profile": "jev"})
    d = r.json()
    assert r.status_code == 200 and d["token"] == TOKEN and d["endpoint"] == "edge.example.com:5443" and r.headers["cache-control"] == "no-store"
    log = (Path(rt.env["NETCLAW_EDGE_DATA"]) / "audit/audit.jsonl").read_text()
    assert '"members.enroll"' in log and '"actor": "admin"' in log and "edge/jev" in log
    assert TOKEN not in log and "N2N_ENROLLMENT_TOKEN" not in log and KEY not in log
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err


def test_enroll_endpoint_surfaces_daemon_errors_and_audits_the_refusal_without_a_token(tmp_path, daemon):
    c, rt, gw = setup(tmp_path, env=env_for(tmp_path, daemon.url))
    login(c, "admin")
    r = c.post("/edge/api/members/enroll", headers=H, json={"name": "dup", "profile": "custom"})
    assert r.status_code == 409 and r.json()["code"] == "enroll_refused" and "already exists" in r.json()["message"]
    assert c.post("/edge/api/members/enroll", headers=H, json={"name": "BAD NAME", "profile": "custom"}).status_code == 400
    log = (Path(rt.env["NETCLAW_EDGE_DATA"]) / "audit/audit.jsonl").read_text()
    assert '"refused"' in log and "enroll_refused" in log and TOKEN not in log


def test_remote_members_endpoint_reports_a_dead_daemon(tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dead = f"http://127.0.0.1:{s.getsockname()[1]}"
    s.close()
    c, rt, gw = setup(tmp_path, env={"NETCLAW_BGP_API": dead})
    login(c, "admin")
    r = c.get("/edge/api/members/remote", headers=H)
    assert r.status_code == 502 and r.json()["code"] == "daemon_unreachable"


# ---- gateway chip endpoints ------------------------------------------------------------------------------------------------------
class FakeKeeper:
    """A unix-socket stand-in for the warmer's GatewayKeeper (gw_status / gw_wake / gw_touch)."""

    def __init__(self, path, state="asleep"):
        self.seen, self.state, outer = [], state, self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                req = json.loads(self.rfile.readline())
                outer.seen.append(req["op"])
                if req["op"] == "gw_status":
                    out = {"ok": True, "state": outer.state, "mode": "cold", "warn": False, "sleep_in_s": None}
                elif req["op"] == "gw_wake":
                    outer.state = "ready"
                    out = {"ok": True, "state": "ready", "waited_s": 0.0}
                else:
                    out = {"ok": True}
                self.wfile.write((json.dumps(out) + "\n").encode())

        self.srv = socketserver.ThreadingUnixStreamServer(str(path), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def test_gateway_chip_endpoints_follow_the_keeper_and_default_to_ready_without_one(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge/api/gateway").status_code == 401
    login(c, "admin")
    r = c.get("/edge/api/gateway").json()
    assert r["state"] == "ready" and r["mode"] == "hot"                      # no warmer: the gateway is simply there
    short = Path(tempfile.mkdtemp(prefix="nc", dir="/tmp"))                    # unix socket paths are short
    try:
        (short / "run").mkdir()
        k = FakeKeeper(short / "run" / "warmer.sock")
        (tmp_path / "b").mkdir()
        c2, rt2, _ = setup(tmp_path / "b", env={"NETCLAW_EDGE_DATA": str(short)})
        login(c2, "admin")
        assert c2.get("/edge/api/gateway").json()["state"] == "asleep"
        assert c2.post("/edge/api/gateway/wake", json={}).status_code == 403              # CSRF header required
        assert c2.post("/edge/api/gateway/wake", headers=H, json={}).json()["state"] == "waking"
        for _ in range(50):
            if "gw_wake" in k.seen:
                break
            threading.Event().wait(0.05)
        assert "gw_wake" in k.seen
        assert c2.post("/edge/api/gateway/stay", headers=H, json={}).json()["ok"] is True and "gw_touch" in k.seen
        assert c2.post("/edge/api/gateway/bogus", headers=H, json={}).status_code == 404
        k.close()
    finally:
        shutil.rmtree(short, ignore_errors=True)


# ---- the page --------------------------------------------------------------------------------------------------------------------
def rendered():
    return hud_page.PAGE.replace("<!--EXT_CARDS-->", card_ext.page_html()).replace("/*EXT_JS*/", card_ext.page_js())


SECTIONS = ("overview", "routing", "security", "interfaces", "telemetry", "members", "change", "model", "timeline")


def test_menu_markup_is_accessible_and_complete():
    page = rendered()
    assert re.search(r'<nav id=sidenav aria-label="[^"]+">', page)
    assert 'id=navtoggle aria-controls=sidenav aria-expanded=true aria-label="Hide the side menu"' in page          # a labelled, keyboard-reachable button
    for k in SECTIONS + ("all",):
        assert f'<a href="#{k}" data-nav={k}>' in page, k
    assert 'href=/chat' in page and 'href=/edge/viz' in page                                                       # links out
    assert page.count("<nav ") == 1 and "aria-current" in page


def test_every_card_belongs_to_a_valid_section_and_each_section_has_a_filter_rule():
    page = rendered()
    cards = [t for t in re.findall(r'<div class="card[^>]*>', page) if "'+k+'" not in t]    # the two script templates are tagged when drawn (next test)
    assert len(cards) >= 25
    for tag in cards:
        m = re.search(r'data-sec=(?:"([a-z ]+)"|([a-z]+))', tag)
        assert m, tag                                                         # an untagged card would vanish from every section but All
        assert set((m.group(1) or m.group(2)).split()) <= set(SECTIONS), tag
    for k in SECTIONS:
        assert f"body[data-sec={k}] main .card:not([data-sec~={k}]){{display:none!important}}" in page
    assert re.search(r"\[data-cap\]\[hidden\]\{display:none!important\}", page) or "[data-cap][hidden]{display:none!important}" in page   # capability gating untouched


def test_script_drawn_protocol_cards_are_tagged_routing_when_drawn():
    page = rendered()
    assert "$('protos').innerHTML=h;$('protos').querySelectorAll('.card').forEach(c=>c.dataset.sec='routing')" in page


def test_sections_land_where_a_user_would_look():
    page = rendered()
    def sec(card_id):
        tag = re.search(r'<div class="card[^>]*\bid="?%s"?[ >][^>]*>' % card_id, page).group(0)
        m = re.search(r'data-sec=(?:"([a-z ]+)"|([a-z]+))', tag)
        return (m.group(1) or m.group(2)).split()
    assert "routing" in sec("rhcard") and "overview" in sec("rhcard")
    assert sec("psirtcard") == ["security"] and sec("cvecard") == ["security"] and "security" in sec("seccard")
    assert "members" in sec("nbcard") and "members" in sec("memcard") and sec("enrollcard") == ["members"] and sec("rmemcard") == ["members"]
    assert "interfaces" in sec("ctrcard") and sec("modelcard") == ["model"] and sec("ext_jev") == ["members"] and sec("ext_protocols") == ["routing"]


def test_extension_cards_default_to_overview_and_honour_an_explicit_section():
    class M:
        pass
    m = M()
    assert card_ext.section_of("brand_new", m) == "overview"                  # never hidden by the menu
    m.SECTION = "security"
    assert card_ext.section_of("brand_new", m) == "security"
    m.SECTION = "nonsense"
    assert card_ext.section_of("brand_new", m) == "overview"
    assert card_ext.section_of("stp", M()) == "interfaces"


def test_page_script_has_the_navigation_hooks_and_the_members_flow():
    page = rendered()
    for needle in ("function setSection", "function navRoute", "addEventListener('hashchange',navRoute)", "history.replaceState", "PREF('nav.off'",
                   "setPref('nav.off'", "e.key=='Escape'", "NARROW()", "/edge/api/members/enroll", "/edge/api/members/remote", "/edge/api/gateway",
                   "'x-edge-action':'members'", "function showNoMember", "No\\s+([A-Za-z0-9-]+)\\s+member is enrolled"):
        assert needle in page, needle
    for fn, card in (("psirt", "PSIRT"), ("cve", "CVE"), ("netbox", "NetBox")):
        assert re.search(r"async function %s\(force\)\{.*?showNoMember\('%s'" % (fn, card), page, re.S), fn      # calm state, not a red failure
    assert page.rstrip().endswith("</script>") and page.index("navRoute();   /* last") > page.index("function rmem")   # the initial route runs after rmem exists


def test_new_script_uses_no_dangerous_sinks_and_escapes_what_it_writes():
    page = rendered()
    seg = page[page.index("/* ---- side menu, sections"):page.rindex("</script>")]
    for bad in (r"\beval\s*\(", r"new\s+Function", r"\.outerHTML", r"insertAdjacentHTML", r"document\.write", r"XMLHttpRequest", r"sendBeacon", r"https?://",
                r"setTimeout\s*\(\s*[\"']", r"setInterval\s*\(\s*[\"']"):
        assert not re.search(bad, seg), bad
    for line in seg.splitlines():
        if ".innerHTML" in line:                                              # every write is either escaped data or a fixed string
            assert "esc(" in line or '<a href="#members">' in line or re.search(r"innerHTML=M\.length\?|innerHTML=P\.map\(fedPeer\)", line), line
    fp = seg[seg.index("function fedPeer("):seg.index("async function fmem(")]            # the NCFED card's HTML builder: every peer-supplied field escaped
    for expr in ("esc(p.display_name)", "esc(p.identity)", "esc(k.name)", "esc(k.usable?k.description:(k.reason+(k.description?", "esc(p.llm)"):
        assert expr in fp, expr                                                     # peer-supplied text only ever goes through esc()
    assert "localStorage" not in seg or "PREF(" in seg                         # preferences go through the page's own wrapper
    assert "$('encmd').textContent=d.command" in seg                          # the token is written as text, never as HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_whole_page_script_parses(tmp_path):
    page = rendered()
    js = re.search(r"<script>(.*)</script>", page, re.S).group(1)
    f = tmp_path / "page.js"
    f.write_text(js)
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:400]


def test_edge_page_serves_the_menu_to_a_signed_in_user(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge").status_code == 303
    login(c, "admin")
    r = c.get("/edge")
    assert r.status_code == 200 and "<nav id=sidenav" in r.text and 'id=enrollcard' in r.text and r.headers["cache-control"] == "no-store"


def test_standalone_enroll_panels_follow_the_setting_and_ncfed_stays_available(tmp_path):
    """Remote members normally come over NCFED. The old standalone enroll panel and the 'enrolled' table appear only when
    NETCLAW_REMOTE_MEMBERS is on; the NCFED card is always there."""
    import capabilities

    class R:
        env = {"NETCLAW_EDGE_DATA": str(tmp_path)}

    class On:
        env = {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_REMOTE_MEMBERS": "on"}
    assert capabilities.compute(R(), {})["members_ui"] is True
    assert capabilities.compute(R(), {})["standalone_members"] is False
    assert capabilities.compute(On(), {})["standalone_members"] is True
    page = rendered()
    for cid in ("enrollcard", "rmemcard"):
        assert re.search(r'<div class="card[^>]*\bid=%s data-cap=standalone_members\b' % cid, page), cid
    assert re.search(r'<div class="card[^>]*\bid=fedmemcard data-cap=members_ui\b', page)


# ---- remote members via NCFED ------------------------------------------------------------------------------------------------------
def _fed_daemon(monkeypatch, peers, inventories):
    def fake(env, method, path, body=None, timeout=10):
        if path == "/n2n/health":
            return 200, {"identity": "as65010-1.1.1.1", "peers": peers}
        for ident, inv in inventories.items():
            if path == f"/n2n/peers/{ident}/inventory":
                return 200, inv
        return 404, {"error": "no inventory cached for peer"}
    monkeypatch.setattr(members_api, "_call", fake)


def test_federated_says_which_peer_capabilities_can_be_used_and_why_not(monkeypatch):
    up = {"identity": "as65001-4.4.4.4", "display_name": "Itential claw", "state": "federated", "channel_state": "up", "endpoint": "h:1179"}
    down = {"identity": "as65002-5.5.5.5", "display_name": "Other", "state": "federated", "channel_state": "unreachable", "last_cause": "ConnectionRefusedError:111"}
    inv = {"inventory": {"llm": {"primary_model": "m/x"}, "skills": [
        {"name": "jev-change-review", "description": 'description: "Review a change"', "invocable": True},
        {"name": "admin-config", "description": "Admin", "invocable": False}]}, "stale": False}
    _fed_daemon(monkeypatch, [up, down], {"as65001-4.4.4.4": inv, "as65002-5.5.5.5": inv})
    out = members_api.federated({})
    a, b = out["peers"]
    assert a["usable"] == 1 and a["total"] == 2 and a["llm"] == "m/x"
    ok, no = a["skills"]                                   # usable first
    assert ok["name"] == "jev-change-review" and ok["usable"] and ok["reason"] == "" and "description:" not in ok["description"]
    assert no["name"] == "admin-config" and not no["usable"] and "does not offer" in no["reason"]
    assert b["usable"] == 0 and all("not connected" in k["reason"] for k in b["skills"]) and b["last_cause"]


def test_federated_marks_a_stale_list_unusable_and_survives_a_missing_inventory(monkeypatch):
    p = {"identity": "as1", "display_name": "P", "state": "federated", "channel_state": "up"}
    _fed_daemon(monkeypatch, [p], {"as1": {"inventory": {"skills": [{"name": "s", "description": "d", "invocable": True}]}, "stale": True}})
    assert members_api.federated({})["peers"][0]["skills"][0]["reason"].startswith("the peer's list is out of date")
    _fed_daemon(monkeypatch, [p], {})
    out = members_api.federated({})["peers"][0]
    assert out["total"] == 0 and out["usable"] == 0


def test_members_tab_has_the_ncfed_card_and_script():
    from hud_page import PAGE
    assert 'id=fedmemcard' in PAGE and "/edge/api/members/federated" in PAGE and "offered" in PAGE and "cannot use" in PAGE

"""The /edge page when the full HUD is not installed (the on-box default), and the IP-to-name redirect for the real certificate."""
import re

from test_chat import setup
from test_edge_app import login


def page(tmp_path, env=None):
    c, rt, gw = setup(tmp_path, env=env)
    login(c, "admin")
    return c, c.get("/edge", headers={"host": "example.test"})


def test_no_hud_button_or_hud_link_is_sent_when_the_hud_is_off(tmp_path):
    c, r = page(tmp_path)
    assert r.status_code == 200
    assert "Go to the NetClaw HUD" not in r.text and 'href=/hud/' not in r.text and "gohud2" not in r.text.split("</style>")[-1]
    assert "<title>NetClaw Edge</title>" in r.text and "Edge HUD" not in r.text
    assert 'href=/chat' in r.text                                   # the chat link is the way in
    assert r.headers["cache-control"] == "no-store"                  # a stale page must never keep showing an old button


def test_the_hud_button_is_sent_only_when_the_hud_is_on(tmp_path):
    c, r = page(tmp_path / "on", {"NETCLAW_EDGE_HUD": "1"}) if (tmp_path / "on").mkdir() is None else (None, None)
    assert "Go to the NetClaw HUD" in r.text and "href=/hud/" in r.text


HTML = {"accept": "text/html,application/xhtml+xml"}


def redirecting(tmp_path):
    c, rt, gw = setup(tmp_path, env={"NETCLAW_EDGE_PUBLIC_NAME": "Edge.Example.com"})
    return c


def test_a_browser_that_arrives_by_ip_is_sent_to_the_certificate_name(tmp_path):
    c = redirecting(tmp_path)
    r = c.get("/edge?x=1", headers={"host": "10.10.20.182:8443", **HTML})
    assert r.status_code == 307 and r.headers["location"] == "https://edge.example.com:8443/edge?x=1"
    assert c.get("/", headers={"host": "10.10.20.182", **HTML}).headers["location"] == "https://edge.example.com/"


def test_the_redirect_never_touches_scripts_apis_the_tunnel_or_name_visits(tmp_path):
    c = redirecting(tmp_path)
    ip = {"host": "10.10.20.182:8443"}
    assert c.get("/edge/api/state", headers={**ip, **HTML}).status_code != 307          # API paths
    assert c.get("/healthz", headers=ip).status_code == 200                              # no Accept: text/html (scripts, probes)
    assert c.get("/auth/login", headers={**ip, "accept": "*/*"}).status_code != 307
    assert c.post("/auth/login", headers={**ip, **HTML}, data={"username": "x", "password": "y"}).status_code != 307   # POST
    assert c.get("/edge", headers={"host": "edge.example.com:8443", **HTML}).status_code != 307   # already the name
    assert c.get("/edge", headers={"host": "[::1]:8443", **HTML}).status_code != 307              # not an IPv4 literal


def test_no_certificate_name_means_no_redirect(tmp_path):
    c, rt, gw = setup(tmp_path)          # no env name, no certificate on disk
    assert c.get("/edge", headers={"host": "10.10.20.182:8443", **HTML}).status_code != 307


def test_public_name_reads_the_first_dns_name_from_the_served_certificate(tmp_path):
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    from edge_app import public_name
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "box.example.com")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("Box.Example.com")]), critical=False).sign(key, hashes.SHA256()))
    (tmp_path / "tls").mkdir()
    (tmp_path / "tls/fullchain.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    assert public_name({"NETCLAW_EDGE_DATA": str(tmp_path)}) == "box.example.com"
    assert public_name({"NETCLAW_EDGE_DATA": str(tmp_path / "nope")}) == ""


def test_scrolling_cards_always_show_a_scrollbar_and_say_when_there_is_more():
    from hud_page import PAGE
    assert ".scroll::-webkit-scrollbar{width:12px" in PAGE and "scrollbar-color" in PAGE     # visible even where the OS hides them
    assert "function hintScrolls" in PAGE and "more below" in PAGE and "setInterval(hintScrolls" in PAGE
    assert PAGE.count("</script>") == PAGE.count("<script") == 1                                # the script block is still one piece


def test_the_security_posture_list_fills_its_card_and_is_never_clipped():
    from hud_page import PAGE
    import re
    tag = re.search(r'<div id=secl[^>]*>', PAGE).group(0)
    assert "max-height:none" in tag and "overflow:visible" in tag     # all checks visible, no inner scrollbox


def test_tests_card_has_a_dropdown_and_shows_last_results():
    from hud_page import PAGE
    assert "id=testsel" in PAGE and "id=testrun" in PAGE and "Run test" in PAGE
    assert "runall" not in PAGE and "not run yet" in PAGE and "function ago(" in PAGE      # no row of Run buttons; last result per test


def test_last_test_results_are_remembered_and_sent_with_the_state(tmp_path, monkeypatch):
    import json, stat
    import member_delegate
    from test_chat import setup
    from test_edge_app import login
    c, rt, gw = setup(tmp_path)
    login(c, "admin")
    import time
    ran = time.time() - 60
    first = member_delegate.TEST_CATALOG[0]["id"]
    monkeypatch.setattr(member_delegate.Delegator, "run", lambda self, *a, **k: {
        "ok": True, "engine": "pyats", "ran_at": ran,
        "results": {first: {"status": "pass", "detail": "CPU 3%"}, "bogus-id": {"status": "pass", "detail": "x"}}})
    assert c.post("/edge/api/tests", json={"tests": [first]}).status_code == 200
    f = tmp_path / "tests-last.json"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600 and set(json.loads(f.read_text())) == {first}     # unknown ids are never stored
    st = c.get("/edge/api/state").json()["tests"]
    row = next(t for t in st if t["id"] == first)
    assert row["last"] == {"status": "pass", "detail": "CPU 3%", "at": ran}
    # the same stored result, read 3 hours later, is no longer shown as a current pass
    f.write_text(json.dumps({first: {"status": "pass", "detail": "CPU 3%", "at": time.time() - 3 * 3600}}))
    old = next(t for t in c.get("/edge/api/state").json()["tests"] if t["id"] == first)["last"]
    assert old["status"] == "unknown" and old["stale"] is True and "3 h ago" in old["detail"]
    assert all(t["last"] is None for t in st if t["id"] != first)


# ── every "Check now" / Run button: fires, shows it is working, polls to the answer, refreshes data and the last-run stamp ──
def test_every_check_button_is_wired_to_the_shared_working_visual():
    from hud_page import PAGE
    script = PAGE.split("<script>")[-1]
    for btn in ("psirtrun", "cverun", "nbrun", "secrun", "testrun"):
        assert f"id={btn}" in PAGE, btn
        assert f"$('{btn}')" in script, btn
    # one busy() visual (spinner + elapsed seconds + aria-busy) and one polling helper used by all three member checks
    assert "function busy(" in script and "aria-busy" in script and "button.busy::before" in PAGE and "prefers-reduced-motion" in PAGE
    for call in ("memberCall('psirt'", "memberCall('cve'", "memberCall('netbox'"):
        assert call in script, call
    assert "busy($('testrun'),true" in script and "busy(b,true,'Checking')" in script
    # a user-pressed check keeps asking the same job (no force) while the member is working, and refreshes the page when done
    assert "while(force&&d&&d.pending" in script and "await post(false)" in script and "await state()" in script
    # manual runs count in the 'last run' stamp
    assert "MANUAL[e.dataset.sched]" in script and "(manual)" in script


def test_background_refreshes_never_poll_or_force():
    from hud_page import PAGE
    script = PAGE.split("<script>")[-1]
    assert "setInterval(()=>{if(capOn('netbox'))netbox()}" in script          # the timer calls netbox() with no force: one cheap request


def test_security_run_needs_sign_in_runs_once_and_returns_the_new_state(tmp_path):
    import threading
    from test_chat import setup
    from test_edge_app import login
    c, rt, gw = setup(tmp_path)
    assert c.post("/edge/api/security/run", json={}).status_code in (401, 303)          # not signed in
    login(c, "admin")

    class Watch:
        def __init__(self):
            self._lock, self.runs = threading.Lock(), 0
        def run_once(self):
            with self._lock:
                self.runs += 1
        def snapshot(self):
            return {"overall": "pass", "chip": "green", "checks": [], "last_run": 123.0}
    rt._sec = Watch()
    r = c.post("/edge/api/security/run", json={})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["security"]["last_run"] == 123.0 and rt._sec.runs == 1
    rt._sec._lock.acquire()                                                              # one is already running
    r = c.post("/edge/api/security/run", json={})
    assert r.status_code == 409 and r.json()["code"] == "already_running" and rt._sec.runs == 1
    rt._sec._lock.release()


def test_security_run_without_a_watch_is_a_clear_404(tmp_path):
    from test_chat import setup
    from test_edge_app import login
    c, rt, gw = setup(tmp_path)
    login(c, "admin")
    rt._sec = None
    assert c.post("/edge/api/security/run", json={}).status_code == 404


def test_the_app_starts_without_the_optional_viz_module(tmp_path, monkeypatch):
    """Regression: a box that lacks viz_app.py crashed at startup (ModuleNotFoundError) after a partial overlay."""
    import sys
    monkeypatch.setitem(sys.modules, "viz_app", None)       # makes `import viz_app` raise ImportError for this test
    from test_chat import setup
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge/viz").status_code in (404, 401, 303)


# ── one on-demand run at a time (owner rule, protects the 1792 MB box from OOM) ──
def test_page_locks_the_other_run_buttons_while_one_runs():
    from hud_page import PAGE
    script = PAGE.split("<script>")[-1]
    for b in ("psirtrun", "cverun", "nbrun", "secrun", "testrun"):
        assert f"<button class=ondemand id={b}" in PAGE, b
    assert "function lockOthers(" in script and "lockOthers(on,btn)" in script and "busy_other" in script


def test_server_refuses_a_second_on_demand_run_until_the_first_finishes(tmp_path):
    from test_chat import setup
    from test_edge_app import login
    c, rt, gw = setup(tmp_path)
    login(c, "admin")
    slot = rt._ondemand
    assert slot.acquire("psirt/check") is None            # a run holds the slot
    hdr = {"x-edge-action": "member"}
    r = c.post("/edge/api/member/cve/check", json={"force": True}, headers=hdr)
    assert r.status_code == 409 and r.json()["code"] == "busy_other" and r.json()["running"] == "psirt/check"
    assert c.post("/edge/api/tests", json={"force": True}, headers=hdr).status_code == 409
    assert slot.acquire("psirt/check") is None            # the same run re-asking (polling) is fine
    slot.release("psirt/check")
    assert slot.acquire("cve/check") is None              # free again



def test_telemetry_link_survives_the_hud_button_filter():
    """Regression: the server strips every <a class="gohud gohud2"> when the full HUD is not installed; the telemetry link must not use that class."""
    import hud_page
    assert 'href=/edge/viz' in hud_page.PAGE if hasattr(hud_page, "PAGE") else True
    src = open(hud_page.__file__).read()
    assert '<a class="gohud gohud3" href=/edge/viz>' in src
    assert '<a class="gohud gohud2" href=/edge/viz' not in src


def test_iox_private_optional_code_keeps_dashboard_and_tunnel(tmp_path, monkeypatch):
    import builtins
    import edge_app_main
    import errno
    from pathlib import Path

    original = builtins.__import__

    def unreadable(name, *args, **kwargs):
        if name in {"viz_app", "card_ext"}:
            raise PermissionError(errno.EACCES, "Permission denied", str(Path(edge_app_main._ov) / (name + ".py")))
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unreadable)
    client, _, _ = setup(tmp_path)
    assert client.get("/healthz").json()["ok"]
    assert any(route.path == "/tunnel" for route in client.app.routes)
    assert client.get("/edge").status_code == 303
    assert client.get("/edge/viz").status_code == 303
    assert client.get("/edge/api/ext/example").status_code == 401
    login(client, "admin")
    page = client.get("/edge")
    assert page.status_code == 200 and "Extension cards unavailable" in page.text
    assert client.get("/edge/api/ext/example").status_code == 503
    assert client.get("/edge/viz").status_code == 503
    import mcp_bridge
    from starlette.testclient import TestClient
    local = TestClient(client.app, client=("127.0.0.1", 50000))
    assert local.post("/edge/mcp/cards").status_code == 401
    token = mcp_bridge.ensure_token(client.app.state.runtime.env)
    response = local.post("/edge/mcp/cards", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 503 and response.json()["code"] == "cards_unavailable"


def test_optional_code_does_not_hide_private_data_failure(tmp_path, monkeypatch):
    import builtins
    import errno
    import pytest

    original = builtins.__import__

    def unreadable(name, *args, **kwargs):
        if name == "viz_app":
            raise PermissionError(errno.EACCES, "Permission denied", str(tmp_path / "secrets" / "viz_app.py"))
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unreadable)
    with pytest.raises(PermissionError):
        setup(tmp_path)

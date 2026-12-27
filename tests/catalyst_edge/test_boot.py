"""Start-up: the instant loading wrapper (edge_boot, phase A), the settling signals (edge_ready, phase B) and their pages."""
import asyncio
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import edge_boot
import edge_ready
from edge_boot import BootApp, clean_error, render_page

HTML = {"accept": "text/html,application/xhtml+xml"}
SRC = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"


def real_app(counter):
    @asynccontextmanager
    async def lifespan(_app):
        counter["up"] += 1
        yield
        counter["down"] += 1

    async def hello(_):
        return PlainTextResponse("the real app")

    async def health(_):
        return JSONResponse({"ok": True, "phase": "ready", "feeds": {"syslog": "ok"}})

    async def echo(ws):
        await ws.accept()
        await ws.send_text("hello from the real app")
        await ws.close()
    return Starlette(routes=[Route("/edge", hello), Route("/healthz", health), WebSocketRoute("/ws", echo)], lifespan=lifespan)


def gated(counter, gate, steps=True):
    def builder(progress):
        if steps:
            progress("imports", "running")
        gate.wait(10)
        if steps:
            progress("imports", "ok")
            progress("runtime", "ok")
            progress("routes", "ok")
        return real_app(counter)
    return builder


def wait_for(fn, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("timed out")


# ---- phase A: the wrapper answers at once -----------------------------------------------------------------------------------
def test_loading_page_before_ready_is_self_contained_and_csp_safe():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate)), follow_redirects=False) as c:
        r = c.get("/edge?tab=routing", headers=HTML)
        assert r.status_code == 503 and r.headers["retry-after"] == "3"
        assert "NetClaw is starting" in r.text and "Starting feeds and listeners" in r.text
        assert 'data-path="/edge?tab=routing"' in r.text and "data-elapsed=" in r.text
        scripts = re.findall(r"<script\b[^>]*>", r.text)
        assert scripts and all("src=" in s for s in scripts)                 # no inline script: the CSP says script-src 'self'
        assert "<script>" not in r.text and "http://" not in r.text and "https://" not in r.text
        assert "script-src 'self'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["cache-control"] == "no-store"
        gate.set()


def test_assets_are_served_by_the_wrapper_and_are_xss_safe():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate))) as c:
        for name, ctype in (("boot.js", "javascript"), ("boot.css", "css"), ("strip.js", "javascript"), ("strip.css", "css")):
            r = c.get("/edge-boot/" + name)
            assert r.status_code == 200 and ctype in r.headers["content-type"], name
        assert c.get("/edge-boot/nope.js").status_code == 503                  # unknown asset while booting: just the 503 JSON
        for name in ("boot.js", "strip.js"):
            js = c.get("/edge-boot/" + name).text
            for bad in (r"\.innerHTML", r"\.outerHTML", r"insertAdjacentHTML", r"document\.write", r"\beval\s*\(", r"new\s+Function",
                        r"XMLHttpRequest", r"sendBeacon", r"https?://", r"setTimeout\s*\(\s*[\"']", r"localStorage"):
                assert not re.search(bad, js), (name, bad)
        gate.set()


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("name", ["boot.js", "strip.js"])
def test_page_scripts_parse(tmp_path, name):
    f = tmp_path / name
    f.write_bytes(edge_boot.asset(name)[0])
    assert subprocess.run(["node", "--check", str(f)], capture_output=True).returncode == 0


def test_api_requests_get_503_json_with_retry_after_and_phase():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate))) as c:
        for path in ("/edge/api/state", "/api/x", "/chat/api/chat"):
            r = c.get(path, headers={"accept": "application/json"})
            assert r.status_code == 503 and r.headers["retry-after"] == "3", path
            assert r.json()["phase"] == "starting" and r.json()["ok"] is False
        assert c.post("/auth/login", data={"username": "a", "password": "b"}, headers={"accept": "application/json"}).status_code == 503
        assert c.get("/edge/api/state", headers=HTML).status_code == 503 and "text/html" in c.get("/edge", headers=HTML).headers["content-type"]
        gate.set()


def test_healthz_while_booting_says_not_ok_and_lists_steps():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate))) as c:
        wait_for(lambda: c.get("/healthz").json()["steps"][1]["state"] == "running")
        h = c.get("/healthz")
        assert h.status_code == 200
        j = h.json()
        assert j["ok"] is False and j["phase"] == "starting" and isinstance(j["elapsed_s"], float) and j["elapsed_s"] >= 0
        assert [s["id"] for s in j["steps"]] == ["web", "imports", "runtime", "routes", "listeners"]
        assert j["steps"][0]["state"] == "ok" and j["steps"][1]["state"] == "running" and j["feeds"] == {}
        gate.set()


def test_elapsed_counts_from_process_start_so_a_refresh_keeps_counting():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    now = {"t": 1000.0}
    app = BootApp(gated(counter, gate), clock=lambda: now["t"], started_at=940.0)
    with TestClient(app) as c:
        assert c.get("/healthz").json()["elapsed_s"] == 60.0
        assert "data-elapsed=\"60.0\"" in c.get("/edge", headers=HTML).text and ">1:00<" in c.get("/edge", headers=HTML).text
        now["t"] = 1042.0
        assert c.get("/healthz").json()["elapsed_s"] == 102.0
        gate.set()


def test_redirect_target_never_leaves_the_site_and_is_escaped():
    st = {"phase": "starting", "elapsed_s": 1.0, "steps": [], "attempt": 1}
    page = render_page(st, '/x"><script>alert(1)</script>')
    assert "<script>alert" not in page and "&quot;&gt;&lt;script&gt;" in page
    gate = threading.Event()
    app = BootApp(gated({"up": 0, "down": 0}, gate))
    out = []

    async def call(path):
        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(m):
            out.append(m)
        await app._boot_http({"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": [(b"accept", b"text/html")]}, receive, send)
    asyncio.run(call("//evil.example/x"))
    body = b"".join(m.get("body", b"") for m in out).decode()
    assert 'data-path="/evil.example/x"' in body and 'data-path="//' not in body
    gate.set()


def test_non_get_html_requests_redirect_to_root_not_the_post_url():
    gate = threading.Event()
    with TestClient(BootApp(gated({"up": 0, "down": 0}, gate))) as c:
        r = c.post("/auth/login", data={"username": "a", "password": "b"}, headers=HTML)
        assert r.status_code == 503 and 'data-path="/"' in r.text
        gate.set()


def test_websocket_is_refused_with_1013_while_booting_then_works():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate))) as c:
        with pytest.raises(WebSocketDisconnect) as ei:
            with c.websocket_connect("/ws"):
                pass
        assert ei.value.code == 1013
        gate.set()
        wait_for(lambda: c.get("/healthz").json().get("ok") is True)
        with c.websocket_connect("/ws") as ws:
            assert ws.receive_text() == "hello from the real app"


# ---- switch-over: everything is delegated, startup handlers run exactly once ---------------------------------------------------
def test_switch_over_to_the_real_app_and_lifespan_runs_once():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate)), follow_redirects=False) as c:
        assert c.get("/edge", headers=HTML).status_code == 503 and counter["up"] == 0     # not started before the build finished
        gate.set()
        wait_for(lambda: c.get("/healthz").json().get("ok") is True)
        h = c.get("/healthz").json()
        assert h["phase"] == "ready" and h["feeds"] == {"syslog": "ok"}                    # the REAL app's own /healthz took over
        r = c.get("/edge", headers=HTML)
        assert r.status_code == 200 and r.text == "the real app"
        for _ in range(3):
            c.get("/edge")
        assert counter == {"up": 1, "down": 0}
    assert counter == {"up": 1, "down": 1}                                                 # shut down exactly once with the server


def test_server_shutdown_while_still_building_does_not_hang():
    gate = threading.Event()
    t0 = time.time()
    with TestClient(BootApp(gated({"up": 0, "down": 0}, gate))) as c:
        assert c.get("/healthz").json()["ok"] is False
    assert time.time() - t0 < 5
    gate.set()


def test_status_file_free_progress_goes_ok_when_ready():
    gate, counter = threading.Event(), {"up": 0, "down": 0}
    with TestClient(BootApp(gated(counter, gate))) as c:
        gate.set()
        wait_for(lambda: c.get("/healthz").json().get("ok") is True)
    app = BootApp(gated({"up": 0, "down": 0}, threading.Event()), start=False)
    assert all(s["state"] in ("ok", "pending") for s in app.status()["steps"]) and app.phase() == "starting"


# ---- failure path ------------------------------------------------------------------------------------------------------------
def test_failed_build_shows_clear_failure_and_retries_then_recovers():
    attempts = {"n": 0}

    def builder(progress):
        attempts["n"] += 1
        progress("runtime", "running")
        if attempts["n"] <= 2:
            raise ValueError("bad config\nTraceback ignored /opt/x/y.py\npassword=hunter2 token abcdefghijklmnopqrstuvwxyz0123456789ABCDEF")
        progress("runtime", "ok")
        return real_app({"up": 0, "down": 0})
    with TestClient(BootApp(builder, retry_s=0.4)) as c:
        j = wait_for(lambda: (lambda x: x if x["phase"] == "failed" else None)(c.get("/healthz").json()))
        assert j["ok"] is False and j["error"]["class"] == "ValueError" and j["error"]["step"] == "runtime"
        flat = json.dumps(j)
        assert "hunter2" not in flat and "abcdefghijklmnopqrstuvwxyz0123456789ABCDEF" not in flat and "Traceback" not in flat and "/opt/x" not in flat
        assert j["steps"][2]["state"] == "failed" and "retry_in_s" in j
        page = c.get("/edge", headers=HTML)
        assert page.status_code == 503 and "NetClaw failed to start" in page.text and "<b>ValueError</b>" in page.text and "hunter2" not in page.text
        wait_for(lambda: c.get("/healthz").json().get("ok") is True)
        assert attempts["n"] == 3 and c.get("/edge").text == "the real app"


def test_failure_in_lifespan_startup_is_also_a_failed_boot_and_retried():
    state = {"n": 0}

    def builder(progress):
        state["n"] += 1
        n = state["n"]

        @asynccontextmanager
        async def lifespan(_app):
            if n == 1:
                raise OSError("address already in use")
            yield
        return Starlette(routes=[Route("/healthz", lambda r: JSONResponse({"ok": True}))], lifespan=lifespan)
    with TestClient(BootApp(builder, retry_s=0.3)) as c:
        j = wait_for(lambda: (lambda x: x if x["phase"] == "failed" else None)(c.get("/healthz").json()))
        assert j["error"]["class"] == "OSError" and j["error"]["step"] == "listeners"
        wait_for(lambda: c.get("/healthz").json().get("ok") is True)


def test_clean_error_keeps_only_the_last_line_and_redacts():
    e = clean_error(RuntimeError("first\nsecond line with API_KEY=abc123 and Authorization: Bearer xyz\n"))
    assert e["class"] == "RuntimeError" and "abc123" not in e["message"] and "xyz" not in e["message"] and "first" not in e["message"]
    assert clean_error(RuntimeError("x" * 500))["message"] == "***"                 # one long unbroken token is a secret until proven otherwise
    assert clean_error(KeyError())["message"] == ""
    assert len(clean_error(RuntimeError("ab cd " * 100))["message"]) <= 200


def test_process_start_is_a_sane_epoch():
    assert time.time() - 5 * 365 * 86400 < edge_boot.process_start() <= time.time()
    assert edge_boot.fmt_clock(102) == "1:42" and edge_boot.fmt_clock(-3) == "0:00"


# ---- the shim keeps every name working and is import-light -------------------------------------------------------------------
def test_edge_app_shim_resolves_every_old_name_lazily():
    import edge_app
    import edge_app_main
    for name in ("public_name", "NameRedirect", "COOKIE", "PAGE", "Runtime", "hud_enabled"):
        assert getattr(edge_app, name) is getattr(edge_app_main, name), name
    with pytest.raises(AttributeError):
        edge_app.definitely_not_a_name
    from edge_app import public_name
    assert public_name({"NETCLAW_EDGE_PUBLIC_NAME": "Edge.Example.Com"}) == "edge.example.com"


def test_build_app_without_a_runtime_returns_the_instant_wrapper(monkeypatch):
    import edge_app
    made = {}
    monkeypatch.setattr(edge_boot, "BootApp", lambda builder: made.setdefault("b", builder) or "wrapper")
    assert edge_app.build_app() == edge_app._default_builder
    assert not hasattr(edge_app, "uvicorn")


def test_importing_edge_app_does_not_import_the_heavy_modules():
    code = ("import sys, edge_app\nbad=[m for m in ('edge_app_main','starlette','runtime','chat_app','hud_page','cryptography','httpx') if m in sys.modules]\n"
            "assert not bad, bad\nprint('ok')")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), os.environ.get("PYTHONPATH", "")])}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=str(SRC))
    assert out.returncode == 0 and "ok" in out.stdout, out.stderr[-600:]


def test_built_in_default_builder_is_reached_with_the_delay_and_fail_hooks(monkeypatch, tmp_path):
    import edge_app
    seen = []
    monkeypatch.setenv("NETCLAW_EDGE_DATA", str(tmp_path))
    monkeypatch.setenv("NETCLAW_EDGE_BOOT_DELAY_S", "0")
    monkeypatch.setenv("NETCLAW_EDGE_BOOT_FAIL_N", "1")
    monkeypatch.setitem(edge_app._ATTEMPTS, "n", 0)
    with pytest.raises(RuntimeError) as ei:
        edge_app._default_builder(lambda *a: seen.append(a))
    assert "simulated" in str(ei.value) and ("runtime", "running") in seen
    assert "hunter2" not in clean_error(ei.value)["message"]


# ---- phase B: the settling signals --------------------------------------------------------------------------------------------
class FakeFeeds:
    def __init__(self, st):
        self.st = st

    def status(self):
        return {k: {"status": v} for k, v in self.st.items()}


def fake_rt(tmp_path, **kw):
    env = {"NETCLAW_EDGE_DATA": str(tmp_path), "C9K_PASSWORD": "sekrit-pw", "C9K_USERNAME": "svc-user"}
    env.update(kw.pop("env", {}))
    rt = SimpleNamespace(env=env, host="10.9.9.9", _udp=[object()], feeds=FakeFeeds({"syslog": "ok", "restconf": "ok"}),
                         restconf=SimpleNamespace(latest={"cpu": {}}, last_error=None), tunnel=SimpleNamespace(up=True))
    for k, v in kw.items():
        setattr(rt, k, v)
    return rt


def settle_all(rt, tmp_path, monkeypatch):
    import card_ext
    import catclaw_health
    for cid in card_ext.registry():
        card_ext._CACHE[cid] = (time.time(), {"available": True})
    rt._caps_prot_last = {"bgp": False}
    rt._timeline_thread = threading.Thread(target=time.sleep, args=(5,), daemon=True)
    rt._history_thread = threading.Thread(target=time.sleep, args=(5,), daemon=True)
    rt._timeline_thread.start()
    rt._history_thread.start()
    p = catclaw_health.health_path(rt.env)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"status": "green", "updated_at": time.time()}))


def ids(res, state=None):
    return {s["id"]: s["state"] for s in res["steps"] if state is None or s["state"] == state}


@pytest.fixture(autouse=True)
def clean_card_cache():
    import card_ext
    saved = dict(card_ext._CACHE)
    card_ext._CACHE.clear()
    yield
    card_ext._CACHE.clear()
    card_ext._CACHE.update(saved)


def test_ready_when_every_required_step_is_ok_and_it_latches(tmp_path, monkeypatch):
    now = time.time()
    monkeypatch.setattr(edge_boot, "PROC_START", now - 108)
    rt = fake_rt(tmp_path)
    settle_all(rt, tmp_path, monkeypatch)
    r = edge_ready.compute(rt, now=now, client=True)
    assert r["phase"] == "ready" and r["settled_after_s"] == 108.0 and r["checks_ok"] == r["checks_total"]
    assert set(ids(r).values()) == {"ok"}
    rt.feeds = FakeFeeds({"syslog": "stalled", "restconf": "ok"})                # a later hiccup shows in the list, not as a re-opened strip
    later = edge_ready.compute(rt, now=now + 500, client=True)
    assert later["phase"] == "ready" and later["settled_after_s"] == 108.0 and ids(later)["feeds"] in ("slow", "pending")


def test_warming_then_degraded_after_the_grace_period_and_plain_words(tmp_path, monkeypatch):
    now = time.time()
    rt = fake_rt(tmp_path, restconf=SimpleNamespace(latest={}, last_error="boom"))
    settle_all(rt, tmp_path, monkeypatch)
    monkeypatch.setattr(edge_boot, "PROC_START", now - 20)
    w = edge_ready.compute(rt, now=now, client=True)
    assert w["phase"] == "warming" and ids(w)["switch"] == "pending" and w["settled_after_s"] is None
    monkeypatch.setattr(edge_boot, "PROC_START", now - 100)
    s = edge_ready.compute(rt, now=now, client=True)
    assert ids(s)["switch"] == "failed" and s["phase"] == "warming"                # failed already, but still inside the grace period
    monkeypatch.setattr(edge_boot, "PROC_START", now - 400)
    d = edge_ready.compute(rt, now=now, client=True)
    assert d["phase"] == "degraded" and ids(d, "failed") == {"switch": "failed"} and d["settled_after_s"] is None
    sw = next(x for x in d["steps"] if x["id"] == "switch")
    assert sw["label"] == "Switch connection" and "retrying" in sw["detail"]


def test_a_step_is_slow_when_pending_longer_than_its_own_expected_time(tmp_path, monkeypatch):
    now = time.time()
    rt = fake_rt(tmp_path, feeds=FakeFeeds({"syslog": "stalled"}))
    settle_all(rt, tmp_path, monkeypatch)
    monkeypatch.setattr(edge_boot, "PROC_START", now - 30)
    assert ids(edge_ready.compute(rt, now=now, client=True))["feeds"] == "pending"
    monkeypatch.setattr(edge_boot, "PROC_START", now - (edge_ready.EXPECT["feeds"] + 5))
    r = edge_ready.compute(rt, now=now, client=True)
    assert ids(r)["feeds"] == "slow" and "stalled: syslog" in next(x for x in r["steps"] if x["id"] == "feeds")["detail"]


def test_starting_until_the_listeners_are_up(tmp_path, monkeypatch):
    now = time.time()
    monkeypatch.setattr(edge_boot, "PROC_START", now - 5)
    r = edge_ready.compute(fake_rt(tmp_path, _udp=[]), now=now, client=True)
    assert r["phase"] == "starting" and ids(r)["listeners"] == "pending"


def test_cards_report_loaded_count_and_are_only_required_once_a_browser_asked(tmp_path, monkeypatch):
    import card_ext
    now = time.time()
    monkeypatch.setattr(edge_boot, "PROC_START", now - 50)
    rt = fake_rt(tmp_path)
    settle_all(rt, tmp_path, monkeypatch)
    reg = [c for c, m in card_ext.registry().items() if getattr(m, "DASHBOARD", True) is not False]   # only cards the page requests can load
    assert len(reg) > 3
    for cid in reg[3:]:
        card_ext._CACHE.pop(cid, None)
    quiet = edge_ready.compute(rt, now=now)                                          # a monitor: never waits for on-demand reads, never latches
    c = next(x for x in quiet["steps"] if x["id"] == "cards")
    assert c["state"] == "ok" and f"(3 of {len(reg)} loaded)" in c["label"] and "dashboard is opened" in c["detail"]
    assert quiet["settled_after_s"] is None and not hasattr(rt, "_settled_after_s")
    busy = edge_ready.compute(rt, now=now, client=True)
    c = next(x for x in busy["steps"] if x["id"] == "cards")
    assert c["state"] == "pending" and busy["phase"] == "warming" and busy["checks_ok"] == busy["checks_total"] - 1
    for cid in reg:
        card_ext._CACHE[cid] = (now, {"available": False})                           # an unavailable card was still READ
    assert edge_ready.compute(rt, now=now, client=True)["phase"] == "ready"


def test_members_warmer_and_gateway_use_the_risk_signals_and_asleep_is_fine(tmp_path, monkeypatch):
    now = time.time()
    monkeypatch.setattr(edge_boot, "PROC_START", now - 60)
    (tmp_path / "risk-enabled").write_text("1")
    rt = fake_rt(tmp_path, _caps_cache={"members": [{"name": "a"}, {"name": "b"}]})
    settle_all(rt, tmp_path, monkeypatch)
    r = edge_ready.compute(rt, now=now, client=True, warmer=(True, True, "asleep"))
    m = {x["id"]: x for x in r["steps"]}
    assert m["members"]["state"] == "ok" and "(2 listed)" in m["members"]["label"]
    assert m["warmer"]["state"] == "ok" and m["gateway"]["state"] == "ok" and m["gateway"]["detail"] == "state: asleep" and r["phase"] == "ready"
    rt2 = fake_rt(tmp_path, _caps_cache={"members": []})
    settle_all(rt2, tmp_path, monkeypatch)
    r2 = edge_ready.compute(rt2, now=now, client=True, warmer=(False, False, None))
    assert ids(r2)["warmer"] == "pending" and ids(r2)["gateway"] == "pending" and r2["phase"] == "warming"


def test_time_bridge_is_information_only(tmp_path, monkeypatch):
    now = time.time()
    monkeypatch.setattr(edge_boot, "PROC_START", now - 500)
    rt = fake_rt(tmp_path, env={"NETCLAW_TIMEBRIDGE_BIND": "172.31.254.2"})
    settle_all(rt, tmp_path, monkeypatch)
    r = edge_ready.compute(rt, now=now, client=True)
    tb = next(x for x in r["steps"] if x["id"] == "timebridge")
    assert tb["info"] is True and tb["state"] in ("pending", "slow") and r["phase"] == "ready"      # not required, not counted
    assert r["checks_total"] == len([x for x in r["steps"] if not x.get("info")])


def test_no_secret_or_identifying_value_in_the_ready_answer(tmp_path, monkeypatch):
    now = time.time()
    rt = fake_rt(tmp_path, restconf=SimpleNamespace(latest={}, last_error="login failed for svc-user at 10.9.9.9 password sekrit-pw"))
    settle_all(rt, tmp_path, monkeypatch)
    monkeypatch.setattr(edge_boot, "PROC_START", now - 400)
    flat = json.dumps(edge_ready.compute(rt, now=now, client=True))
    for leaked in ("sekrit-pw", "svc-user", "10.9.9.9", str(tmp_path), "login failed"):
        assert leaked not in flat


def test_ready_route_needs_no_sign_in_has_the_documented_shape_and_leaks_nothing(tmp_path):
    from test_edge_app import make
    c, rt = make(tmp_path, {})
    rt.env["C9K_PASSWORD"] = "sekrit-pw"
    r = c.get("/edge/api/ready")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    j = r.json()
    assert j["phase"] in ("starting", "warming", "ready", "degraded") and {"elapsed_s", "settled_after_s", "steps"} <= set(j)
    assert all({"id", "label", "state", "detail"} <= set(s) and s["state"] in ("pending", "ok", "slow", "failed") for s in j["steps"])
    assert "sekrit" not in r.text and str(tmp_path) not in r.text
    assert c.get("/healthz").json()["phase"] == "ready" and c.get("/healthz").json()["ok"] is True       # the real /healthz keeps ok


def test_boot_assets_are_also_served_by_the_real_app_without_sign_in(tmp_path):
    from test_edge_app import make
    c, _ = make(tmp_path, {})
    for n in ("boot.js", "boot.css", "strip.js", "strip.css"):
        assert c.get("/edge-boot/" + n).status_code == 200
    assert c.get("/edge-boot/other.js").status_code == 404


# ---- the pages carry the strip and the "loading, not unavailable" wording ---------------------------------------------------------------
def test_edge_page_loads_the_strip_before_its_script_and_keeps_one_inline_script(tmp_path):
    from test_edge_app import make, login
    c, _ = make(tmp_path, {"admin": 15})
    login(c, "admin")
    page = c.get("/edge").text
    tag = '<script src="/edge-boot/strip.js" data-mode="flow"></script>'
    assert page.count(tag) == 1 and page.index(tag) < page.index("<script>\nconst $=")
    assert page.count("</script>") == 2 and "const WARM=()=>" in page


def test_card_and_gnmi_loaders_say_loading_while_warming_not_unavailable():
    from hud_page import PAGE
    import card_ext
    js = card_ext.page_js()
    loader = js[js.index("const _extAt"):]
    assert "NC_WARM" in loader and "'loading\u2026'" in loader and loader.index("NC_WARM") < loader.index("'unavailable'")
    for card in ("gnmim", "fedm", "l3m", "ctrm"):
        assert re.search(r"\$\('%s'\)\.textContent=WARM\(\)\?'Warming up" % card, PAGE), card
    assert "WARM()?'loading':'unavailable'" in PAGE
    for line in PAGE.splitlines():
        if ".innerHTML" in line and "WARM()" in line:
            assert "esc(" in line or "innerHTML=''" in line


def test_chat_and_viz_pages_get_the_same_one_tag():
    import chat_app
    import viz_app
    assert '<script src="/edge-boot/strip.js" defer></script>' in chat_app.EXT_TAG
    assert viz_app.STRIP_TAG == '<script src="/edge-boot/strip.js" defer></script>\n'

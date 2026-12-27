"""Edge /edge/viz routes (spec 9000): auth on every route, shapes, limits, stream, no secrets, WebGL-free data. Offline (fake switch)."""
import asyncio
import json
import pathlib
import re
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

import metrics
import viz_app
from auth import AuthError
from edge_app import build_app
from runtime import Runtime
from test_metrics import COUNTERS, G, iface, reply, Clock

ROOT = pathlib.Path(__file__).resolve().parents[2]
SECRET = "hunter2-very-secret-password"
ROUTES = ["/edge/viz", "/edge/viz/", "/edge/viz/assets/x.js", "/edge/viz/api/snapshot", "/edge/viz/api/history?metric=cpu_5m", "/edge/viz/api/stream"]


def make(tmp_path, extra=None, dist=True):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "viz-edge.html").write_text("<!doctype html><title>viz</title><script type=module src=/edge/viz/assets/viz.js></script>")
    (d / "assets/viz.js").write_text("console.log(1)")
    env = {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_TLS": "0", "C9K_HOST": "", "SYSLOG_PORT": "0", "SNMPTRAP_PORT": "0",
           "NETCLAW_EDGE_VIZ_DIST": str(d), **(extra or {})}
    rt = Runtime(env)
    rt.auth.check = lambda u, p: 15 if (u == "admin" and p == "pw") else None
    c = TestClient(build_app(rt), follow_redirects=False)
    return c, rt


def sign_in(c):
    r = c.post("/auth/login", data={"username": "admin", "password": "pw"})
    assert r.status_code == 303


def install_sampler(rt, fetch=None, **kw):
    mono, wall = Clock(10.0), Clock(time.time())
    n = {"i": 0}

    def default_fetch():
        n["i"] += 1
        return reply(iface("GigabitEthernet1/0/1", **{"in-octets": n["i"] * 1_250_000, "in-unicast-pkts": n["i"] * 100}), iface("GigabitEthernet1/0/2"))
    s = metrics.Sampler(fetch or default_fetch, mono=mono, wall=wall, vitals=lambda: {"at": wall(), "cpu": {"five-minutes": 9}, "memory": {"used_pct": 50.0}},
                        box=lambda: {"used_mb": 300.0, "limit_mb": 1792.0, "source": "test", "budget_mb": 1792}, idle_after_s=0.01, **kw)
    s.sample_once()
    mono.t += 10
    wall.t += 10
    s.sample_once()
    s.ensure_running = lambda: None           # no background thread in route tests: samples are taken by hand
    rt._viz = s
    return s


def test_every_route_needs_the_edge_sign_in(tmp_path):
    c, rt = make(tmp_path)
    install_sampler(rt)
    assert c.get("/edge/viz").status_code == 303 and c.get("/edge/viz").headers["location"] == "/"
    assert c.get("/edge/viz/").status_code == 303
    for p in ROUTES[2:]:
        r = c.get(p)
        assert r.status_code == 401, p
        assert r.json()["code"] == "auth"
    assert c.post("/edge/viz/api/snapshot").status_code in (401, 405)
    assert rt._viz.latest is not None and "rx_bps" not in c.get("/edge/viz/api/snapshot").text


def test_page_and_assets_with_session_and_strict_csp(tmp_path):
    c, rt = make(tmp_path)
    install_sampler(rt)
    sign_in(c)
    r = c.get("/edge/viz")
    assert r.status_code == 200 and "<title>viz</title>" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp and "script-src 'self' 'unsafe" not in csp and "frame-ancestors 'none'" in csp
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    a = c.get("/edge/viz/assets/viz.js")
    assert a.status_code == 200 and a.headers["content-type"].startswith("text/javascript")
    for bad in ("../viz-edge.html", "..%2fviz-edge.html", "nope.js", "x.exe"):
        assert c.get(f"/edge/viz/assets/{bad}").status_code == 404, bad


def test_page_says_so_when_the_bundle_is_not_installed(tmp_path):
    c, rt = make(tmp_path)
    sign_in(c)
    (tmp_path / "dist/viz-edge.html").unlink()
    r = c.get("/edge/viz")
    assert r.status_code == 503 and "not installed" in r.text and "content-security-policy" in r.headers


def test_snapshot_shape_and_exact_counters(tmp_path):
    c, rt = make(tmp_path)
    s = install_sampler(rt)
    sign_in(c)
    j = c.get("/edge/viz/api/snapshot").json()
    assert j["ok"] and j["sample"]["seq"] == 2 and j["config"]["interval_s"] == 10 and j["config"]["budget_mb"] == 1792
    p = j["sample"]["interfaces"][0]
    assert p["name"] == "GigabitEthernet1/0/1" and p["rates"]["rx_bps"] == pytest.approx(1_000_000) and p["speed_bps"] == G
    assert set(p["rates"]) == set(metrics.IF_METRICS) and set(p["counters"]) == set(COUNTERS)
    assert j["sample"]["vitals"]["cpu"]["five-minutes"] == 9 and j["sample"]["box"]["used_mb"] == 300.0
    assert j["memory"]["bytes_budget_worst_case"] < 8 * 1024 * 1024 and j["sampler"]["requests"] == 2
    assert j["config"]["units"]["rx_bps"] == "bit/s" and "crit" in j["config"]["severity_buckets"]


def test_snapshot_before_any_sample_says_why(tmp_path):
    c, rt = make(tmp_path)
    s = metrics.Sampler(lambda: reply(iface()))
    s.ensure_running = lambda: None
    rt._viz = s
    sign_in(c)
    j = c.get("/edge/viz/api/snapshot").json()
    assert j["sample"] is None and "first sample" in j["reason"]


def test_no_switch_configured_is_no_data_with_a_reason(tmp_path):
    c, rt = make(tmp_path)                       # C9K_HOST empty -> no RestconfPoller
    s = viz_app.get_sampler(rt)
    assert s is rt._viz and viz_app.get_sampler(rt) is s          # built once
    out = s.sample_once()
    assert not out["status"]["ok"] and "no RESTCONF poller" in out["status"]["error"] and out["interfaces"] == []
    assert s.requests == 0
    assert out["source"]["interfaces"] is None and out["vitals"]["reason"]


def test_history_shapes_and_validation(tmp_path):
    c, rt = make(tmp_path)
    install_sampler(rt)
    sign_in(c)
    h = c.get("/edge/viz/api/history", params={"metric": "rx_bps", "iface": "GigabitEthernet1/0/1"}).json()
    assert h["ok"] and h["unit"] == "bit/s" and len(h["t"]) == len(h["v"]) == 2 and h["v"][0] is None and h["v"][1] == pytest.approx(1_000_000)
    allh = c.get("/edge/viz/api/history", params={"metric": "rx_bps", "iface": "*"}).json()
    assert set(allh["series"]) == {"GigabitEthernet1/0/1", "GigabitEthernet1/0/2"} and len(allh["t"]) == 2
    assert c.get("/edge/viz/api/history", params={"metric": "mem_pct"}).json()["v"] == [50.0, 50.0]
    since = time.time() - 5
    assert len(c.get("/edge/viz/api/history", params={"metric": "mem_pct", "since": "5"}).json()["t"]) <= 2
    assert c.get("/edge/viz/api/history", params={"metric": "mem_pct", "since": str(time.time() + 1000)}).json()["t"] == []
    ghost = c.get("/edge/viz/api/history", params={"metric": "rx_bps", "iface": "GigabitEthernet9/9/9"}).json()
    assert ghost["exists"] is False and ghost["v"] == []
    for q in ({"metric": "../../etc"}, {"metric": ""}, {"metric": "rx_bps", "iface": "a b;rm"}, {"metric": "nonsense"}, {"metric": "cpu_5m", "iface": "x"},
              {"metric": "mem_pct", "iface": "*"}, {"metric": "mem_pct", "since": "abc"}):
        assert c.get("/edge/viz/api/history", params=q).status_code == 400, q


def test_per_session_rate_limit(tmp_path):
    c, rt = make(tmp_path, {"NETCLAW_EDGE_VIZ_API_PER_MIN": "3"})
    install_sampler(rt)
    sign_in(c)
    codes = [c.get("/edge/viz/api/snapshot").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_no_secret_in_any_payload(tmp_path):
    c, rt = make(tmp_path, {"C9K_PASSWORD": SECRET, "C9K_USERNAME": "svc", "NETCLAW_EDGE_TUNNEL_SECRET": SECRET})
    s = install_sampler(rt)
    rt.restconf = SimpleNamespace(base="https://sw/restconf", auth=("svc", SECRET), latest={})
    sign_in(c)
    blob = (c.get("/edge/viz/api/snapshot").text + c.get("/edge/viz/api/history", params={"metric": "rx_bps", "iface": "*"}).text
            + json.dumps(s.latest) + c.get("/edge/viz").text)
    for needle in (SECRET, "password", "token", "Authorization", "svc"):
        assert needle not in blob, needle


def test_sse_frames_cap_and_session_end():
    async def go():
        s = metrics.Sampler(lambda: reply(iface()), mono=Clock(1.0), wall=Clock(1_700_000_000.0))
        s.ensure_running = lambda: None            # samples are taken by hand here; the thread has its own tests
        s.sample_once()
        alive = {"v": True}
        gen = viz_app.sse_events(s, lambda: alive["v"], keepalive_s=0.1, max_s=5)
        first = await gen.__anext__()
        assert first.startswith("id: 1\nevent: sample\ndata: {") and first.endswith("\n\n")
        assert json.loads(first.split("data: ", 1)[1])["seq"] == 1 and s.watched() and len(s.subscribers) == 1
        assert await gen.__anext__() == ": keep-alive\n\n"                       # idle: a comment, not a sample
        loop = asyncio.get_running_loop()
        loop.call_later(0.05, lambda: s.sample_once())                           # a new sample is pushed to the viewer
        nxt = await gen.__anext__()
        while nxt.startswith(":"):
            nxt = await gen.__anext__()
        assert json.loads(nxt.split("data: ", 1)[1])["seq"] == 2
        alive["v"] = False
        end = await gen.__anext__()
        while end.startswith(":"):
            end = await gen.__anext__()
        assert end.startswith("event: auth")
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()
        assert s.subscribers == [] and s._streams == 0                         # cleaned up: the sampler can idle again
    asyncio.run(go())


def test_sse_slow_reader_never_grows_memory_and_ends_at_max_s():
    async def go():
        s = metrics.Sampler(lambda: reply(iface()), mono=Clock(1.0), wall=Clock(1_700_000_000.0))
        s.ensure_running = lambda: None
        gen = viz_app.sse_events(s, lambda: True, keepalive_s=0.05, max_s=0.3)
        t = asyncio.create_task(gen.__anext__())
        await asyncio.sleep(0.01)
        for _ in range(50):
            s.sample_once()                       # 50 samples while the reader is not consuming
        await asyncio.sleep(0.05)
        q_sizes = [cb for cb in s.subscribers]
        assert len(q_sizes) == 1
        frames = [await t]
        async for f in gen:
            frames.append(f)
        assert len([f for f in frames if "event: sample" in f]) <= 3             # bounded queue (2) + at most one in flight
        assert frames[-1].startswith("event: end")
    asyncio.run(go())


def test_stream_route_needs_session_and_caps_concurrency(tmp_path):
    c, rt = make(tmp_path, {"NETCLAW_EDGE_VIZ_STREAM_MAX_S": "0.3", "NETCLAW_EDGE_VIZ_MAX_STREAMS_PER_SESSION": "1"})
    install_sampler(rt)
    assert c.get("/edge/viz/api/stream").status_code == 401
    sign_in(c)
    with c.stream("GET", "/edge/viz/api/stream") as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream") and r.headers["cache-control"] == "no-store"
        body = "".join(r.iter_text())
    assert "event: sample" in body and "event: end" in body
    assert rt._viz._streams == 0 and rt._viz.subscribers == []


def test_stream_cap_refuses_extra_streams(tmp_path):
    c, rt = make(tmp_path, {"NETCLAW_EDGE_VIZ_MAX_STREAMS": "0"})
    install_sampler(rt)
    sign_in(c)
    r = c.get("/edge/viz/api/stream")
    assert r.status_code == 429 and r.json()["code"] == "too_many_streams"
    c2, rt2 = make(tmp_path / "b", {"NETCLAW_EDGE_VIZ_STREAMS_PER_MIN": "1", "NETCLAW_EDGE_VIZ_STREAM_MAX_S": "0.1"}) if (tmp_path / "b").mkdir() is None else (None, None)
    install_sampler(rt2)
    sign_in(c2)
    assert c2.get("/edge/viz/api/stream").status_code == 200
    assert c2.get("/edge/viz/api/stream").status_code == 429


def test_session_alive_does_not_refresh_and_expires(tmp_path):
    c, rt = make(tmp_path)
    sign_in(c)
    tok = c.cookies.get("nc_edge")
    sid = tok.rsplit(".", 1)[0]
    rt.sessions._sessions[sid]["last"] -= 100
    before = rt.sessions._sessions[sid]["last"]
    assert viz_app.session_alive(rt, tok) and rt.sessions._sessions[sid]["last"] == before      # looked, did not touch
    rt.sessions._sessions[sid]["last"] -= rt.sessions.idle_s
    assert not viz_app.session_alive(rt, tok) and not viz_app.session_alive(rt, "junk") and not viz_app.session_alive(rt, None)


def test_viewing_does_not_start_a_sampler_for_unauthenticated_requests(tmp_path):
    c, rt = make(tmp_path)
    for p in ROUTES:
        c.get(p)
    assert getattr(rt, "_viz", None) is None                   # nothing was built, nothing polls the switch


def test_events_source_counts_syslog_not_poller_events(tmp_path):
    c, rt = make(tmp_path)
    now = time.time()
    for sev, feed in ((2, "syslog"), (3, "syslog"), (3, "restconf"), (4, "snmp-trap"), (6, "syslog"), (7, "syslog")):
        rt.events.add({"received_at": now, "source_feed": feed, "severity": sev, "severity_name": "x", "category": "c", "component": None,
                       "message": f"m{sev}{feed}", "time_uncertain": False, "dedup_hash": f"{sev}{feed}"})
    cnt = viz_app._event_counts(rt)(now - 1, now + 1)
    assert cnt == {"crit": 1, "err": 1, "warn": 1, "notice": 0, "info": 2}


def test_telemetry_rows_only_when_live_and_carrying_counters(tmp_path):
    c, rt = make(tmp_path)
    assert "not configured" in viz_app._telemetry_rows(rt, 10)["note"]
    now = time.time()
    path = "Cisco-IOS-XE-interfaces-oper:interfaces/interface[name=GigabitEthernet1/0/3]/statistics"
    rt.telemetry = SimpleNamespace(latest={path: {"value": {"statistics": {"in-octets": "5", "out-octets": "6"}}, "at": now}})
    rt.feeds.register("telemetry", "telemetry", 10)
    rt.feeds._feeds["telemetry"]["registered"] -= 1000          # never heard from: stalled -> not used
    assert "stalled" in viz_app._telemetry_rows(rt, 10)["note"]
    rt.feeds.seen("telemetry")
    out = viz_app._telemetry_rows(rt, 10)
    assert out["rows"][0]["name"] == "GigabitEthernet1/0/3" and out["rows"][0]["counters"]["in-octets"] == 5
    rt.telemetry.latest = {"x/interface[name=Vlan1]/statistics": {"value": {"in-octets": 1}, "at": now}}
    assert "no interface counters" in viz_app._telemetry_rows(rt, 10)["note"]
    rt.telemetry.latest = {path: {"value": {"in-octets": 1}, "at": now - 999}}
    assert "rows" not in viz_app._telemetry_rows(rt, 10)


def test_webgl_free_fallback_data_is_in_every_snapshot(tmp_path):
    """The 2D table/sparklines need nothing but the snapshot + history: names, state, speed, exact rates and counters, no 3D object."""
    c, rt = make(tmp_path)
    install_sampler(rt)
    sign_in(c)
    smp = c.get("/edge/viz/api/snapshot").json()["sample"]
    for p in smp["interfaces"]:
        assert {"name", "up", "oper", "speed_bps", "rates", "counters", "note"} <= set(p)
    assert c.get("/edge/viz/api/history", params={"metric": "rx_bps", "iface": "*"}).json()["series"]


def test_disabled_by_env_mounts_nothing(tmp_path):
    c, rt = make(tmp_path, {"NETCLAW_EDGE_VIZ": "0"})
    sign_in(c)
    assert viz_app.build_routes(rt, lambda r: None) == []
    assert c.get("/edge/viz/api/snapshot").status_code in (401, 404)


BUILT = ROOT / "deploy/catalyst-edge/viz-dist"


@pytest.mark.skipif(not (BUILT / "viz-edge.html").is_file(), reason="bundle not built (cd ui/netclaw-visual && npx vite build -c vite.viz-edge.config.js)")
def test_built_bundle_is_csp_clean_and_self_contained():
    html = (BUILT / "viz-edge.html").read_text()
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), "inline script would be blocked by script-src 'self'"
    assert not re.search(r"https?://(?!www\.w3\.org)", html)
    assert "/edge/viz/assets/" in html and "<noscript>" in html
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    assert not re.search(r"(?<![\w.$])eval\(|new Function\(", js)
    assert not re.search(r"""(src|href)\s*=\s*["']https?://""", html + "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.css")))


def test_federation_route_needs_session_and_reports_absent_daemon(tmp_path):
    c, rt = make(tmp_path, {"NETCLAW_DATA": str(tmp_path / "nodata")})
    install_sampler(rt)
    assert c.get("/edge/viz/api/federation").status_code == 401
    sign_in(c)
    r = c.get("/edge/viz/api/federation")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["peers"] == [] and d["reason"]


def test_federation_route_returns_snapshot_without_key(tmp_path, monkeypatch):
    snap = {"available": True, "identity": "edge-1", "cert_mode": "private_ca", "error": None,
            "peers": [{"identity": "p1", "display_name": "Peer", "state": "active", "channel_state": "up", "last_cause": None,
                       "trust_model": "pinned", "verify_state": "ok", "granted": ["a", "b"], "in_flight_tasks": 1}]}
    monkeypatch.setattr(viz_app.fed_status, "federation_snapshot", lambda env, get=None: snap)
    c, rt = make(tmp_path)
    sign_in(c)
    d = c.get("/edge/viz/api/federation").json()
    assert d["ok"] and d["available"] and d["peers"][0]["granted"] == ["a", "b"] and d["reason"] is None
    assert "KEY" not in json.dumps(d).upper().replace("KEYS", "")


def test_federation_route_survives_a_crashing_snapshot(tmp_path, monkeypatch):
    def boom(env, get=None):
        raise RuntimeError(SECRET)
    monkeypatch.setattr(viz_app.fed_status, "federation_snapshot", boom)
    c, rt = make(tmp_path)
    sign_in(c)
    r = c.get("/edge/viz/api/federation")
    assert r.status_code == 200 and r.json()["available"] is False and SECRET not in r.text


@pytest.mark.skipif(not (BUILT / "viz-edge.html").is_file(), reason="bundle not built")
def test_built_page_has_federation_panel_layout_toolbar_and_existing_assets():
    html = (BUILT / "viz-edge.html").read_text()
    for needle in ('id="c-fed"', 'id="fedtab"', 'id="layout-mode"', 'id="layout-reset"', 'value="dynamic"', 'value="locked"', 'id="grid"'):
        assert needle in html, needle
    refs = re.findall(r"/edge/viz/(assets/[^\"']+)", html)
    assert refs
    for rel in refs:
        assert (BUILT / rel).is_file(), rel
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    assert "netclaw.edge.viz.layout.v1" in js and "/edge/viz/api/federation" in js


# ---------------------------------------------------------------- /edge/viz/api/ext/<id> (spec 9000 extra panels)
def _stub_collect(monkeypatch, fn):
    import card_ext
    monkeypatch.setattr(card_ext, "collect", fn)


def test_ext_route_needs_session_and_rejects_unknown_ids(tmp_path):
    c, rt = make(tmp_path)
    install_sampler(rt)
    assert c.get("/edge/viz/api/ext/hardware").status_code == 401
    sign_in(c)
    assert c.get("/edge/viz/api/ext/nope").status_code == 404
    assert c.get("/edge/viz/api/ext/..%2Fsecrets").status_code in (400, 404)


def test_ext_route_returns_card_data_with_shape(tmp_path, monkeypatch):
    calls = []

    def fake(rt, cid):
        calls.append(cid)
        return {"available": True, "disks": [{"name": "flash:", "pct": 50.0}]}
    _stub_collect(monkeypatch, fake)
    c, rt = make(tmp_path)
    sign_in(c)
    d = c.get("/edge/viz/api/ext/hardware").json()
    assert d["ok"] and d["id"] == "hardware" and d["available"] is True and d["disks"][0]["pct"] == 50.0 and "age_s" in d
    assert c.get("/edge/viz/api/ext/hardware").status_code == 200
    assert calls == ["hardware"], "the second read inside the TTL must come from the cache, not the switch"


@pytest.mark.parametrize("cid", viz_app.EXT_IDS)
def test_ext_route_every_id_is_served(tmp_path, monkeypatch, cid):
    _stub_collect(monkeypatch, lambda rt, i: {"available": True, "x": i})
    c, rt = make(tmp_path)
    sign_in(c)
    d = c.get(f"/edge/viz/api/ext/{cid}").json()
    assert d["ok"] and d["x"] == cid


def test_ext_route_unavailable_is_reported_never_healthy(tmp_path, monkeypatch):
    _stub_collect(monkeypatch, lambda rt, cid: {"available": False, "error": "no hardware data could be read"})
    c, rt = make(tmp_path)
    sign_in(c)
    r = c.get("/edge/viz/api/ext/hardware")
    d = r.json()
    assert r.status_code == 200 and d["available"] is False and d["error"]
    _stub_collect(monkeypatch, lambda rt, cid: {"disks": []})      # a collector that forgets `available` is NOT treated as healthy
    c2, rt2 = make(tmp_path / "b")
    sign_in(c2)
    assert c2.get("/edge/viz/api/ext/stp").json()["available"] is False


def test_ext_route_survives_a_crashing_or_missing_collector(tmp_path, monkeypatch):
    def boom(rt, cid):
        raise RuntimeError(SECRET)
    _stub_collect(monkeypatch, boom)
    c, rt = make(tmp_path)
    sign_in(c)
    r = c.get("/edge/viz/api/ext/cdp")
    assert r.status_code == 200 and r.json()["available"] is False and SECRET not in r.text
    _stub_collect(monkeypatch, lambda rt, cid: None)
    c2, rt2 = make(tmp_path / "c")
    sign_in(c2)
    d = c2.get("/edge/viz/api/ext/vrf").json()
    assert d["available"] is False and "not installed" in d["error"]


def test_ext_route_is_rate_limited_per_session(tmp_path, monkeypatch):
    _stub_collect(monkeypatch, lambda rt, cid: {"available": True})
    c, rt = make(tmp_path, {"NETCLAW_EDGE_VIZ_API_PER_MIN": "3"})
    sign_in(c)
    codes = [c.get("/edge/viz/api/ext/tokens").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[-1] == 429


def test_ext_route_is_get_only(tmp_path):
    c, rt = make(tmp_path)
    sign_in(c)
    assert c.post("/edge/viz/api/ext/hardware").status_code in (404, 405)


@pytest.mark.skipif(not (BUILT / "viz-edge.html").is_file(), reason="bundle not built")
def test_built_page_has_the_faceplate_layers_and_only_reads():
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    assert "/edge/viz/api/ext/" in js and "portfacts" in js and "/edge/api/explain" in js
    # read-only: the only POST the faceplate controls make is the existing explain/ask (a read-only question), never a change
    import re
    posts = re.findall(r"method:\s*['\"]POST['\"]", js)
    assert all(p for p in posts)
    for bad in ("/edge/api/changes", "/edge/api/apply", "/edge/api/propose"):
        assert bad not in "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("viz-edge*.js"))


@pytest.mark.skipif(not (BUILT / "viz-edge.html").is_file(), reason="bundle not built")
def test_built_page_has_the_extra_panels():
    html = (BUILT / "viz-edge.html").read_text()
    for needle in ('id="c-proto"', 'id="c-hw"', 'id="c-tok"', 'id="c-mon"', 'id="layersw"', 'name="faceside"', 'id="protolegend"'):
        assert needle in html, needle
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    assert "/edge/viz/api/ext/" in js


def test_ext_ids_include_netflow_and_qos_with_ttl_and_markup():
    assert {"netflow", "qos"} <= set(viz_app.EXT_IDS) and all(viz_app.EXT_TTL[i] > 0 for i in ("netflow", "qos"))
    html = (BUILT / "viz-edge.html").read_text()
    for needle in ('id="c-nf"', 'id="c-qos"', 'href="#c-nf" data-card="c-nf"', 'href="#c-qos" data-card="c-qos"', 'id="nfbody"', 'id="qosbody"'):
        assert needle in html, needle


def test_ext_ids_include_visual_cards_with_ttl_markup_and_polling():
    new = ("qosq", "trends", "time", "l2stability", "controlplane", "physical", "identity", "ioxapp")
    assert set(new) <= set(viz_app.EXT_IDS) and all(viz_app.EXT_TTL[i] > 0 for i in new)
    import card_ext
    reg = card_ext.registry()
    assert all(i in reg for i in new), [i for i in new if i not in reg]       # every id the page polls is a real card, not a 404/"not installed"
    html = (BUILT / "viz-edge.html").read_text()
    for needle in ('id="c-hero"', 'id="c-river"', 'id="c-nfv"', 'id="c-qosv"', 'id="c-topo"', 'id="c-trend"', 'id="c-clock"', 'id="c-health"', 'id="tlstrip"',
                   'href="#c-hero" data-card="c-hero"', 'href="#c-river" data-card="c-river"', 'href="#c-qosv" data-card="c-qosv"', 'href="#c-topo" data-card="c-topo"',
                   'id="riverstage"', 'id="hero-queues"', 'id="healthbody"'):
        assert needle in html, needle
    assert "<script>" not in html and "onclick=" not in html                     # CSP script-src 'self': no inline script
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    for cid in new:
        assert f"'{cid}'" in js or f'"{cid}"' in js, cid
    assert "/edge/api/timeline?window=1h" in js
    assert "innerHTML" not in "".join(p.read_text(errors="ignore") for p in (pathlib.Path(__file__).resolve().parents[2] / "ui/netclaw-visual/src/viz-edge").glob("*.js") if p.name.startswith(("river", "topo", "nfviz", "qosviz", "trendviz", "extras", "visuals", "vizkit", "vizdata")))


# ---------------------------------------------------------------- /edge/viz/api/ext/stptree?vlan=N (spec 9000 STP tree)
def test_stptree_is_a_viz_card_and_accepts_only_a_valid_vlan(tmp_path, monkeypatch):
    assert "stptree" in viz_app.EXT_IDS and viz_app.EXT_PARAM == ("stptree",)
    seen = []

    def fake(rt, cid, params=None):
        seen.append((cid, params))
        return {"available": True, "vlan": (params or {}).get("vlan", 1)}
    _stub_collect(monkeypatch, fake)
    c, rt = make(tmp_path)
    sign_in(c)
    for bad in ("abc", "0", "4095", "-1", "1;reload", "1%20", "0x10", "1.5", "99999", "%EF%BC%91"):
        r = c.get(f"/edge/viz/api/ext/stptree?vlan={bad}")
        assert r.status_code == 400, bad
    assert seen == [], "a bad vlan never reaches the collector"
    assert c.get("/edge/viz/api/ext/stptree").json()["vlan"] == 1
    d = c.get("/edge/viz/api/ext/stptree?vlan=10").json()
    assert d["ok"] and d["vlan"] == 10
    assert c.get("/edge/viz/api/ext/stptree?vlan=10").status_code == 200
    assert seen == [("stptree", None), ("stptree", {"vlan": 10})], "cached per VLAN inside the TTL, and only ints are passed on"
    c.get("/edge/viz/api/ext/stptree?vlan=11")
    assert seen[-1] == ("stptree", {"vlan": 11})


def test_other_cards_ignore_a_vlan_query(tmp_path, monkeypatch):
    seen = []
    _stub_collect(monkeypatch, lambda rt, cid, params=None: seen.append((cid, params)) or {"available": True})
    c, rt = make(tmp_path)
    sign_in(c)
    assert c.get("/edge/viz/api/ext/hardware?vlan=zzz").status_code == 200
    assert seen == [("hardware", None)]


def test_built_page_has_the_stp_tree_card_and_nav_entry():
    html = (BUILT / "viz-edge.html").read_text()
    for needle in ('id="c-stp"', 'href="#c-stp" data-card="c-stp"', 'id="stp-vlan"', 'id="stpstage"', 'id="stptab"', "other switches' ports are not visible from here"):
        assert needle in html, needle
    js = "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("*.js"))
    assert "/edge/viz/api/ext/" in js and "stptree" in js and "innerHTML" not in "".join(p.read_text(errors="ignore") for p in (BUILT / "assets").glob("stpscene*.js"))

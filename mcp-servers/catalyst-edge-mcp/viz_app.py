"""Edge /edge/viz (spec 9000): the live three.js telemetry tab. Routes only; the maths and the buffer live in metrics.py.

  GET /edge/viz                      the page (viz-dist/viz-edge.html, built by ui/netclaw-visual/vite.viz-edge.config.js)
  GET /edge/viz/assets/{path}        its JS/CSS (session required, like everything here)
  GET /edge/viz/api/snapshot         {ok, sample|null, reason, config, memory, sampler}      latest sample (shape: metrics.Sampler.sample_once)
  GET /edge/viz/api/history          ?metric=rx_bps&iface=GigabitEthernet1/0/1[&since=<epoch | seconds ago>]
                                     ?metric=rx_bps&iface=*                 every interface: {t:[], series:{iface:[]}}
                                     ?metric=cpu_5m                          system metrics: cpu_5s cpu_1m cpu_5m mem_pct temp_max box_mem_mb proc_rss_mb ev_<bucket>
  GET /edge/viz/api/federation       fed_status.federation_snapshot: {available, identity, cert_mode, peers[], error, reason}; always HTTP 200 (available:false + reason when the daemon is absent)
  GET /edge/viz/api/ext/<id>         read-only card data for the extra panels, id in EXT_IDS (hardware stp cdp protocols vrf monitors tokens netflow qos time qosq trends l2stability controlplane physical identity ioxapp stptree portfacts): the SAME dict as
                                     GET /edge/api/ext/<id> (card_ext.collect) plus {ok, id, age_s}; always HTTP 200 for a known id (available:false + error when unreadable)
  GET /edge/viz/api/ext/stptree?vlan=<1..4094>   the STP tree for one VLAN (only `vlan` is read from the query; a bad value is HTTP 400)
  GET /edge/viz/api/stream           Server-Sent Events: one `sample` event per new sample, `: keep-alive` comments, `auth` when the session ends

Security: the SAME sign-in cookie as /edge (nothing public); GET-only, no state change anywhere, so no CSRF surface, and every payload is
numbers/names/states from the switch's operational data (no credential, token, config text or description ever enters a sample).
Per-session rate limits, a cap on concurrent streams (total and per session), a CSP as strict as /chat's, `no-store` on data.
The sampler runs ONCE for every viewer and stops polling the switch after NETCLAW_EDGE_VIZ_IDLE_MIN minutes with nobody watching.
A stream does not refresh the session's idle timer (an unattended tab must still sign out); the page pings on real user activity.
"""
from __future__ import annotations
import asyncio
import json
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

import fed_status
import metrics
from capabilities import read_member_status

VIZ_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
           "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")
SEC = {"Content-Security-Policy": VIZ_CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
       "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin"}
MIME = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".json": "application/json", ".map": "application/json",
        ".svg": "image/svg+xml", ".png": "image/png"}
SAFE_METRIC = re.compile(r"^[a-z0-9_:\-]{1,64}$", re.I)
SAFE_IFACE = re.compile(r"^[A-Za-z0-9/._\-]{1,48}$")
PAGE_FILE = "viz-edge.html"
STRIP_TAG = '<script src="/edge-boot/strip.js" defer></script>\n'
# Card ids the viz page may read, with the seconds a collected answer is reused. One switch read per id per TTL however many viewers/tabs.
EXT_TTL = {"hardware": 20, "stp": 20, "cdp": 20, "protocols": 15, "vrf": 20, "monitors": 8, "tokens": 30, "netflow": 15, "qos": 20, "time": 20,
           "qosq": 20, "trends": 30, "l2stability": 30, "controlplane": 30, "physical": 30, "identity": 60, "ioxapp": 30, "stptree": 15, "portfacts": 25, "fhrp": 20}
EXT_IDS = tuple(EXT_TTL)
EXT_PARAM = ("stptree",)      # cards that accept ?vlan=


def _valid_vlan(raw):
    return int(raw) if isinstance(raw, str) and raw.isascii() and raw.isdigit() and len(raw) <= 4 and 1 <= int(raw) <= 4094 else None


def dist_dir(env) -> Path | None:
    here = Path(__file__).resolve()
    data = Path(env.get("NETCLAW_EDGE_DATA") or "/var/lib/netclaw")
    for c in (env.get("NETCLAW_EDGE_VIZ_DIST"), data / "viz-dist", "/opt/netclaw/catalyst-edge-viz", here.parents[2] / "deploy/catalyst-edge/viz-dist"):
        if c and (Path(c) / PAGE_FILE).is_file():
            return Path(c)
    return None


class Limit:
    def __init__(self, limit, window_s, clock=time.time):
        self.limit, self.window, self.clock, self._h = limit, window_s, clock, defaultdict(deque)

    def hit(self, key) -> int:
        now = self.clock()
        if key not in self._h:
            for k, hits in list(self._h.items()):
                if not hits or now - hits[-1] >= self.window:
                    del self._h[k]
        q = self._h[key]
        while q and now - q[0] >= self.window:
            q.popleft()
        if len(q) >= self.limit:
            return max(1, int(self.window - (now - q[0])) + 1)
        q.append(now)
        return 0


# ------------------------------------------------------------------------------------------------ sources from the Runtime
def _telemetry_rows(rt, interval_s):
    """Interface counters from the gNMI dial-out feed WHEN it is live (fresh samples carrying `in-octets`); else {note: why not}.
    The feed is stalled today, so the RESTCONF path must (and does) work alone. Shape is read defensively and is unverified on a switch."""
    tel = getattr(rt, "telemetry", None)
    if tel is None:
        return {"note": "gNMI feed not configured; using RESTCONF"}
    try:
        status = rt.feeds.status().get("telemetry", {}).get("status")
    except Exception:
        status = None
    if status != "ok":
        return {"note": "gNMI feed is stalled; using RESTCONF"}
    now, rows = time.time(), []
    for path, rec in list((getattr(tel, "latest", {}) or {}).items()):
        m = re.search(r"interface\[name=([^\]]+)\]", str(path))
        val, at = (rec or {}).get("value"), (rec or {}).get("at")
        if not m or at is None or now - at > 3 * max(interval_s, 10):
            continue
        st = _find_stats(val)
        if st is None:
            continue
        rows.append({"name": m.group(1), "kind": "", "oper": "", "up": True, "admin": "", "speed_bps": None, "t": at, "disc": None,
                     "counters": {k: metrics.parse_uint(st.get(k)) for k in metrics.COUNTERS}})
    rows = [r for r in rows if metrics.IFACE_RE.match(r["name"])]
    if not rows:
        return {"note": "gNMI feed is live but carries no interface counters (it is not subscribed to them); using RESTCONF"}
    oper = ((getattr(getattr(rt, "restconf", None), "latest", {}) or {}).get("interfaces") or {})
    for r in rows:
        o = (oper.get(r["name"]) or {})
        r["oper"], r["admin"] = o.get("oper", ""), o.get("admin", "")
        r["up"] = ("ready" in r["oper"]) if r["oper"] else True
    rows.sort(key=lambda r: metrics._port_key(r["name"]))
    return {"rows": rows[:metrics.MAX_IFACES], "note": "gNMI dial-out feed is live: interface counters come from it (no RESTCONF request)"}


def _find_stats(v, depth=0):
    if isinstance(v, dict) and depth < 4:
        if "in-octets" in v:
            return v
        for x in v.values():
            r = _find_stats(x, depth + 1)
            if r is not None:
                return r
    return None


def _event_counts(rt):
    def counts(since, until):
        evs = rt.events.search(min_severity=7, since=since, limit=50000)
        out = {b: 0 for b, _ in metrics.SEVERITY_BUCKETS}
        for e in evs:
            if e.get("received_at", 0) > until or e.get("source_feed") == "restconf":
                continue      # the poller's own derived events are not syslog/trap arrivals
            for b, rng in metrics.SEVERITY_BUCKETS:
                if e["severity"] in rng:
                    out[b] += 1
                    break
        return out
    return counts


def _box(rt, budget_mb):
    def box():
        b = metrics.read_box_memory(rt.env)
        b.update(budget_mb=budget_mb, proc_rss_mb=metrics.read_self_rss_mb())
        return b
    return box


def _members(rt):
    def members():
        out = []
        for name, m in sorted(read_member_status(rt.env).items())[:16]:
            rss = m.get("rss_mb")
            out.append({"name": name, "mode": m.get("mode"), "state": m.get("state"),
                        "rss_mb": rss if isinstance(rss, (int, float)) and not isinstance(rss, bool) else None})
        return out
    return members


def get_sampler(rt):
    s = getattr(rt, "_viz", None)
    if s is not None:
        return s
    env = rt.env
    try:
        interval = float(env.get("NETCLAW_EDGE_VIZ_INTERVAL_S", metrics.DEFAULT_INTERVAL_S))
    except ValueError:
        interval = metrics.DEFAULT_INTERVAL_S
    interval = max(metrics.MIN_INTERVAL_S, min(interval, metrics.MAX_INTERVAL_S))
    budgets = []
    for key in ("NETCLAW_EDGE_VIZ_BUDGET_MB", "NETCLAW_BUDGET_MB"):
        try:
            cap = float(env.get(key, 0))
            if 0 < cap < float("inf"):
                budgets.append(cap)
        except (ValueError, TypeError):
            pass
    budget = min(budgets, default=1792)
    rc = getattr(rt, "restconf", None)
    if rc is not None:
        bulk = metrics.RestconfBulk(rc.base, rc.auth)
    else:
        def bulk():
            raise RuntimeError("no RESTCONF poller on this box (C9K_HOST / credentials not configured)")
        bulk.fields_note = None
    s = metrics.Sampler(bulk, vitals=lambda: getattr(getattr(rt, "restconf", None), "latest", {}) or {}, events=_event_counts(rt),
                        box=_box(rt, budget), members=_members(rt), telemetry=lambda: _telemetry_rows(rt, interval),
                        interval_s=interval, idle_after_s=float(env.get("NETCLAW_EDGE_VIZ_IDLE_MIN", "2")) * 60)
    if hasattr(bulk, "fields_note"):
        s.fields_note = lambda: getattr(bulk, "fields_note", None)
    s.budget_mb = budget
    rt._viz = s
    return s


# ------------------------------------------------------------------------------------------------ SSE
def _sse(event, data, eid=None):
    return (f"id: {eid}\n" if eid is not None else "") + f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def sse_events(sampler, alive, keepalive_s=15.0, max_s=3600.0, clock=time.monotonic):
    """Async generator of SSE frames. Ends when the session is gone (`auth` event), after max_s (the page reconnects) or on cancellation."""
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue(maxsize=2)

    def offer(sample):
        if q.full():
            try:
                q.get_nowait()        # a slow reader only ever misses old samples; it never makes memory grow
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(sample)

    def cb(sample):
        try:
            loop.call_soon_threadsafe(offer, sample)
        except RuntimeError:
            pass
    sampler.subscribers.append(cb)
    sampler.stream_opened()
    t_end = clock() + max_s
    try:
        if sampler.latest is not None:
            yield _sse("sample", sampler.latest, sampler.latest["seq"])
        while clock() < t_end:
            try:
                s = await asyncio.wait_for(q.get(), min(keepalive_s, max(0.05, t_end - clock())))
            except asyncio.TimeoutError:
                if not alive():
                    yield _sse("auth", {"code": "auth"})
                    return
                yield ": keep-alive\n\n"
                continue
            if not alive():
                yield _sse("auth", {"code": "auth"})
                return
            yield _sse("sample", s, s["seq"])
        yield _sse("end", {"reconnect": True})
    finally:
        try:
            sampler.subscribers.remove(cb)
        except ValueError:
            pass
        sampler.stream_closed()


# ------------------------------------------------------------------------------------------------ routes
def session_alive(rt, token) -> bool:
    """Is the session still valid? Does NOT refresh its idle timer (sessions.get would), so an open stream never keeps a session alive."""
    return rt.sessions.get(token, touch=False) is not None


def build_routes(rt, sess):
    env = rt.env
    dist = dist_dir(env)
    api_limit = Limit(int(env.get("NETCLAW_EDGE_VIZ_API_PER_MIN", "120")), 60)
    stream_limit = Limit(int(env.get("NETCLAW_EDGE_VIZ_STREAMS_PER_MIN", "6")), 60)
    max_streams = int(env.get("NETCLAW_EDGE_VIZ_MAX_STREAMS", "6"))
    max_per_session = int(env.get("NETCLAW_EDGE_VIZ_MAX_STREAMS_PER_SESSION", "2"))
    stream_max_s = float(env.get("NETCLAW_EDGE_VIZ_STREAM_MAX_S", "3600"))
    open_streams: dict = defaultdict(int)

    def j(data, status=200):
        return JSONResponse(data, status_code=status, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    def guard(request, limiter=api_limit):
        s = sess(request)
        if not s:
            return None, j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        wait = limiter.hit(("viz", s["id"]))
        if wait:
            return None, j({"ok": False, "code": "rate_limited", "error": f"Too many requests. Try again in {wait}s."}, 429)
        return s, None

    def peek(request):
        return session_alive(rt, request.cookies.get("nc_edge"))

    async def page(request):
        if not sess(request):
            return RedirectResponse("/", status_code=303)
        f = dist / PAGE_FILE if dist else None
        if f is None or not f.is_file():
            return Response("The NetClaw live-telemetry bundle is not installed on this box (deploy/catalyst-edge/viz-dist).", status_code=503,
                            media_type="text/plain", headers=SEC)
        s = sess(request)
        try:
            rt.audit.record("viz_open", "ok", actor=s["user"], session=s["id"])
        except Exception:
            pass
        get_sampler(rt).touch()
        body = f.read_text()      # the built bundle is untouched but for one same-origin tag: the start-up "Settling" strip (edge_boot.STRIP_JS)
        body = body.replace("</body>", STRIP_TAG + "</body>", 1) if "</body>" in body else body + STRIP_TAG
        return Response(body, media_type=MIME[".html"], headers={**SEC, "Cache-Control": "no-store"})

    def static_file(rel):
        if dist is None or not rel or ".." in rel.split("/") or rel.startswith("/") or "\\" in rel or "\x00" in rel:
            return None
        p = (dist / "assets" / rel).resolve()
        try:
            p.relative_to((dist / "assets").resolve())
        except ValueError:
            return None
        return p if p.is_file() and p.suffix in MIME else None

    async def asset(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        p = static_file(request.path_params["rest"])
        if not p:
            return j({"ok": False, "code": "not_found"}, 404)
        return FileResponse(p, media_type=MIME[p.suffix], headers={**SEC, "Cache-Control": "private, max-age=3600"})

    def config(sampler):
        return {"interval_s": sampler.interval, "history_s": metrics.HISTORY_S, "budget_mb": getattr(sampler, "budget_mb", 1792),
                "idle_after_s": sampler.idle_after, "max_ifaces": metrics.MAX_IFACES, "if_metrics": list(metrics.IF_METRICS),
                "system_metrics": list(metrics.SYSTEM_METRICS), "units": metrics.UNITS,
                "severity_buckets": [b for b, _ in metrics.SEVERITY_BUCKETS]}

    async def snapshot(request):
        s, e = guard(request)
        if e:
            return e
        sampler = get_sampler(rt)
        sampler.touch()
        latest = sampler.snapshot()
        reason = None
        if latest is None:
            reason = sampler.last_error or "the first sample is being taken (the switch is polled once every %ds)" % sampler.interval
        return j({"ok": True, "sample": latest, "reason": reason, "config": config(sampler), "memory": sampler.memory_report(),
                  "sampler": {"running": sampler.running(), "watched": sampler.watched(), "requests": sampler.requests,
                              "errors": sampler.errors, "last_error": sampler.last_error}})

    async def history(request):
        s, e = guard(request)
        if e:
            return e
        q = request.query_params
        metric, iface = q.get("metric", ""), q.get("iface")
        if not SAFE_METRIC.match(metric) or (iface is not None and iface != "*" and not SAFE_IFACE.match(iface)):
            return j({"ok": False, "code": "bad_request", "error": "metric/iface not understood"}, 400)
        since = None
        if q.get("since"):
            try:
                v = float(q["since"])
            except ValueError:
                return j({"ok": False, "code": "bad_request", "error": "since must be a number"}, 400)
            since = v if v > 1e9 else time.time() - max(0.0, v)
        sampler = get_sampler(rt)
        sampler.touch()
        if iface == "*":
            if metric not in metrics.IF_METRICS:
                return j({"ok": False, "code": "bad_request", "error": "unknown interface metric"}, 400)
            return j({"ok": True, **sampler.history_all(metric, since)})
        if iface is None and not (metric in metrics.SYSTEM_METRICS or metric.startswith("member:")):
            return j({"ok": False, "code": "bad_request", "error": "unknown metric"}, 400)
        if iface is not None and metric not in metrics.IF_METRICS:
            return j({"ok": False, "code": "bad_request", "error": "unknown interface metric"}, 400)
        return j({"ok": True, **sampler.history(metric, iface, since)})

    fed_cache = {"at": 0.0, "v": None}

    async def federation(request):
        s, e = guard(request)
        if e:
            return e
        if fed_cache["v"] is None or time.monotonic() - fed_cache["at"] > 4:     # one daemon read per 4 s however many viewers
            try:
                v = await asyncio.to_thread(fed_status.federation_snapshot, rt.env)
            except Exception as exc:      # noqa: BLE001  (never leak detail; the type is enough)
                v = {"available": False, "identity": None, "cert_mode": None, "peers": [], "error": f"federation status failed ({type(exc).__name__})"}
            v = dict(v)
            v["reason"] = v.get("error") if not v.get("available") else None
            fed_cache.update(at=time.monotonic(), v=v)
        return j({"ok": True, **fed_cache["v"]})

    ext_cache: dict = {}                       # id -> (monotonic time, dict)
    ext_locks: dict = {}                       # id -> asyncio.Lock (a slow collector is never run twice at once)

    async def ext(request):
        s, e = guard(request)
        if e:
            return e
        cid = request.path_params["cid"]
        if cid not in EXT_TTL:
            return j({"ok": False, "code": "not_found", "error": "unknown card"}, 404)
        params, ckey = None, cid
        if cid in EXT_PARAM:                 # the only query value any card ever sees: an integer VLAN 1..4094 (validated here, never passed on as text)
            raw = request.query_params.get("vlan")
            if raw not in (None, ""):
                n = _valid_vlan(raw)
                if n is None:
                    return j({"ok": False, "code": "bad_request", "error": "vlan must be a whole number from 1 to 4094"}, 400)
                params, ckey = {"vlan": n}, f"{cid}:{n}"
        lock = ext_locks.setdefault(cid, asyncio.Lock())
        async with lock:
            hit = ext_cache.get(ckey)
            if len(ext_cache) > 64 and hit is None:
                ext_cache.clear()
            if hit is None or time.monotonic() - hit[0] > EXT_TTL[cid]:
                try:
                    import card_ext
                    v = await asyncio.to_thread(*((card_ext.collect, rt, cid, params) if params else (card_ext.collect, rt, cid)))
                    if v is None:
                        v = {"available": False, "error": "this card is not installed on this box"}
                except Exception as exc:      # noqa: BLE001  (the type is enough; never leak detail)
                    v = {"available": False, "error": f"read failed ({type(exc).__name__})"}
                hit = (time.monotonic(), dict(v))
                ext_cache[ckey] = hit
        out = dict(hit[1])
        out.update(ok=True, id=cid, age_s=round(time.monotonic() - hit[0], 1))
        if out.get("available") is not True:
            out["available"] = False
            out.setdefault("error", "unavailable")
        return j(out)

    async def stream(request):
        s, e = guard(request, stream_limit)
        if e:
            return e
        sid = s["id"]
        if sum(open_streams.values()) >= max_streams or open_streams[sid] >= max_per_session:
            return j({"ok": False, "code": "too_many_streams", "error": "Too many live streams are open; close another tab."}, 429)
        sampler = get_sampler(rt)

        async def gen():
            open_streams[sid] += 1
            try:
                async for frame in sse_events(sampler, lambda: peek(request), max_s=stream_max_s):
                    yield frame
            finally:
                open_streams[sid] -= 1
                if open_streams[sid] <= 0:
                    open_streams.pop(sid, None)
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={**SEC, "Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    if env.get("NETCLAW_EDGE_VIZ", "1") == "0":
        return []
    return [Route("/edge/viz", page), Route("/edge/viz/", page), Route("/edge/viz/assets/{rest:path}", asset),
            Route("/edge/viz/api/snapshot", snapshot), Route("/edge/viz/api/history", history), Route("/edge/viz/api/federation", federation), Route("/edge/viz/api/ext/{cid}", ext), Route("/edge/viz/api/stream", stream)]

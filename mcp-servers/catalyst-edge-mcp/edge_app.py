"""Edge gateway: TLS front door, device sign-in, role-aware Edge page, health and reverse proxy to the HUD."""
from __future__ import annotations
import os as _os, sys as _sys
# New modules delivered by the code overlay live in <data>/overlay (owned by the app user); overlay modules win (they are readable by the app user; copies placed in the image dir are not).
_ov = _os.path.join(_os.environ.get('NETCLAW_EDGE_DATA', '/var/lib/netclaw'), 'overlay')
if _os.path.isdir(_ov) and _ov not in _sys.path:
    _sys.path.insert(0, _ov)
import asyncio, html, os
from pathlib import Path
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route, WebSocketRoute
from auth import AuthError
from policy import PolicyError
from device import DeviceError
from runtime import Runtime

COOKIE = "nc_edge"
PAGE = """<!doctype html><meta charset=utf-8><title>NetClaw Edge</title>
<style>body{font:15px system-ui;max-width:880px;margin:2rem auto;color:#e6e6e6;background:#101418}
input,button{font:inherit;padding:.5rem;margin:.2rem 0}h1{font-weight:500}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #2a3139;padding:.3rem .5rem;text-align:left}.warn{color:#ffb454}.bad{color:#ff6b6b}.ok{color:#7bd88f}
pre{background:#1a2027;padding:.7rem;overflow:auto}</style>"""


def build_app(rt: Runtime | None = None):
    rt = rt or Runtime()

    def sess(request):
        tok = request.cookies.get(COOKIE)
        return rt.sessions.get(tok) if tok else None

    def need(request, write=False):
        s = sess(request)
        if not s:
            raise PermissionError
        if write and s["role"] != "approver":
            raise PolicyError("privilege", "Your device privilege does not allow changes.")
        return s

    async def health(_):
        return JSONResponse(rt.health())

    async def login_page(request):
        return HTMLResponse(PAGE + "<h1>NetClaw Edge Border</h1><p>Sign in with your switch account.</p>"
                            "<form method=post action=/auth/login><input name=username placeholder=username autocomplete=username><br>"
                            "<input name=password type=password placeholder=password autocomplete=current-password><br>"
                            "<button>Sign in</button></form>" + ("<p class=bad>Sign-in failed.</p>" if request.query_params.get("e") else ""))

    async def login(request):
        form = await request.form()
        src = request.client.host if request.client else "?"
        try:
            tok, who = rt.auth.login(str(form.get("username", "")), str(form.get("password", "")), src)
        except AuthError as exc:
            if exc.code == "device_unreachable":
                return HTMLResponse(PAGE + "<p class=bad>" + html.escape(exc.message) + "</p>", status_code=503)
            return RedirectResponse("/?e=1" if exc.code != "blocked" else "/?e=2", status_code=303)
        r = RedirectResponse("/edge", status_code=303)
        r.set_cookie(COOKIE, tok, httponly=True, secure=rt.env.get("NETCLAW_EDGE_TLS", "1") == "1",
                     samesite="strict", max_age=rt.sessions.idle_s)
        return r

    async def logout(request):
        s = sess(request)
        tok = request.cookies.get(COOKIE)
        if tok:
            rt.sessions.end(tok)
        if s:
            rt.audit.record("logout", "ok", actor=s["user"], session=s["id"])
            rt.audit.summarize(s["id"], actor=s["user"])
        r = RedirectResponse("/", status_code=303)
        r.delete_cookie(COOKIE)
        return r

    async def edge_classic(request):
        try:
            s = need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        rows = "".join(f"<tr><td>{html.escape(k)}</td><td class={'ok' if v['status']=='ok' else 'warn'}>{v['status']}</td><td>{v['gaps']}</td></tr>"
                       for k, v in rt.feeds.status().items())
        ev = "".join(f"<tr><td>{e['severity_name']}</td><td>{html.escape(str(e['component'] or ''))}</td><td>{html.escape(e['message'][:160])}</td></tr>"
                     for e in reversed(rt.events.search(limit=25)))
        return HTMLResponse(PAGE + f"<h1>NetClaw Edge Border</h1><p>Signed in as <b>{html.escape(s['user'])}</b> "
                            f"(privilege {s['privilege']}, {s['role']}) · mode {rt.mode} · <a href=/auth/logout>sign out</a></p>"
                            f"<h3>Feeds</h3><table><tr><th>feed</th><th>status</th><th>gaps</th></tr>{rows}</table>"
                            f"<h3>Recent events</h3><table><tr><th>sev</th><th>component</th><th>message</th></tr>{ev}</table>"
                            f"<p><a href=/hud/>Open the NetClaw HUD</a></p>")

    async def edge_page(request):
        try:
            need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        from hud_page import PAGE as HUD
        return HTMLResponse(HUD)

    async def api_state(request):
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        rc = getattr(getattr(rt, "restconf", None), "latest", {}) or {}
        tun = getattr(rt, "tunnel", None)
        members = [{"name": "restconf poller", "ok": not getattr(rt.restconf, "last_error", None) if hasattr(rt, "restconf") else False,
                    "note": (getattr(rt.restconf, "last_error", None) or "polling every 30s") if hasattr(rt, "restconf") else "off"},
                   {"name": "gNMI telemetry", "ok": rt.feeds.status().get("telemetry", {}).get("status") == "ok",
                    "note": getattr(getattr(rt, "telemetry", None), "last_error", None) or ("streaming every 10s" if rt.feeds.status().get("telemetry", {}).get("status") == "ok" else "subscribed, waiting for first sample")},
                   {"name": "egress tunnel", "ok": bool(tun and tun.up), "note": ("model access via operator workstation" if tun and tun.up else "down or off")}]
        import protocols
        if getattr(rt, "_pw", None) is None:
            rt._pw = protocols.ProtocolWatch(lambda c: rt.device().t.run(c))
        prot = await asyncio.to_thread(rt._pw.snapshot)
        cv = getattr(rt, "_cve_last", None)
        pm = rt.env.get("NETCLAW_PYATS_URL")
        if pm:
            members.append({"name": "pyATS member", "ok": True, "note": "on-box, read-only"})
        changes = [rt.engine._view(p) for p in getattr(rt.engine, "_p", {}).values()]
        return JSONResponse({"user": s["user"], "privilege": s["privilege"], "role": s["role"], "mode": rt.mode,
                             "egress": rt.health().get("egress", "off"), "feeds": rt.feeds.status(), "restconf": rc,
                             "changes": changes, "members": members, "cve": getattr(rt, "_cve_last", None),
                             "protocols": prot, "security": __import__("security_checks").state_for(rt), "tests": __import__("pyats_engine").catalog(rt.env, protocols.TEST_CATALOG), "hostname": (rt.env.get("NETCLAW_EDGE_HOSTNAME", "cat9300").split(".")[0])})

    async def api_tests(request):
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        import protocols
        try:
            body = await request.json()
        except Exception:
            body = {}
        which = body.get("tests") or None
        rt.audit.record("tests.run", "ok", actor=s["user"], session=s["id"], target=",".join(which or ["all"]))
        import pyats_engine   # AEtest when the lean pyATS venv is on the box, built-in checks otherwise; the label says which
        engine, res, note = await asyncio.to_thread(pyats_engine.run, rt, which, protocols.run_tests)
        return JSONResponse({"ok": True, "engine": engine, "ran_at": __import__("time").time(), "results": res,
                             **({"note": note} if note else {})})

    async def api_member(request):
        try:
            return await _api_member(request)
        except Exception as exc:
            import traceback
            return JSONResponse({"ok": False, "code": "member_error", "message": f"{type(exc).__name__}: {str(exc)[:200]}",
                                 "where": traceback.format_exc().splitlines()[-3:-1]}, status_code=200)

    async def _api_member(request):
        import asyncio, members
        name, action = request.path_params["name"], request.path_params["action"]
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        body = {}
        if request.method == "POST":
            try:
                body = await request.json()
            except Exception:
                body = {}
        rt.audit.record(f"member.{name}.{action}", "ok", actor=s["user"], session=s["id"])
        try:
            return await _member_run(name, action, body)
        except Exception as exc:   # a member failing must be a readable answer, not a 500
            return JSONResponse({"member": name, "ok": False, "code": "member_error",
                                 "message": f"{type(exc).__name__}: {str(exc)[:200]}"}, status_code=200)

    async def _member_run(name, action, body):
        import asyncio, members
        env = rt.env
        if name == "cve" and action == "check":
            rel = body.get("release")
            if not rel:
                v = await asyncio.to_thread(rt.device().t.run, "show version")
                rel = members.parse_version(str(v))["release"]
            r = await asyncio.to_thread(members.cve_report, env, rel)
            rt._cve_last = r
            return JSONResponse(r)
        if name == "psirt" and action == "check":
            import psirt
            rel = body.get("release")
            if not rel:
                v = await asyncio.to_thread(rt.device().t.run, "show version")
                rel = members.parse_version(str(v))["release"]
            r = await asyncio.to_thread(psirt.psirt_report, env, rel)
            rt._psirt_last = r
            return JSONResponse(r)
        if name == "netbox" and action == "device":
            return JSONResponse(await asyncio.to_thread(members.netbox_device, env, body.get("name", "cat9300")))
        if name == "netbox" and action == "drift":
            live = (getattr(getattr(rt, "restconf", None), "latest", {}) or {}).get("interfaces", {})
            return JSONResponse(await asyncio.to_thread(members.netbox_drift, env, body.get("name", "cat9300"), live))
        if name == "pyats" and action == "parse":
            return JSONResponse(await asyncio.to_thread(members.pyats_call, env, str(body.get("command", ""))))
        if name == "pyats" and action == "health":
            return JSONResponse(await asyncio.to_thread(members.pyats_health, env))
        return JSONResponse({"ok": False, "code": "unknown_member_action"}, status_code=404)

    def err(exc):
        if isinstance(exc, PermissionError):
            return JSONResponse({"ok": False, "code": "auth", "message": "Sign in required"}, status_code=401)
        if isinstance(exc, PolicyError):
            return JSONResponse({"ok": False, "code": exc.code, "message": exc.message}, status_code=403)
        if isinstance(exc, DeviceError):
            return JSONResponse({"ok": False, "code": exc.code, "message": exc.message, "retryable": exc.retryable}, status_code=502)
        raise exc

    async def api_events(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        q = request.query_params
        return JSONResponse({"events": rt.events.search(text=q.get("q"), min_severity=int(q.get("sev", 7)), limit=int(q.get("n", 100))),
                             "stats": rt.events.stats()})

    async def api_feeds(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        return JSONResponse(rt.feeds.status())

    async def api_change(request):
        action = request.path_params["action"]
        try:
            s = need(request, write=True)
            b = await request.json()
            if action == "propose":
                out = rt.engine.propose(s, b["operation"], b["target"], b.get("diff", ""), netconf=b.get("netconf"), cli=b.get("cli"),
                                        expect_present=b.get("expect_present", ()), expect_absent=b.get("expect_absent", ()))
            elif action == "approve":
                out = rt.engine.approve(b["id"], s, elevated=bool(b.get("elevated")))
            elif action == "apply":
                out = rt.engine.apply(b["id"], s)
            elif action == "rollback":
                out = rt.engine.rollback(b["id"], s)
            else:
                return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
            return JSONResponse({"ok": True, "change": out})
        except (PermissionError, PolicyError, DeviceError) as e:
            return err(e)

    async def hud_proxy(request):
        try:
            need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        import httpx
        upstream = rt.env.get("NETCLAW_HUD_UPSTREAM", "http://127.0.0.1:3000")
        # /hud/x and the HUD's own root-relative URLs (/assets/x, /api/x, /logos/x) all map to the upstream path
        path = request.path_params.get("rest", "") if request.url.path.startswith("/hud") else request.url.path.lstrip("/")
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "cookie", "content-length")}
        key = rt.env.get("NETCLAW_HUD_LOCAL_KEY")
        if not key:   # the on-box HUD creates its own local-access key; read it from its home (owner-private)
            try:
                import json as _json
                kf = Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "border/netclaw-hud/local-access.json"
                key = _json.loads(kf.read_text()).get("key")
            except Exception:
                key = None
        if key:
            headers["x-netclaw-local-key"] = key
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.request(request.method, f"{upstream}/{path}", params=request.query_params, headers=headers,
                                    content=await request.body())
        except httpx.HTTPError:
            return JSONResponse({"ok": False, "code": "hud_unavailable", "message": "The HUD is not running."}, status_code=502)
        return Response(r.content, status_code=r.status_code,
                        headers={k: v for k, v in r.headers.items() if k.lower() in ("content-type", "cache-control")})

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        await rt.start_listeners()
        yield

    routes = [Route("/healthz", health), Route("/", login_page), Route("/auth/login", login, methods=["POST"]),
              Route("/auth/logout", logout), Route("/edge", edge_page), Route("/edge/classic", edge_classic), Route("/edge/api/state", api_state), Route("/edge/api/tests", api_tests, methods=["POST"]), Route("/edge/api/member/{name}/{action}", api_member, methods=["GET", "POST"]),
              Route("/edge/api/events", api_events), Route("/edge/api/feeds", api_feeds),
              Route("/edge/api/change/{action}", api_change, methods=["POST"]),
              Route("/hud/{rest:path}", hud_proxy, methods=["GET", "POST", "PUT", "DELETE"]),
              Route("/assets/{rest:path}", hud_proxy), Route("/logos/{rest:path}", hud_proxy),
              Route("/api/{rest:path}", hud_proxy, methods=["GET", "POST", "PUT", "DELETE"])]
    async def tunnel_ws(websocket):
        hub = getattr(rt, "tunnel", None)
        if hub is None:
            await websocket.close(code=4404)
            return
        await hub.serve_ws(websocket)

    routes.append(WebSocketRoute("/tunnel", tunnel_ws))
    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.runtime = rt
    return app


app = None  # created by uvicorn factory: `uvicorn edge_app:build_app --factory`

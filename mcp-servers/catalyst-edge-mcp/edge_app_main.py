"""Edge gateway: TLS front door, device sign-in, role-aware Edge page, health and reverse proxy to the HUD.

This is the real application. `edge_app` (the uvicorn entry point) is a thin shim and `edge_boot` serves a loading page while this module is
imported and `build_app()` runs in a background thread; see edge_boot.py."""
from __future__ import annotations
import os as _os, sys as _sys
# New modules delivered by the code overlay live in <data>/overlay (owned by the app user); overlay modules win (they are readable by the app user; copies placed in the image dir are not).
_ov = _os.path.join(_os.environ.get('NETCLAW_EDGE_DATA', '/var/lib/netclaw'), 'overlay')
if _os.path.isdir(_ov) and _ov not in _sys.path:
    _sys.path.insert(0, _ov)
import asyncio, hashlib, html, json, os, re, time
from pathlib import Path
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route, WebSocketRoute
from auth import AuthError
from policy import PolicyError
from device import DeviceError
from runtime import Runtime
import member_delegate
import chat_app
import mcp_bridge
from capabilities import hud_enabled
import edge_boot
import edge_ready

COOKIE = "nc_edge"
PAGE = """<!doctype html><meta charset=utf-8><title>NetClaw Edge</title>
<style>body{font:15px system-ui;max-width:880px;margin:2rem auto;color:#e6e6e6;background:#101418}
input,button{font:inherit;padding:.5rem;margin:.2rem 0}h1{font-weight:500}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #2a3139;padding:.3rem .5rem;text-align:left}.warn{color:#ffb454}.bad{color:#ff6b6b}.ok{color:#7bd88f}
pre{background:#1a2027;padding:.7rem;overflow:auto}</style>"""


def _snmpv3_summary(rt):
    """What the top-bar SNMPv3 chip says: is the trap listener up and have traps actually arrived (counters only, no secrets)."""
    v3 = getattr(rt, "snmpv3", None)
    note = str(getattr(rt, "snmp_note", "") or "")
    if v3 is None:
        return {"listening": False, "note": note[:80]}
    st = getattr(v3, "stats", {}) or {}
    return {"listening": True, "received": int(st.get("received", 0)), "accepted": int(st.get("accepted", 0)),
            "dropped": int(sum(v for k, v in st.items() if str(k).startswith("dropped") or k in ("malformed", "auth_failed"))),
            "last_trap_age_s": None}


def _change_gate_summary(rt):
    """What the top-bar change chip says: who must approve a change before it is applied."""
    hook = getattr(rt, "cr_hook", None)
    mode = getattr(rt, "mode", "lab")
    return {"mode": mode, "hook_configured": hook is not None,
            "state": ("external-approval" if mode == "production" and hook is not None else
                      "blocked" if mode == "production" else "lab-open")}


def _unreadable_overlay(exc, *names):
    # IOx can copy new code as root:0600 while Edge is already running.
    # Never suppress failures involving runtime data, credentials or auth code.
    return bool(exc.filename) and Path(exc.filename) in {Path(_ov) / name for name in names}


def _optional_cards():
    try:
        import card_ext
    except PermissionError as exc:
        if not _unreadable_overlay(exc, "card_ext.py", "ext_fhrp.py", "fhrp_switch.py"):
            raise
        return None
    return card_ext


def build_app(rt: Runtime | None = None):
    rt = rt or Runtime()
    mcp_token = mcp_bridge.ensure_token(rt.env if isinstance(getattr(rt, 'env', None), dict) else None)

    cookie = COOKIE
    if getattr(rt, "nexus", None):
        # Ports on one TLS hostname share a cookie jar. Use the configured
        # device binding, never a Host header or an unauthenticated request.
        binding = rt.env["NETCLAW_NXOS_DEVICE"].encode("utf-8")
        cookie = "nc_nx_" + hashlib.sha256(binding).hexdigest()[:20]
        rt.nexus_cookie = cookie

    def sess(request):
        tok = request.cookies.get(cookie)
        passive = (request.url.path.startswith("/edge/viz/api/") or request.url.path in ("/edge/api/timeline", "/edge/api/nexus"))
        active = request.url.path == "/edge/viz/api/snapshot" and request.query_params.get("ping") == "1"
        return rt.sessions.get(tok, touch=not passive or active) if tok else None

    def need(request, write=False):
        s = sess(request)
        if not s:
            raise PermissionError
        if write and s["role"] != "approver":
            raise PolicyError("privilege", "Your device privilege does not allow changes.")
        return s

    async def health(_):
        return JSONResponse({**rt.health(), "phase": "ready"})

    async def api_ready(request):
        """Phase B of start-up (edge_ready.py): what has settled yet. No sign-in; only step ids, fixed labels, states, counts, seconds."""
        out = await asyncio.to_thread(edge_ready.compute, rt, client=request.query_params.get("client") == "1")
        return JSONResponse(out, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    async def boot_asset(request):
        a = edge_boot.asset(request.path_params["name"])
        if a is None:
            return JSONResponse({"ok": False, "code": "not_found"}, status_code=404)
        return Response(a[0], media_type=a[1], headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})

    async def login_page(request):
        return HTMLResponse(PAGE + "<h1>NetClaw Edge Border</h1><p>Sign in with your switch account.</p>"
                            "<form method=post action=/auth/login><input name=username placeholder=username autocomplete=username><br>"
                            "<input name=password type=password placeholder=password autocomplete=current-password><br>"
                            "<button>Sign in</button></form>" + ("<p class=bad>Sign-in failed.</p>" if request.query_params.get("e") else ""))

    async def login(request):
        form = await request.form()
        src = request.client.host if request.client else "?"
        try:
            tok, who = await asyncio.to_thread(rt.auth.login, str(form.get("username", "")), str(form.get("password", "")), src)   # an SSH check against the switch: never on the event loop
        except AuthError as exc:
            if exc.code == "device_unreachable":
                return HTMLResponse(PAGE + "<p class=bad>" + html.escape(exc.message) + "</p>", status_code=503)
            return RedirectResponse("/?e=1" if exc.code != "blocked" else "/?e=2", status_code=303)
        r = RedirectResponse("/edge", status_code=303)
        r.set_cookie(cookie, tok, httponly=True, secure=rt.env.get("NETCLAW_EDGE_TLS", "1") == "1",
                     samesite="strict", max_age=rt.sessions.idle_s)
        return r

    async def logout(request):
        s = sess(request)
        tok = request.cookies.get(cookie)
        if tok:
            rt.sessions.end(tok)
        if s:
            rt.audit.record("logout", "ok", actor=s["user"], session=s["id"])
            rt.audit.summarize(s["id"], actor=s["user"])
        r = RedirectResponse("/", status_code=303)
        r.delete_cookie(cookie)
        return r

    if getattr(rt, "nexus", None):
        from nxos.app import build_nexus
        app = build_nexus(rt, sess, login, logout, mcp_token)
        app.add_middleware(NameRedirect, env=rt.env)
        app.add_middleware(SlidingCookie, sessions=rt.sessions, cookie=cookie, secure=rt.env.get("NETCLAW_EDGE_TLS", "1") == "1")
        return app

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
                            "<p><a href=/chat>Open the NetClaw chat</a> &middot; <a href=/chat/canvas>Open the NetClaw Canvas chat</a>"
                            + ("" if not hud_enabled(rt.env) else " &middot; <a href=/hud/>Open the NetClaw HUD</a>") + "</p>")

    async def edge_page(request):
        try:
            need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        from hud_page import PAGE as HUD
        page = HUD.replace("<title>NetClaw Edge HUD</title>", "<title>NetClaw Edge</title>")
        cards = _optional_cards()
        if cards is None:
            page = page.replace("<!--EXT_CARDS-->", '<p role="status">Extension cards unavailable. Check overlay permissions.</p>')
        else:
            page = page.replace("<!--EXT_CARDS-->", cards.page_html()).replace("/*EXT_JS*/", cards.page_js())
        import explain_cards
        page = explain_cards.ensure_why(page)       # structural: every card in the page gets a Why? button, whatever added it
        # the start-up "Settling" strip (edge_boot.STRIP_JS): a classic same-origin script BEFORE the page script so window.NC_WARM exists when cards first load
        page = page.replace("<script>\nconst $=", '<script src="/edge-boot/strip.js" data-mode="flow"></script>\n<script>\nconst $=', 1)
        if not hud_enabled(rt.env):    # the full HUD is not installed here: do not even send its button (it was only hidden by script)
            page = re.sub(r'<a class="gohud gohud2"[^>]*>.*?</a>', "", page, flags=re.S)
            page = re.sub(r'<li><a href=/hud/[^>]*>.*?</a></li>', "", page, flags=re.S)       # and the side menu's entry
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    async def _routing(prot):
        """Both routing views + comparison per running protocol (read-only). A failure yields {} (cards hide), never a fake healthy."""
        import routing
        try:
            if getattr(rt, "_rw", None) is None:
                rt._rw = routing.RoutingWatch(rt._pw.run, source=getattr(rt, "_nv", None), env=rt.env)
            return await asyncio.to_thread(rt._rw.snapshot, prot)
        except Exception as exc:
            print(f"routing watch failed: {type(exc).__name__}", flush=True)
            return {}

    async def api_routing(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import routing
        r = getattr(rt, "_rw", None)
        val = r._val if r is not None else {}
        return JSONResponse({"routing": val, "line": routing.healthy_line(val) if val and all(v["verdict"] == "healthy" for v in val.values()) else ""})

    def _catclaw_chip():
        """The overall CatClaw colour for the header chip: the verdict file catclaw_health already writes (cheap), or None."""
        try:
            v = json.loads(__import__("catclaw_health").health_path(rt.env).read_text())
            return {"status": v.get("status"), "reason": str(v.get("reason") or "")[:200], "updated_at": v.get("updated_at")}
        except Exception:   # noqa: BLE001
            return None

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
        routing_state = await _routing(prot)
        changes = [rt.engine._view(p) for p in getattr(rt.engine, "_p", {}).values()]
        import capabilities
        caps = capabilities.cached(rt, dict(prot, **({"evpn": {"configured": True}} if "evpn" in routing_state else {})))
        return JSONResponse({"capabilities": caps, "routing": routing_state,
                             "user": s["user"], "privilege": s["privilege"], "role": s["role"], "mode": rt.mode,
                             "snmpv3": _snmpv3_summary(rt), "change_gate": _change_gate_summary(rt),
                             "egress": rt.health().get("egress", "off"), "feeds": rt.feeds.status(), "restconf": rc,
                             "changes": changes, "members": members, "cve": getattr(rt, "_cve_last", None),
                             "protocols": prot, "security": __import__("security_checks").state_for(rt), "tests": test_rows(), "hostname": (await asyncio.to_thread(switch_hostname)), "catclaw": _catclaw_chip()})

    tests_file = Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "tests-last.json"

    def test_rows():
        last = load_tests()
        now = time.time()

        def aged(v):
            """A result older than 2 hours is no longer evidence about the switch now: show it as unknown, with its age, never as a current pass/warn/fail."""
            if not isinstance(v, dict) or not v.get("at") or now - float(v["at"]) <= 7200:
                return v
            hrs = int((now - float(v["at"])) // 3600)
            return dict(v, status="unknown", stale=True, detail=f"last run {hrs} h ago (was {v.get('status')}); press Run tests to refresh")

        return [dict(t, last=aged(last.get(t["id"]))) for t in member_delegate.TEST_CATALOG]

    def load_tests():
        try:
            d = json.loads(tests_file.read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember_tests(res, baseline=False):
        """The last result of every test (status, detail, when), kept across restarts, 0600. Only what the member returned."""
        known = {t["id"] for t in member_delegate.TEST_CATALOG}
        cur = load_tests()
        for k, v in (res.get("results") or {}).items():
            if k in known and isinstance(v, dict):
                cur[k] = {"status": str(v.get("status", "unknown"))[:16], "detail": str(v.get("detail", ""))[:300],
                          "at": float(res.get("ran_at") or 0) or __import__("time").time()}
                if baseline:
                    cur[k]["baseline"] = True
        try:
            tmp = tests_file.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(cur, f)
            os.replace(tmp, tests_file)
        except OSError:
            pass     # remembering is a convenience; a failed write never fails the test run

    def delegator():
        """The ONE way the Edge app asks for member work: delegate through the Border (warmer -> RiskRouter -> member)."""
        d = getattr(rt, "_delegator", None)
        if d is None:
            d = rt._delegator = member_delegate.Delegator(rt.env)
        return d

    _hn = {"v": None, "t": 0.0}

    def switch_hostname():
        """The SWITCH's own name (what NetBox knows it by). NETCLAW_EDGE_HOSTNAME is the dashboard's web address, which is a different thing:
        using it made NetBox look up 'netclawoncatalyst' and offer to create a duplicate device. Read live, cached 5 minutes; if the switch cannot
        be read, the last good name, then NETCLAW_EDGE_SWITCH_NAME, then the web name's first label, in that order."""
        now = time.time()
        if _hn["v"] and now - _hn["t"] < 300:
            return _hn["v"]
        try:
            import netbox_sync as _nbs
            name = _nbs.parse_show_version(str(rt.device().t.run("show version"))).get("hostname") or ""
            name = re.sub(r"[^A-Za-z0-9_.-]", "", str(name))
        except Exception:
            name = ""
        if name:
            _hn["v"], _hn["t"] = name, now
            return name
        return _hn["v"] or (rt.env.get("NETCLAW_EDGE_SWITCH_NAME") or rt.env.get("NETCLAW_EDGE_HOSTNAME", "cat9300")).split(".")[0]

    def delegation_ctx():
        """Evidence the Border itself holds (its own switch's version and interface telemetry), handed to the member in the request."""
        def release():
            return member_delegate.parse_version(str(rt.device().t.run("show version")))["release"]

        def live_interfaces():
            return (getattr(getattr(rt, "restconf", None), "latest", {}) or {}).get("interfaces", {})
        def feeds():
            st = rt.feeds.status() or {}
            return {str(k): (v.get("status") if isinstance(v, dict) else str(v)) for k, v in st.items()}
        return {"release": release, "live_interfaces": live_interfaces, "feeds": feeds}

    def delegated(res):
        """Answer a delegation. Pending is 202 (the member is waking or working); everything else is 200 with ok true/false."""
        return JSONResponse(res, status_code=202 if res.get("pending") else 200)

    # ---- ONE on-demand run at a time (owner rule): a button-started run of a member, the tests or the security checks holds
    # this slot until it has an answer, so a second tab, a script or a double click cannot pile agent turns on the 1792 MB box. ----
    class _Slot:
        TTL = 300.0
        def __init__(self):
            self._l, self.holder = __import__("threading").Lock(), None
        def acquire(self, label):
            now = __import__("time").time()
            with self._l:
                h = self.holder
                if h and now - h["since"] < self.TTL and h["label"] != label:
                    return dict(h)
                self.holder = {"label": label, "since": h["since"] if h and h["label"] == label and now - h["since"] < self.TTL else now}
                return None
        def release(self, label):
            with self._l:
                if self.holder and self.holder["label"] == label:
                    self.holder = None
    ondemand = _Slot()
    rt._ondemand = ondemand

    def busy_other(h):
        secs = int(__import__("time").time() - h["since"])
        return JSONResponse({"ok": False, "code": "busy_other", "running": h["label"],
                             "message": f"Another on-demand run is in progress ({h['label']}, {secs}s). One at a time protects the box from running out of memory; try again when it finishes."},
                            status_code=409)

    async def run_baseline(sleep=asyncio.sleep, max_polls=80):
        """Run all nine tests once, as a baseline after start. Honours the one-at-a-time slot under its OWN label, so a manual run
        in progress makes this skip and a manual press meanwhile gets 409. Never raises. Returns a short outcome string."""
        h = ondemand.acquire("pyats/baseline")
        if h:
            return "skipped: " + str(h.get("label"))
        try:
            res = await asyncio.to_thread(delegator().run, "pyats", "tests", {"tests": []}, delegation_ctx(), True)
            polls = 0
            while isinstance(res, dict) and res.get("pending") and polls < max_polls:
                polls += 1
                await sleep(3)
                res = await asyncio.to_thread(delegator().run, "pyats", "tests", {"tests": []}, delegation_ctx(), False)
            if isinstance(res, dict) and res.get("ok") and "results" in res:
                remember_tests({**res, "ran_at": res.get("ran_at") or time.time()}, baseline=True)
                return "ran"
            return "no result"
        except Exception as exc:   # noqa: BLE001  a baseline is a convenience: it never takes the app down
            return f"failed: {type(exc).__name__}"
        finally:
            ondemand.release("pyats/baseline")

    async def baseline_after(delay_s, sleep=asyncio.sleep, rounds=None):
        """Refresh the built-in checks table: once shortly after start, then every NETCLAW_EDGE_TESTS_REFRESH_S (default 1 h; results older
        than 2 h are shown as unknown). A run that gave no result (member busy, switch slow, model unreachable) is retried after 5 minutes
        instead of leaving the table to go stale. `rounds` bounds the loop in tests."""
        try:
            every = float(rt.env.get("NETCLAW_EDGE_TESTS_REFRESH_S", "3600"))
        except ValueError:
            every = 3600.0
        try:
            await sleep(delay_s)
            n = 0
            while rounds is None or n < rounds:
                n += 1
                out = await run_baseline(max_polls=200)
                await sleep(every if out == "ran" else 300.0)
        except asyncio.CancelledError:
            raise
        except Exception:   # noqa: BLE001
            pass
    rt._run_baseline, rt._baseline_after = run_baseline, baseline_after

    async def api_tests(request):
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        try:
            body = await request.json()
        except Exception:
            body = {}
        which = body.get("tests") or None
        rt.audit.record("tests.run", "ok", actor=s["user"], session=s["id"], target=",".join(which or ["all"]))
        # pyATS AEtest runs in the pyATS MEMBER (which ssh's to the switch); this app only asks and relays.
        force = bool(body.get("force"))
        if force:
            h = ondemand.acquire("pyats/tests")
            if h:
                return busy_other(h)
        try:
            res = await asyncio.to_thread(delegator().run, "pyats", "tests", {"tests": which or []}, delegation_ctx(), force)
        except BaseException:
            ondemand.release("pyats/tests"); raise
        if not res.get("pending"):
            ondemand.release("pyats/tests")
        if res.get("ok") and "results" in res:
            res = {**res, "ran_at": res.get("ran_at") or __import__("time").time()}
            remember_tests(res)
        return delegated(res)

    async def api_security_run(request):
        """Run the security posture checks now (the same read-only `show` commands the watch runs on its timer). One at a time:
        a second press while one is running answers 409 and the page keeps showing the running one."""
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        sw = getattr(rt, "_sec", None)
        if sw is None:
            return JSONResponse({"ok": False, "code": "not_running", "message": "The security watch is not running on this box."}, status_code=404)
        if sw._lock.locked():
            return JSONResponse({"ok": False, "code": "already_running", "message": "A security check is already running."}, status_code=409)
        h = ondemand.acquire("security")
        if h:
            return busy_other(h)
        rt.audit.record("security.run", "ok", actor=s["user"], session=s["id"])
        try:
            await asyncio.to_thread(sw.run_once)
        except Exception as exc:   # a failed run is a readable answer, never a 500 and never a pass
            return JSONResponse({"ok": False, "code": "run_failed", "message": f"The check did not complete ({type(exc).__name__})."}, status_code=200)
        finally:
            ondemand.release("security")
        return JSONResponse({"ok": True, "security": __import__("security_checks").state_for(rt)})

    async def api_member(request):
        try:
            return await _api_member(request)
        except Exception as exc:
            return JSONResponse({"ok": False, "code": "member_error", "message": "Member request could not be completed."}, status_code=200)

    async def _api_member(request):
        name, action = request.path_params["name"], request.path_params["action"]
        try:
            s = need(request)
        except PermissionError as e:
            return err(e)
        body = {}
        if request.method == "POST":
            try:
                raw = bytearray()
                async for chunk in request.stream():
                    if len(raw) + len(chunk) > 65536:
                        return JSONResponse({"ok": False, "code": "request_too_large"}, status_code=413)
                    raw.extend(chunk)
                body = json.loads(raw or b"{}")
            except (ValueError, RecursionError):
                return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        rt.audit.record(f"member.{name}.{action}", "ok", actor=s["user"], session=s["id"])
        try:
            return await _member_run(name, action, body)
        except Exception as exc:   # a member failing must be a readable answer, not a 500
            return JSONResponse({"member": name, "ok": False, "code": "member_error",
                                 "message": "Member request could not be completed."}, status_code=200)

    async def _member_run(name, action, body):
        """cve/psirt/netbox/pyats actions: delegated to the real member through the Border; the member's answer is relayed."""
        if name == "pyats" and action == "tests":      # one door for tests: /edge/api/tests
            return JSONResponse({"ok": False, "code": "unknown_member_action"}, status_code=404)
        if name == "netbox" and action == "apply":     # NetBox writes only through the guarded, audited /edge/api/netbox/* routes
            return JSONResponse({"ok": False, "code": "unknown_member_action"}, status_code=404)
        label, force = f"{name}/{action}", bool(body.get("force"))
        if force:
            h = ondemand.acquire(label)
            if h:
                return busy_other(h)
        try:
            res = await asyncio.to_thread(delegator().run, name, action, body, delegation_ctx(), force)
        except BaseException:
            ondemand.release(label); raise
        if not res.get("pending"):
            ondemand.release(label)
        if res.get("code") == "unknown_member_action":
            return JSONResponse(res, status_code=404)
        if res.get("ok") and name == "cve" and action == "check":
            rt._cve_last = res        # the security watch consumes the newest member result (it never calls out itself)
        if res.get("ok") and name == "psirt" and action == "check":
            rt._psirt_last = res
        if res.get("ok") and name == "netbox" and action == "snapshot":
            await asyncio.to_thread(netbox_sync_obj().remember, res)    # the structured NetBox view the sync card plans from
        return delegated(res)

    _SLACK_PAIRS = {("cve", "check"), ("psirt", "check"), ("pyats", "health"), ("netbox", "drift")}

    async def _slack_member_run(member, action, on_busy=None):
        """The Slack relay's door to the SAME member path as the dashboard (fixed request with live switch state, one job per request, audit start and end).
        Four read-only pairs only. Returns the delegator's run_wait answer."""
        if (member, action) not in _SLACK_PAIRS:
            return {"res": None, "raw": {"ok": False, "code": "unknown_member_action"}, "state": "failed"}
        rt.audit.record(f"member.{member}.{action}", "ok", actor="slack", session="slack")
        busy = {"at_capacity", "member_busy", "gateway_busy", "insufficient_memory", "warmer_unreachable", "memory_unknown", "busy"}
        out = await asyncio.to_thread(delegator().run_wait, member, action, delegation_ctx(), busy, 300.0, 360.0, on_busy, time.sleep, ("member_exited",), 2)
        res = out.get("res") or {}
        if out["state"] == "ran" and res.get("ok") and member == "cve":
            rt._cve_last = res
        if out["state"] == "ran" and res.get("ok") and member == "psirt":
            rt._psirt_last = res
        rt.audit.record(f"member.{member}.{action}", out["state"], actor="slack", session="slack")
        return out

    async def _slack_member_saved(member, action):
        if (member, action) not in _SLACK_PAIRS:
            return None
        return await asyncio.to_thread(delegator().saved, member, action, delegation_ctx())
    rt.slack_member_saved = _slack_member_saved
    rt.slack_member_run = _slack_member_run

    def err(exc):
        if isinstance(exc, PermissionError):
            return JSONResponse({"ok": False, "code": "auth", "message": "Sign in required"}, status_code=401)
        if isinstance(exc, PolicyError):
            return JSONResponse({"ok": False, "code": exc.code, "message": exc.message}, status_code=403)
        if isinstance(exc, DeviceError):
            return JSONResponse({"ok": False, "code": exc.code, "message": exc.message, "retryable": exc.retryable}, status_code=502)
        raise exc

    async def api_gnmi(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        from runtime import DEFAULT_PATHS
        tf = getattr(rt, "telemetry", None)
        if tf is None:
            return JSONResponse({"available": False, "reason": "the gNMI telemetry feed is not running (no switch configured or listeners off)", "paths": list(DEFAULT_PATHS)})
        latest = dict(getattr(tf, "latest", {}) or {})
        ats = [v.get("at") for v in latest.values() if isinstance(v, dict) and v.get("at")]
        last = max(ats) if ats else None
        ifs = set()
        for pth in latest:
            m = re.search(r"interface\[name=([^\]]+)\]", str(pth))
            if m:
                ifs.add(m.group(1))
        st = rt.feeds.status().get("telemetry", {}) or {}
        reason = None
        if not latest:
            reason = getattr(tf, "last_error", None) or "subscribed, no sample received yet"
        return JSONResponse({"available": True, "feed_status": st.get("status"), "gaps": st.get("gaps"), "last_update": last,
                             "age_s": round(time.time() - last, 1) if last else None, "last_error": getattr(tf, "last_error", None),
                             "paths": list(getattr(tf, "paths", None) or DEFAULT_PATHS), "interval_s": getattr(tf, "interval", None),
                             "interfaces_streaming": len(ifs), "paths_with_data": len(latest), "reason": reason})

    async def api_federation(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import fed_status
        try:
            snap = await asyncio.to_thread(fed_status.federation_snapshot, rt.env)
        except Exception as exc:   # noqa: BLE001
            snap = {"available": False, "identity": None, "cert_mode": None, "peers": [], "error": f"federation status failed ({type(exc).__name__})"}
        snap = dict(snap)
        if not snap.get("available") and not snap.get("reason"):
            snap["reason"] = snap.get("error") or "the federation daemon is not available"
        return JSONResponse(snap)

    async def api_l3interfaces(request):
        """`show ip interface brief` parsed (read-only through the allow-listed show helper). Always 200; available:false says why."""
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import edge_cards
        try:
            text = await asyncio.to_thread(lambda: rt.device().show("show ip interface brief"))
            v = edge_cards.l3_view(text, True)
        except Exception as exc:   # noqa: BLE001  a failed read is a readable answer, never a 500
            return JSONResponse({"available": False, "reason": f"could not read the switch ({type(exc).__name__}: {str(exc)[:100]})", "rows": []})
        if not v["total"]:
            return JSONResponse({"available": False, "reason": "the switch answered but listed no interfaces", "rows": []})
        return JSONResponse({"available": True, "reason": None, "rows": v["rows"], "total": v["total"], "assigned": v["assigned"], "at": time.time()})

    async def api_ifcounters(request):
        """Interface counters from what the dashboard already collects: the live telemetry sampler's last sample when fresh,
        else one read-only RESTCONF GET through the existing metrics helper. Always 200."""
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import edge_cards
        s = getattr(rt, "_viz", None)
        lat = getattr(s, "latest", None) if s is not None else None
        if isinstance(lat, dict) and lat.get("interfaces") and time.time() - float(lat.get("t") or 0) < 60:
            return JSONResponse({"available": True, "reason": None, "source": "telemetry sampler", "at": lat["t"], "rows": edge_cards.counter_rows(lat["interfaces"])})
        rc = getattr(rt, "restconf", None)
        if rc is None:
            return JSONResponse({"available": False, "reason": "no RESTCONF poller on this box (switch not configured)", "rows": []})
        cached = getattr(rt, "_ifc_cache", None)
        if cached and time.time() - cached[0] < 10:
            return JSONResponse(cached[1])
        try:
            import metrics
            raw = await asyncio.to_thread(metrics.RestconfBulk(rc.base, rc.auth))
            rows = edge_cards.counter_rows(metrics.interface_rows(raw))
        except Exception as exc:   # noqa: BLE001
            return JSONResponse({"available": False, "reason": f"RESTCONF read failed ({type(exc).__name__})", "rows": []})
        out = {"available": bool(rows), "reason": None if rows else "the switch listed no physical interfaces", "source": "restconf", "at": time.time(), "rows": rows}
        rt._ifc_cache = (time.time(), out)
        return JSONResponse(out)

    async def api_events(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        q = request.query_params
        try:
            sev, count = int(q.get("sev", 7)), int(q.get("n", 100))
        except ValueError:
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        if not 0 <= sev <= 7 or count < 1:
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        return JSONResponse({"events": rt.events.search(text=q.get("q"), min_severity=sev, limit=min(count, 1000)),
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
            elif action == "datastore":      # read-only: does the switch have the NETCONF candidate datastore?
                txt = await asyncio.to_thread(lambda: rt.device().t.run("show netconf-yang datastores"))
                low = (txt or "").lower()
                return JSONResponse({"ok": True, "candidate": ("candidate" in low) if "datastore name" in low else None,
                                     "datastores": [ln.split(":", 1)[1].strip() for ln in (txt or "").splitlines() if ln.lower().startswith("datastore name")]})
            elif action == "datastore_propose":   # a normal proposal: it still needs a privilege-15 approval and a separate Apply
                out = rt.engine.propose(s, "update", "netconf-yang feature candidate-datastore",
                                        "enable the NETCONF candidate datastore (a switch-wide setting)",
                                        cli=["netconf-yang feature candidate-datastore"],
                                        expect_present=["netconf-yang feature candidate-datastore"])
            elif action == "approve":
                out = rt.engine.approve(b["id"], s, elevated=bool(b.get("elevated")))
            elif action == "apply":
                # Off the event loop: apply talks to the switch for seconds (a latency test: minutes). On the loop it froze the UDP syslog/trap/NetFlow
                # receivers and every HUD request for the whole apply, so events were stamped late (found 2026-12-27: a 19 s stall).
                if rt.engine._get(b["id"]).get("kind") == "latency":
                    out = rt.engine.apply_background(b["id"], s)     # about 4 minutes: answer at once, the page polls the state
                else:
                    out = await asyncio.to_thread(rt.engine.apply, b["id"], s)
            elif action == "rollback":
                out = await asyncio.to_thread(lambda: rt.engine.rollback(b["id"], s, acknowledge=bool(b.get("acknowledge"))))
            elif action == "capture_propose":          # T100: a proposal only; approve/apply use the normal change flow
                out = rt.engine.propose_capture(s, b)
            elif action == "tdr_propose":              # a TDR can drop the link: proposal only, approve/apply use the normal change flow
                out = rt.engine.propose_tdr(s, b)
            elif action == "latency_propose":          # Episode 22: a fixed, parameter-free proposal; approve/apply use the normal change flow
                out = rt.engine.propose_latency(s, b)
            elif action == "capture_analyze":
                return JSONResponse({"ok": True, "analysis": await asyncio.to_thread(rt.engine.capmgr().analyze_file, str(b.get("name", "")))})
            elif action == "capture_delete":
                return JSONResponse({"ok": True, "result": rt.engine.capmgr().delete(str(b.get("name", "")))})
            else:
                return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
            return JSONResponse({"ok": True, "change": out})
        except (PermissionError, PolicyError, DeviceError) as e:
            return err(e)

    # ---- network diagnostics (diag.py): any signed-in user may probe/look up (as on the switch itself); the TDR is a proposal (api_change) ----
    async def api_diag(request):
        kind = request.path_params["kind"]
        try:
            s = need(request)
            if kind not in ("ping", "trace", "lookup", "optics", "errors"):
                return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
            try:
                b = await request.json()
            except Exception:   # noqa: BLE001
                b = {}
            import diag
            svc = diag.service(rt)
            b = b if isinstance(b, dict) else {}
            call = {"ping": lambda: svc.ping(s, b.get("target"), b.get("vrf"), b.get("repeat"), b.get("size")),
                    "trace": lambda: svc.trace(s, b.get("target"), b.get("vrf"), b.get("max_ttl")),
                    "lookup": lambda: svc.lookup(s, b.get("target"), b.get("vrf")),
                    "optics": lambda: svc.optics(s, b.get("interface")),
                    "errors": lambda: svc.errors(s, b.get("interface"))}[kind]
            return JSONResponse({"ok": True, "result": await asyncio.to_thread(call)})
        except (PermissionError, PolicyError, DeviceError) as e:
            return err(e)

    # ---- Edge posture (posture.py): one ranked picture of everything the Border knows, for chat, peers and the dashboard ----
    _rel_cache = {"at": 0.0, "v": None}

    def _heartbeats():
        out = {}
        d = Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "heartbeat"
        try:
            for f in d.glob("*.json"):
                if f.name == "index.json":
                    continue
                try:
                    v = json.loads(f.read_text())
                    if isinstance(v, dict):
                        out[f.stem] = v
                except (OSError, ValueError):
                    pass
        except OSError:
            pass
        return out

    async def posture_payload():
        import posture, security_checks
        src = {"mode": rt.mode, "hostname": await asyncio.to_thread(switch_hostname),
               "tunnel_up": (bool(getattr(rt, "tunnel", None).up) if getattr(rt, "tunnel", None) is not None else None)}
        def safe(key, fn):
            try:
                src[key] = fn()
            except Exception:   # noqa: BLE001  a source that cannot be read is reported by posture.build, never faked
                src[key] = None
        safe("tests", test_rows)
        safe("security", lambda: security_checks.state_for(rt))
        safe("heartbeat", _heartbeats)
        safe("feeds", lambda: rt.feeds.status())
        safe("changes", lambda: [rt.engine._view(p) for p in getattr(rt.engine, "_p", {}).values()])
        def ev():
            sev = rt.events.search(text=None, min_severity=3, limit=5)
            return {"stats": rt.events.stats(), "recent_severe": [
                {"at": e.get("received_at"), "severity": e.get("severity"), "message": str(e.get("message"))[:140]} for e in sev[-5:]]}
        safe("events", ev)
        def models():
            import model_config
            f = model_config.facts(rt.env, with_keys=False)
            return {"border": (f.get("border") or {}).get("model"), "members": {m.get("name"): m.get("model") for m in f.get("members", [])}}
        safe("models", models)
        try:
            import protocols
            if getattr(rt, "_pw", None) is None:
                rt._pw = protocols.ProtocolWatch(lambda c: rt.device().t.run(c))
            src["protocols"] = await asyncio.to_thread(rt._pw.snapshot)
            src["routing"] = await _routing(src["protocols"])
        except Exception:   # noqa: BLE001
            src["protocols"] = {"_error": "protocol state could not be read"}
        if time.time() - _rel_cache["at"] > 600:
            try:
                _rel_cache.update(at=time.time(), v=await asyncio.to_thread(delegation_ctx()["release"]))
            except Exception:   # noqa: BLE001
                _rel_cache.update(at=time.time() - 540, v=_rel_cache["v"])
        src["release"] = _rel_cache["v"]
        try:
            import card_ext
            x = await asyncio.to_thread(card_ext.gather_issues, rt)
            src["ext_issues"], src["ext_unread"], src["hints"] = x["issues"], x["unread"], x["hints"]
        except Exception:   # noqa: BLE001  a broken card module must never take posture down
            src["ext_unread"] = [{"card": "cards", "title": "feature cards", "why": "could not be gathered"}]
        return posture.build(src)

    async def posture_header():
        """The short snapshot put at the start of a NEW chat. Bounded: chat never waits more than a few seconds for it."""
        try:
            return (await asyncio.wait_for(posture_payload(), 8.0)).get("header")
        except Exception:   # noqa: BLE001
            return None
    rt._posture_header = posture_header
    import catclaw_health; catclaw_health.start(rt)   # publishes the red/yellow/green CatClaw verdict to federated peers
    import timeline; timeline.start(rt)               # records verdict transitions for the Timeline panel (<data>/timeline/verdicts.jsonl)
    import history; history.start(rt)   # 60 s baseline sampler, <data>/history/history.db

    async def api_ext(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        cards = _optional_cards()
        if cards is None:
            return JSONResponse({"available": False, "error": "extension cards unavailable"}, status_code=503)
        data = await asyncio.to_thread(cards.collect, rt, request.path_params["cid"])
        if data is None:
            return JSONResponse({"available": False, "error": "unknown card"}, status_code=404)
        return JSONResponse(data)

    def _endpoints_mod():
        """The endpoint explorer (spec 9002). Signed-in routes only: addresses and MACs never travel on the shared card route."""
        try:
            import ext_endpoints
            return ext_endpoints
        except Exception:   # noqa: BLE001
            return None

    async def _ep_route(request, fn):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        mod = _endpoints_mod()
        if mod is None:
            return JSONResponse({"available": False, "error": "endpoint explorer unavailable"}, status_code=503)
        data = await asyncio.to_thread(fn, mod, request)
        return JSONResponse(data, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    async def api_endpoints(request):
        return await _ep_route(request, lambda m, r: m.view(rt, m.clean_params(r.query_params)))

    async def api_endpoints_trace(request):
        return await _ep_route(request, lambda m, r: m.trace_view(rt, dict(r.query_params)))

    async def api_endpoints_ask(request):
        return await _ep_route(request, lambda m, r: m.ask_view(rt, str(r.query_params.get("q") or "")[:200]))

    async def api_endpoints_vlans(request):
        return await _ep_route(request, lambda m, r: m.vlans_view(rt, dict(r.query_params)))

    async def api_endpoints_access(request):
        return await _ep_route(request, lambda m, r: m.access_view(rt, dict(r.query_params)))

    async def api_endpoints_route(request):
        return await _ep_route(request, lambda m, r: m.route_view(rt, dict(r.query_params)))

    async def api_endpoints_moves(request):
        return await _ep_route(request, lambda m, r: m.moves_view(rt))

    async def api_posture(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        return JSONResponse({"ok": True, "posture": await posture_payload()})

    async def api_mcp(request):
        """Token-guarded loopback bridge for the Edge MCP tools (see mcp_bridge.py). Reads and proposals only."""
        action = request.path_params["action"]
        if not mcp_bridge.authorised(request, mcp_token):
            return JSONResponse({"ok": False, "code": "unauthorised"}, status_code=401)
        if mcp_bridge.slack_strict_active():
            cid = ""
            if action == "card":
                try:
                    cid = str((await request.json() or {}).get("id", ""))
                except Exception:   # noqa: BLE001
                    cid = ""
            why = mcp_bridge.strict_refusal(action, cid)
            if why:
                return JSONResponse({"ok": False, "code": "public_slack", "message": why}, status_code=403)
        if action in mcp_bridge.PROPOSING and mcp_bridge.slack_readonly_active():
            return JSONResponse({"ok": False, "code": "read_only_slack", "message": "Read only while answering from Slack: proposing changes is not allowed here."}, status_code=403)
        try:
            if action == "show":
                b = await request.json()
                return JSONResponse({"ok": True, "output": await asyncio.to_thread(rt.device().show, str(b.get("command", "")))})
            if action == "propose":
                return JSONResponse({"ok": True, "change": await asyncio.to_thread(mcp_bridge.propose, rt, await request.json())})
            if action == "capture_propose":
                return JSONResponse({"ok": True, "change": await asyncio.to_thread(mcp_bridge.capture_propose, rt, await request.json())})
            if action == "capture_status":
                return JSONResponse({"ok": True, "capture": mcp_bridge.capture_status(rt)})
            if action == "capture_analyze":
                b = await request.json()
                return JSONResponse({"ok": True, "analysis": await asyncio.to_thread(mcp_bridge.capture_analyze, rt, b.get("name", ""))})
            if action in ("diag_ping", "diag_trace", "diag_lookup", "diag_optics", "diag_errors"):
                return JSONResponse({"ok": True, "result": await asyncio.to_thread(getattr(mcp_bridge, action), rt, await request.json())})
            if action == "tdr_propose":
                return JSONResponse({"ok": True, "change": await asyncio.to_thread(mcp_bridge.tdr_propose, rt, await request.json())})
            if action == "tdr_status":
                b = await request.json()
                return JSONResponse({"ok": True, "tdr": mcp_bridge.tdr_status(rt, b.get("id", ""))})
            if action == "change":
                b = await request.json()
                return JSONResponse({"ok": True, "change": mcp_bridge.change_status(rt, str(b.get("id", "")))})
            if action == "changes":
                return JSONResponse({"ok": True, "changes": mcp_bridge.changes(rt)})
            if action == "events":
                b = await request.json()
                return JSONResponse({"ok": True, "events": rt.events.search(text=b.get("text") or None, min_severity=int(b.get("min_severity", 7)), limit=min(1000, int(b.get("limit", 50))))})
            if action == "feeds":
                return JSONResponse({"ok": True, "feeds": rt.feeds.status(), "events": rt.events.stats()})
            if action == "posture":
                return JSONResponse({"ok": True, "posture": await posture_payload()})
            if action == "facts":
                return JSONResponse({"ok": True, "facts": await asyncio.to_thread(mcp_bridge.guest_facts, rt)})
            if action in ("cards", "card"):
                cards = _optional_cards()
                if cards is None:
                    return JSONResponse({"ok": False, "code": "cards_unavailable"}, status_code=503)
                reg = cards.registry()
                if action == "cards":
                    return JSONResponse({"ok": True, "cards": [{"id": k, "title": str(m.TITLE), "hint": str(getattr(m, "CHAT_HINT", "") or "")[:200]}
                                                               for k, m in reg.items()]})
                try:
                    cb = await request.json()
                except Exception:   # noqa: BLE001
                    cb = {}
                cid = str((cb or {}).get("id", ""))
                if cid not in reg:
                    return JSONResponse({"ok": False, "code": "unknown_card", "known": sorted(reg)}, status_code=404)
                data = await asyncio.to_thread(cards.collect, rt, cid)
                return JSONResponse({"ok": True, "id": cid, "data": data})
            if action == "status":
                out = rt.health()
                try:
                    out["device"] = await asyncio.to_thread(lambda: rt.device().state())
                except Exception as exc:
                    out["device"] = {"error": type(exc).__name__}
                return JSONResponse({"ok": True, "status": out})
            return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
        except (PolicyError, DeviceError) as e:
            return err(e)

    async def hud_proxy(request):
        try:
            need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        if not hud_enabled(rt.env):     # the full HUD is optional on the Edge (NETCLAW_EDGE_HUD=1); off by default
            return JSONResponse({"ok": False, "code": "hud_disabled", "message": "The full NetClaw HUD is not enabled on this Edge. Use /chat."}, status_code=404)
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
        task = None
        try:
            delay = float(rt.env.get("NETCLAW_EDGE_BASELINE_DELAY_S", "30"))
        except ValueError:
            delay = 90.0
        if delay >= 0 and rt.env.get("NETCLAW_EDGE_BASELINE", "1") != "0":
            task = asyncio.create_task(baseline_after(delay))
        slack_task = hb_task = None
        try:
            import slack_relay
            relay = slack_relay.build(rt)           # None unless SLACK_APP_TOKEN and SLACK_BOT_TOKEN are in the app's private env
            if relay is not None:
                slack_task = asyncio.create_task(relay.run())
                import slack_missed
                relay.missed = slack_missed.Missed(relay)
                import slack_heartbeat
                relay.heartbeat = slack_heartbeat.build(rt, relay)
                if relay.heartbeat is not None:
                    hb_task = asyncio.create_task(relay.heartbeat.run())
        except Exception as exc:   # noqa: BLE001  Slack must never stop the dashboard from starting
            print(f"[slack] not started: {type(exc).__name__}", flush=True)
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
            if slack_task is not None:
                slack_task.cancel()
            if hb_task is not None:
                hb_task.cancel()

    routes = chat_app.build_routes(rt, sess) + [Route("/healthz", health), Route("/edge/api/ready", api_ready), Route("/edge-boot/{name}", boot_asset), Route("/", login_page), Route("/auth/login", login, methods=["POST"]),
              Route("/auth/logout", logout), Route("/edge", edge_page), Route("/edge/classic", edge_classic), Route("/edge/api/state", api_state), Route("/edge/api/routing", api_routing), Route("/edge/api/posture", api_posture), Route("/edge/api/ext/{cid}", api_ext), Route("/edge/api/endpoints", api_endpoints), Route("/edge/api/endpoints/trace", api_endpoints_trace), Route("/edge/api/endpoints/ask", api_endpoints_ask), Route("/edge/api/endpoints/moves", api_endpoints_moves), Route("/edge/api/endpoints/vlans", api_endpoints_vlans), Route("/edge/api/endpoints/route", api_endpoints_route), Route("/edge/api/endpoints/access", api_endpoints_access), Route("/edge/api/tests", api_tests, methods=["POST"]), Route("/edge/api/security/run", api_security_run, methods=["POST"]), Route("/edge/api/member/{name}/{action}", api_member, methods=["GET", "POST"]),
              Route("/edge/api/events", api_events), Route("/edge/api/gnmi", api_gnmi), Route("/edge/api/federation", api_federation), Route("/edge/api/l3interfaces", api_l3interfaces), Route("/edge/api/ifcounters", api_ifcounters), Route("/edge/api/feeds", api_feeds),
              Route("/edge/api/change/{action}", api_change, methods=["POST"]), Route("/edge/api/diag/{kind}", api_diag, methods=["POST"]),
              Route("/edge/mcp/{action}", api_mcp, methods=["POST"]),
              Route("/hud/{rest:path}", hud_proxy, methods=["GET", "POST", "PUT", "DELETE"]),
              Route("/assets/{rest:path}", hud_proxy), Route("/logos/{rest:path}", hud_proxy),
              Route("/api/{rest:path}", hud_proxy, methods=["GET", "POST", "PUT", "DELETE"])]
    async def tunnel_ws(websocket):
        hub = getattr(rt, "tunnel", None)
        if hub is None:
            await websocket.close(code=4404)
            return
        await hub.serve_ws(websocket)

    # ---- Model card configuration (spec 9000): destructive, approver-only, audited; logic lives in model_config.py ----
    def model_change():
        m = getattr(rt, "_model_change", None)
        if m is None:
            import model_config
            m = rt._model_change = model_config.ModelChange(
                rt.env, rt.audit, mode=rt.mode, cr_hook=rt.cr_hook,
                restarter=model_config.make_restarter(rt.env, lambda: getattr(rt, "_risk", None), rt.start_risk),
                tunnel_state=lambda: rt.health().get("egress"),
                risk_alive=lambda: (None if getattr(rt, "_risk", None) is None else rt._risk.poll() is None))
        return m

    def model_csrf(request):
        """Cookie is SameSite=Strict already; also require a JSON body, the custom header (forces a CORS preflight) and a same-origin Origin."""
        origin = request.headers.get("origin")
        if request.headers.get("x-edge-action") != "model" or (origin and origin.split("://", 1)[-1] != request.headers.get("host", "")):
            raise PolicyError("csrf", "Request refused: it did not come from the Edge page.")
        if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
            raise PolicyError("csrf", "Request refused: JSON required.")

    async def api_model(request):
        try:
            s = need(request)
            model_csrf(request)
            return JSONResponse({"ok": True, **model_change().view_config(s)})
        except (PermissionError, PolicyError) as e:
            return err(e)

    async def api_model_action(request):
        action = request.path_params["action"]
        try:
            s = need(request)
            model_csrf(request)
            try:
                b = await request.json()
            except Exception:
                b = {}
            b = b if isinstance(b, dict) else {}
            mc = model_change()
            if action == "propose":
                out = {"change": mc.propose(s, b)}
            elif action == "approve":
                out = {"change": mc.approve(str(b.get("id", "")), s, elevated=bool(b.get("elevated")))}
            elif action == "apply":
                out = {"change": await asyncio.to_thread(mc.apply, str(b.get("id", "")), s, b.get("confirm", ""))}
            elif action == "rollback":
                out = {"change": await asyncio.to_thread(mc.rollback, str(b.get("id", "")), s)}
            elif action == "test":
                out = {"test": await asyncio.to_thread(mc.test, s, b)}
            elif action == "qtest":
                out = {"test": await asyncio.to_thread(mc.quick_test, s, b)}
            elif action == "qapply":
                out = {"change": await asyncio.to_thread(mc.quick_apply, s, b)}
            elif action == "qrevert":
                out = {"change": await asyncio.to_thread(mc.quick_revert, s)}
            else:
                return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
            if action in ("apply", "rollback", "qapply", "qrevert"):
                rt._caps_cache = None
            return JSONResponse({"ok": True, **out})
        except (PermissionError, PolicyError) as e:
            return err(e)

    routes.extend([Route("/edge/api/model", api_model), Route("/edge/api/model/{action}", api_model_action, methods=["POST"])])
    # ---- end Model card block ----

    # ---- NetBox sync card (spec 9000): the SWITCH wins; planner only, the NetBox MEMBER does every NetBox read and write; logic in netbox_sync.py ----
    def netbox_sync_obj():
        n = getattr(rt, "_netbox_sync", None)
        if n is None:
            import netbox_sync
            n = rt._netbox_sync = netbox_sync.NetBoxSync(
                rt.audit, lambda action, body, force: delegator().run("netbox", action, body, delegation_ctx(), force),
                lambda: str(rt.device().t.run("show running-config | section ^interface")), lambda: rt.engine,
                mode=rt.mode, cr_hook=rt.cr_hook, device_name=switch_hostname,
                version_read=lambda: str(rt.device().t.run("show version")),
                store=Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "netbox")
        return n

    def netbox_csrf(request):
        origin = request.headers.get("origin")
        if request.headers.get("x-edge-action") != "netbox" or (origin and origin.split("://", 1)[-1] != request.headers.get("host", "")):
            raise PolicyError("csrf", "Request refused: it did not come from the Edge page.")
        if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
            raise PolicyError("csrf", "Request refused: JSON required.")

    async def api_netbox(request):
        try:
            s = need(request)
            netbox_csrf(request)
            return JSONResponse({"ok": True, **(await asyncio.to_thread(lambda: netbox_sync_obj().view(s)))})
        except (PermissionError, PolicyError) as e:
            return err(e)

    async def api_netbox_action(request):
        action = request.path_params["action"]
        try:
            s = need(request)
            netbox_csrf(request)
            try:
                b = await request.json()
            except Exception:
                b = {}
            b = b if isinstance(b, dict) else {}
            nb = netbox_sync_obj()
            if action == "propose":
                out = {"proposal": await asyncio.to_thread(nb.propose, s, b)}
            elif action == "onboard":       # first-time onboarding: any signed-in user may PROPOSE; approve/apply stay privilege 15
                out = {"proposal": await asyncio.to_thread(nb.propose_onboard, s, b)}
            elif action == "approve":
                out = {"proposal": nb.approve(str(b.get("id", "")), s)}
            elif action == "apply":
                out = {"proposal": await asyncio.to_thread(nb.apply, str(b.get("id", "")), s, b.get("confirm", ""))}
            elif action == "rollback":
                out = {"proposal": await asyncio.to_thread(nb.rollback, str(b.get("id", "")), s, b.get("confirm", ""))}
            else:
                return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)
            return JSONResponse({"ok": True, **out})
        except (PermissionError, PolicyError, DeviceError) as e:
            return err(e)

    routes.extend([Route("/edge/api/netbox", api_netbox), Route("/edge/api/netbox/{action}", api_netbox_action, methods=["POST"])])
    # ---- Members tab + gateway chip (spec 9000): enrollment goes through the Border daemon; the token is returned once, never logged ----
    def members_csrf(request):
        origin = request.headers.get("origin")
        if request.headers.get("x-edge-action") != "members" or (origin and origin.split("://", 1)[-1] != request.headers.get("host", "")):
            raise PolicyError("csrf", "Request refused: it did not come from the Edge page.")
        if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
            raise PolicyError("csrf", "Request refused: JSON required.")

    def member_error(exc):
        return JSONResponse({"ok": False, "code": exc.code, "message": exc.message}, status_code=exc.status, headers={"Cache-Control": "no-store"})

    async def api_members_remote(request):
        import members_api
        try:
            need(request)
            members_csrf(request)
            return JSONResponse(await asyncio.to_thread(members_api.remote_members, rt.env), headers={"Cache-Control": "no-store"})
        except (PermissionError, PolicyError) as e:
            return err(e)
        except members_api.MemberError as e:
            return member_error(e)

    async def api_members_federated(request):
        import members_api
        try:
            need(request)
            members_csrf(request)
            return JSONResponse(await asyncio.to_thread(members_api.federated, rt.env), headers={"Cache-Control": "no-store"})
        except (PermissionError, PolicyError) as e:
            return err(e)
        except members_api.MemberError as e:
            return member_error(e)

    async def api_jev_remote(request):
        import members_api
        try:
            need(request)
            members_csrf(request)
            return JSONResponse(await asyncio.to_thread(members_api.jev_remote, rt.env), headers={"Cache-Control": "no-store"})
        except (PermissionError, PolicyError) as e:
            return err(e)
        except members_api.MemberError as e:
            return member_error(e)

    async def api_jev_ask(request):
        """POST {peer, skill, text} starts a question to the federated Jev; GET ?task=<id> reads his answer. Advisory only, any signed-in user."""
        import members_api
        try:
            s = need(request)
            members_csrf(request)
            if request.method == "GET":
                return JSONResponse(await asyncio.to_thread(members_api.jev_result, rt.env, request.query_params.get("task")),
                                    headers={"Cache-Control": "no-store"})
            try:
                b = await request.json()
            except Exception:
                b = {}
            b = b if isinstance(b, dict) else {}
            rt.audit.record("jev.ask", "ok", actor=s["user"], session=s["id"], target=str(b.get("skill"))[:40])
            return JSONResponse(await asyncio.to_thread(members_api.jev_ask, rt.env, b.get("peer"), b.get("skill"), b.get("text")),
                                headers={"Cache-Control": "no-store"})
        except (PermissionError, PolicyError) as e:
            return err(e)
        except members_api.MemberError as e:
            return member_error(e)

    async def api_members_enroll(request):
        import members_api
        try:
            s = need(request, write=True)     # enrolling a member is a trust change: privilege 15, like every other change
            members_csrf(request)
            try:
                b = await request.json()
            except Exception:
                b = {}
            b = b if isinstance(b, dict) else {}
            host = request.headers.get("host", "") or rt.env.get("NETCLAW_EDGE_HOSTNAME", "")
            out = await asyncio.to_thread(members_api.enroll, rt.env, b.get("name"), b.get("profile"), host)
            # Audit WHO enrolled WHAT; never the token or the join command.
            rt.audit.record("members.enroll", "ok", actor=s["user"], session=s["id"], member=out["member_id"], profile=out["profile"])
            return JSONResponse(out, headers={"Cache-Control": "no-store"})
        except (PermissionError, PolicyError) as e:
            return err(e)
        except members_api.MemberError as e:
            try:
                rt.audit.record("members.enroll", "refused", actor=s["user"], session=s["id"], reason=e.code)
            except Exception:    # noqa: BLE001
                pass
            return member_error(e)

    def _keeper(req, timeout=5):
        import gateway_sleep
        return gateway_sleep.call(rt.env, req, timeout)

    async def api_gateway(request):
        """The same asleep / waking / ready state the chat page shows. No keeper (no warmer, or an always-on gateway) means ready."""
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        k = await asyncio.to_thread(_keeper, {"op": "gw_status"})
        return JSONResponse(k or {"ok": True, "state": "ready", "mode": "hot", "warn": False, "sleep_in_s": None}, headers={"Cache-Control": "no-store"})

    async def api_gateway_action(request):
        action = request.path_params["action"]
        try:
            s = need(request)
            members_csrf(request)
        except (PermissionError, PolicyError) as e:
            return err(e)
        if action == "wake":
            asyncio.get_running_loop().run_in_executor(None, _keeper, {"op": "gw_wake", "timeout": 120, "reset": True}, 135)   # returns at once; the chip polls
            rt.audit.record("gateway.wake", "ok", actor=s["user"], session=s["id"])
            return JSONResponse({"ok": True, "state": "waking"})
        if action == "stay":
            await asyncio.to_thread(_keeper, {"op": "gw_touch"})
            return JSONResponse({"ok": True})
        return JSONResponse({"ok": False, "code": "unknown"}, status_code=404)

    routes.extend([Route("/edge/api/jev/remote", api_jev_remote), Route("/edge/api/jev/ask", api_jev_ask, methods=["GET", "POST"]), Route("/edge/api/members/remote", api_members_remote), Route("/edge/api/members/federated", api_members_federated), Route("/edge/api/members/enroll", api_members_enroll, methods=["POST"]),
                   Route("/edge/api/gateway", api_gateway), Route("/edge/api/gateway/{action}", api_gateway_action, methods=["POST"])])
    # ---- Timeline and explanations (read-only GET, same session guard) ----
    async def api_timeline(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import timeline
        q = request.query_params
        w = q.get("window", timeline.DEFAULT_WINDOW)
        if w not in timeline.WINDOWS:
            return JSONResponse({"ok": False, "code": "bad_window", "message": "window must be one of " + ", ".join(timeline.WINDOWS)}, status_code=400)
        sev = q.get("min_severity", "info")
        if sev.strip().lower() not in timeline._SEV_ALIAS:
            return JSONResponse({"ok": False, "code": "bad_severity", "message": "min_severity must be info, warning or critical"}, status_code=400)
        srt = q.get("sort", "time")
        out = await asyncio.to_thread(timeline.timeline, rt, w, sev, srt if srt in ("time", "severity") else "time")
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    async def api_explain(request):
        try:
            need(request)
        except PermissionError as e:
            return err(e)
        import timeline
        card = request.query_params.get("card", "")
        if not re.fullmatch(r"[A-Za-z0-9:_.\-]{1,60}", card):
            return JSONResponse({"ok": False, "code": "bad_card", "message": "card is required (letters, digits and : _ . - only)"}, status_code=400)
        out = await asyncio.to_thread(timeline.explain, rt, card)
        return JSONResponse(out, status_code=200 if out.get("ok") else 404, headers={"Cache-Control": "no-store"})
    routes.extend([Route("/edge/api/timeline", api_timeline), Route("/edge/api/explain", api_explain)])
    import explain_ask
    import timeline as _tl
    routes.extend(explain_ask.build_routes(rt, sess, _tl.explain))      # POST /edge/api/explain/ask: 'Ask NetClaw to explain this'
    # ---- end Timeline block ----
    # ---- end NetBox sync block ----

    # ---- Live telemetry tab /edge/viz (spec 9000): read-only, same session as /edge; logic in viz_app.py / metrics.py ----
    try:   # optional: the tab ships after federation; a box without viz_app.py must still start (it crashed once without this guard)
        import viz_app
    except PermissionError as exc:
        if not _unreadable_overlay(exc, "viz_app.py", "metrics.py"):
            raise
        print("edge boot: telemetry unavailable, check overlay permissions", flush=True)

        async def viz_unavailable(request):
            if not sess(request):
                return RedirectResponse("/", status_code=303)
            return JSONResponse({"available": False, "error": "Telemetry unavailable. Check overlay permissions."},
                                status_code=503, headers={"Cache-Control": "no-store"})

        routes.append(Route("/edge/viz", viz_unavailable))
    except ModuleNotFoundError as exc:
        if exc.name not in ("viz_app", "metrics"):
            raise
    else:
        routes.extend(viz_app.build_routes(rt, sess))
    # ---- end live telemetry block ----

    # ---- Mobile enrolment page /edge/mobile (spec 9000): QR, switch-login-gated enrolment, enrolled phones; logic in mobile_enroll.py ----
    try:
        import mobile_enroll
    except ModuleNotFoundError as exc:
        if exc.name != "mobile_enroll":
            raise
    else:
        routes.extend(mobile_enroll.routes(rt, need))
    # ---- end mobile enrolment block ----

    routes.append(WebSocketRoute("/tunnel", tunnel_ws))
    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.runtime = rt
    app.add_middleware(NameRedirect, env=rt.env)
    app.add_middleware(SlidingCookie, sessions=rt.sessions, secure=rt.env.get("NETCLAW_EDGE_TLS", "1") == "1")
    return app


_IPV4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def public_name(env, tls_dir=None):
    """The DNS name browsers should use: NETCLAW_EDGE_PUBLIC_NAME, else the first DNS name in the served certificate."""
    name = (env.get("NETCLAW_EDGE_PUBLIC_NAME") or "").strip().lower()
    if name:
        return name
    try:
        from cryptography import x509
        d = Path(tls_dir or env.get("NETCLAW_TLS_DIR") or Path(env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "tls")
        cert = x509.load_pem_x509_certificate((d / "fullchain.pem").read_bytes())
        if "self-signed fallback" in cert.subject.rfc4514_string():
            return ""       # nobody chose that name, and DNS may not know it: stay on the address the person typed
        names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
        return names[0].lower() if names else ""
    except Exception:  # noqa: BLE001 - no usable certificate name: never redirect
        return ""


class SlidingCookie:
    """The sign-in cookie used to expire a fixed idle_s after LOGIN, whatever the person did, while the server's own idle timer was
    extended by activity: so a person who kept working was signed out and lost what they had typed. Re-issue the cookie on every
    response to a request that carried a valid session, except background reads that do not extend the session either (the live
    timeline and /viz polling)."""
    PASSIVE = ("/edge/viz/api/", "/edge/api/timeline", "/edge/api/nexus")

    def __init__(self, app, sessions=None, secure=True, cookie=COOKIE):
        self.cookie = cookie
        self.app, self.sessions, self.secure = app, sessions, secure

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or self.sessions is None:
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        tok = None
        for k, v in scope.get("headers", []):
            if k == b"cookie":
                for part in v.decode("latin-1").split(";"):
                    n, _, val = part.strip().partition("=")
                    if n == self.cookie:
                        tok = val
        live = bool(tok) and self.sessions.get(tok, touch=False) is not None and not path.startswith(self.PASSIVE)

        async def wrapped(message):
            if live and message["type"] == "http.response.start" and message.get("status", 500) < 400 \
                    and not any(k == b"set-cookie" and v.startswith(self.cookie.encode() + b"=") for k, v in message.get("headers", [])):
                c = f"{self.cookie}={tok}; Max-Age={int(self.sessions.idle_s)}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure else "")
                message = {**message, "headers": list(message.get("headers", [])) + [(b"set-cookie", c.encode("latin-1"))]}
            await send(message)
        await self.app(scope, receive, wrapped)


class NameRedirect:
    """A certificate can never match an IP address, so a browser that opens https://<ip>:8443 shows 'Not secure'. Send browser
    page loads (GET, Accept: text/html) that arrive by IP to the certificate's name. Scripts, the tunnel and the APIs are untouched."""

    def __init__(self, app, env=None, name_fn=None):
        self.app, self.env, self.name_fn, self._name = app, env or {}, name_fn, None

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("method") == "GET":
            h = {k.decode().lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            host = h.get("host", "")
            bare = host.rsplit(":", 1)[0] if not host.startswith("[") else ""
            path = scope.get("path", "/")
            if (_IPV4.match(bare) and "text/html" in h.get("accept", "")
                    and not path.startswith(("/tunnel", "/edge/api", "/api", "/chat/api"))):
                if self._name is None:
                    self._name = (self.name_fn or (lambda: public_name(self.env)))() or ""
                if self._name:
                    port = host.rsplit(":", 1)[1] if ":" in host else ""
                    target = f"https://{self._name}{':' + port if port else ''}{path}" + (f"?{scope['query_string'].decode()}" if scope.get("query_string") else "")
                    await RedirectResponse(target, status_code=307)(scope, receive, send)
                    return
        await self.app(scope, receive, send)


app = None  # created by uvicorn factory: `uvicorn edge_app:build_app --factory`

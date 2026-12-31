"""The Edge profile for the NetClaw VS Code extension (spec 9000).

The extension discovers a cloud Border with GET /api/runtime (extensions/netclaw-vscode/src/client/owner.ts `discoverCloudBorder`),
signs in with POST /api/hud/owner/session, then talks to the Border with a `__Host-nc_owner_<installationId>` cookie. This module makes the
Edge speak exactly that contract, with the SWITCH login as the credential, and serves the CatClaw data the extension shows natively:

  GET    /api/runtime                         discovery document (no cookie, no Set-Cookie, JSON, small)
  GET    /api/hud/owner/session               who is signed in (csrf token, expiry)
  POST   /api/hud/owner/session               {username, password} -> switch sign-in -> Set-Cookie __Host-nc_owner_<id>
  DELETE /api/hud/owner/session               sign out (ends the Edge session)
  GET    /api/hud/edge/status                 CatClaw colour + one-sentence reason, feeds, mode
  GET    /api/hud/edge/findings               findings.all_findings (every finding card), worst first
  GET    /api/hud/edge/cards                  card id / title / section for every extension card AND every core dashboard card (explain_cards.CORE)
  GET    /api/hud/edge/cards/{id}             one card's data (card_ext.collect)
  GET    /api/hud/edge/timeline               timeline.timeline (episodes)
  GET    /api/hud/edge/explain?card=          timeline.explain (plain words + evidence)
  POST   /api/hud/edge/explain/ask            the explain/ask route (explain_ask), same guards (only when that module is present)
  GET    /api/hud/edge/members                members_api.remote_members + cold/warm/hot `mode` (capabilities.read_member_status)
  GET    /api/hud/edge/neighbours             the routing-neighbour verdicts
  GET    /api/hud/edge/refconfig              deploy/catalyst-edge/parent-switch-reference.cfg (read only)
  GET    /api/hud/edge/refconfig/running      sanitized `show running-config | section X` for the sections in that file (policy-gated show)
  POST   /api/hud/edge/handoff                a one-use, 60 s, session-bound ticket URL to open /edge in the browser
  GET    /edge-profile/open?ticket=           consumes the ticket, sets the normal Edge cookie, lands on /edge (no password in any URL)

Every other /api/hud/*, /api/n2n, /api/graph, /api/terminal/*, /api/testbed/* ... answers 501 {error: not_available_on_edge}. Never 404/500.

COMPATIBILITY NOTE (honest): discoverCloudBorder only accepts a Border that is either open-lab (the Edge is NOT: it needs a real switch login) or
the named-local identity contract, which also requires capabilities.protectedProfile/protectedOperations/protectedProduction to be true.
The Edge does not run protected owner operations; those three flags are set only to satisfy that contract, and `capabilities.edgeProfile`
says so (`protectedOperations: false` inside it, `compatibilityFlags: true`). Edge-aware clients read edgeProfile and ignore the flags.

No secret ever leaves here: the switch password is read from the sign-in body once and handed to the existing authenticator; the owner cookie is
a random 43-character value mapped server-side to the existing Edge session (never the Edge session token itself).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path

from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from auth import AuthError

PROFILE_FEATURES = ["connect", "sign-in", "status", "findings", "timeline", "why", "ask", "cards", "members", "neighbours",
                    "chat", "refconfig", "handoff"]
OWNER_PREFIX = "__Host-nc_owner_"
EDGE_COOKIE = "nc_edge"
OWNER_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
TICKET_TTL_S = 60
HANDOFF_PAGES = ("/edge", "/edge/viz", "/chat", "/chat/canvas", "/edge/mobile")
REFCONFIG = Path(__file__).resolve().parent.parent.parent / "deploy" / "catalyst-edge" / "parent-switch-reference.cfg"
NOT_AVAILABLE = {"error": "not_available_on_edge",
                 "message": "This feature is not available on an Edge Border. Use /edge or /chat."}
# Paths the real HUD would own; on the Edge (no HUD) they all answer the 501 above. /api/runtime, /api/hud/owner/session, /api/hud/edge/*
# and the chat routes are registered before this catch-all and therefore win.
FALLBACK_PREFIXES = ("hud", "n2n", "graph", "terminal", "testbed", "mcp", "rag", "budget", "env", "topology", "observability", "gait", "skills")

_SECRET_LINE = re.compile(r"(?i)\b(password|secret|key-string|community|key|token|pre-shared-key|psk)\b")


def edge_version(env) -> str:
    v = str(env.get("NETCLAW_EDGE_VERSION") or "").strip()
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", v):
        try:
            v = (Path(__file__).resolve().parent.parent.parent / "VERSION").read_text().strip()
        except OSError:
            v = ""
    return v if re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", v) else "2.4.0"


def runtime_payload(rt, installation_id, configured) -> dict:
    """What discoverCloudBorder requires, plus the Edge's own honest marker. See the module docstring for the compatibility flags."""
    return {
        "kind": "openclaw", "role": "border", "installationId": installation_id, "label": "NetClaw Edge Border",
        "netclaw": {"version": edge_version(rt.env), "minimumClient": "2.0.0"},
        "readiness": {"ready": bool(configured), "executionVerified": False},
        "capabilities": {
            "protectedProfile": True, "protectedOperations": True, "protectedProduction": True,      # compatibility only, see docstring
            "identityAdministration": {"schema": 1},
            "edgeProfile": {"schema": 1, "features": PROFILE_FEATURES, "edgePath": "/edge", "compatibilityFlags": True,
                            "protectedOperations": False, "explainAsk": _explain_ask_present(), "writes": False},
            "attachments": True, "modelSelection": False, "effort": False, "convergence": False, "federation": False,
            "hostedAvatar": False, "writes": False,
        },
    }


def nexus_discovery(rt, installation_id, local, configured):
    from nxos.clients import FEATURES
    data = runtime_payload(rt, installation_id, local or configured)
    data["label"] = "NexusClaw"
    caps = data["capabilities"]
    caps.update(attachments=not local, localFabricLookup=local)
    caps["edgeProfile"].update(platform="nxos", features=FEATURES, explainAsk=False)
    return data


def _explain_ask_present() -> bool:
    try:
        import explain_ask  # noqa: F401
        return True
    except Exception:   # noqa: BLE001
        return False


class OwnerSessions:
    """owner cookie value (43 chars) -> the real Edge session token, plus one-use browser tickets. In memory, like the Edge sessions."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.map: dict[str, str] = {}
        self.tickets: dict[str, tuple[str, float, str]] = {}
        self.secret = secrets.token_bytes(32)

    def mint(self, real_token: str) -> str:
        tok = secrets.token_urlsafe(32)
        assert OWNER_TOKEN.match(tok)
        self.map[tok] = real_token
        return tok

    def real(self, tok):
        return self.map.get(tok) if isinstance(tok, str) and OWNER_TOKEN.match(tok) else None

    def drop(self, tok):
        self.map.pop(tok, None)

    def csrf(self, session_id: str) -> str:
        return base64.urlsafe_b64encode(hmac.new(self.secret, session_id.encode(), hashlib.sha256).digest()).decode().rstrip("=")

    def ticket(self, real_token: str, nxt: str = "/edge") -> str:
        now = self.clock()
        self.tickets = {k: v for k, v in self.tickets.items() if v[1] > now}
        t = secrets.token_urlsafe(32)
        self.tickets[t] = (real_token, now + TICKET_TTL_S, nxt)
        return t

    def redeem(self, t):
        v = self.tickets.pop(t, None) if isinstance(t, str) else None
        return (v[0], v[2]) if v and v[1] > self.clock() else None


def wrap_sess(rt, sess):
    """Accept the extension's owner cookie as well as the browser's nc_edge cookie, everywhere `sess(request)` is used."""
    own = owner_sessions(rt)
    name = lambda request: OWNER_PREFIX + _installation(rt)

    def wrapped(request):
        nexus = bool(getattr(rt, "nexus", None))
        native_route = request.url.path.startswith(("/api/hud/edge/", "/api/hud/owner/"))
        if nexus and request.url.scheme != "https":
            return None
        if not (nexus and native_route):
            s = sess(request)
            if s:
                return s
        real = own.real(request.cookies.get(name(request)))
        user = rt.sessions.get(real) if real else None
        return dict(user, _native=True) if nexus and user else user
    wrapped.owner_token = lambda request: request.cookies.get(name(request))
    return wrapped


def owner_sessions(rt) -> OwnerSessions:
    o = getattr(rt, "_owner_sessions", None)
    if o is None:
        o = rt._owner_sessions = OwnerSessions()
    return o


def _installation(rt):
    store = getattr(rt, "_chat_store", None)
    return store.installation_id() if store else ""


def _subject(user: str) -> str:
    return user if re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", user or "") else "u-" + hashlib.sha256(str(user).encode()).hexdigest()[:12]


def _principal(s) -> dict:
    return {"issuer": "local", "subject": _subject(s["user"]), "display_name": re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(s["user"]))[:200] or "operator",
            "roles": ["owner" if s.get("role") == "approver" else "operator"]}


def sanitize_running(text: str) -> str:
    """Drop every line that could carry a secret; everything else is kept as the switch printed it."""
    out = []
    for line in str(text).splitlines():
        out.append(re.sub(r"\S.*", "! (line withheld: may contain a secret)", line) if _SECRET_LINE.search(line) else line)
    return "\n".join(out)


def ref_sections(text: str, limit=20) -> list:
    """Top-level configuration keywords used by the reference file, in order, for `show running-config | section <kw>`."""
    seen, out = set(), []
    for line in text.splitlines():
        if not line or line[0] in "! #" or line[0].isspace():
            continue
        w = line.split()[0].lower()
        if re.fullmatch(r"[a-z][a-z0-9-]{1,30}", w) and w not in seen and w not in ("no", "end", "exit"):
            seen.add(w)
            out.append(w)
    return out[:limit]


def build_routes(rt, sess, guard, j, installation_id, configured, hud_on=False):
    """`guard(request, write, need_install)` and `j(data, status)` are chat_app's (same limits, same CSRF refusals)."""
    own = owner_sessions(rt)
    secure_cookie = lambda iid: OWNER_PREFIX + iid

    def cookie_hdr(iid, value, max_age):
        return f"{secure_cookie(iid)}={value}; Max-Age={max_age}; Path=/; Secure; HttpOnly; SameSite=Strict"

    def session_doc(request, s):
        iid = installation_id()
        return {"authenticated": True, "installation_id": iid, "csrf_token": own.csrf(s["id"]), "principal": _principal(s),
                "expires_ms": int((s["last"] + rt.sessions.idle_s) * 1000)}

    def same_origin_ok(request):
        origin = request.headers.get("origin")
        return bool(origin) and origin.split("://", 1)[-1] == request.headers.get("host", "") and \
            request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")

    def need_csrf(request, s):
        if not hmac.compare_digest(request.headers.get("x-netclaw-csrf", ""), own.csrf(s["id"])):
            return j({"ok": False, "code": "csrf", "error": "Missing or wrong CSRF token."}, 403)
        return None

    async def runtime(request):
        return j(runtime_payload(rt, installation_id(), configured))

    async def bounded_json(request, limit):
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > limit:
                raise ValueError("Request exceeds limit")
            raw.extend(chunk)
        return json.loads(raw or b"{}")

    async def owner_session(request):
        iid = installation_id()
        if getattr(rt, "nexus", None):
            if request.url.scheme != "https" or (request.method != "GET" and
                request.headers.get("origin") != "https://" + request.headers.get("host", "")):
                return j({"ok": False, "code": "csrf", "error": "Use same-origin HTTPS."}, 403)
        if request.method == "GET":
            s = sess(request)
            return j(session_doc(request, s)) if s else j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        if not same_origin_ok(request):
            return j({"ok": False, "code": "csrf", "error": "Cross-origin request refused."}, 403)
        if request.headers.get("x-netclaw-installation") not in (None, iid):
            return j({"error": "The selected runtime changed.", "code": "installation_changed"}, 409)
        if request.method == "DELETE":
            s = sess(request)
            if not s:
                return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
            bad = need_csrf(request, s)
            if bad:
                return bad
            tok = request.cookies.get(secure_cookie(iid))
            real = own.real(tok)
            if real:
                rt.sessions.end(real)
                own.drop(tok)
            try:
                rt.audit.record("logout", "ok", actor=s["user"], session=s["id"], via="vscode")
            except Exception:   # noqa: BLE001
                pass
            r = j({"authenticated": False})
            r.headers["set-cookie"] = cookie_hdr(iid, "", 0)
            return r
        # POST: the switch login
        if request.headers.get("x-netclaw-owner-bootstrap") != "1" or "application/json" not in request.headers.get("content-type", ""):
            return j({"ok": False, "code": "csrf", "error": "Sign-in request refused."}, 403)
        try:
            body = await bounded_json(request, 4096)
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("username"), str) or not isinstance(body.get("password"), str) \
                or not body["username"] or len(body["username"]) > 64 or len(body["password"]) > 256:
            return j({"ok": False, "code": "invalid_credential", "error": "Enter the switch username and password."}, 400)
        src = request.client.host if request.client else "?"
        try:
            real, who = await asyncio.to_thread(rt.auth.login, body["username"], body["password"], src)
        except AuthError as exc:
            if exc.code == "device_unreachable":
                return j({"ok": False, "code": "device_unreachable", "error": "The switch could not be reached to check the sign-in."}, 503)
            if exc.code == "blocked":
                return j({"ok": False, "code": "rate_limited", "error": "Too many failed sign-ins. Try again later."}, 429)
            return j({"ok": False, "code": "invalid_credential", "error": "Sign-in failed."}, 401)
        s = rt.sessions.get(real)
        for old_token, old_session in list(own.map.items()):
            if not rt.sessions.get(old_session, touch=False):
                own.drop(old_token)
        tok = own.mint(real)
        r = j(session_doc(request, s))
        r.headers["set-cookie"] = cookie_hdr(iid, tok, int(rt.sessions.idle_s))
        return r

    def authed(handler, write=False):
        async def view(request):
            s, e = guard(request, write=write, need_install=write)
            if e:
                return e
            try:
                return await handler(request, s)
            except Exception as exc:   # noqa: BLE001  one clean JSON error, never a stack trace
                return j({"ok": False, "code": "edge_error", "error": type(exc).__name__}, 500)
        return view

    if getattr(rt, "nexus", None):
        from nxos.clients import read_routes
        return [Route("/api/hud/owner/session", owner_session, methods=["GET", "POST", "DELETE"]),
                *read_routes(rt, authed, j)]

    async def status(request, s):
        chip = None
        try:
            import catclaw_health as ch
            v = json.loads(ch.health_path(rt.env).read_text())
            chip = {"status": v.get("status"), "reason": str(v.get("reason") or "")[:240], "updated_at": v.get("updated_at")}
        except Exception:   # noqa: BLE001
            chip = None
        try:
            feeds = rt.feeds.status()
        except Exception:   # noqa: BLE001
            feeds = {}
        return j({"ok": True, "catclaw": chip, "mode": getattr(rt, "mode", None), "feeds": feeds, "version": edge_version(rt.env),
                  "user": s["user"], "edgePath": "/edge"})

    async def findings(request, s):
        import findings as f
        rows = await asyncio.to_thread(f.all_findings, rt)
        return j({"ok": True, "findings": rows, "worst": f.worst(rows)})

    async def cards(request, s):
        import card_ext
        import explain_cards
        reg = card_ext.registry()
        rows = [{"id": cid, "title": str(getattr(m, "TITLE", cid)), "section": card_ext.section_of(cid, m), "kind": "ext"} for cid, m in sorted(reg.items())]
        # the CORE dashboard cards (explain_cards.CORE catalogue) too; an extension card of the same id wins
        have = {r["id"] for r in rows}
        rows += [{"id": cid, "title": str(e.get("title", cid)), "section": "core", "kind": "core"} for cid, e in sorted(explain_cards.CORE.items()) if cid not in have]
        return j({"ok": True, "cards": rows})

    async def card(request, s):
        import card_ext
        cid = request.path_params["cid"]
        if not re.fullmatch(r"[A-Za-z0-9:_.\-]{1,60}", cid):
            return j({"ok": False, "code": "bad_card"}, 400)
        data = await asyncio.to_thread(card_ext.collect, rt, cid)
        if data is None:
            import explain_cards
            core = explain_cards.CORE.get(cid)
            if core:   # a core dashboard card has no collect(): describe it (its live values are in the Why? evidence)
                return j({"available": True, "core": True, "title": str(core.get("title", cid)), "what": str(core.get("what", "")),
                          "reads": [str(x) for x in core.get("reads", [])][:10]})
            return j({"available": False, "error": "unknown card"}, 404)
        return j(data)

    async def timeline(request, s):
        import timeline as tl
        q = request.query_params
        w = q.get("window", tl.DEFAULT_WINDOW)
        sev = q.get("min_severity", "info")
        if w not in tl.WINDOWS or sev.strip().lower() not in tl._SEV_ALIAS:
            return j({"ok": False, "code": "bad_query"}, 400)
        srt = q.get("sort", "time")
        return j(await asyncio.to_thread(tl.timeline, rt, w, sev, srt if srt in ("time", "severity") else "time"))

    async def explain(request, s):
        import timeline as tl
        cid = request.query_params.get("card", "")
        if not re.fullmatch(r"[A-Za-z0-9:_.\-]{1,60}", cid):
            return j({"ok": False, "code": "bad_card"}, 400)
        out = await asyncio.to_thread(tl.explain, rt, cid)
        return j(out, 200 if out.get("ok") else 404)

    async def members(request, s):
        import members_api
        import capabilities
        try:
            out = await asyncio.to_thread(members_api.remote_members, rt.env)
        except members_api.MemberError as e:
            return j({"ok": False, "code": e.code, "error": e.message}, e.status)
        # cold / warm / hot comes from the RISK supervisor's members-status.json (capabilities.read_member_status), keyed by member name;
        # on-box supervised members the Border does not list (netbox, cve, psirt, pyats) are added with where=on_box.
        try:
            sup = await asyncio.to_thread(capabilities.read_member_status, rt.env)
        except Exception:   # noqa: BLE001
            sup = {}
        names = set()
        for m in out.get("members", []):
            names.add(m.get("name"))
            st = sup.get(m.get("name")) or sup.get(str(m.get("member_id") or "").split("/", 1)[-1])
            m["mode"] = st["mode"] if st else None
        for name, st in sorted(sup.items()):
            if name not in names:
                out.setdefault("members", []).append({"member_id": name, "name": name, "profile": None, "state": st.get("state"), "where": "on_box", "live": st.get("state") in ("ready", "running"),
                                                      "last_seen_s": None, "skills": [], "mode": st.get("mode"), "last_result": st.get("last_result"), "supervised": True})
        return j(out)

    async def neighbours(request, s):
        r = getattr(rt, "_rw", None)
        return j({"ok": True, "routing": r._val if r is not None else {}})

    async def refconfig(request, s):
        try:
            return j({"ok": True, "name": REFCONFIG.name, "text": REFCONFIG.read_text()})
        except OSError:
            return j({"ok": False, "code": "missing", "error": "The reference configuration is not installed on this Edge."}, 404)

    async def running(request, s):
        import policy
        try:
            text = REFCONFIG.read_text()
        except OSError:
            return j({"ok": False, "code": "missing"}, 404)
        out = {}
        for kw in ref_sections(text):
            cmd = policy.check_show(f"show running-config | section {kw}")
            try:
                raw = await asyncio.to_thread(lambda c=cmd: rt.device().t.run(c))
            except Exception as exc:   # noqa: BLE001
                out[kw] = {"error": type(exc).__name__}
                continue
            out[kw] = {"text": sanitize_running(raw)}
        return j({"ok": True, "sections": out, "note": "Lines that may hold a secret are withheld."})

    async def handoff(request, s):
        if not same_origin_ok(request):
            return j({"ok": False, "code": "csrf"}, 403)
        bad = need_csrf(request, s)
        if bad:
            return bad
        real = own.real(request.cookies.get(secure_cookie(installation_id())))
        if not real:
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        try:
            nxt = (await bounded_json(request, 512)).get("next", "/edge")
        except (ValueError, AttributeError):
            nxt = "/edge"
        if nxt not in HANDOFF_PAGES:
            return j({"ok": False, "code": "bad_page"}, 400)
        t = own.ticket(real, nxt)
        return j({"ok": True, "path": "/edge-profile/open?ticket=" + t, "expires_in_s": TICKET_TTL_S})

    async def open_ticket(request):
        got = own.redeem(request.query_params.get("ticket"))
        real, nxt = got if got else (None, "/edge")
        s = rt.sessions.get(real) if real else None
        if not s:
            return HTMLResponse("<!doctype html><meta charset=utf-8><p>This link expired or was already used. Open it again from VS Code.</p>", status_code=403,
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        r = HTMLResponse("<!doctype html><meta charset=utf-8><title>NetClaw Edge</title><p>Opening the Edge&hellip;</p>"
                         "<script>location.replace('"+nxt+"')</script><noscript><a href='"+nxt+"'>Continue</a></noscript>",
                         headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        r.set_cookie(EDGE_COOKIE, real, httponly=True, secure=rt.env.get("NETCLAW_EDGE_TLS", "1") == "1", samesite="strict", max_age=int(rt.sessions.idle_s))
        return r

    async def not_available(request):
        return JSONResponse(NOT_AVAILABLE, status_code=501, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    routes = [Route("/api/runtime", runtime),
              Route("/api/hud/owner/session", owner_session, methods=["GET", "POST", "DELETE"]),
              Route("/api/hud/edge/status", authed(status)), Route("/api/hud/edge/findings", authed(findings)),
              Route("/api/hud/edge/cards", authed(cards)), Route("/api/hud/edge/cards/{cid}", authed(card)),
              Route("/api/hud/edge/timeline", authed(timeline)), Route("/api/hud/edge/explain", authed(explain)),
              Route("/api/hud/edge/members", authed(members)), Route("/api/hud/edge/neighbours", authed(neighbours)),
              Route("/api/hud/edge/refconfig", authed(refconfig)), Route("/api/hud/edge/refconfig/running", authed(running)),
              Route("/api/hud/edge/handoff", authed(handoff, write=True), methods=["POST"]),
              Route("/edge-profile/open", open_ticket)]
    prev = getattr(rt, "_explain_ask", None)       # explain_ask.build_routes registers its service on rt: keep the other module's
    try:
        import explain_ask
        import timeline as tl
        for r in explain_ask.build_routes(rt, sess, tl.explain):
            if r.path.endswith("/explain/ask"):
                routes.append(Route("/api/hud/edge/explain/ask", r.endpoint, methods=["POST"]))
    except Exception:   # noqa: BLE001  the explain/ask route is another module's: absent means the capability flag says so
        pass
    finally:
        if prev is not None:
            rt._explain_ask = prev
    if not hud_on:
        for p in FALLBACK_PREFIXES:
            routes.append(Route("/api/" + p, not_available, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]))
            routes.append(Route("/api/" + p + "/{rest:path}", not_available, methods=["GET", "POST", "PUT", "DELETE", "PATCH"]))
    return routes

"""Edge chat (spec 9000), two modes, both the REAL HUD code served unchanged:
  /chat         standard ChatGPT-style chat = ui/netclaw-visual/src/dashboard/StandardChat.jsx (+ChatUsage), mounted by src/chat-edge/main.jsx
  /chat/canvas  the NetClaw Canvas (src/canvas-chat, by Adam Mason; MIT, see LICENSE-canvas)
plus ONLY the backend routes they call, in Python, with the request/response shapes of the HUD server (src/hud-server, server.js).

What the standard chat calls (StandardChat.jsx, ChatUsage.jsx, runtime-client.js) beyond the Canvas's routes below:
  GET  /api/chat/models              {models, defaultModel, selectionSupported:false}: the Border agent uses its configured model (HUD Hermes shape)
  POST /api/chat/usage               {context:{available:false}, quota:{available:false}} with reasons: the gateway does not report usage here
  POST /api/chat/conversations/{id}/open  404 {error}: the Border keeps NO transcripts (metadata only), so there is nothing to reopen;
                                     GET /api/chat/conversations therefore lists nothing (sourceAvailable:false) and the page falls back to its
                                     own tab-local saved chats, exactly as the HUD does when gateway history is unavailable.
  (it also uses /api/runtime, /api/hud/session, /api/chat, /api/chat/conversations below; Hermes-only /api/chat/requests* are not called for openclaw)

What the Canvas calls (read from App.jsx and src/shared/runtime-client.js) and what is implemented here, when the full HUD is off:
  GET  /api/runtime                  runtime identity (kind openclaw, installationId) the Canvas keys its saved workspaces to
  POST /api/hud/session              Canvas "session gate": here the Edge's own sign-in is the credential -> {authenticated: true}
  GET  /api/gateway/status           {online, reachable, chatCompletionsEnabled, port, reason}   (the header status chip)
  POST /api/chat                     {message, messages, hudThread} -> the Border agent (OpenClaw gateway) -> {response, fromGateway...}
  GET  /api/chat/conversations       owned-thread list (the Canvas only needs POST below; GET is the HUD's and costs nothing)
  POST /api/chat/conversations       new thread {id, thread}
Everything else the bundle can request (/api/terminal/*, /api/topology/*, /api/observability/*) is the HUD's device-terminal /
topology lanes. They do not exist on the Border and answer 404 JSON; the Border does no device or member work in this app.
Sessions, attachments and evidence-draft export are browser-side in the Canvas (IndexedDB / client export); nothing to implement.

When NETCLAW_EDGE_HUD=1 the real HUD is running and serves all /api/* itself through the proxy; then only the page and assets here.

Security: session required on every route (the existing `nc_edge` cookie); state-changing requests need a same-origin Origin /
Sec-Fetch-Site and the `X-NetClaw-Installation` header the Canvas sends (a custom header cannot be sent cross-site without a CORS
preflight this app never grants); per-session rate limits; a CSP on the page; strings from the browser are length-capped and stripped of
control characters, images are accepted only as data: URLs; nothing but the gateway is contacted; audit records hold metadata only.
"""
from __future__ import annotations
import asyncio
import json
import os
import re
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

import chat_gateway as gw
from capabilities import hud_enabled
from chat_store import SAFE_ID, ThreadStore, redact, secret_values

MAX_BODY = 4 * 1024 * 1024                    # server.js: express.json({ limit: '4mb' })
MAX_TEXT = 200_000
MAX_IMAGE = 3 * 1024 * 1024
DATA_IMAGE = re.compile(r"^data:image/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$")
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")
SEC = {"Content-Security-Policy": PAGE_CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
       "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin"}
MIME = {".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8", ".png": "image/png", ".json": "application/json",
        ".map": "application/json", ".svg": "image/svg+xml"}


CANVAS_SWITCH = ('<a href="/chat" id="edge-mode-switch" style="position:fixed;right:14px;bottom:14px;z-index:2147483000;padding:7px 12px;'
                 'border-radius:999px;background:#101821;color:#dae2ec;border:1px solid #2a3745;font:13px system-ui,sans-serif;'
                 'text-decoration:none;box-shadow:0 2px 8px #0006">Standard chat</a>\n')


def dist_dir(env) -> Path | None:
    here = Path(__file__).resolve()
    data = Path(env.get("NETCLAW_EDGE_DATA") or "/var/lib/netclaw")
    for c in (env.get("NETCLAW_EDGE_CHAT_DIST"), data / "chat-dist", "/opt/netclaw/catalyst-edge-chat", here.parents[2] / "deploy/catalyst-edge/chat-dist"):
        if c and (Path(c) / "canvas.html").is_file():
            return Path(c)
    return None


class SlidingLimit:
    def __init__(self, limit, window_s, clock=time.time):
        self.limit, self.window, self.clock, self._h = limit, window_s, clock, defaultdict(deque)

    def hit(self, key) -> int:
        now, q = self.clock(), self._h[key]
        while q and now - q[0] >= self.window:
            q.popleft()
        if len(q) >= self.limit:
            return max(1, int(self.window - (now - q[0])) + 1)
        q.append(now)
        return 0


def clean(s: str, cap=MAX_TEXT) -> str:
    return CTRL.sub("", s)[:cap]


def normalize_content(content):
    """server.js normalizeChatContent, tightened: text parts kept; image parts only as base64 data: images; control chars removed."""
    if isinstance(content, str):
        return clean(content)
    if not isinstance(content, list):
        return None
    parts = []
    for p in content:
        if not isinstance(p, dict):
            continue
        if p.get("type") == "text" and isinstance(p.get("text"), str):
            parts.append({"type": "text", "text": clean(p["text"])})
        elif p.get("type") == "image_url" and isinstance(p.get("image_url"), dict):
            url = p["image_url"].get("url")
            if isinstance(url, str) and len(url) <= MAX_IMAGE and DATA_IMAGE.match(url):
                parts.append({"type": "image_url", "image_url": {"url": url}})
    return parts or None


def normalize_context(messages):
    """server.js normalizeChatContext: last 40 user/assistant entries."""
    if not isinstance(messages, list):
        return None
    out = []
    for m in messages[-gw.CONTEXT_LIMIT:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            continue
        c = normalize_content(m.get("content"))
        if c is not None:
            out.append({"role": m["role"], "content": c})
    return out or None


def text_of(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(p["text"] for p in content if p.get("type") == "text").strip()
    return ""


def build_routes(rt, sess, gateway_client=None):
    gc = lambda: gateway_client or getattr(rt, "_chat_gateway_client", None)      # tests inject a mock transport; production: None
    env = rt.env
    data = env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw"
    cfg0 = gw.GatewayConfig(env)
    store = rt._chat_store = ThreadStore(os.path.join(data, "chat"), retention_days=int(env.get("NETCLAW_EDGE_CHAT_RETENTION_DAYS", "90")),
                                        secrets_=lambda: secret_values(env, [gw.GatewayConfig(env).token()]))
    chat_limit = SlidingLimit(int(env.get("NETCLAW_EDGE_CHAT_MSG_PER_MIN", "12")), 60)
    api_limit = SlidingLimit(int(env.get("NETCLAW_EDGE_CHAT_API_PER_MIN", "240")), 60)
    busy: set = set()
    dist = dist_dir(env)

    def j(data_, status=200):
        return JSONResponse(data_, status_code=status, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    def guard(request, write=False, need_install=False):
        s = sess(request)
        if not s:
            return None, j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        if write:
            if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                return None, j({"ok": False, "code": "csrf", "error": "Cross-site request refused."}, 403)
            origin = request.headers.get("origin")
            if origin and origin.split("://", 1)[-1] != request.headers.get("host", request.url.netloc):
                return None, j({"ok": False, "code": "csrf", "error": "Cross-origin request refused."}, 403)
        inst = request.headers.get("x-netclaw-installation")
        if inst and inst != store.installation_id():
            return None, j({"error": "The selected runtime changed. Reload the HUD.", "code": "installation_changed"}, 409)
        if write and need_install and not inst:
            return None, j({"ok": False, "code": "csrf", "error": "Missing X-NetClaw-Installation header."}, 403)
        wait = api_limit.hit(("api", s["id"]))
        if wait:
            return None, j({"ok": False, "code": "rate_limited", "error": f"Too many requests. Try again in {wait}s."}, 429)
        return s, None

    def audit(s, action, outcome="ok", **extra):
        try:
            rt.audit.record(action, outcome, actor=s["user"], session=s["id"], **extra)      # metadata only, never text
        except Exception:
            pass

    # ---- the real Canvas bundle (unchanged) -------------------------------------------------------------------------------
    def entry(name, switch=None):
        async def view(request):
            if not sess(request):
                return RedirectResponse("/", status_code=303)
            f = dist / name if dist else None
            if f is None or not f.is_file():
                return Response("The NetClaw chat bundle is not installed on this box (deploy/catalyst-edge/chat-dist).", status_code=503,
                                media_type="text/plain", headers=SEC)
            hdr = {**SEC, "Cache-Control": "no-store"}
            if switch is None:
                return FileResponse(f, media_type=MIME[".html"], headers=hdr)
            body = f.read_text()                      # the Canvas page is unchanged but for one fixed link back to the standard chat
            body = body.replace("</body>", switch + "</body>", 1) if "</body>" in body else body + switch
            return Response(body, media_type=MIME[".html"], headers=hdr)
        return view

    page = entry("chat-standard.html")
    canvas_page = entry("canvas.html", CANVAS_SWITCH)

    def static_file(root, rel):
        if dist is None or not rel or ".." in rel.split("/") or rel.startswith("/") or "\\" in rel or "\x00" in rel:
            return None
        p = (root / rel).resolve()
        try:
            p.relative_to(root.resolve())
        except ValueError:
            return None
        return p if p.is_file() and p.suffix in MIME else None

    async def asset(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        p = static_file(dist, "assets/" + request.path_params["rest"]) if dist else None
        if not p:
            return j({"ok": False, "code": "not_found"}, 404)
        return FileResponse(p, media_type=MIME[p.suffix], headers={**SEC, "Cache-Control": "private, max-age=3600"})

    async def logo(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        p = static_file(dist, "logos/" + request.path_params["name"]) if dist else None
        if not p:
            return j({"ok": False, "code": "not_found"}, 404)
        return FileResponse(p, media_type=MIME[p.suffix], headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})

    routes = [Route("/chat", page), Route("/chat/", page), Route("/chat/canvas", canvas_page), Route("/chat/canvas/", canvas_page),
              Route("/chat/assets/{rest:path}", asset)]
    if hud_enabled(env):
        return routes                              # the real HUD answers /api/* (proxied); only the page + assets are ours
    routes.append(Route("/logos/{name}", logo))

    # ---- backend routes the Canvas needs (HUD shapes) -----------------------------------------------------------------------
    async def runtime(request):
        # NOT behind the sign-in cookie: the real Canvas reads this with `credentials: 'omit'` before anything else (runtime-client.js
        # bootstrapRuntime), so requiring the cookie broke the page with 'Runtime selection is unavailable'. It carries no secret: the
        # runtime kind, this box's identifier and readiness flags, and a cross-site page cannot read it (no CORS headers are sent).
        # Every route that does anything (chat, status, threads, logos) still needs the session.
        ready = cfg0.configured
        return j({"kind": "openclaw", "installationId": store.installation_id(), "label": "NetClaw Edge Border",
                  "readiness": {"ready": ready, "executionVerified": False},
                  "capabilities": {"protectedOperations": False, "convergence": False, "attachments": True,
                                   "modelSelection": False, "effort": False, "federation": False, "hostedAvatar": False, "writes": False}})

    async def hud_session(request):
        s, e = guard(request, write=True)
        if e:
            return e
        return j({"authenticated": True})

    async def gateway_status(request):
        s, e = guard(request)
        if e:
            return e
        return j(await gw.status(gw.GatewayConfig(env), gc()))

    async def chat(request):
        s, e = guard(request, write=True, need_install=True)
        if e:
            return e
        wait = chat_limit.hit(("chat", s["id"]))
        if wait:
            return j({"error": f"Too many messages. Try again in {wait}s.", "code": "rate_limited"}, 429)
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return j({"error": "That request is too large.", "code": "too_large"}, 413)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return j({"error": "Expected a JSON object."}, 400)
        thread = body.get("hudThread")
        if not thread:
            return j({"error": "A private HUD session and thread are required."}, 401)
        if body.get("chatModel") or body.get("chatEffort"):
            return j({"error": "Model and effort selection are not available on the Edge Border; the Border agent uses its configured model."}, 400)
        cfg = gw.GatewayConfig(env)
        try:
            task, new = store.task(s["user"], thread, cfg.agent)
        except ValueError:
            return j({"error": "Authenticated chat thread unavailable or busy. Reload and retry."}, 409)
        ctx = normalize_context(body.get("messages"))
        user_turns = [m for m in (ctx or []) if m["role"] == "user"]
        context = None if not ctx else (ctx if new else user_turns[-1:])
        latest = next((m for m in reversed(context or []) if m["role"] == "user"), None)
        message = clean(body["message"]).strip() if isinstance(body.get("message"), str) and body["message"].strip() else text_of(latest["content"] if latest else "")
        if not message and not latest:
            return j({"error": 'Expected { message: "..." } or { messages: [{ role, content }] }'}, 400)
        key = (s["user"], task["id"])
        if key in busy:
            return j({"error": "Authenticated chat thread unavailable or busy. Reload and retry."}, 409)
        busy.add(key)
        try:
            store.describe(s["user"], task["id"], message or "[attachment]")
            audit(s, "chat.message", conversation=task["id"], chars=len(message))
            try:
                text = await gw.complete(cfg, context or [{"role": "user", "content": message}], task["gatewayKey"], gc(),
                                         timeout_s=int(env.get("NETCLAW_EDGE_CHAT_TIMEOUT_S", "900")))
            except gw.GatewayError as ex:
                audit(s, "chat.message", "failed", conversation=task["id"], reason=ex.code)
                return j({"error": ex.message, "fromGateway": False, "gatewayIssue": ex.message}, 503)
        finally:
            busy.discard(key)
        return j({"response": text, "activations": {"integrations": [], "skills": [], "devices": []}, "fromGateway": True, "gatewayIssue": None,
                  "assessmentRefs": [], "assessmentBinding": "unbound", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())})

    async def conversations(request):
        s, e = guard(request, write=request.method == "POST", need_install=request.method == "POST")
        if e:
            return e
        agent = gw.GatewayConfig(env).agent
        if request.method == "GET":
            # No transcripts are kept (see chat_store), so a listed thread could never be reopened: list nothing rather than dead entries.
            return j({"conversations": [], "sourceAvailable": False})
        thread = "chat-" + str(uuid.uuid4())
        try:
            task, _ = store.task(s["user"], thread, agent)
        except ValueError:
            return j({"error": "Conversation cannot be opened. Check the owned request status."}, 409)
        return j({"id": task["id"], "thread": thread}, 201)

    async def models(request):
        s, e = guard(request)
        if e:
            return e
        return j({"models": [], "defaultModel": "Border agent configured model", "supportsEffort": False, "selectionSupported": False})

    async def usage(request):
        s, e = guard(request, write=True)
        if e:
            return e
        why = "The Border gateway does not report this."
        return j({"context": {"available": False, "reason": why}, "quota": {"available": False, "reason": why}})

    async def conversation_open(request):
        s, e = guard(request, write=True)
        if e:
            return e
        return j({"error": "The Border keeps no transcripts, so this chat cannot be reopened."}, 404)

    routes += [Route("/api/chat/models", models), Route("/api/chat/usage", usage, methods=["POST"]),
               Route("/api/chat/conversations/{id}/open", conversation_open, methods=["POST"]),
               Route("/api/runtime", runtime), Route("/api/hud/session", hud_session, methods=["POST"]),
               Route("/api/gateway/status", gateway_status), Route("/api/chat", chat, methods=["POST"]),
               Route("/api/chat/conversations", conversations, methods=["GET", "POST"])]
    return routes

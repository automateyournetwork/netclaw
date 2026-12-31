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
import gateway_sleep as gws
from capabilities import hud_enabled
from chat_store import ThreadStore, secret_values

MAX_BODY = 4 * 1024 * 1024                    # server.js: express.json({ limit: '4mb' })
MAX_TEXT = 200_000
MAX_IMAGE = 3 * 1024 * 1024
DATA_IMAGE = re.compile(r"^data:image/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$")
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")
SEC = {"Content-Security-Policy": PAGE_CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
       "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin"}
EXT_TAG = '<script src="/chat/ext.js" defer></script>\n<script src="/chat/wake.js" defer></script>\n<script src="/edge-boot/strip.js" defer></script>\n'      # copy buttons; same-origin file, so the CSP stays script-src 'self'
EXT_JS = Path(__file__).with_name("chat_ext.js")
WAKE_JS = Path(__file__).with_name("chat_wake.js")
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


MODEL_DOWN_TEXT = ("CatClaw can't reach its AI model at the moment, so it can't answer questions right now. "
                   "The dashboard, the alerts and everything that reads the switch keep working. "
                   "Nothing was sent and nothing will be sent later by itself: ask again when the model link is back.")


def _egress(rt):
    """'up' | 'down' | 'off' (no tunnel on this Border) | None (unknown). Never raises."""
    try:
        t = getattr(rt, "tunnel", None)
        return "off" if t is None else ("up" if t.up else "down")
    except Exception:   # noqa: BLE001
        return None


def build_routes(rt, sess, gateway_client=None):
    import vscode_profile                       # the VS Code extension's owner cookie is accepted wherever the Edge cookie is
    nexus = bool(getattr(rt, "nexus", None))
    local = nexus and rt.nexus_chat == "local"
    clients = nexus and rt.env.get("NETCLAW_NXOS_CLIENTS") == "1"
    if not nexus or clients:
        sess = vscode_profile.wrap_sess(rt, sess)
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

    def installation(session):
        # The Edge build discovers runtime metadata with same-origin cookies.
        # Namespace browser transcripts by switch identity and account.
        identity=store.installation_id()
        return str(uuid.uuid5(uuid.UUID(identity),session["user"])) if nexus and not session.get("_native") else identity

    if nexus:
        rt.nexus_account = installation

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
        if inst and inst != installation(s):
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
            s = sess(request)
            if not s:
                return RedirectResponse("/", status_code=303)
            f = dist / name if dist else None
            if f is None or not f.is_file():
                return Response("The NetClaw chat bundle is not installed on this box (deploy/catalyst-edge/chat-dist).", status_code=503,
                                media_type="text/plain", headers=SEC)
            hdr = {**SEC, "Cache-Control": "no-store"}
            body = f.read_text()                      # the bundle is unchanged but for one same-origin copy-helper tag (+ on Canvas a link back)
            add = (switch or "") + EXT_TAG
            if nexus:
                # No IOS XE gateway controls or readiness strip on the Nexus profile.
                add = (switch or "") + '<script src="/chat/ext.js" defer></script>'
                label = "Local fabric lookup" if local else "Border gateway"
                add += f'<script src="/edge/nexus/chat.js" data-scope="{installation(s)}" data-source="{label}"></script>'
            body = body.replace("</body>", add + "</body>", 1) if "</body>" in body else body + add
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
        reword = getattr(rt, "nexus_wording", None)   # set by the EOS profile
        if p.suffix == ".js" and reword:
            return Response(reword(p.read_text()), media_type=MIME[p.suffix], headers={**SEC, "Cache-Control": "private, max-age=3600"})
        return FileResponse(p, media_type=MIME[p.suffix], headers={**SEC, "Cache-Control": "private, max-age=3600"})

    async def logo(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        p = static_file(dist, "logos/" + request.path_params["name"]) if dist else None
        if not p:
            return j({"ok": False, "code": "not_found"}, 404)
        return FileResponse(p, media_type=MIME[p.suffix], headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})

    async def ext(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        return FileResponse(EXT_JS, media_type=MIME[".js"], headers={**SEC, "Cache-Control": "no-store"})

    async def wake_js(request):
        if not sess(request):
            return j({"ok": False, "code": "auth", "error": "Sign in required"}, 401)
        return FileResponse(WAKE_JS, media_type=MIME[".js"], headers={**SEC, "Cache-Control": "no-store"})

    routes = [Route("/chat/ext.js", ext), Route("/chat/wake.js", wake_js), Route("/chat", page), Route("/chat/", page), Route("/chat/canvas", canvas_page), Route("/chat/canvas/", canvas_page),
              Route("/chat/assets/{rest:path}", asset)]
    if hud_enabled(env):
        return routes                              # the real HUD answers /api/* (proxied); only the page + assets are ours
    routes.append(Route("/logos/{name}", logo))

    # ---- backend routes the Canvas needs (HUD shapes) -----------------------------------------------------------------------
    async def hud_session(request):
        s, e = guard(request, write=True)
        if e:
            return e
        return j({"authenticated": True})

    def keeper(req, timeout=5):
        """The cold-gateway keeper in the RISK warmer (None when there is none: the gateway is then always on)."""
        return gws.call(env, req, timeout)

    async def gateway_status(request):
        s, e = guard(request)
        if e:
            return e
        if local:
            return j({"online": True, "reachable": True, "chatCompletionsEnabled": False, "local": True, "reason": "fabric-lookup"})
        k = await asyncio.to_thread(keeper, {"op": "gw_status"})
        if k and k.get("state") in ("asleep", "waking"):   # asleep is a healthy state, not a failure
            return j({"ok": True, "asleep": k["state"] == "asleep", "waking": k["state"] == "waking", "keeper": k})
        out = await gw.status(gw.GatewayConfig(env), gc())
        if k and isinstance(out, dict):
            out = {**out, "keeper": k}
        return j(out)

    async def gateway_sleep_state(request):
        """GET: {state: asleep|waking|ready, sleep_in_s, warn, ...} for the chat page's status pill."""
        s, e = guard(request)
        if e:
            return e
        k = await asyncio.to_thread(keeper, {"op": "gw_status"})
        return j(k or {"ok": True, "state": "ready", "mode": "hot", "warn": False, "sleep_in_s": None})

    async def gateway_wake(request):
        """POST: start waking now (returns at once; the pill polls). With ?wait=1 it blocks until ready."""
        s, e = guard(request, write=True)
        if e:
            return e
        if request.query_params.get("wait") == "1":
            out = await asyncio.to_thread(keeper, {"op": "gw_wake", "timeout": 120, "hold": True}, 135)
        else:
            asyncio.get_running_loop().run_in_executor(None, keeper, {"op": "gw_wake", "timeout": 120, "hold": True}, 135)   # the Wake button holds the gateway awake
            out = {"ok": True, "state": "waking"}
        audit(s, "gateway.wake", "ok")
        return j(out or {"ok": True, "state": "ready"})

    async def gateway_stay_awake(request):
        s, e = guard(request, write=True)
        if e:
            return e
        await asyncio.to_thread(keeper, {"op": "gw_touch"})
        return j({"ok": True})

    async def chat(request):
        s, e = guard(request, write=True, need_install=True)
        if e:
            return e
        wait = chat_limit.hit(("chat", s["id"]))
        if wait:
            return j({"error": f"Too many messages. Try again in {wait}s.", "code": "rate_limited"}, 429)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BODY:
                return j({"error": "That request is too large.", "code": "too_large"}, 413)
            raw.extend(chunk)
        try:
            body = json.loads(raw or b"{}")
            del raw
        except (ValueError, RecursionError):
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
        if not nexus and new and context and str(env.get("NETCLAW_EDGE_CHAT_POSTURE", "1")) != "0":
            hdr = getattr(rt, "_posture_header", None)
            text_hdr = await hdr() if hdr else None
            if text_hdr:     # a NEW conversation starts with the current posture (read-only facts); later turns keep it in the session
                context = [{"role": "user", "content": text_hdr}, {"role": "assistant", "content": "Understood. I will use this snapshot and call edge_posture for anything fresher."}] + list(context)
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
            if not nexus and message:
                local_ep = await asyncio.to_thread(getattr(rt, 'endpoint_local', lambda _m: None), message)
                if local_ep is not None:
                    audit(s, "chat.endpoint_local", conversation=task["id"], chars=len(message))
                    return j({"response": local_ep,
                              "activations": {"integrations": [], "skills": [], "devices": []},
                              "fromGateway": False, "source": "endpoint-explorer", "confirmed": True, "installationId": installation(s), "gatewayIssue": None,
                              "assessmentRefs": [], "assessmentBinding": "unbound",
                              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())})
            if nexus:
                snapshot = await asyncio.to_thread(rt.nexus_snapshot)
                if local:
                    if getattr(rt, "nexus_delegations", None):
                        await rt.nexus_delegations.add_context(snapshot, s, message)
                    text = rt.nexus_turn(snapshot, message, [text_of(m["content"]) for m in user_turns[-4:]])
                    s["_nexus_answers"] = s.get("_nexus_answers", 0) + 1
                    s["_nexus_answered"] = int(time.time())
                    return j({"response": text,
                              "activations": {"integrations": [], "skills": [], "devices": []},
                              "fromGateway": False, "source": rt.env.get("NETCLAW_EDGE_PLATFORM", "nxos"), "confirmed": True, "installationId": installation(s), "gatewayIssue": None,
                              "assessmentRefs": [], "assessmentBinding": "unbound",
                              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())})
                if str(env.get("NETCLAW_EDGE_CHAT_POSTURE", "1")) != "0":
                    context = [{"role": "user", "content": rt.nexus_context(snapshot, message)},
                               {"role": "assistant", "content": "I will use this read-only evidence with its freshness limits."}] + (
                                   context or [{"role": "user", "content": message}])
            if _egress(rt) == "down":       # known to be down: say so in a few seconds, in plain words; nothing is sent, nothing is queued, nothing is resent
                audit(s, "chat.message", "failed", conversation=task["id"], reason="model_unreachable")
                return j({"error": MODEL_DOWN_TEXT, "fromGateway": False, "gatewayIssue": "model_unreachable"}, 503)
            woke = await asyncio.to_thread(keeper, {"op": "gw_wake", "timeout": 120, "begin": True}, 135)   # no-op when it is awake / always on; marks the turn in flight in the same step
            if woke is not None and not woke.get("ok"):
                audit(s, "chat.message", "failed", conversation=task["id"], reason="gateway_wake")
                return j({"error": "I was asleep and could not wake up (" + str(woke.get("error") or "unknown") + "). Press Wake and try again.",
                          "fromGateway": False, "gatewayIssue": "asleep"}, 503)
            if not (woke and woke.get("began")):
                await asyncio.to_thread(keeper, {"op": "gw_begin"})
            try:
                text = await gw.complete(cfg, context or [{"role": "user", "content": message}], task["gatewayKey"], gc(),
                                         timeout_s=int(env.get("NETCLAW_EDGE_CHAT_TIMEOUT_S", "900")))
            except gw.GatewayError as ex:
                audit(s, "chat.message", "failed", conversation=task["id"], reason=ex.code)
                msg = ex.message
                if _egress(rt) == "up":     # the link is up, so do not blame it: say what is known and nothing more
                    msg = "The link to the AI model is up, but it did not answer this question. " + msg
                return j({"error": msg, "fromGateway": False, "gatewayIssue": ex.message}, 503)
            finally:
                await asyncio.to_thread(keeper, {"op": "gw_end"})
        finally:
            busy.discard(key)
        if nexus:
            s["_nexus_answers"] = s.get("_nexus_answers", 0) + 1
            s["_nexus_answered"] = int(time.time())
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
        return j({"models": [], "defaultModel": "Local fabric lookup" if local else "Border agent configured model", "supportsEffort": False, "selectionSupported": False})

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
               Route("/api/hud/session", hud_session, methods=["POST"]),
               Route("/api/gateway/status", gateway_status), Route("/api/chat", chat, methods=["POST"]),
               Route("/api/chat/gateway", gateway_sleep_state), Route("/api/chat/gateway/wake", gateway_wake, methods=["POST"]),
               Route("/api/chat/gateway/stay", gateway_stay_awake, methods=["POST"]),
               Route("/api/chat/conversations", conversations, methods=["GET", "POST"])]
    # The VS Code extension's discovery document, sign-in and CatClaw data routes (vscode_profile.py). After the chat routes so
    # /api/hud/session (the Canvas) is not shadowed by the 501 fallback for the rest of /api/hud/*.
    if nexus:
        async def canvas_identity(request):
            # Shared Canvas probes for an Itential browser session. Switch
            # AAA is local to this device even when its parent is a Gateway.
            account = sess(request)
            if not account or account.get("_native"):
                return j({"error": "Sign in required"}, 401)
            return j({"signIn": "switch", "identity": None})

        routes.append(Route("/api/hud/whoami", canvas_identity))

        async def nexus_runtime(request):
            account = sess(request)
            if clients and (not account or account.get("_native")):
                return j(vscode_profile.nexus_discovery(rt, store.installation_id(), local, cfg0.configured))
            if not account:
                return j({"error": "Sign in required"},401)
            return j({"kind": "openclaw", "role": "border", "label": "AristaClaw" if env.get("NETCLAW_EDGE_PLATFORM") == "eos" else "NexusClaw",
                      "installationId": installation(account), "netclaw": {"version": "2.2.8"},
                      "capabilities": {"writes": False, "localFabricLookup": local, "attachments": not local, "modelSelection": False},
                      "readiness": {"ready": local or cfg0.configured, "executionVerified": False}})
        routes.append(Route("/api/runtime", nexus_runtime))
        if clients:
            routes += vscode_profile.build_routes(rt, sess, guard, j, store.installation_id, local or cfg0.configured)
    else:
        routes += vscode_profile.build_routes(rt, sess, guard, j, store.installation_id, cfg0.configured)
    return routes

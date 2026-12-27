"""Instant front door for the Edge app (spec 9000): answer at once, build the real app in the background.

Why: `uvicorn edge_app:build_app --factory` binds its socket only AFTER build_app() returned and the app's lifespan startup
finished. On the slow box that is 60-90 s of "connection refused". `edge_app.build_app()` now returns a `BootApp` straight away
(this module imports the standard library only, so that costs milliseconds); uvicorn runs the wrapper's trivial lifespan,
binds, and the wrapper serves a "NetClaw is starting" page while a daemon thread imports and builds the real app.

Phase A (this module), until the real app is built AND its lifespan startup has completed:
  * a browser page request (Accept: text/html) gets a self-contained loading page: elapsed timer counted from PROCESS start (a
    refresh keeps counting), a step checklist, and it opens the originally requested path by itself when ready. No inline
    script and no external asset: its JS and CSS come from /edge-boot/boot.js and /edge-boot/boot.css (CSP script-src 'self').
  * GET /healthz answers 200 {"ok": false, "phase": "starting"|"failed", "elapsed_s", "steps", ...}. `ok` is true only once the
    real app answers (its own /healthz then takes over), so "ok" keeps its old meaning for scripts that wait for it.
  * every other request (API, XHR, anything not HTML) gets 503 JSON with Retry-After: 3 and the phase. Websockets are refused
    with close code 1013 (try again later).
  * if the background build raises, nothing is served from a half-built app: the page and /healthz say phase "failed" with the
    error class and the LAST LINE of its message (secrets and long tokens redacted), and the build is retried every 30 s.
Afterwards every scope (http, websocket) is delegated to the real app, and the lifespan protocol is driven for it exactly once:
the wrapper runs the real app's lifespan startup (start_listeners, ...) on the server's event loop, and sends it the shutdown
message when the server shuts down. Startup work that build_app() itself does (catclaw_health.start, timeline.start,
history.start) simply runs in the background thread.

Test/demo hooks (all default off): NETCLAW_EDGE_BOOT_DELAY_S sleeps that many seconds inside the background build (split over the
three build steps), NETCLAW_EDGE_BOOT_FAIL_N makes the first N build attempts raise, NETCLAW_EDGE_BOOT_RETRY_S changes the 30 s retry.
The phase B strip (edge_ready.py + STRIP_JS below) covers the time after the real app answers.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import re
import threading
import time

_IMPORTED_AT = time.time()
RETRY_S = 30.0
ASSET_PREFIX = "/edge-boot/"

# Same conventions as chat_app / viz_app pages: same-origin scripts only.
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")
SEC = {"Content-Security-Policy": PAGE_CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
       "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}

STEPS = (("web", "Web service listening"), ("imports", "Loading NetClaw code"), ("runtime", "Starting the NetClaw runtime"),
         ("routes", "Preparing pages and APIs"), ("listeners", "Starting feeds and listeners"))
_STATES = ("pending", "running", "ok", "failed")


def process_start() -> float:
    """Epoch seconds when THIS process started (Linux /proc); the import time of this module elsewhere (a few ms later)."""
    try:
        with open("/proc/self/stat") as f:
            start_ticks = int(f.read().rsplit(")", 1)[1].split()[19])
        with open("/proc/stat") as f:
            btime = next(int(line.split()[1]) for line in f if line.startswith("btime"))
        return btime + start_ticks / os.sysconf("SC_CLK_TCK")
    except Exception:   # noqa: BLE001 - not Linux, or /proc hidden
        return _IMPORTED_AT


PROC_START = process_start()


_SECRET_KV = re.compile(r"(?i)\b([\w-]*(?:pass(?:word|wd)?|secret|token|api[_-]?key|authorization|bearer|credential)[\w-]*)(\s*[=:]\s*|\s+)(?:(?:Bearer|Basic)\s+)?\S+")
_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/_\-=.]{32,}")


class ReportedError(RuntimeError):
    """A failure that arrived as text (ASGI lifespan.startup.failed carries only a formatted traceback): keeps the original class name."""

    def __init__(self, cls_name, message):
        super().__init__(message)
        self.cls_name = cls_name


def _reported(text: str) -> ReportedError:
    last = next((ln.strip() for ln in reversed(text.splitlines()) if ln.strip()), "startup failed")
    m = re.match(r"^([A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning)):\s*(.*)$", last)
    return ReportedError(m.group(1).rsplit(".", 1)[-1], m.group(2)) if m else ReportedError("RuntimeError", last)


def clean_error(exc: BaseException) -> dict:
    """Error class + last line of the message, bounded, secrets redacted. Never a traceback, never an environment value."""
    msg = ""
    for line in reversed(str(exc).splitlines()):
        if line.strip():
            msg = line.strip()
            break
    msg = _SECRET_KV.sub(lambda m: m.group(1) + "=***", msg)
    msg = _LONG_TOKEN.sub("***", msg)
    return {"class": getattr(exc, "cls_name", None) or type(exc).__name__, "message": msg[:200]}


def fmt_clock(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60}:{s % 60:02d}"


# ---------------------------------------------------------------------------------------------------------------------------
# The wrapper
# ---------------------------------------------------------------------------------------------------------------------------
class BootApp:
    """ASGI app that is serving immediately and becomes the real app when `builder(progress)` has returned it and its lifespan
    startup has completed. `builder` runs in a daemon thread and reports steps with progress(step_id, state[, detail])."""

    def __init__(self, builder, *, env=None, clock=time.time, started_at=None, retry_s=None, start=True):
        self.env = env if env is not None else os.environ
        self.clock = clock
        self.started_at = PROC_START if started_at is None else started_at
        try:
            self.retry_s = float(retry_s if retry_s is not None else self.env.get("NETCLAW_EDGE_BOOT_RETRY_S", RETRY_S))
        except ValueError:
            self.retry_s = RETRY_S
        self._builder = builder
        self._lock = threading.Lock()
        self._steps = {k: ["pending", ""] for k, _ in STEPS}
        self._steps["web"][0] = "ok"
        self._real = None            # the real ASGI app, set once its lifespan startup has completed
        self._ready_at = None
        self._error = None           # {"class", "message", "step"} of the last failed attempt
        self._attempt = 0
        self._next_retry_at = None
        self._candidate = None       # built app waiting for the event loop to run its lifespan startup
        self._outcome = threading.Event()
        self._outcome_val = (True, None)
        self._state: dict = {}       # lifespan state of the real app, copied into every scope (ASGI lifespan "state")
        self._life_task = None
        self._life_q = None
        self._shutdown_evt = None
        self._pump_task = None
        self._pump_loop = None
        self._stopping = False
        self._thread = threading.Thread(target=self._run, name="netclaw-edge-boot", daemon=True)
        if start:
            self._thread.start()

    # ---- state ------------------------------------------------------------------------------------------------------
    def progress(self, step, state, detail=""):
        if step in self._steps and state in _STATES:
            with self._lock:
                self._steps[step] = [state, str(detail)[:120]]

    @property
    def ready(self) -> bool:
        return self._real is not None

    def phase(self) -> str:
        return "ready" if self.ready else ("failed" if self._error else "starting")

    def status(self) -> dict:
        now = self.clock()
        with self._lock:
            steps = [{"id": k, "label": lbl, "state": self._steps[k][0], "detail": self._steps[k][1]} for k, lbl in STEPS]
        out = {"ok": self.ready, "phase": self.phase(), "elapsed_s": round(max(0.0, now - self.started_at), 1), "steps": steps,
               "attempt": self._attempt, "feeds": {}}
        if self._error and not self.ready:
            out["error"] = dict(self._error)
            if self._next_retry_at is not None:
                out["retry_in_s"] = max(0, int(round(self._next_retry_at - now)))
        return out

    # ---- the background build ---------------------------------------------------------------------------------------
    def _run(self):
        while not self._stopping:
            self._attempt += 1
            with self._lock:
                for k, _ in STEPS[1:]:
                    self._steps[k] = ["pending", ""]
            try:
                app = self._builder(self.progress)
            except Exception as exc:   # noqa: BLE001 - whatever went wrong must reach the page, not kill the thread
                self._fail(exc)
                if self._wait_retry():
                    continue
                return
            self.progress("listeners", "running")
            self._outcome.clear()
            self._candidate = app
            while not self._outcome.wait(0.2):
                if self._stopping:
                    return
            ok, err = self._outcome_val
            if ok:
                return
            self._fail(err, step="listeners")
            if not self._wait_retry():
                return

    def _fail(self, exc, step=None):
        info = clean_error(exc)
        with self._lock:
            running = next((k for k, _ in STEPS if self._steps[k][0] == "running"), step or "routes")
            self._steps[running] = ["failed", info["class"]]
            self._error = {**info, "step": running}
        print(f"edge boot attempt {self._attempt} failed in step {self._error['step']}: {info['class']}: {info['message']}", flush=True)

    def _wait_retry(self) -> bool:
        self._next_retry_at = self.clock() + self.retry_s
        while self.clock() < self._next_retry_at:
            if self._stopping:
                return False
            time.sleep(min(0.2, max(0.0, self._next_retry_at - self.clock())))
        self._next_retry_at = None
        return True

    # ---- driving the real app's lifespan on the server's event loop -------------------------------------------------------
    def _ensure_pump(self):
        loop = asyncio.get_running_loop()
        if self._pump_task is None or self._pump_task.done() or self._pump_loop is not loop:
            self._pump_loop = loop
            self._pump_task = loop.create_task(self._pump())

    async def _pump(self):
        while not self.ready and not self._stopping:
            app, self._candidate = self._candidate, None
            if app is None:
                await asyncio.sleep(0.1)
                continue
            ok, err = await self._start_real(app)
            if ok:
                self._real = app
                self._ready_at = self.clock()
                with self._lock:
                    self._error = None
                    for k, _ in STEPS:
                        self._steps[k][0] = "ok"
            self._outcome_val = (ok, err)
            self._outcome.set()

    async def _start_real(self, app):
        q: asyncio.Queue = asyncio.Queue()
        started = asyncio.Event()
        result = {"ok": False, "err": None}
        shutdown = asyncio.Event()
        state: dict = {}

        async def receive():
            return await q.get()

        async def send(msg):
            t = msg.get("type")
            if t == "lifespan.startup.complete":
                result["ok"] = True
                started.set()
            elif t == "lifespan.startup.failed":
                result["err"] = _reported(str(msg.get("message") or "startup failed"))
                started.set()
            elif t in ("lifespan.shutdown.complete", "lifespan.shutdown.failed"):
                shutdown.set()

        async def drive():
            try:
                await app({"type": "lifespan", "asgi": {"version": "3.0", "spec_version": "2.0"}, "state": state}, receive, send)
            except Exception as exc:   # noqa: BLE001
                if not started.is_set():
                    result["err"] = exc
                    started.set()
            finally:
                shutdown.set()
                started.set()

        q.put_nowait({"type": "lifespan.startup"})
        task = asyncio.get_running_loop().create_task(drive())
        await started.wait()
        if not result["ok"]:
            task.cancel()
            return False, result["err"] or RuntimeError("the application exited during startup")
        self._state, self._life_task, self._life_q, self._shutdown_evt = state, task, q, shutdown
        return True, None

    async def _stop_real(self):
        self._stopping = True
        if self._life_q is not None and self._life_task is not None and not self._life_task.done():
            self._life_q.put_nowait({"type": "lifespan.shutdown"})
            try:
                await asyncio.wait_for(self._shutdown_evt.wait(), 20)
            except asyncio.TimeoutError:
                self._life_task.cancel()
        if self._pump_task is not None and not self._pump_task.done() and self._pump_task is not asyncio.current_task():
            self._pump_task.cancel()

    # ---- ASGI ---------------------------------------------------------------------------------------------------------
    async def __call__(self, scope, receive, send):
        t = scope["type"]
        if t == "lifespan":
            await self._lifespan(receive, send)
            return
        if self._real is not None:
            if self._state:
                scope = {**scope, "state": dict(self._state)}
            await self._real(scope, receive, send)
            return
        self._ensure_pump()
        if t == "websocket":
            await receive()
            await send({"type": "websocket.close", "code": 1013})
            return
        if t == "http":
            await self._boot_http(scope, receive, send)

    async def _lifespan(self, receive, send):
        self._ensure_pump()
        while True:
            msg = await receive()
            if msg["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})      # at once: the socket opens now, the real app follows
            elif msg["type"] == "lifespan.shutdown":
                await self._stop_real()
                await send({"type": "lifespan.shutdown.complete"})
                return

    async def _boot_http(self, scope, receive, send):
        path = scope.get("path", "/")
        method = scope.get("method", "GET")
        head = method == "HEAD"
        if path.startswith(ASSET_PREFIX):
            a = asset(path[len(ASSET_PREFIX):])
            if a is not None and method in ("GET", "HEAD"):
                await _respond(send, 200, {**SEC, "Content-Type": a[1], "Cache-Control": "no-cache"}, a[0], head)
                return
        st = self.status()
        if path == "/healthz":
            await _respond(send, 200, {"Content-Type": "application/json", "Cache-Control": "no-store"}, json.dumps(st).encode(), head)
            return
        h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        wants_html = "text/html" in h.get("accept", "")
        if wants_html and not path.startswith(("/edge/api", "/api", "/chat/api", "/tunnel")):
            target = "/" + (path.lstrip("/"))                           # never "//host": the page redirects to this path
            qs = scope.get("query_string", b"").decode("latin-1")
            if method not in ("GET", "HEAD"):
                target, qs = "/", ""
            body = render_page(st, target + (("?" + qs) if qs else ""))
            await _respond(send, 503, {**SEC, "Content-Type": "text/html; charset=utf-8", "Retry-After": "3"}, body.encode(), head)
            return
        body = json.dumps({"ok": False, "phase": st["phase"], "elapsed_s": st["elapsed_s"],
                           "message": "NetClaw is starting; try again in a few seconds." if st["phase"] != "failed"
                           else "NetClaw failed to start; it retries automatically."}).encode()
        await _respond(send, 503, {"Content-Type": "application/json", "Retry-After": "3", "Cache-Control": "no-store",
                                   "X-Content-Type-Options": "nosniff"}, body, head)


async def _respond(send, status, headers, body: bytes, head=False):
    hdrs = [(k.lower().encode("latin-1"), str(v).encode("latin-1")) for k, v in headers.items()]
    hdrs.append((b"content-length", str(len(body)).encode()))
    await send({"type": "http.response.start", "status": status, "headers": hdrs})
    await send({"type": "http.response.body", "body": b"" if head else body})


# ---------------------------------------------------------------------------------------------------------------------------
# Loading page (server-rendered first paint; boot.js keeps it live)
# ---------------------------------------------------------------------------------------------------------------------------
_GLYPH = {"ok": "\u2713", "running": "\u2026", "pending": "\u00b7", "failed": "\u2715"}
_WORD = {"ok": "done", "running": "in progress", "pending": "waiting", "failed": "failed"}


def render_page(st: dict, target: str) -> str:
    failed = st["phase"] == "failed"
    lis = "".join(f'<li class="st-{html.escape(s["state"])}"><span class=g aria-hidden=true>{_GLYPH.get(s["state"], "")}</span>'
                  f'<span class=l>{html.escape(s["label"])}</span><span class=w>{_WORD.get(s["state"], "")}</span></li>' for s in st["steps"])
    err = st.get("error")
    err_html = ""
    if err:
        err_html = (f'<div id=nc-err class=err role=alert><b>{html.escape(err["class"])}</b>: {html.escape(err["message"])}'
                    f'<div class=mut>Retrying automatically every {int(RETRY_S)} s (attempt {int(st.get("attempt", 1))}).</div></div>')
    title = "NetClaw failed to start" if failed else "NetClaw is starting"
    sub = ("The service could not finish starting. It keeps retrying by itself; you do not need to do anything unless this stays." if failed
           else "The Edge Border is starting up. This page opens your page by itself the moment it is ready.")
    return ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content=\"width=device-width,initial-scale=1\">"
            f"<title>{title}</title><link rel=stylesheet href=/edge-boot/boot.css>"
            "<noscript><meta http-equiv=refresh content=5></noscript></head><body>"
            f'<main id=nc-boot data-path="{html.escape(target, quote=True)}" data-elapsed="{st["elapsed_s"]}" data-phase="{html.escape(st["phase"])}">'
            f'<h1 id=nc-title>{title}</h1><p id=nc-sub class=mut>{sub}</p>'
            f'<div id=nc-timer class=timer aria-label="Time since start">{fmt_clock(st["elapsed_s"])}</div>'
            f'<p id=nc-msg class=msg role=status aria-live=polite>{"Failed to start." if failed else "Starting. Waiting for the service to finish loading."}</p>'
            f'<ol id=nc-steps class=steps aria-label="Startup steps">{lis}</ol>{err_html}'
            '<noscript><p class=mut>JavaScript is off: this page reloads every 5 seconds until NetClaw is ready.</p></noscript>'
            "<p class=mut id=nc-foot>Refreshing this page is safe: the timer counts from when the process started.</p>"
            "</main><script src=/edge-boot/boot.js defer></script></body></html>")


BOOT_CSS = r"""
:root{--bg:#0d1117;--card:#161b22;--line:#2a3139;--tx:#e6edf3;--mut:#8b949e;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--acc:#58a6ff}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,sans-serif}
main{max-width:560px;margin:0 auto;padding:2.2rem 1.1rem 3rem}h1{font-size:1.5rem;font-weight:600;margin:0 0 .3rem}
.mut{color:var(--mut)}.timer{font:600 3rem/1.1 ui-monospace,Menlo,monospace;margin:.8rem 0 .2rem;letter-spacing:.02em}
.msg{margin:.2rem 0 1rem}.steps{list-style:none;padding:0;margin:.6rem 0;border:1px solid var(--line);border-radius:8px;background:var(--card)}
.steps li{display:flex;gap:.6rem;align-items:baseline;padding:.5rem .8rem;border-bottom:1px solid var(--line)}.steps li:last-child{border-bottom:0}
.steps .g{width:1.2rem;text-align:center;font-weight:700}.steps .l{flex:1}.steps .w{color:var(--mut);font-size:.8rem}
.st-ok .g{color:var(--ok)}.st-running .g{color:var(--acc);animation:pulse 1s ease-in-out infinite}.st-failed .g,.st-failed .l{color:var(--bad)}.st-pending{color:var(--mut)}
.err{border-left:4px solid var(--bad);background:var(--card);padding:.6rem .8rem;border-radius:4px;margin:1rem 0;word-break:break-word}
@keyframes pulse{50%{opacity:.35}}@media(prefers-reduced-motion:reduce){.st-running .g{animation:none}}
@media(max-width:480px){main{padding-top:1.4rem}.timer{font-size:2.4rem}.steps .w{display:none}}
"""

BOOT_JS = r"""(function(){'use strict';
var root=document.getElementById('nc-boot');if(!root)return;
var path=root.getAttribute('data-path')||'/';if(path.charAt(0)!=='/'||path.charAt(1)==='/'||path.charAt(1)==='\\')path='/';
var base=parseFloat(root.getAttribute('data-elapsed'))||0,t0=Date.now(),done=false;
var G={ok:'\u2713',running:'\u2026',pending:'\u00b7',failed:'\u2715'},W={ok:'done',running:'in progress',pending:'waiting',failed:'failed'};
function $(i){return document.getElementById(i)}
function fmt(s){s=Math.max(0,Math.floor(s));var r=s%60;return Math.floor(s/60)+':'+(r<10?'0':'')+r}
function tick(){$('nc-timer').textContent=fmt(base+(Date.now()-t0)/1000)}
function steps(list){var ol=$('nc-steps');while(ol.firstChild)ol.removeChild(ol.firstChild);
 (list||[]).forEach(function(s){var li=document.createElement('li');li.className='st-'+String(s.state).replace(/[^a-z]/g,'');
  var g=document.createElement('span');g.className='g';g.setAttribute('aria-hidden','true');g.textContent=G[s.state]||'';
  var l=document.createElement('span');l.className='l';l.textContent=s.label;var w=document.createElement('span');w.className='w';w.textContent=W[s.state]||'';
  li.appendChild(g);li.appendChild(l);li.appendChild(w);ol.appendChild(li)})}
function err(e){var box=$('nc-err');if(!e){if(box&&box.parentNode)box.parentNode.removeChild(box);return}
 if(!box){box=document.createElement('div');box.id='nc-err';box.className='err';box.setAttribute('role','alert');$('nc-steps').parentNode.insertBefore(box,$('nc-steps').nextSibling)}
 while(box.firstChild)box.removeChild(box.firstChild);var b=document.createElement('b');b.textContent=e.class;box.appendChild(b);box.appendChild(document.createTextNode(': '+e.message));
 var d=document.createElement('div');d.className='mut';d.id='nc-retry';box.appendChild(d)}
function show(j){base=+j.elapsed_s||0;t0=Date.now();steps(j.steps);
 if(j.phase==='failed'){$('nc-title').textContent='NetClaw failed to start';document.title='NetClaw failed to start';err(j.error);
  var r=$('nc-retry');if(r)r.textContent='Retrying automatically (attempt '+j.attempt+'), next try in '+(j.retry_in_s==null?'a moment':j.retry_in_s+' s')+'.';
  $('nc-msg').textContent='Failed to start. It keeps retrying by itself.'}
 else{$('nc-title').textContent='NetClaw is starting';document.title='NetClaw is starting';err(null);$('nc-msg').textContent='Starting. '+(j.steps||[]).filter(function(s){return s.state==='ok'}).length+' of '+(j.steps||[]).length+' steps done.'}}
function poll(){if(done)return;fetch('/healthz',{cache:'no-store',headers:{Accept:'application/json'}}).then(function(r){return r.json()}).then(function(j){
  if(j&&j.ok===true){done=true;$('nc-msg').textContent='Ready. Opening\u2026';location.replace(path);return}
  if(j&&j.phase)show(j)}).catch(function(){$('nc-msg').textContent='Waiting for the service to answer\u2026'}).then(function(){if(!done)setTimeout(poll,1500)})}
setInterval(tick,250);tick();poll();
})();
"""


# ---------------------------------------------------------------------------------------------------------------------------
# Phase B strip: shared by /edge, /edge/viz and /chat (one same-origin file, so every page's CSP stays script-src 'self')
# ---------------------------------------------------------------------------------------------------------------------------
STRIP_CSS = r"""
.ncs{font:13px/1.4 system-ui,sans-serif;color:#e6edf3;background:#161b22;border:1px solid #2a3139;border-left:4px solid #58a6ff;box-sizing:border-box}
.ncs *{box-sizing:border-box}.ncs[hidden]{display:none}
.ncs-flow{margin:0;padding:.35rem 1rem;border-width:0 0 1px 0;border-left:4px solid #58a6ff;border-radius:0}
.ncs-float{position:fixed;top:8px;left:50%;transform:translateX(-50%);width:min(560px,calc(100vw - 16px));z-index:2147483000;border-radius:8px;padding:.4rem .7rem;box-shadow:0 4px 18px #000a}
.ncs.ok{border-left-color:#3fb950}.ncs.warn{border-left-color:#d29922}.ncs.bad{border-left-color:#f85149}
.ncs-row{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}.ncs-line{flex:1 1 220px;min-width:0}
.ncs button{font:inherit;font-size:12px;background:#21262d;color:#e6edf3;border:1px solid #2a3139;border-radius:6px;padding:.1rem .6rem;cursor:pointer}
.ncs button:focus-visible{outline:2px solid #58a6ff;outline-offset:1px}
.ncs-bar{height:4px;background:#2a3139;border-radius:2px;margin-top:.3rem;overflow:hidden}.ncs-bar i{display:block;height:100%;background:#58a6ff;transition:width .4s}
.ncs.ok .ncs-bar i{background:#3fb950}.ncs.warn .ncs-bar i{background:#d29922}
.ncs-list{list-style:none;margin:.4rem 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:.1rem .8rem}
.ncs-list li{display:flex;gap:.4rem;align-items:baseline;min-width:0}.ncs-list .g{width:1rem;text-align:center;font-weight:700}
.ncs-list .t{flex:1;min-width:0;overflow-wrap:anywhere}.ncs-list .d{color:#8b949e;font-size:12px}
.ncs-list .s-ok .g{color:#3fb950}.ncs-list .s-slow .g{color:#d29922}.ncs-list .s-failed .g{color:#f85149}.ncs-list .s-pending{color:#8b949e}
@media(max-width:480px){.ncs-flow{padding:.35rem .6rem}.ncs-list{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){.ncs-bar i{transition:none}}
"""

STRIP_JS = r"""(function(){'use strict';
if(window.__ncStrip)return;window.__ncStrip=true;
var me=document.currentScript,mode=(me&&me.getAttribute('data-mode'))||'float';
var S={lastEl:-1,sawWarm:false,greenDone:false,fails:0,open:false,hide:null,restarting:false};
window.NC_PHASE='unknown';
window.NC_WARM=function(){var p=window.NC_PHASE;return p==='unknown'||p==='starting'||p==='warming'};
var el,line,bar,barI,list,tog;
function fmt(s){s=Math.max(0,Math.floor(+s||0));var r=s%60;return Math.floor(s/60)+':'+(r<10?'0':'')+r}
function build(){if(el)return;var l=document.createElement('link');l.rel='stylesheet';l.href='/edge-boot/strip.css';document.head.appendChild(l);
 el=document.createElement('section');el.className='ncs ncs-'+(mode==='flow'?'flow':'float');el.setAttribute('role','region');el.setAttribute('aria-label','Startup status');el.hidden=true;
 var row=document.createElement('div');row.className='ncs-row';line=document.createElement('span');line.className='ncs-line';line.setAttribute('role','status');line.setAttribute('aria-live','polite');
 tog=document.createElement('button');tog.type='button';tog.textContent='Details';tog.setAttribute('aria-expanded','false');tog.setAttribute('aria-controls','ncs-list');
 tog.onclick=function(){S.open=!S.open;S.userClosed=!S.open;tog.setAttribute('aria-expanded',S.open?'true':'false');list.hidden=!S.open};
 row.appendChild(line);row.appendChild(tog);bar=document.createElement('div');bar.className='ncs-bar';bar.setAttribute('role','progressbar');bar.setAttribute('aria-valuemin','0');bar.setAttribute('aria-valuemax','100');
 bar.setAttribute('aria-label','Startup checks passed');barI=document.createElement('i');bar.appendChild(barI);
 list=document.createElement('ul');list.id='ncs-list';list.className='ncs-list';list.hidden=true;list.setAttribute('aria-label','Startup checks');
 el.appendChild(row);el.appendChild(bar);el.appendChild(list);
 if(mode==='flow'&&document.body.firstChild)document.body.insertBefore(el,document.body.firstChild);else document.body.appendChild(el)}
var G={ok:'\u2713',pending:'\u2026',slow:'\u26a0',failed:'\u2715'};
function steps(j){while(list.firstChild)list.removeChild(list.firstChild);
 (j.steps||[]).forEach(function(s){var li=document.createElement('li');li.className='s-'+String(s.state).replace(/[^a-z]/g,'');
  var g=document.createElement('span');g.className='g';g.setAttribute('aria-hidden','true');g.textContent=G[s.state]||'';
  var t=document.createElement('span');t.className='t';t.textContent=s.label+' \u2014 '+s.state+(s.detail?': '+s.detail:'');li.appendChild(g);li.appendChild(t);list.appendChild(li)})}
function show(cls,text,j){build();el.hidden=false;el.className='ncs ncs-'+(mode==='flow'?'flow':'float')+(cls?' '+cls:'');line.textContent=text;
 var req=(j&&j.steps||[]).filter(function(s){return !s.info}),ok=req.filter(function(s){return s.state==='ok'}).length;
 var pct=req.length?Math.round(100*ok/req.length):0;barI.style.width=pct+'%';bar.setAttribute('aria-valuenow',String(pct));bar.hidden=!j;if(j)steps(j);tog.hidden=!j;
 /* Not healthy although loaded: put the reason at the top of Details, link to the audit card, and open the list (it used to open onto 12 green checks and look broken). */
 var vd=j&&j.verdict;if(vd&&vd.colour&&vd.colour!=='green'){var li=document.createElement('li');li.className='s-failed';var g=document.createElement('span');g.className='g';g.setAttribute('aria-hidden','true');g.textContent=G.failed;
  var t=document.createElement('span');t.className='t';t.textContent='CatClaw is '+vd.colour+': '+(vd.reason||'see the findings')+' ';var a=document.createElement('a');a.href='#seccard';a.textContent='Open the security audit';
  a.onclick=function(){var c=document.getElementById('seccard');if(c&&c.scrollIntoView)c.scrollIntoView({behavior:'smooth',block:'start'})};t.appendChild(a);li.appendChild(g);li.appendChild(t);list.insertBefore(li,list.firstChild);
  /* never opens the list by itself: it pushed the page down ~350 px mid-click. The reason is the panel's own headline and CatClaw's header chip; Details stays as the person left it. */}}
function hideLater(ms){clearTimeout(S.hide);S.hide=setTimeout(function(){if(el)el.hidden=true},ms||8000)}
function onData(j){S.fails=0;
 if(S.lastEl>=0&&(+j.elapsed_s||0)<S.lastEl-2){S.sawWarm=false;S.greenDone=false}
 S.lastEl=+j.elapsed_s||0;window.NC_PHASE=j.phase;clearTimeout(S.hide);
 var req=(j.steps||[]).filter(function(s){return !s.info}),ok=req.filter(function(s){return s.state==='ok'}).length;
 if(j.phase==='ready'){
  if(S.sawWarm&&!S.greenDone){S.greenDone=true;var t=fmt(j.settled_after_s==null?j.elapsed_s:j.settled_after_s),vd=j.verdict;
   if(vd&&vd.colour==='green'){show('ok','All systems healthy (settled in '+t+')',j);hideLater()}
   else if(vd){show('warn','Ready (settled in '+t+'), but CatClaw is '+vd.colour+': '+(vd.reason||'see the findings'),j);hideLater()}   /* loaded is not healthy, so say so; 20 s, then the header CatClaw chip carries it (a strip that never leaves is worse) */
   else{show('warn','Ready (settled in '+t+'). CatClaw health has not been published yet',j);hideLater()}}
  else if(!S.sawWarm){if(el)el.hidden=true}
  return}
 S.sawWarm=true;S.greenDone=false;
 if(j.phase==='degraded'){var bad=(j.steps||[]).filter(function(s){return !s.info&&s.state!=='ok'}).map(function(s){return s.label+' ('+s.state+')'});
  /* polled every 2 s, and each poll cancels any hide timer, so decide by time: show a given set of problems for 15 s, then leave it to the header chip */
  var key=bad.join('|');if(S.degKey!==key){S.degKey=key;S.degAt=Date.now()}
  if(Date.now()-S.degAt<15000)show('warn','Running, but '+bad.length+' check'+(bad.length===1?'':'s')+' need attention: '+bad.slice(0,3).join(', ')+(bad.length>3?' and '+(bad.length-3)+' more':'')+'.',j);
  else if(el)el.hidden=true;
  return}
 S.degKey='';
 show('', 'Getting ready: '+ok+' of '+req.length+' checks passed, '+fmt(j.elapsed_s)+' elapsed',j)}
function onFail(){S.fails++;if(S.fails>=2){window.NC_PHASE='starting';S.sawWarm=true;S.greenDone=false;S.lastEl=-1;show('warn','NetClaw is not answering (restarting?). Waiting for it to come back\u2026',null)}}
function poll(){
 fetch('/edge/api/ready?client=1',{cache:'no-store',credentials:'same-origin',headers:{Accept:'application/json'}}).then(function(r){return r.json()}).then(function(j){
  if(j&&typeof j.phase==='string'&&Array.isArray(j.steps||[])){onData(j)}else onFail()}).catch(onFail).then(function(){setTimeout(poll,(window.NC_PHASE==='ready')?30000:2000)})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',poll);else poll();
})();
"""

_ASSETS = {"boot.js": (BOOT_JS, "text/javascript; charset=utf-8"), "boot.css": (BOOT_CSS, "text/css; charset=utf-8"),
           "strip.js": (STRIP_JS, "text/javascript; charset=utf-8"), "strip.css": (STRIP_CSS, "text/css; charset=utf-8")}


def asset(name: str):
    """(bytes, content-type) for /edge-boot/<name>, or None. Public by design: static code only, no data."""
    a = _ASSETS.get(name)
    return (a[0].encode(), a[1]) if a else None

"""Mobile page for the Edge Border (/edge/mobile): enroll NetClaw Mobile phones with the HOST PARENT DEVICE's login.

An operator signed in to /edge with privilege 15 mints a single-use, 5-minute enrollment code here (QR plus a manual-entry form).
The QR carries host_login:true, so the app asks for the switch username/password after the scan, and the Border (not this page and
not the phone) verifies that login against the switch before it admits the phone (protocol-mcp bgp/federation/host_login.py, wired
into the daemon's in2n/enroll). This module only asks the Border daemon: it mints through POST /n2n/mobile/enrollment/host-login,
lists phones through GET /n2n/members and revokes through POST /n2n/members/remove (daemon key as in members_api).

  routes(rt, need) -> [Route...]   GET  /edge/mobile                  the page (signed in; any role)
                                   GET  /edge/mobile/mobile.js|.css   its script and style (CSP: same-origin only, no inline)
                                   GET  /edge/api/mobile/devices      enrolled phones (signed in)
                                   POST /edge/api/mobile/token        mint a code (privilege 15 + X-Edge-Action: mobile)
                                   POST /edge/api/mobile/revoke       revoke a phone (privilege 15 + X-Edge-Action: mobile)
  host_login_checker()             factory for the daemon: NETCLAW_EDGE_HOST_LOGIN_CHECKER=mobile_enroll:host_login_checker
                                   (reuses the Edge sign-in backends: local SSH, TACACS+ or RADIUS, per NETCLAW_EDGE_AUTH).

Secrets: the enrollment token is returned to the privileged caller once (no-store) and is never logged or audited; no password
ever reaches this module (the phone sends it straight to the Border over wss).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import time

from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

import members_api
from policy import APPROVER, READ_ONLY, PolicyError

MAX_MINTS = 10          # per signed-in session ...
MINT_WINDOW_S = 600     # ... per 10 minutes
NAME_OK = re.compile(r"[^A-Za-z0-9._ -]")

PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'")
SEC = {"Content-Security-Policy": PAGE_CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
       "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}

PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>NetClaw Edge: Mobile</title><link rel=stylesheet href=/edge/mobile/mobile.css>
<body><header><a href=/edge>&larr; Edge Border</a><h1>NetClaw Mobile</h1><span id=who class=mut></span></header>
<main>
<section class=card><h2>What enrolling a phone grants</h2>
<p>A phone enrolled here becomes a <b>trusted device of this Border</b>: it can ask NetClaw questions, receive alerts, and (with the right
switch account) approve or deny change requests. Enrolling is a trust change, so it needs two things: this single-use code
<b>and</b> a sign-in with a <b>switch account</b> (the same username and password you use on this switch). The Border checks that
login against the switch itself and forgets the password straight away.</p>
<ul><li><b>Switch privilege 15</b>: the phone may also approve and deny changes.</li>
<li><b>Switch privilege 1-14</b>: the phone can ask and receive alerts only; it can never approve.</li>
<li>Wrong password: nothing is enrolled. After 5 failed sign-ins the source, the user and the code are locked out for 5 minutes.</li></ul>
<p class=mut>The phone must be able to reach this Border's address from where it is. Anyone who scans the code still cannot enroll
without a valid switch login. Revoke a phone at any time below.</p></section>
<section class=card><h2>Enroll a phone</h2>
<p><button id=mint type=button>Create enrollment code</button> <span id=mintmsg class=mut></span></p>
<div id=codebox hidden>
<p class=count>Code valid for <b id=countdown>5:00</b> &middot; single use &middot; <span id=hostname></span></p>
<div id=qr aria-label="Enrollment QR code"></div>
<details open><summary>Enter it by hand instead</summary>
<p class=mut>In the app: Enroll &rarr; Enter manually. Paste this whole line.</p>
<textarea id=manual readonly rows=4 aria-label="Manual enrollment text"></textarea>
<p><button id=copy type=button>Copy</button> <button id=cancel type=button>Hide code now</button></p></details></div>
<p id=nowrite class="warn" hidden>Your switch account is below privilege 15, so you can see this page but not create codes or revoke phones.</p>
</section>
<section class=card><h2>Enrolled phones</h2>
<table id=devs><thead><tr><th>Phone</th><th>Enrolled by</th><th>Switch privilege</th><th>Can approve</th><th>Last seen</th><th>Scope</th><th></th></tr></thead><tbody id=rows></tbody></table>
<p id=none class=mut hidden>No phones enrolled yet.</p></section>
</main><script src=/edge/mobile/mobile.js></script>"""

CSS = """body{font:15px system-ui;margin:0;color:#e6e6e6;background:#101418}header{display:flex;gap:1rem;align-items:baseline;padding:.8rem 1.2rem;border-bottom:1px solid #2a3139}
header h1{font-weight:500;font-size:1.2rem;margin:0}a{color:#7cc4ff}main{max-width:900px;margin:1rem auto;padding:0 1rem}
.card{background:#161c22;border:1px solid #2a3139;border-radius:8px;padding:.2rem 1.1rem 1rem;margin:1rem 0}.mut{color:#9aa7b4}.warn{color:#ffb454}.bad{color:#ff6b6b}.ok{color:#7bd88f}
button{font:inherit;padding:.45rem .9rem;border-radius:6px;border:1px solid #3a4652;background:#1f2933;color:#e6e6e6;cursor:pointer}button:hover{background:#2a3744}
button.danger{border-color:#7a3b3b}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #2a3139;padding:.35rem .5rem;text-align:left}
#qr{background:#fff;display:inline-block;padding:0;line-height:0}#qr svg{width:280px;height:280px;display:block}textarea{width:100%;box-sizing:border-box;background:#0d1115;color:#e6e6e6;border:1px solid #2a3139;border-radius:6px;font:12px ui-monospace,monospace}
.count{font-size:1.05rem}"""

JS = r"""(function(){'use strict';
var H={'X-Edge-Action':'mobile'},timer=null,expires=0,seenIds=null,mintedAt=0;
function $(i){return document.getElementById(i)}
function api(path,opt){opt=opt||{};opt.credentials='same-origin';opt.headers=Object.assign({},opt.headers||{});
 if(opt.method==='POST'){opt.headers['X-Edge-Action']='mobile';opt.headers['Content-Type']='application/json';}
 return fetch(path,opt).then(function(r){if(r.status===401){location.href='/';throw new Error('signed out')}
  return r.json().then(function(j){j._status=r.status;return j})})}
function hideCode(){clearInterval(timer);timer=null;$('codebox').hidden=true;$('qr').textContent='';$('manual').value=''}
function fmt(s){s=Math.max(0,s);return Math.floor(s/60)+':'+('0'+(s%60)).slice(-2)}
function tick(){var left=Math.round((expires-Date.now())/1000);$('countdown').textContent=fmt(left);
 if(left<=0){hideCode();$('mintmsg').textContent='That code expired. Create a new one.';$('mintmsg').className='mut'}}
function drawQr(rows){var n=rows.length,q=4,d=[];
 for(var y=0;y<n;y++){var r=rows[y];for(var x=0;x<n;x++){if(r.charAt(x)==='1')d.push('M'+(x+q)+' '+(y+q)+'h1v1h-1z')}}
 var ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('viewBox','0 0 '+(n+2*q)+' '+(n+2*q));svg.setAttribute('shape-rendering','crispEdges');
 var bg=document.createElementNS(ns,'rect');bg.setAttribute('width',n+2*q);bg.setAttribute('height',n+2*q);bg.setAttribute('fill','#fff');svg.appendChild(bg);
 var p=document.createElementNS(ns,'path');p.setAttribute('d',d.join(''));p.setAttribute('fill','#000');svg.appendChild(p);
 $('qr').textContent='';$('qr').appendChild(svg)}
function mint(){$('mint').disabled=true;$('mintmsg').textContent='Creating...';$('mintmsg').className='mut';
 api('/edge/api/mobile/token',{method:'POST',body:'{}'}).then(function(j){
  $('mint').disabled=false;
  if(!j.ok){$('mintmsg').textContent=j.message||'Could not create a code.';$('mintmsg').className='bad';return}
  $('mintmsg').textContent='';mintedAt=Date.now();expires=mintedAt+j.expires_in_s*1000;
  $('hostname').textContent='for '+(j.host_name||'this switch');
  if(j.qr){drawQr(j.qr)}else{$('qr').textContent='(QR unavailable on this Border: use the manual text below)'}
  $('manual').value=j.manual;$('codebox').hidden=false;clearInterval(timer);timer=setInterval(tick,1000);tick();refresh()
 }).catch(function(){$('mint').disabled=false;$('mintmsg').textContent='Could not reach the Border.';$('mintmsg').className='bad'})}
function cell(tr,text,cls){var td=document.createElement('td');td.textContent=text==null?'':String(text);if(cls)td.className=cls;tr.appendChild(td);return td}
function ago(s){if(s==null)return 'never';if(s<90)return Math.round(s)+' s ago';if(s<5400)return Math.round(s/60)+' min ago';return Math.round(s/3600)+' h ago'}
function revoke(id,name){if(!confirm('Revoke '+name+'? It is signed out at once and must enroll again.'))return;
 api('/edge/api/mobile/revoke',{method:'POST',body:JSON.stringify({member_id:id})}).then(function(j){if(!j.ok)alert(j.message||'Could not revoke.');refresh()})}
function render(j){var tb=$('rows');tb.textContent='';var list=j.devices||[];$('none').hidden=list.length>0;$('devs').hidden=list.length===0;
 $('who').textContent='Signed in as '+j.user+' (privilege '+j.privilege+')';$('nowrite').hidden=!!j.can_write;$('mint').disabled=!j.can_write;
 list.forEach(function(d){var tr=document.createElement('tr');cell(tr,d.name);cell(tr,d.enrolled_by||'(no switch login recorded)',d.enrolled_by?null:'warn');
  cell(tr,d.privilege==null?'-':d.privilege);cell(tr,d.can_approve?'yes':'no',d.can_approve?'ok':'mut');
  cell(tr,(d.live?'online, ':'')+ago(d.last_seen_s));cell(tr,d.can_approve?'ask, alerts, approve'+(d.skills.length?', '+d.skills.join('/'):''):'ask, alerts'+(d.skills.length?', '+d.skills.join('/'):''));
  var td=document.createElement('td');if(j.can_write){var b=document.createElement('button');b.type='button';b.className='danger';b.textContent='Revoke';b.addEventListener('click',function(){revoke(d.member_id,d.name)});td.appendChild(b)}tr.appendChild(td);tb.appendChild(tr)});
 var ids=list.map(function(d){return d.member_id});
 if(seenIds&&!$('codebox').hidden){var fresh=ids.filter(function(i){return seenIds.indexOf(i)<0});
  if(fresh.length){hideCode();$('mintmsg').textContent='A phone just enrolled.';$('mintmsg').className='ok'}}
 seenIds=ids}
function refresh(){return api('/edge/api/mobile/devices').then(function(j){if(j.ok)render(j)}).catch(function(){})}
$('mint').addEventListener('click',mint);$('cancel').addEventListener('click',hideCode);
$('copy').addEventListener('click',function(){var t=$('manual');t.select();try{document.execCommand('copy');$('mintmsg').textContent='Copied.'}catch(e){}});
refresh();setInterval(refresh,4000);
})();"""

ORIGIN_OK = re.compile(r"^https://[a-z0-9][a-z0-9.-]{0,251}(:[0-9]{1,5})?$")
COOKIE = "nc_edge"
SESSION_TTL_S = 600          # a phone web session is hard-capped at 10 minutes; the app re-proves its device key to renew
CHALLENGE_TTL_S = 60
SESSION_PREFIX = b"netclaw.edge.web-session/v1\x00"     # must equal MobileEnrollment.WEB_SESSION_PREFIX in the Border


def _edge_origin(env, request) -> str:
    """Where this Edge's pages live, for the app: NETCLAW_EDGE_PUBLIC_ORIGIN, else the host the operator is using now. https only."""
    o = (env.get("NETCLAW_EDGE_PUBLIC_ORIGIN") or "").strip().lower().rstrip("/")
    if not o:
        host = (request.headers.get("host") or "").strip().lower()
        o = "https://" + host if host else ""
    return o if ORIGIN_OK.match(o) else ""


def _display_name(env) -> str:
    raw = env.get("NETCLAW_EDGE_SWITCH_NAME") or env.get("NETCLAW_EDGE_HOSTNAME") or "this switch"
    return NAME_OK.sub("", str(raw))[:64].strip() or "this switch"


def _csrf(request):
    origin = request.headers.get("origin")
    if request.headers.get("x-edge-action") != "mobile" or (origin and origin.split("://", 1)[-1] != request.headers.get("host", "")):
        raise PolicyError("csrf", "Request refused: it did not come from the Edge Mobile page.")
    if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
        raise PolicyError("csrf", "Request refused: JSON required.")


def matrix_rows(matrix):
    """Boolean matrix -> list of '0101' strings (compact on the wire, drawn as one SVG path by the page)."""
    return ["".join("1" if c else "0" for c in row) for row in (matrix or [])] or None


def manual_text(payload) -> str:
    """The same content as the QR as ONE line of JSON for the app's manual-entry form."""
    import json
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def mint(env, host_name, edge_origin=""):
    """Ask the Border daemon for one host-login offer. Returns the page's view; the token is in `manual`/`qr` ONLY."""
    status, out = members_api._call(env, "POST", "/n2n/mobile/enrollment/host-login", {"host_name": host_name, **({"edge_origin": edge_origin} if edge_origin else {})})
    if status != 200:
        code = out.get("code") or "daemon_error"
        msg = {"mobile_listener_unavailable": "The Border is not accepting phones yet (its mobile listener is not up).",
               "mobile_endpoint_unavailable": "The Border has no public name or port for phones yet.",
               "mobile_border_required": "This claw is not a Border.",
               "protected_bridge_required": "This Border runs in protected mode; use the protected enrollment flow."
               }.get(code, str(out.get("error") or f"The Border refused ({code}).")[:200])
        raise members_api.MemberError(code, msg, 409 if status in (400, 403, 409) else 503 if status == 503 else 502)
    payload = out.get("payload") or {}
    if not payload.get("enrollment_token"):
        raise members_api.MemberError("enroll_failed", "The Border did not return a code.", 502)
    ttl = max(0, int(((out.get("expires_ms") or 0) - time.time() * 1000) / 1000))
    return {"ok": True, "expires_in_s": ttl or 300, "host_name": payload.get("host_name") or host_name,
            "qr": matrix_rows(out.get("qr_matrix")), "manual": manual_text(payload)}


def devices(env):
    status, listing = members_api._call(env, "GET", "/n2n/members")
    if status != 200:
        raise members_api.MemberError("daemon_error", str(listing.get("error") or "The Border could not list phones.")[:200], 502)
    rows = []
    for m in listing.get("members", []):
        if m.get("node_type") != "edge":
            continue
        priv = m.get("host_login_privilege")
        rows.append({"member_id": m.get("member_id"), "name": m.get("display_name") or str(m.get("member_id") or "").split("/", 1)[-1],
                     "state": m.get("state"), "enrolled_by": m.get("host_login_user"), "privilege": priv,
                     "can_approve": priv is None or priv >= 15, "live": bool(m.get("live", False)),
                     "last_seen_s": m.get("heartbeat_age_s"), "enrolled_at": m.get("enrolled_at"), "skills": m.get("skills") or []})
    return rows


def revoke(env, member_id):
    if not any(d["member_id"] == member_id for d in devices(env)):
        raise members_api.MemberError("not_found", "That phone is not enrolled.", 404)
    status, out = members_api._call(env, "POST", "/n2n/members/remove", {"member_id": member_id})
    if status != 200:
        raise members_api.MemberError("revoke_failed", str(out.get("error") or "The Border could not revoke that phone.")[:200], 502)
    return {"ok": True}


def routes(rt, need):
    """Starlette routes for the Mobile page. `need(request, write=False)` is edge_app_main's session guard (PermissionError / PolicyError)."""
    mints = {}

    def jerr(exc):
        if isinstance(exc, PermissionError):
            return JSONResponse({"ok": False, "code": "auth", "message": "Sign in required"}, status_code=401, headers=SEC)
        if isinstance(exc, PolicyError):
            return JSONResponse({"ok": False, "code": exc.code, "message": exc.message}, status_code=403, headers=SEC)
        return JSONResponse({"ok": False, "code": exc.code, "message": exc.message}, status_code=exc.status, headers=SEC)

    async def page(request):
        try:
            need(request)
        except PermissionError:
            return RedirectResponse("/", status_code=303)
        return HTMLResponse(PAGE, headers=SEC)

    async def js(_):
        return Response(JS, media_type="application/javascript", headers={**SEC, "Cache-Control": "no-cache"})

    async def css(_):
        return Response(CSS, media_type="text/css", headers={**SEC, "Cache-Control": "no-cache"})

    async def api_devices(request):
        try:
            s = need(request)
            rows = await asyncio.to_thread(devices, rt.env)
        except (PermissionError, PolicyError, members_api.MemberError) as e:
            return jerr(e)
        return JSONResponse({"ok": True, "devices": rows, "user": s["user"], "privilege": s["privilege"], "can_write": s["role"] == "approver"}, headers=SEC)

    async def api_token(request):
        try:
            s = need(request, write=True)       # minting an enrollment code is a trust change: privilege 15
            _csrf(request)
            now = time.time()
            recent = [t for t in mints.get(s["id"], []) if now - t < MINT_WINDOW_S]
            if len(recent) >= MAX_MINTS:
                raise members_api.MemberError("rate_limited", "Too many codes created. Wait a few minutes.", 429)
            mints[s["id"]] = recent + [now]
            out = await asyncio.to_thread(mint, rt.env, _display_name(rt.env), _edge_origin(rt.env, request))
            rt.audit.record("mobile.token", "ok", actor=s["user"], session=s["id"])    # never the code
            return JSONResponse(out, headers=SEC)
        except (PermissionError, PolicyError) as e:
            return jerr(e)
        except members_api.MemberError as e:
            try:
                rt.audit.record("mobile.token", "refused", actor=s["user"], session=s["id"], reason=e.code)
            except Exception:    # noqa: BLE001
                pass
            return jerr(e)

    async def api_revoke(request):
        try:
            s = need(request, write=True)
            _csrf(request)
            try:
                body = await request.json()
            except Exception:    # noqa: BLE001
                body = {}
            member_id = body.get("member_id") if isinstance(body, dict) else None
            if not isinstance(member_id, str) or not 0 < len(member_id) <= 256:
                raise members_api.MemberError("bad_request", "member_id required.", 400)
            out = await asyncio.to_thread(revoke, rt.env, member_id)
            for tok in web_sessions.pop(member_id, []):     # a revoked phone loses its Edge web sessions at once
                rt.sessions.end(tok)
            rt.audit.record("mobile.revoke", "ok", actor=s["user"], session=s["id"], member=member_id)
            return JSONResponse(out, headers=SEC)
        except (PermissionError, PolicyError) as e:
            return jerr(e)
        except members_api.MemberError as e:
            return jerr(e)


    # ---- phone web session: the enrolled device key signs a single-use challenge; no switch password again ----
    challenges = {}          # nonce_hex -> (member_id, expires)
    web_sessions = {}        # member_id -> [session tokens]
    ip_hits = {}

    def _src(request):
        return request.client.host if request.client else "?"

    def _throttle(request, limit=30, window=60):
        now = time.time()
        xs = [t for t in ip_hits.get(_src(request), []) if now - t < window]
        if len(xs) >= limit:
            raise members_api.MemberError("rate_limited", "Too many requests. Wait a minute.", 429)
        ip_hits[_src(request)] = xs + [now]

    async def _json(request):
        try:
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 16384:
                    raise members_api.MemberError("bad_request", "Request too large.", 413)
                raw.extend(chunk)
            b = json.loads(raw)
        except members_api.MemberError:
            raise
        except Exception:    # noqa: BLE001
            b = {}
        return b if isinstance(b, dict) else {}

    async def api_session_challenge(request):
        try:
            _throttle(request)
            b = await _json(request)
            mid = b.get("member_id")
            if not isinstance(mid, str) or not 0 < len(mid) <= 256:
                raise members_api.MemberError("bad_request", "member_id required.", 400)
            now = time.time()
            for k in [k for k, v in challenges.items() if v[1] < now]:
                challenges.pop(k, None)
            if len(challenges) > 500:
                raise members_api.MemberError("rate_limited", "Busy. Try again shortly.", 429)
            nonce = secrets.token_hex(32)       # always issued, so the answer does not reveal which members exist
            challenges[nonce] = (mid, now + CHALLENGE_TTL_S)
            return JSONResponse({"ok": True, "nonce": nonce, "expires_in_s": CHALLENGE_TTL_S}, headers=SEC)
        except members_api.MemberError as e:
            return jerr(e)

    async def api_session(request):
        try:
            _throttle(request, limit=20)
            b = await _json(request)
            mid, nonce, sig, scope = b.get("member_id"), b.get("nonce"), b.get("signature"), b.get("scope", "read")
            if not all(isinstance(x, str) for x in (mid, nonce, sig)) or scope not in ("read", "write"):
                raise members_api.MemberError("bad_request", "member_id, nonce, signature required.", 400)
            held = challenges.pop(nonce, None)          # single use, whatever happens next
            if not held or held[0] != mid or held[1] < time.time():
                raise members_api.MemberError("challenge_invalid", "The sign-in challenge expired. Try again.", 403)
            status, out = await asyncio.to_thread(members_api._call, rt.env, "POST", "/n2n/mobile/device-proof",
                                                  {"member_id": mid, "nonce_hex": nonce, "signature_hex": sig})
            if status != 200 or out.get("ok") is not True or out.get("member_id") != mid:
                raise members_api.MemberError("device_refused", "This phone is not an enrolled device of this Border.", 403)
            priv = out.get("host_login_privilege")
            user = str(out.get("host_login_user") or ("phone:" + str(out.get("display_name") or mid)))[:64]
            # write scope only for a phone enrolled with a privilege-15 switch account; everything else is read-only (fail closed)
            write = scope == "write" and isinstance(priv, int) and priv >= 15
            if scope == "write" and not write:
                raise members_api.MemberError("privilege", "This phone was not enrolled with a privilege-15 switch account.", 403)
            role = APPROVER if write else READ_ONLY
            token = rt.sessions.create(user, priv if isinstance(priv, int) else 1, role, _src(request))
            sid = token.rsplit(".", 1)[0]
            rt.sessions._sessions[sid]["until"] = rt.sessions.clock() + SESSION_TTL_S
            web_sessions.setdefault(mid, []).append(token)
            while len(web_sessions[mid]) > 8:
                rt.sessions.end(web_sessions[mid].pop(0))
            rt.audit.record("mobile.session", "ok", actor=user, session=sid, member=mid, scope="write" if write else "read")
            return JSONResponse({"ok": True, "cookie_name": COOKIE, "cookie_value": token, "expires_in_s": SESSION_TTL_S,
                                 "user": user, "privilege": priv, "scope": "write" if write else "read"}, headers=SEC)
        except members_api.MemberError as e:
            return jerr(e)

    async def api_catclaw(request):
        """One read-only bundle for the app's CatClaw header and lists: verdict, findings, cards (the verdict's checks)."""
        try:
            need(request)
        except (PermissionError, PolicyError) as e:
            return jerr(e)
        def build():
            import catclaw_health
            try:
                import json
                v = json.loads(catclaw_health.health_path(rt.env).read_text())
            except Exception:    # noqa: BLE001
                v = {}
            try:
                import findings
                f = findings.all_findings(rt)
            except Exception:    # noqa: BLE001
                f = []
            return {"ok": True, "verdict": {"status": v.get("status"), "reason": v.get("reason"), "updated_at": v.get("updated_at"),
                                            "name": v.get("name"), "checks": v.get("checks") or [], "gauges": v.get("gauges") or {}},
                    "findings": f}
        return JSONResponse(await asyncio.to_thread(build), headers=SEC)

    return [Route("/edge/mobile", page), Route("/edge/mobile/mobile.js", js), Route("/edge/mobile/mobile.css", css),
            Route("/edge/api/mobile/devices", api_devices), Route("/edge/api/mobile/token", api_token, methods=["POST"]),
            Route("/edge/api/mobile/revoke", api_revoke, methods=["POST"]),
            Route("/edge/api/mobile/session/challenge", api_session_challenge, methods=["POST"]),
            Route("/edge/api/mobile/session", api_session, methods=["POST"]), Route("/edge/api/mobile/catclaw", api_catclaw)]


def host_login_checker():
    """Checker factory for the Border daemon (NETCLAW_EDGE_HOST_LOGIN_CHECKER=mobile_enroll:host_login_checker): returns
    checker(username, password) -> privilege | None using the same backend as the Edge sign-in (local SSH, TACACS+, RADIUS).
    Read-only: a login test only. Raises when the switch/AAA is unreachable (the Border then fails closed)."""
    from auth import ParamikoChecker
    from auth_backends import make_checker
    env = os.environ
    return make_checker(env, env.get("C9K_HOST", ""), lambda: ParamikoChecker(env.get("C9K_HOST", "")))

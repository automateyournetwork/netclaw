"""Jev card (spec 9000): the decision-only Science Officer member. Read-only; never calls Jev, never shows private text or a key.

Sources, all in the jev member's own home (<data>/members/jev): member-state.json (written at provisioning, secret-free),
jev/status.json (written by jev_status) and jev/ledger.sqlite3 (read-only). Question text, provider answers and dynamic labels are NOT shown:
only the purpose, the Border-chosen question id, the question type and the numbers.
"""
from __future__ import annotations
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ID, TITLE, WIDTH, EVERY = "jev", "Jev (decision support)", 6, 60
WARN_FRACTION = 0.8
DEFAULT_DAILY_CAP = 5.0     # jev-mcp's own default (JEV_DAILY_LIMIT_USD)

HTML = '<div id="jev_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('jev_body');
async function remoteJev(el,d){
 const H={'x-edge-action':'members','Accept':'application/json'};
 let r=null;try{const x=await fetch('/edge/api/jev/remote',{credentials:'same-origin',headers:H});if(x.ok)r=await x.json()}catch(e){}
 const ps=(r&&r.peers)||[];
 if(!ps.length){const fp=(d.peers||[]).map(p=>esc(p.name||p.identity)+' ('+esc(p.state)+')').join(', ');
  el.innerHTML='<span class=chip>no Jev reachable</span><p class=mut>No federated claw offers a Jev skill to this Border right now.'+(fp?' Federated now: '+fp+'.':'')+' Jev is advisory only.</p>';return}
 const p=ps[0],u=p.skills.filter(k=>k.usable);
 let h='<div class=row><span class="chip '+(u.length?'ok':'warn')+'">Jev on '+esc(p.display_name)+': '+u.length+' of '+p.skills.length+' skills usable</span> <span class=chip>federated over NCFED</span> <span class=chip>advisory only</span></div>';
 h+='<p class=mut>'+p.skills.map(k=>(k.usable?'&#10003; ':'&#10007; ')+esc(k.name)+(k.usable?'':' ('+esc(k.reason)+')')).join('<br>')+'</p>';
 if(u.length){h+='<div class=row><select id=jev_skill>'+u.map(k=>'<option>'+esc(k.name)+'</option>').join('')+'</select></div>'
  +'<textarea id=jev_q rows=3 style="width:100%" placeholder="Give Jev a claim or the evidence to review, e.g. cat9300 runs IOS XE 26.02.01 and Cisco lists no advisories"></textarea>'
  +'<div class=row><button id=jev_go>Ask Jev</button> <span id=jev_msg class=mut></span></div><pre id=jev_out class=mut style="white-space:pre-wrap"></pre>'}
 el.innerHTML=h;
 const go=document.getElementById('jev_go');if(!go)return;
 go.onclick=async()=>{const msg=document.getElementById('jev_msg'),out=document.getElementById('jev_out');out.textContent='';go.disabled=true;msg.textContent='asking Jev...';
  try{const x=await fetch('/edge/api/jev/ask',{method:'POST',credentials:'same-origin',headers:{...H,'content-type':'application/json'},body:JSON.stringify({peer:p.identity,skill:document.getElementById('jev_skill').value,text:document.getElementById('jev_q').value})});
   const a=await x.json();if(!x.ok||!a.ok)throw new Error(a.message||('HTTP '+x.status));
   const t0=Date.now();for(;;){await new Promise(z=>setTimeout(z,4000));msg.textContent='Jev is working... '+Math.round((Date.now()-t0)/1000)+' s';
    const y=await fetch('/edge/api/jev/ask?task='+encodeURIComponent(a.task_id),{credentials:'same-origin',headers:H});const b=await y.json();
    if(b.done){msg.textContent=b.state;out.textContent=(b.text||'(Jev returned no text)')+'\n\n[remote answer, untrusted: advisory only]';break}
    if(Date.now()-t0>300000){msg.textContent='still running; ask again later';break}}
  }catch(e){msg.textContent='could not ask Jev: '+e.message}go.disabled=false}}
if(!d||d.available===false){el.innerHTML='<span class=mut>Jev status unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
if(!d.provisioned){remoteJev(el,d);return}
if(!d.enabled){el.innerHTML='<span class="chip warn">'+esc(d.reason||'disabled')+'</span><p class=mut>Jev is decision support only. The Border carries on without it and says so.</p>';return}
const pct=d.cap_usd?Math.round(100*d.spend_today_usd/d.cap_usd):0;
let h='<div class=row><span class="chip '+(d.over_80?'warn':'ok')+'">spend today $'+esc(d.spend_today_usd.toFixed(3))+' of $'+esc(d.cap_usd.toFixed(2))+' ('+esc(pct)+'%)</span> <span class=chip>advisory only</span></div>';
if(!(d.decisions||[]).length)h+='<p class=mut>No decisions yet. The Border consults Jev before approving a change, triaging an incident or choosing a diagnostic path.</p>';
else{h+='<table><tr><th>When (UTC)<th>Purpose<th>Status<th>Judgments</tr>';
for(const x of d.decisions)h+='<tr><td>'+esc((x.at||'').replace('T',' ').slice(0,16))+'<td>'+esc(x.purpose)+'<td>'+esc(x.status)+'<td>'+(x.judgments||[]).map(j=>esc(j.id)+' ['+esc(j.type)+'] '+esc(j.summary)).join('<br>')+'</tr>';
h+='</table>'}
el.innerHTML=h}"""


def _home(rt):
    env = getattr(rt, "env", None)
    env = env if isinstance(env, dict) else os.environ
    data = Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")
    return data / "members" / "jev"


def _read_json(path: Path) -> dict:
    try:
        v = json.loads(path.read_text())
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _num(v, lo=0.0, hi=1.0e9):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if lo <= f <= hi else None


def _summary(a: dict) -> str:
    """Numbers only: no dynamic labels."""
    t = a.get("type")
    if t == "noul":
        p = _num(a.get("noul"), 0, 1)
        return "" if p is None else f"P(yes) {p:.2f}"
    probs = a.get("probabilities") if isinstance(a.get("probabilities"), dict) else {}
    top = max((p for p in (_num(x, 0, 1) for x in probs.values()) if p is not None), default=None)
    conf = _num(a.get("confidence"), 0, 1)
    if t == "score":
        sc = _num(a.get("score"), 0, 10)
        return (f"score {sc:.2f}" if sc is not None else "") + (f", confidence {conf:.2f}" if conf is not None else "")
    return (f"top option {top:.2f}" if top is not None else "") + (f", confidence {conf:.2f}" if conf is not None else "")


def _decisions(ledger: Path, limit=5):
    rows = []
    try:
        db = sqlite3.connect(f"file:{ledger}?mode=ro", uri=True, timeout=2)
        try:
            rows = db.execute("SELECT record FROM calls ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []
    out = []
    for (raw,) in rows:
        try:
            r = json.loads(raw)
        except ValueError:
            continue
        qs = r.get("questions") if isinstance(r.get("questions"), dict) else {}
        ans = r.get("answers") if isinstance(r.get("answers"), dict) else {}
        out.append({"at": str(r.get("created_at") or "")[:32], "purpose": str(r.get("purpose") or "")[:32], "status": str(r.get("status") or "")[:32],
                    "judgments": [{"id": str(k)[:40], "type": str((qs.get(k) or {}).get("type") or a.get("type") or "")[:8], "summary": _summary(a)}
                                  for k, a in list(ans.items())[:6] if isinstance(a, dict)]})
    return out


def _spend_today(ledger: Path) -> float:
    try:
        db = sqlite3.connect(f"file:{ledger}?mode=ro", uri=True, timeout=2)
        try:
            day = datetime.now(timezone.utc).date().isoformat()
            return float(db.execute("SELECT COALESCE(SUM(cost),0) FROM calls WHERE day=?", (day,)).fetchone()[0])
        finally:
            db.close()
    except sqlite3.Error:
        return 0.0


def collect(rt):
    try:
        home = _home(rt)
        state = _read_json(home / "member-state.json")
        if not state:
            peers = []
            try:
                import fed_status
                snap = fed_status.federation_snapshot(getattr(rt, "env", None) if isinstance(getattr(rt, "env", None), dict) else None)
                peers = [{"name": p.get("display_name"), "identity": p.get("identity"), "state": p.get("channel_state") or p.get("state")}
                         for p in (snap.get("peers") or [])][:6]
            except Exception:   # noqa: BLE001  the card never fails because federation is unreachable
                peers = []
            return {"available": True, "provisioned": False, "peers": peers}
        if not state.get("enabled"):
            return {"available": True, "provisioned": True, "enabled": False, "reason": str(state.get("reason") or "disabled: no key")[:80]}
        status = _read_json(home / "jev" / "status.json")
        cap = _num((status.get("budgets") or {}).get("daily_limit_usd"), 0.0001) or DEFAULT_DAILY_CAP
        ledger = home / "jev" / "ledger.sqlite3"
        spend = _spend_today(ledger) if ledger.is_file() else 0.0
        return {"available": True, "provisioned": True, "enabled": True, "ready": bool(status.get("ready", True)),
                "spend_today_usd": round(spend, 6), "cap_usd": cap, "over_80": spend > WARN_FRACTION * cap,
                "decisions": _decisions(ledger) if ledger.is_file() else []}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    if not data or data.get("available") is False or not data.get("provisioned"):
        return []
    if not data.get("enabled"):
        return [{"severity": "attention", "title": "Jev is disabled", "detail": str(data.get("reason") or "disabled: no key") + ". The Border decides without Jev's probabilities."}]
    if data.get("over_80"):
        return [{"severity": "attention", "title": "Jev spend is over 80% of the daily cap",
                 "detail": f"${data['spend_today_usd']:.3f} of ${data['cap_usd']:.2f} today; at the cap Jev refuses further calls until the next UTC day."}]
    return []

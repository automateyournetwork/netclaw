"""Latency test card (Episode 22 'How Fast Is a Cat?'): PROPOSES the fixed latency test; an approver approves and applies it in Pending changes.

collect() never touches the switch: it only reads the last saved result file under <data>/latency. The test itself is the change type 'latency'
(change_engine.propose_latency / _apply_latency): one empty test interface, switched off and on 30 times, removed again, timed on the Border's
own monotonic clock."""
from __future__ import annotations
import json
import os
from pathlib import Path

ID, TITLE, WIDTH, EVERY = "latency", "Latency test (how fast is CatClaw?)", 12, 60
SECTION = "change"

HTML = '<div id="latency_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('latency_body');
const P=(a,b)=>fetch('/edge/api/change/'+a,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());
if(!d||d.available===false){el.innerHTML='<span class=mut>unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
let h='<p>One empty test interface (<b>'+esc(d.interface)+'</b>, no address, no neighbours) is switched off and on '+esc(d.repeats)+' times: '+esc(d.repeats*2)+' switchings, about '+esc(d.minutes)+' minutes, one command at a time in one open SSH session, then it is removed. For each switching CatClaw notes, on its own clock, when the command was sent and when the switch\'s link message was heard. It never writes the startup configuration.</p>';
h+='<div class=row><button id=lat_go>Propose latency test</button> <span id=lat_msg class=mut></span></div>';
const r=d.last;
if(r){h+='<h3>Last result</h3><p><b>'+esc(r.summary||'')+'</b></p>'+(r.note?'<p class=mut>'+esc(r.note)+'</p>':'')+(r.cleanup?'<p>'+esc(r.cleanup)+'</p>':'')+(r.raw_file?'<p class=mut>All raw values: '+esc(r.raw_file)+' (on the Border)</p>':'')}
else h+='<p class=mut>No latency test has been run yet.</p>';
el.innerHTML=h;
document.getElementById('lat_go').onclick=async()=>{
 if(!confirm('Propose the latency test? It is created, switched off and on '+d.repeats+' times, and removed again. An approver must still approve and apply it.'))return;
 const r=await P('latency_propose',{});
 document.getElementById('lat_msg').textContent=r.ok?'Proposed '+r.change.id+'. Approve and apply it in Pending changes.':(r.message||r.code||'refused');if(r.ok){if(typeof pendChg==='function')pendChg(r.change);if(typeof state==='function')state()}}
}"""

CHAT_HINT = ("Latency test: the fixed change type 'latency' (propose from the Latency card, a human approves and applies it): one empty test interface, "
             "30 off/on cycles, timed on the Border's monotonic clock; results are saved under <data>/latency. Read-only API: /edge/api/ext/latency.")


def collect(rt):
    try:
        d = Path(os.environ.get("NETCLAW_EDGE_DATA") or "/var/lib/netclaw") / "latency"
        last = None
        files = sorted(d.glob("latency-*.json"), key=lambda f: f.stat().st_mtime) if d.is_dir() else []
        if files:
            j = json.loads(files[-1].read_text())
            last = {**(j.get("summary") or {}), "raw_file": str(files[-1])}
        eng = rt.engine
        return {"available": True, "interface": "Loopback210", "repeats": eng.LAT_REPEATS, "minutes": eng.latency_minutes(), "last": last}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    return []

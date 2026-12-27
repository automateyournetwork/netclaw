"""Packet capture card (spec 9000, T100): stored pcaps, a Capture PROPOSAL form, Analyze (Packet Buddy/tshark) and delete.
The form only PROPOSES through the change API; a signed-in approver approves and applies it from the Pending changes list."""
from __future__ import annotations
import re

ID, TITLE, WIDTH, EVERY = "pcap", "Packet capture", 6, 60

HTML = ('<div id="pcap_body" class=mut>Loading...</div>')

JS = r"""d => {
const el=document.getElementById('pcap_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>Capture unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const P=(a,b)=>fetch('/edge/api/change/'+a,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());
const u=d.usage,mb=n=>(n/1048576).toFixed(1);
let h='';
for(const r of (d.results||[]).slice().reverse().slice(0,2)){h+='<div class=card-result style="border-left:3px solid #3fb950;padding:.3rem .6rem;margin:.3rem 0"><p><b>'+esc(r.summary||'')+'</b></p>'+(r.note?'<p class=mut>'+esc(r.note)+'</p>':'')+(r.cleanup?'<p class="'+(r.capture_point_gone===false||r.file_gone===false?'bad':'mut')+'">'+esc(r.cleanup)+'</p>':'')+(r.decoded_by_switch?'<details><summary class=mut>Decoded by the switch</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'+esc(r.decoded_by_switch)+'</pre>'+(r.decoded_detail?'<p class=mut>First packets in detail, decoded by the switch</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'+esc(r.decoded_detail)+'</pre>':'')+'</details>':'')+'</div>'}
if(d.mode!='switch')h+='<p class=mut>Stored '+esc(u.count)+'/'+esc(u.keep_max)+' &middot; '+esc(mb(u.bytes))+'/'+esc(mb(u.total_max_bytes))+' MB &middot; files stay on this Border</p>';
if(d.running&&d.running.length)h+='<p><span class="chip bad">running</span> '+d.running.map(esc).join(', ')+'</p>';
if(d.mode=='switch'){if(!(d.results||[]).length)h+='<p class=mut>No capture has been run yet. A capture is read on the switch; nothing is stored on this Border.</p>'}
else if(d.pcaps.length){h+='<table><tr><th>File<th class=num>MB<th class=num>Age (min)<th></tr>';
for(const f of d.pcaps)h+='<tr><td>'+esc(f.name)+'<td class=num>'+esc(mb(f.size))+'<td class=num>'+esc(Math.round(f.age_s/60))+'<td><button data-pa=analyze data-n="'+esc(f.name)+'">Analyze</button> <button data-pa=delete data-n="'+esc(f.name)+'">Delete</button></tr>';h+='</table>'}
else h+='<p class=mut>No stored captures.</p>';
h+='<h3>Capture (proposal)</h3><div class=row><input id=pcap_if placeholder="GigabitEthernet1/0/5" size=30> <input id=pcap_src placeholder="src ip/prefix" size=14> <input id=pcap_dst placeholder="dst ip/prefix" size=14> <select id=pcap_proto><option>any<option>tcp<option>udp<option>icmp<option value=89>ospf (89)</select> <label class=mut title="Capturing on the Border&#39;s own AppGigabitEthernet port is refused unless you tick this. A narrow filter is still required."><input type=checkbox id=pcap_own> this is CatClaw&#39;s own port, I understand</label> <input id=pcap_dur type=number min=1 max='+esc(d.caps.duration_max)+' value='+esc(d.caps.duration_default)+' size=3 title="seconds"> <button id=pcap_go>Propose</button></div><p class=mut>A source or destination filter is mandatory (max '+esc(d.caps.duration_max)+' s, '+esc(d.caps.packets_max)+' packets). Approve it in Pending changes.</p><div id=pcap_msg></div><div id=pcap_out></div>';
el.innerHTML=h;
const msg=t=>{document.getElementById('pcap_msg').textContent=t};
document.getElementById('pcap_go').onclick=async()=>{const g=i=>document.getElementById(i).value;
 const r=await P('capture_propose',{interface:g('pcap_if'),src:g('pcap_src'),dst:g('pcap_dst'),protocol:g('pcap_proto'),duration:+g('pcap_dur'),allow_own_interface:document.getElementById('pcap_own').checked});
 msg(r.ok?'Proposed '+r.change.id+'. Approve and apply it in Pending changes.':(r.message||r.code||'refused'));if(r.ok){if(typeof pendChg==='function')pendChg(r.change);if(typeof state==='function')state()}};
el.querySelectorAll('button[data-pa]').forEach(b=>b.onclick=async()=>{const n=b.dataset.n;
 if(b.dataset.pa==='delete'){const r=await P('capture_delete',{name:n});msg(r.ok?'Deleted '+n:(r.message||r.code));return}
 document.getElementById('pcap_out').textContent='Analysing...';const r=await P('capture_analyze',{name:n});
 if(!r.ok){document.getElementById('pcap_out').textContent=r.message||r.code;return}
 const a=r.analysis;let o=(a.summary?'<p><b>'+esc(a.summary)+'</b></p>':'')+'<h3>'+esc(n)+' ('+esc(a.packets)+' packets)</h3><p class=mut>TCP retransmissions '+esc(a.tcp.retransmissions)+', resets '+esc(a.tcp.resets)+', zero-window '+esc(a.tcp.zero_window)+'</p>';
 o+='<h3>Protocols</h3><pre>'+a.protocol_hierarchy.map(x=>' '.repeat(x.depth*2)+esc(x.proto)+' '+esc(x.frames)).join('\n')+'</pre>';
 o+='<h3>Top conversations</h3><table>'+a.top_conversations.map(c=>'<tr><td>'+esc(c.a)+'<td>'+esc(c.b)+'<td class=num>'+esc(c.frames)).join('')+'</table>';
 if(a.dns_failures.length)o+='<h3>DNS failures</h3>'+a.dns_failures.map(x=>esc(x.query)+' rcode '+esc(x.rcode)+' x'+esc(x.count)).join('<br>');
 if(a.tls_alerts.length)o+='<h3>TLS alerts</h3>'+a.tls_alerts.map(x=>'alert '+esc(x.alert)+' x'+esc(x.count)).join('<br>');
 if(a.dscp.length)o+='<h3>DSCP</h3>'+a.dscp.map(x=>'DSCP '+esc(x.dscp)+': '+esc(x.packets)).join(', ');
 document.getElementById('pcap_out').innerHTML=o});
}"""


def collect(rt):
    try:
        mgr = rt.engine.capmgr()
        st = mgr.status()
        running = [a["name"] for a in st["active"]]
        try:   # a capture left running on the switch (ours are named nc<8 hex>)
            out = rt.device().t.run("show monitor capture")
            for blk in re.split(r"(?=Status Information for Capture)", out or ""):
                m = re.search(r"Capture\s+(nc[0-9a-f]{8})", blk)
                if m and re.search(r"Status\s*:\s*Active", blk, re.I) and m.group(1) not in running:
                    running.append(m.group(1))
        except Exception:   # noqa: BLE001
            pass
        return {"available": True, "mode": mgr.mode, "results": st.get("results", []), "pcaps": st["pcaps"], "usage": st["usage"], "caps": st["caps"], "running": running,
                "stale": [a["name"] for a in st["active"] if a["age_s"] > a["duration"] + 60]}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False:
        return out
    u = data["usage"]
    if u["count"] >= u["keep_max"] or u["bytes"] >= 0.8 * u["total_max_bytes"]:
        out.append({"severity": "info", "title": "Packet capture store is near its cap",
                    "detail": f"{u['count']}/{u['keep_max']} files, {u['bytes'] // 1048576} MB; delete finished captures."})
    for n in data.get("running") or []:
        out.append({"severity": "high", "title": f"Capture {n} is still running",
                    "detail": "It should have stopped on its own; check the Pending changes list or run 'no monitor capture' on the switch."})
    return out


CHAT_HINT = ("Packet capture: capture_propose proposes a filtered EPC capture (a human approves on /edge); capture_status lists stored "
             "pcaps; capture_analyze summarises one with Packet Buddy. Pcaps never leave the Border.")

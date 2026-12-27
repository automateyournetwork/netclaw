"""Diagnostics card (spec 9000): ping / traceroute / lookup form with a run history, TDR cable-test PROPOSALS for copper ports,
optics (DOM) with a low-light warning, and per-port error counters ranked.

Rules: collect() NEVER runs a disruptive command and never sends probes. It reads the in-memory history, the stored TDR results and cheap
`show` output cached for 60 s, so the dashboard cannot hammer the switch. The form buttons call the authenticated /edge/api/diag/* routes
(read-only probes) and /edge/api/change/tdr_propose (a PROPOSAL only: an approver approves and applies it in Pending changes).
"""
from __future__ import annotations
import re, time
import diag

ID, TITLE, WIDTH, EVERY = "diag", "Diagnostics", 12, 20

HTML = '<div id="diag_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('diag_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>Diagnostics unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const P=(u,b)=>fetch(u,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());
if(!el.dataset.built){el.dataset.built=1;
 el.innerHTML='<div class=row><input id=diag_t placeholder="8.8.8.8 or host" size=22> <input id=diag_v placeholder="vrf (optional)" size=12> <button data-dg=ping>Ping</button> <button data-dg=trace>Traceroute</button> <button data-dg=lookup>Lookup</button></div><div id=diag_msg class=mut></div><div id=diag_out></div><div id=diag_dyn></div>';
 const run=async k=>{const t=document.getElementById('diag_t').value.trim(),v=document.getElementById('diag_v').value.trim();const o=document.getElementById('diag_out'),m=document.getElementById('diag_msg');
  if(!t){m.textContent='Give a target IP or hostname.';return}
  m.textContent='Running '+k+'...';o.innerHTML='';
  const r=await P('/edge/api/diag/'+k,{target:t,vrf:v||undefined});
  if(!r.ok){m.textContent=r.message||r.code||'refused';return}
  m.textContent='';const x=r.result,p=x.parsed;let h='';
  if(k==='ping'){h=p?'<p><b>'+esc(p.received)+'/'+esc(p.sent)+'</b> replies, loss '+esc(p.loss_pct)+'%'+(p.avg_ms!=null?', min/avg/max '+esc(p.min_ms)+'/'+esc(p.avg_ms)+'/'+esc(p.max_ms)+' ms':'')+' <span class=mut>'+esc(p.pattern)+'</span></p>':'<pre>'+esc(x.raw)+'</pre>'}
  else if(k==='trace'){h=p?'<table><tr><th class=num>Hop<th>Address<th>ms</tr>'+p.hops.map(q=>'<tr><td class=num>'+esc(q.hop)+'<td>'+esc(q.addrs.join(', ')||'*')+(q.flags.length?' '+esc(q.flags.join(' ')):'')+'<td>'+esc(q.rtt_ms.join(' / ')||'-')).join('')+'</table>'+(p.reached?'<p class=mut>Reached the target.</p>':p.silent_from?'<p><span class="chip bad">no replies from hop '+esc(p.silent_from)+'</span></p>':''):'<pre>'+esc(x.raw)+'</pre>'}
  else{for(const s of ['route','cef','neighbor','mac']){if(!x[s])continue;h+='<h3>'+esc(s)+'</h3><pre>'+esc(x[s].raw||'')+'</pre>'}}
  o.innerHTML=h;if(typeof loadExt==='function')loadExt(true)};
 el.querySelectorAll('button[data-dg]').forEach(b=>b.onclick=()=>run(b.dataset.dg));
}
const dyn=document.getElementById('diag_dyn');let h='';
h+='<h3>Recent runs</h3>';
if(d.history.length){h+='<table><tr><th>When<th>Kind<th>Target<th class=num>Loss %<th>min / avg / max ms<th>Result</tr>'+d.history.map(e=>'<tr><td>'+esc(new Date(e.at*1000).toLocaleTimeString())+'<td>'+esc(e.kind)+'<td>'+esc(e.target)+(e.vrf?' <span class=mut>vrf '+esc(e.vrf)+'</span>':'')+'<td class=num>'+(e.loss_pct!=null?esc(e.loss_pct):'')+'<td>'+(e.kind==='ping'&&e.avg_ms!=null?esc(e.min_ms)+' / '+esc(e.avg_ms)+' / '+esc(e.max_ms):'')+'<td>'+(e.kind==='trace'?esc((e.hops||[]).map(q=>q.addr+(q.ms!=null?' '+q.ms+'ms':'')).join(' > ')):(e.ok?'ok':'<span class="chip bad">no reply</span>'))).join('')+'</table>'}
else h+='<p class=mut>No diagnostics run yet.</p>';
const T=d.tdr;h+='<h3>Cable test (TDR)</h3>';
if(T.error)h+='<p class=mut>'+esc(T.error)+'</p>';
else{h+='<p class=mut>A TDR test <b>can drop the link for up to ~10 seconds</b>. It is a proposal: an approver approves and applies it in Pending changes. Copper ports only.</p>';
 if(!T.ports.length)h+='<p class=mut>No copper ports found.</p>';
 else{h+='<table><tr><th>Port<th>Status<th>Speed<th>Last TDR<th></tr>'+T.ports.map(p=>{const r=p.last&&p.last.result;
  const res=r?(r.pairs.length?r.pairs.map(q=>esc(q.pair)+': '+(/^(open|short)$/.test(q.status_norm)?'<span class="chip bad">'+esc(q.status)+'</span>':esc(q.status))+(q.length_m!=null?' '+esc(q.length_m)+'&plusmn;'+esc(q.tolerance_m==null?'?':q.tolerance_m)+' m':'')).join('<br>'):esc(r.state)):'<span class=mut>never</span>';
  return '<tr><td>'+esc(p.interface)+(p.uplink?' <span class=mut>uplink</span>':'')+'<td>'+esc(p.status)+'<td>'+esc(p.speed)+'<td>'+res+'<td>'+(p.pending?'<span class=mut>proposed '+esc(p.pending)+'</span>':'<button data-tdr="'+esc(p.interface)+'">Propose TDR</button>')}).join('')+'</table>'}}
const O=d.optics;h+='<h3>Optics (DOM)</h3>';
if(O.error)h+='<p class=mut>'+esc(O.error)+'</p>';
else if(!O.ports.length)h+='<p class=mut>No transceivers reporting DOM.</p>';
else h+='<table><tr><th>Port<th class=num>Temp C<th class=num>Tx dBm<th class=num>Rx dBm<th></tr>'+O.ports.map(p=>'<tr><td>'+esc(p.port)+'<td class=num>'+esc(p.temp_c==null?'':p.temp_c)+'<td class=num>'+esc(p.tx_dbm==null?'':p.tx_dbm)+'<td class=num>'+esc(p.rx_dbm==null?'':p.rx_dbm)+'<td>'+(p.low_light?'<span class="chip bad">low light</span> '+esc(p.warnings.join('; ')):'')).join('')+'</table>';
const E=d.errors;h+='<h3>Port errors (worst first)</h3>';
if(E.error)h+='<p class=mut>'+esc(E.error)+'</p>';
else if(!E.ports.length)h+='<p class=mut>No port reports CRC, alignment or receive errors (from show interfaces counters errors). A port can still show a total input-error count on the Interface counters card; that total has its own breakdown there.</p>';
else h+='<table><tr><th>Port<th class=num>FCS<th class=num>Align<th class=num>Rcv<th class=num>Xmit<th class=num>Runts<th class=num>Late col<th></tr>'+E.ports.map(p=>'<tr><td>'+esc(p.port)+'<td class=num>'+esc(p.fcs_err||0)+'<td class=num>'+esc(p.align_err||0)+'<td class=num>'+esc(p.rcv_err||0)+'<td class=num>'+esc(p.xmit_err||0)+'<td class=num>'+esc(p.runts||0)+'<td class=num>'+esc(p.late_col||0)+'<td>'+(p.rising?'<span class="chip bad">rising +'+esc(p.delta_input)+'</span>':'')).join('')+'</table>';
dyn.innerHTML=h;
dyn.querySelectorAll('button[data-tdr]').forEach(b=>b.onclick=async()=>{const i=b.dataset.tdr;
 if(!confirm('A TDR test on '+i+' may drop the link for up to ~10 seconds. Propose it for approval?'))return;
 const r=await P('/edge/api/change/tdr_propose',{interface:i,reason:'requested from the Diagnostics card'});
 document.getElementById('diag_msg').textContent=r.ok?'Proposed '+r.change.id+'. Approve and apply it in Pending changes.':(r.message||r.code||'refused');if(r.ok){if(typeof pendChg==='function')pendChg(r.change);if(typeof state==='function')state()}});
}"""

_TOP_ERRORS = 10


def _gateway(svc):
    at, ip = getattr(svc, "_gw", (0.0, None))
    if time.time() - at < 300:
        return ip
    ip = None
    try:
        text, _ = svc.show_cached("show ip route 0.0.0.0", 300)
        m = re.search(r"^\s*\*\s+((?:\d{1,3}\.){3}\d{1,3})", text, re.M)
        ip = m.group(1) if m else None
    except Exception:   # noqa: BLE001
        pass
    svc._gw = (time.time(), ip)
    return ip


def collect(rt):
    try:
        svc = diag.service(rt)
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}
    out = {"available": True, "history": svc.history_list(), "gateway": None}
    errs = 0
    # ---- TDR: copper ports + the stored last result (never runs a test) ----
    try:
        text, _ = svc.show_cached("show interfaces status", diag.CARD_CACHE_S)
        rows = diag.parse_interfaces_status(text) or []
        last = rt.engine.tdr_results()
        pending = {}
        for p in getattr(rt.engine, "_p", {}).values():
            if p.get("kind") == "tdr" and p["state"] in ("proposed", "approved"):
                pending[p["tdr"]["interface"]] = p["id"]
        ports = []
        for r in rows:
            if not r["copper"]:
                continue
            try:
                iface, _f = diag.tdr_interface(r["interface"])
            except Exception:   # noqa: BLE001
                continue
            ports.append({"interface": iface, "status": r["status"], "speed": r["speed"], "uplink": r["uplink"],
                          "last": last.get(iface), "pending": pending.get(iface)})
        out["tdr"] = {"ports": ports[:96]}
    except Exception as exc:   # noqa: BLE001
        errs += 1
        out["tdr"] = {"ports": [], "error": f"could not read ports ({type(exc).__name__})"}
    # ---- optics ----
    try:
        text, _ = svc.show_cached("show interfaces transceiver detail", diag.CARD_CACHE_S)
        parsed = diag.parse_transceiver(text)
        ports = []
        for p in (parsed or {"ports": {}})["ports"].values():
            w = diag.optics_warnings(p)
            ports.append({"port": p["port"], "temp_c": p.get("temp_c"), "tx_dbm": p.get("tx_dbm"), "rx_dbm": p.get("rx_dbm"),
                          "warnings": w, "low_light": bool(w)})
        out["optics"] = {"ports": ports[:48]}
    except Exception as exc:   # noqa: BLE001
        errs += 1
        out["optics"] = {"ports": [], "error": f"could not read optics ({type(exc).__name__})"}
    # ---- error counters ----
    try:
        text, fresh = svc.show_cached("show interfaces counters errors", diag.CARD_CACHE_S)
        parsed = diag.parse_counters_errors(text)
        ranked = svc.errors_with_delta(parsed, fresh) if parsed else []
        out["errors"] = {"ports": [p for p in ranked if p["score"] or p["rising"]][:_TOP_ERRORS]}
    except Exception as exc:   # noqa: BLE001
        errs += 1
        out["errors"] = {"ports": [], "error": f"could not read counters ({type(exc).__name__})"}
    out["gateway"] = _gateway(svc)
    if errs == 3 and not out["history"]:
        return {"available": False, "error": "the switch could not be read"}
    return out


def ISSUES(data):
    out = []
    if not data or data.get("available") is False:
        return out
    for p in (data.get("tdr") or {}).get("ports") or []:
        r = ((p.get("last") or {}).get("result")) or {}
        bad = [q for q in r.get("pairs") or [] if q.get("status_norm") in ("open", "short")]
        if bad:
            out.append({"severity": "high", "title": f"TDR: {p['interface']} cable fault ({', '.join(sorted({q['status'] for q in bad}))})",
                        "detail": "Pairs " + ", ".join(f"{q['pair']} {q['status']}" + (f" at ~{q['length_m']} m" if q.get("length_m") is not None else "") for q in bad)
                                  + ". Check the cable and patching."})
        elif r.get("verdict") == "mismatch":
            out.append({"severity": "attention", "title": f"TDR: {p['interface']} impedance mismatch", "detail": "Poor cable or connector quality."})
    for p in (data.get("optics") or {}).get("ports") or []:
        if p.get("low_light"):
            out.append({"severity": "high", "title": f"Optic {p['port']} low light", "detail": "; ".join(p.get("warnings") or [])[:200]})
    for p in (data.get("errors") or {}).get("ports") or []:
        if p.get("rising"):
            out.append({"severity": "high" if (p.get("delta_input") or 0) >= 100 else "attention",
                        "title": f"Port {p['port']} input errors rising (+{p['delta_input']})",
                        "detail": f"FCS {p.get('fcs_err', 0)}, alignment {p.get('align_err', 0)}, Rcv {p.get('rcv_err', 0)}, runts {p.get('runts', 0)}."})
    gw = data.get("gateway")
    if gw:
        now = time.time()
        recent = [e for e in data.get("history") or [] if e.get("kind") == "ping" and e.get("target") == gw and now - e.get("at", 0) < 1800]
        if recent and (recent[0].get("loss_pct") or 0) > 20:     # history is newest first
            out.append({"severity": "high", "title": f"Ping loss to the gateway {gw}: {recent[0]['loss_pct']}%",
                        "detail": "Latest ping from the switch to its default gateway lost more than 20%. Trace to find where it starts."})
    return out


CHAT_HINT = ("Diagnostics: diag_ping / diag_trace (from the switch, optional vrf), diag_lookup (route, CEF, ARP, MAC for one IP), diag_optics "
             "(DOM, low light) and diag_errors (ranked port counters) are read-only. Ping the gateway before blaming the WAN. "
             "tdr_propose only when a copper link shows errors or flaps: it can drop the link ~10 s and an approver must approve it.")

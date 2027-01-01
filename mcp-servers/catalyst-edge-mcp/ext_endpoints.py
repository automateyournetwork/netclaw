"""Endpoint explorer card for /edge (spec 9002): searchable MAC, ARP and IPv6-neighbour tables joined into endpoints, with a click-through trace
from an address to the port it was learned on. Read-only plain `show` commands (policy.check_show on every one); nothing is written to the switch.

Privacy and scope (owner brief 2026-12-30):
* The default card route (/edge/api/ext/endpoints, also read by posture, Why? and the dashboard cache) carries COUNTS and table states only. Addresses
  and MACs travel only on the signed-in routes /edge/api/endpoints[/trace|/ask], never to a model, federation, log or the shared card cache.
* One read of each table is shared by every viewer for CACHE_S seconds (cardkit.ttl, single flight). Port facts, neighbours and VLAN names reuse the reads
  the port-facts and STP-tree cards already make.
* Table state is explicit: ok, empty, truncated, failed or unsupported. A command the switch rejects is `unsupported`, never an empty table.
* Moves and duplicate-IP evidence come from a short in-memory history that starts when the app starts and is labelled as retained history.
"""
from __future__ import annotations
import re
import time

import cardkit as K
import endpoints as E
import policy
import protocols as P
import ext_portfacts
import ext_stptree
from findings import make

ID, TITLE, WIDTH, EVERY = "endpoints", "Endpoint explorer (MAC, ARP, IPv6 neighbours)", 12, 30
SECTION = "interfaces"
CACHE_S = 20
MAX_VRFS = 16
_HIST: dict = {}


def _read(rt, cmd):
    """-> (text, status): ok, unsupported (the switch rejected the command) or failed (it could not be run). Never a guess."""
    try:
        policy.check_show(cmd)
    except Exception:   # noqa: BLE001
        return None, "failed"
    for attempt in range(2):
        try:
            out = K.clean(rt.device().t.run(cmd), cmd)
            return (None, "unsupported") if K.is_error(out) else (out, "ok")
        except Exception:   # noqa: BLE001
            if attempt:
                return None, "failed"
            time.sleep(K.RETRY_PAUSE_S)
    return None, "failed"


def _tab(parse, text, status, vrf, now, err=None):
    if status == "unsupported":
        return E.table([], supported=False, sampled_at=now, error="the switch does not support this command")
    if status == "failed" or text is None:
        return E.table(None, sampled_at=now, error=err or "could not be read")
    rows = parse(text, vrf) if vrf is not None else parse(text)
    return E.table(rows, sampled_at=now) if rows is not None else E.table(None, sampled_at=now, error="unrecognised output")


def _access(rt, now):
    """DHCP snooping, device tracking and 802.1X/MAB sessions. Each read is independent; unsupported or failed is stated, never an empty guess."""
    out = {}
    for key, cmd, parse in (("bindings", "show ip dhcp snooping binding", E.parse_dhcp_bindings), ("tracking", "show device-tracking database", E.parse_device_tracking),
                            ("auth", "show authentication sessions", E.parse_auth_sessions)):
        txt, st = _read(rt, cmd)
        out[key] = _tab(parse, txt, st, None, now)
    txt, st = _read(rt, "show ip dhcp snooping")
    if st == "ok":
        d = E.parse_dhcp_snooping(txt)
        out["snooping"] = {"state": "ok" if d else "failed", "data": d}
    else:
        out["snooping"] = {"state": "unsupported" if st == "unsupported" else "failed", "data": None}
    return out


def _snapshot(rt):
    now = time.time()
    mac_txt, mac_st = _read(rt, "show mac address-table")
    vrf_txt, vrf_st = _read(rt, "show vrf")
    vrfs = [v["name"] for v in P.parse_vrf_table(vrf_txt or "") if E.valid_vrf(v["name"])][:MAX_VRFS] if vrf_st == "ok" else []
    arp_rows, nd_rows, arp_bad, nd_bad, nd_unsup = [], [], [], [], True
    for vrf in ["default"] + vrfs:
        a_txt, a_st = _read(rt, "show ip arp" if vrf == "default" else f"show ip arp vrf {vrf}")
        n_txt, n_st = _read(rt, "show ipv6 neighbors" if vrf == "default" else f"show ipv6 neighbors vrf {vrf}")
        if a_st == "ok":
            arp_rows += E.parse_arp(a_txt, vrf) or []
        else:
            arp_bad.append(f"{vrf}: {a_st}")
        if n_st == "ok":
            nd_unsup = False
            nd_rows += E.parse_nd(n_txt, vrf) or []
        elif n_st == "failed":
            nd_unsup = False
            nd_bad.append(f"{vrf}: failed")
    mac_t = _tab(lambda t: E.parse_mac_table(t), mac_txt, mac_st, None, now)
    arp_t = E.table(arp_rows, sampled_at=now) if len(arp_bad) < len(vrfs) + 1 else E.table(None, sampled_at=now, error="; ".join(arp_bad))
    if arp_bad and arp_t["state"] != "failed":
        arp_t["error"] = "partial: " + "; ".join(arp_bad)
    nd_t = E.table([], supported=False, sampled_at=now, error="IPv6 neighbour discovery is not supported here") if nd_unsup and not nd_rows else \
        E.table(nd_rows, sampled_at=now) if not nd_bad else E.table(None, sampled_at=now, error="; ".join(nd_bad))
    ports, neigh, bundles, vlan_names = {}, {}, None, {}
    pf = ext_portfacts.collect(rt)
    if pf.get("available"):
        ports = {p["port"]: p for p in pf["ports"]}
    shared = ext_stptree._shared(rt) or {}
    if shared.get("show cdp neighbors detail"):
        import l2hw
        for n in l2hw.parse_cdp_detail(shared["show cdp neighbors detail"]) or []:
            neigh[E.canon(n["local"])] = {"device": n["device"], "protocol": "CDP"}
    if shared.get("show lldp neighbors detail"):
        for n in P.parse_lldp_detail(shared["show lldp neighbors detail"]):
            neigh.setdefault(E.canon(n["local_if"]), {"device": n.get("system") or n.get("chassis"), "protocol": "LLDP"})
    tr_txt, tr_st = _read(rt, "show interfaces trunk")
    trunks = ext_portfacts.parse_trunks(tr_txt) if tr_st == "ok" else {}
    trunks = {**trunks, **{E.canon(k): v for k, v in trunks.items()}}
    ec_txt, ec_st = _read(rt, "show etherchannel summary")
    bundles = E.parse_etherchannel(ec_txt) if ec_st == "ok" else None
    vl_txt, vl_st = _read(rt, "show vlan brief")
    sv_txt, sv_st = _read(rt, "show ip interface brief")
    er_txt, er_st = _read(rt, "show interfaces counters errors")
    st_txt, st_st = _read(rt, "show spanning-tree")
    errors = E.parse_error_counters(er_txt) if er_st == "ok" else None
    access = _access(rt, now)
    snap = {"vlans": E.parse_vlan_brief(vl_txt) if vl_st == "ok" else None, "svis": E.parse_svis(sv_txt) if sv_st == "ok" else None,
            "errors": {E.canon(k): v for k, v in errors.items()} if errors is not None else None,
            "stp": E.parse_stp(st_txt) if st_st == "ok" else None, "access": access,
            "taken_at": now, "tables": {"mac": mac_t, "arp": arp_t, "nd": nd_t}, "ports": ports, "trunks": trunks, "bundles": bundles or {}, "neighbours": neigh,
            "vrfs": ["default"] + vrfs, "ports_read": bool(ports), "bundles_read": bundles is not None}
    built = E.build(snap)
    h = _HIST.setdefault(id(rt), E.History())
    h.add(snap, built, now)
    return {"snap": snap, "built": built, "hist": h}


def shared(rt):
    return K.ttl(K.key(rt, "endpoints"), CACHE_S, lambda: _snapshot(rt))


def _states(snap):
    return {k: {"state": v["state"], "total": v["total"], "sampled_at": v["sampled_at"], "error": v["error"]} for k, v in snap["tables"].items()}


def collect(rt):
    """Counts and table states ONLY (this dict is cached for posture and served to the dashboard)."""
    try:
        s = shared(rt)
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    snap, built, hist = s["snap"], s["built"], s["hist"]
    mv, dup = hist.moves(), hist.duplicates()
    return {"available": True, "sampled_at": snap["taken_at"], "tables": _states(snap), "counts": built["counts"], "vrfs": snap["vrfs"],
            "moves": {"available": mv["available"], "count": len(mv.get("moves", [])), "new": mv.get("new"), "gone": mv.get("gone"), "samples": mv["samples"],
                      "retained_since": mv.get("retained_since")},
            "duplicates": len(dup), "access": E.access_counts(snap),
            "ports_read": snap["ports_read"], "bundles_read": snap["bundles_read"],
            "explain": "This reads the switch's MAC, ARP and IPv6 neighbour tables and joins them by VRF and VLAN, so an address can be followed to the port it was learned on. "
                       "Only counts are shown here; the rows load after you sign in. Nothing is sent to a model."}


def ISSUES(data) -> list:
    out = []
    if not data or data.get("available") is False:
        return out
    for k, t in (data.get("tables") or {}).items():
        if t["state"] == "failed":
            out.append({"severity": "attention", "title": f"Endpoint explorer: {k} table unreadable", "detail": "The switch table could not be read, so the explorer shows it as unknown."})
    if data.get("duplicates"):
        out.append({"severity": "attention", "title": "Possible duplicate IP address", "detail": f"{data['duplicates']} IP address(es) were seen with more than one MAC address in the retained history."})
    return out


# ---------------------------------------------------------------- signed-in views (called by the guarded routes)
def clean_params(q) -> dict:
    """Whitelist and bound the query string; anything else is dropped."""
    g = (lambda k: q.get(k)) if hasattr(q, "get") else (lambda k: None)
    out = {}
    t = str(g("q") or "")[:80]
    if t:
        out["q"] = t
    if g("vrf") and E.valid_vrf(str(g("vrf"))):
        out["vrf"] = str(g("vrf"))
    if g("vlan") not in (None, ""):
        v = str(g("vlan"))
        out["vlan"] = int(v) if v.isdigit() and 1 <= int(v) <= 4094 else -1
    if g("port") and re.fullmatch(r"[A-Za-z]{1,12}\d[\d/.]*", str(g("port"))):
        out["port"] = str(g("port"))
    if g("kind") in ("host", "gateway", "unresolved", "static", "arp_only", "multicast", "invalid", "routed"):
        out["kind"] = g("kind")
    out["table"] = g("table") if g("table") in ("endpoints", "mac", "ip4", "ip6") else "endpoints"
    if g("sort") in ("ip", "mac", "vlan", "vrf", "kind", "age_min", "port"):
        out["sort"] = g("sort")
    out["order"] = "desc" if g("order") == "desc" else "asc"
    for k, hi in (("page", 100000), ("size", E.PAGE_MAX)):
        v = str(g(k) or "")
        if v.isdigit():
            out[k] = max(1, min(int(v), hi))
    return out


def view(rt, params) -> dict:
    s = shared(rt)
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    snap, built = s["snap"], s["built"]
    p = dict(params or {})
    if p.get("vlan") == -1:
        return {"available": False, "error": "vlan must be a whole number from 1 to 4094"}
    tab = p.get("table", "endpoints")
    rows = built["mac_rows"] if tab == "mac" else [e for e in built["endpoints"] if e["family"] == (6 if tab == "ip6" else 4)] if tab in ("ip4", "ip6") else built["endpoints"]
    if tab == "mac" and p.get("sort") in ("ip", "age_min"):
        p.pop("sort")
    res = E.query([{**r, "ports": r.get("ports") or []} for r in rows], p)
    keep = ("id", "family", "vrf", "ip", "mac", "vlan", "l3_interface", "kind", "state", "age_min", "ports", "type", "sampled_at", "type", "port", "has_ip")
    res["rows"] = [{k: r[k] for k in keep if k in r} | ({"verdict": r["attachment"]["verdict"]} if r.get("attachment") else {}) for r in res["rows"]]
    return {"available": True, "table": tab, "tables": _states(snap), "sampled_at": snap["taken_at"], **res}


def trace_view(rt, q) -> dict:
    s = shared(rt)
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    ip = str(q.get("ip") or "").strip().lower()
    mac = E.norm_mac(q.get("mac")) if q.get("mac") else None
    port = str(q.get("port") or "").strip()
    vlan = str(q.get("vlan") or "")
    vrf = E.valid_vrf(str(q.get("vrf"))) if q.get("vrf") else None
    if ip and not re.fullmatch(r"[0-9a-f:.]{3,45}", ip):
        return {"available": False, "error": "that is not an IP address"}
    if q.get("mac") and mac is None:
        return {"available": False, "error": "that is not a MAC address (dotted, dashed or colon-delimited)"}
    if port and not re.fullmatch(r"[A-Za-z]{1,12}\d[\d/.]*", port):
        return {"available": False, "error": "that is not a port name"}
    if vlan and not (vlan.isdigit() and 1 <= int(vlan) <= 4094):
        return {"available": False, "error": "vlan must be a whole number from 1 to 4094"}
    if not (ip or mac or port or vlan):
        return {"available": False, "error": "give an ip, mac, port or vlan to trace"}
    t = E.trace(s["snap"], s["built"], ip=ip or None, vrf=vrf, mac=mac, port=port or None, vlan=int(vlan) if vlan else None)
    return {"available": True, "sampled_at": s["snap"]["taken_at"], "tables": _states(s["snap"]), **t,
            "limits": ["Evidence comes from the switch's own tables at the sample time shown.", "A trunk, bundle or neighbour link shows where the address was learned, not where the device is plugged in."]}


def ask_view(rt, q) -> dict:
    s = shared(rt)
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    return {"available": True, **E.answer(q, s["snap"], s["built"], s["hist"])}


def moves_view(rt) -> dict:
    s = shared(rt)
    return {"available": False, "error": "the switch tables could not be read"} if s is None else {"available": True, "moves": s["hist"].moves(), "duplicates": s["hist"].duplicates()}


HTML = ('<div id="endpoints_body" class=mut>Loading\u2026</div>'
        '<div id="endpoints_ui" hidden>'
        '<div class=row style="flex-wrap:wrap;gap:.5rem">'
        '<label>Search <input id="ep_q" type=search maxlength=80 placeholder="IP, MAC (any format), port, VLAN" aria-describedby="ep_count" style="min-width:14rem"></label>'
        '<label>Table <select id="ep_table"><option value=endpoints>Endpoints (joined)<option value=mac>MAC table<option value=ip4>ARP (IPv4)<option value=ip6>IPv6 neighbours</select></label>'
        '<label>VRF <select id="ep_vrf"><option value="">all</select></label>'
        '<label>VLAN <input id="ep_vlan" inputmode=numeric maxlength=4 size=5></label>'
        '<label>Kind <select id="ep_kind"><option value="">all<option value=host>learned hosts<option value=gateway>gateway / switch<option value=unresolved>unresolved<option value=static>static<option value=arp_only>ARP without L2<option value=multicast>multicast</select></label>'
        '<label>Per page <select id="ep_size"><option>25<option selected>50<option>100<option>200</select></label>'
        '</div>'
        '<div class=row style="flex-wrap:wrap;gap:.5rem;margin-top:.4rem"><input id="ep_ask" maxlength=200 placeholder="Ask, e.g. What port did aaaa.bbbb.cccc come from?" aria-label="Ask about the tables" style="flex:1;min-width:14rem">'
        '<button id="ep_askb" type=button>Ask</button><button id="ep_evb" type=button>Evidence</button><button id="ep_accb" type=button>Access control</button></div>'
        '<div id="ep_count" class=mut role=status aria-live=polite></div>'
        '<div id="ep_rows" class=scroll style="max-height:22rem;overflow:auto"></div>'
        '<div class=row><button id="ep_prev" type=button>Previous</button><button id="ep_next" type=button>Next</button><span id="ep_page" class=mut></span></div>'
        '<div id="ep_out" role=region aria-label="Trace and answers" aria-live=polite></div>'
        '</div>')

JS = r'''d=>{const b=document.getElementById('endpoints_body'),ui=document.getElementById('endpoints_ui');if(!b||!ui)return;
if(!d||d.available===false){ui.hidden=true;b.innerHTML='<span class=mut>Unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const S=window.__ep=window.__ep||{page:1,sort:'',order:'asc',busy:false};
const ch=(t,c)=>'<span class="chip '+c+'">'+esc(t)+'</span>';
const st=Object.entries(d.tables||{}).map(([k,v])=>ch((k==='mac'?'MAC':k==='arp'?'ARP':'IPv6 ND')+': '+v.state+' ('+v.total+')',v.state==='ok'||v.state==='empty'?'ok':'warn')).join(' ');
const c=d.counts||{},m=d.moves||{};
b.innerHTML='<p>'+esc(d.explain||'')+'</p><div class=row style="flex-wrap:wrap;gap:.3rem">'+st+ch(c.hosts+' learned hosts','ok')+ch(c.unresolved+' unresolved',c.unresolved?'warn':'')+ch(c.gateway+' gateway/switch','')+ch(c.arp_only+' ARP without L2',c.arp_only?'warn':'')+ch(c.l2_without_ip+' L2 without IP','')+(m.available?ch(m.count+' moved since last sample',m.count?'warn':'ok'):ch('moves: need 2 samples',''))+(d.duplicates?ch(d.duplicates+' duplicate IP','bad'):'')+'</div><div class=mut>Sampled '+new Date(d.sampled_at*1000).toLocaleTimeString()+'. History is retained in memory since the app started'+(m.samples?' ('+m.samples+' samples)':'')+'.</div>';
ui.hidden=false;
const vs=document.getElementById('ep_vrf');if(vs&&vs.options.length<=1)(d.vrfs||[]).forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v;vs.appendChild(o)});
const q=()=>({q:document.getElementById('ep_q').value,table:document.getElementById('ep_table').value,vrf:document.getElementById('ep_vrf').value,vlan:document.getElementById('ep_vlan').value,kind:document.getElementById('ep_kind').value,size:document.getElementById('ep_size').value,page:S.page,sort:S.sort,order:S.order});
const qs=o=>Object.entries(o).filter(([k,v])=>v!==''&&v!=null).map(([k,v])=>k+'='+encodeURIComponent(v)).join('&');
const out=document.getElementById('ep_out');
const trace=async(args)=>{out.innerHTML='<span class=mut>Tracing\u2026</span>';let r;try{r=await J('/edge/api/endpoints/trace?'+qs(args))}catch(e){out.innerHTML='<span class=bad>Trace failed</span>';return}
 if(r.available===false){out.innerHTML='<span class=bad>'+esc(r.error)+'</span>';return}
 out.innerHTML='<h3>Trace: '+esc(r.scope)+'</h3>'+(r.ambiguous?'<p class=warn>This address appears in more than one VRF: every candidate is shown.</p>':'')+(r.chains.length?r.chains.map(x=>'<div class=card style="margin:.3rem 0;padding:.4rem"><b>'+esc(x.ip||x.mac)+'</b> '+(x.vrf?'VRF '+esc(x.vrf)+' ':'')+(x.vlan!=null?'VLAN '+esc(x.vlan):'')+' '+ch(x.attachment.verdict,/behind|ambig|unknown|no_l2/.test(x.attachment.verdict)?'warn':'ok')+'<p>'+esc(x.attachment.text)+'</p><ol>'+x.steps.map(s=>'<li><b>'+esc(s.step)+'</b>: '+esc(s.detail)+' <span class=mut>('+esc(s.source)+')</span></li>').join('')+'</ol></div>').join(''):'<p class=mut>Nothing in the tables matches.</p>')+'<p class=mut>'+(r.limits||[]).map(esc).join(' ')+'</p>'};
const load=async()=>{if(S.busy)return;S.busy=true;let r;try{r=await J('/edge/api/endpoints?'+qs(q()))}catch(e){S.busy=false;return}S.busy=false;
 const box=document.getElementById('ep_rows');if(r.available===false){box.innerHTML='<span class=bad>'+esc(r.error)+'</span>';return}
 const mac=r.table==='mac';const H=mac?['vlan','mac','kind','port']:['kind','vrf','vlan','ip','mac','port','age_min'];
 const L={vlan:'VLAN',mac:'MAC',kind:'Kind',port:'Port(s)',vrf:'VRF',ip:'Address',age_min:'Age (min)'};
 document.getElementById('ep_count').textContent=r.matched+' of '+r.total+' rows match; showing '+r.shown+' (page '+r.page+' of '+r.pages+').';
 document.getElementById('ep_page').textContent='Page '+r.page+' / '+r.pages;document.getElementById('ep_prev').disabled=r.page<=1;document.getElementById('ep_next').disabled=r.page>=r.pages;
 const kc=k=>k==='host'?'ok':(k==='unresolved'||k==='arp_only')?'warn':'';
 box.innerHTML='<table><thead><tr>'+H.map(h=>'<th><button type=button data-sort="'+h+'" aria-label="Sort by '+esc(L[h])+'">'+esc(L[h])+(S.sort===h?(S.order==='asc'?' \u25b2':' \u25bc'):'')+'</button></th>').join('')+'</tr></thead><tbody>'+(r.rows.length?r.rows.map((x,i)=>'<tr tabindex=0 role=button data-i="'+i+'" aria-label="Trace '+esc(x.ip||x.mac)+'">'+H.map(h=>'<td class=mono>'+(h==='kind'?ch(x.kind,kc(x.kind)):h==='port'?esc((x.ports||[]).join(', ')):h==='age_min'?esc(x.age_min==null?'-':x.age_min):esc(x[h]==null?'-':x[h]))+'</td>').join('')+'</tr>').join(''):'<tr><td colspan='+H.length+' class=mut>'+(r.total?'No rows match the filters.':'This table is empty.')+'</td></tr>')+'</tbody></table>';
 box.querySelectorAll('button[data-sort]').forEach(bt=>bt.onclick=()=>{const k=bt.dataset.sort;S.order=S.sort===k&&S.order==='asc'?'desc':'asc';S.sort=k;S.page=1;load()});
 box.querySelectorAll('tr[data-i]').forEach(tr=>{const x=r.rows[+tr.dataset.i];const go=()=>trace(x.ip?{ip:x.ip,vrf:x.vrf}:{mac:x.mac,vlan:x.vlan});tr.onclick=go;tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();go()}}})};
if(!window.__epWired){window.__epWired=1;
 let tm;['ep_q','ep_vlan'].forEach(i=>document.getElementById(i).addEventListener('input',()=>{clearTimeout(tm);tm=setTimeout(()=>{S.page=1;load()},300)}));
 ['ep_table','ep_vrf','ep_kind','ep_size'].forEach(i=>document.getElementById(i).addEventListener('change',()=>{S.page=1;load()}));
 document.getElementById('ep_prev').onclick=()=>{S.page=Math.max(1,S.page-1);load()};document.getElementById('ep_next').onclick=()=>{S.page++;load()};
 const ask=async()=>{const t=document.getElementById('ep_ask').value;if(!t.trim())return;out.innerHTML='<span class=mut>Reading the tables\u2026</span>';let r;try{r=await J('/edge/api/endpoints/ask?q='+encodeURIComponent(t))}catch(e){out.innerHTML='<span class=bad>Ask failed</span>';return}
  out.innerHTML=r.available===false?'<span class=bad>'+esc(r.error)+'</span>':'<h3>Answer</h3><p>'+esc(r.text)+'</p>'+(r.evidence&&r.evidence.length?'<ul>'+r.evidence.map(e=>'<li>'+esc(e)+'</li>').join('')+'</ul>':'')+'<p class=mut>'+(r.limits||[]).map(esc).join(' ')+'</p>'};
 document.getElementById('ep_askb').onclick=ask;document.getElementById('ep_ask').addEventListener('keydown',e=>{if(e.key==='Enter')ask()});
 document.getElementById('ep_accb').onclick=async()=>{out.innerHTML='<span class=mut>Reading\u2026</span>';let r;try{r=await J('/edge/api/endpoints/access')}catch(e){out.innerHTML='<span class=bad>Failed</span>';return}
  if(r.available===false){out.innerHTML='<span class=bad>'+esc(r.error)+'</span>';return}
  const sn=r.snooping||{},T=r.tables||{};const sec=(k,t,cols)=>{const x=T[k]||{};return '<h3>'+esc(t)+' <span class=chip>'+esc(x.state||'failed')+' ('+esc(x.total||0)+')</span></h3>'+(x.error?'<p class=mut>'+esc(x.error)+'</p>':'')+((x.rows||[]).length?'<table><thead><tr>'+cols.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+x.rows.slice(0,50).map(w=>'<tr>'+cols.map(c=>'<td class=mono>'+esc(w[c]==null?'-':w[c])+'</td>').join('')+'</tr>').join('')+'</tbody></table>':'')};
  out.innerHTML='<h3>DHCP snooping <span class=chip>'+esc(sn.state)+'</span></h3>'+(sn.state==='ok'?'<p>'+(sn.enabled?'Enabled':'Disabled')+'; VLANs: '+esc((sn.vlans||[]).slice(0,20).join(', ')||'none')+'; trusted ports: '+esc((sn.trusted||[]).join(', ')||'none')+'.</p>':'')+sec('bindings','DHCP snooping bindings',['mac','ip','vlan','port','type','lease_s'])+sec('tracking','Device tracking',['mac','ip','vlan','port','state','source'])+sec('auth','802.1X / MAB sessions',['port','mac','method','domain','status'])+'<p class=mut>'+(r.limits||[]).map(esc).join(' ')+'</p>'};
 document.getElementById('ep_evb').onclick=async()=>{out.innerHTML='<span class=mut>Reading\u2026</span>';let r;try{r=await J('/edge/api/endpoints/moves')}catch(e){out.innerHTML='<span class=bad>Failed</span>';return}
  const m=r.moves||{};out.innerHTML='<h3>Evidence: what changed</h3>'+(m.available?'<p>'+m.moves.length+' moved, '+m.new+' new, '+m.gone+' gone between the last two samples. '+esc(m.note||'')+'</p>'+(m.moves.length?'<ul>'+m.moves.map(x=>'<li>VLAN '+esc(x.vlan)+' '+esc(x.mac)+': '+esc(x.from.join(', '))+' \u2192 '+esc(x.to.join(', '))+'</li>').join('')+'</ul>':''):'<p class=mut>'+esc(m.reason||'Not enough samples yet.')+'</p>')+((r.duplicates||[]).length?'<h3>Possible duplicate IPs</h3><ul>'+r.duplicates.map(x=>'<li>'+esc(x.ip)+' (VRF '+esc(x.vrf)+'): '+esc(x.macs.join(', '))+'</li>').join('')+'</ul>':'')}}
load()}'''


def vlans_view(rt, q) -> dict:
    """VLAN and SVI view (signed-in route). VLAN names, member ports and MAC counts; no client addresses."""
    s = shared(rt)
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    try:
        vlan = int(q.get("vlan")) if q.get("vlan") not in (None, "") else None
    except (TypeError, ValueError):
        vlan = None
    return {"available": True, **E.vlan_view(s["snap"], vlan), "sampled_at": s["snap"]["taken_at"]}


def route_view(rt, q) -> dict:
    """The switch's own longest-prefix answer for one address in one VRF (`show ip route [vrf X] <addr>`). Input is validated; nothing else is run."""
    import ipaddress
    try:
        ip = ipaddress.ip_address(str(q.get("ip") or "").strip())
    except ValueError:
        return {"available": False, "error": "enter a valid IP address"}
    vrf = E.valid_vrf(q.get("vrf")) if q.get("vrf") not in (None, "", "default") else None
    if q.get("vrf") not in (None, "", "default") and vrf is None:
        return {"available": False, "error": "invalid VRF name"}
    s = shared(rt)
    if vrf and s is not None and vrf not in s["snap"]["vrfs"]:
        return {"available": False, "error": "unknown VRF"}
    fam = "ip" if ip.version == 4 else "ipv6"
    cmd = f"show {fam} route " + (f"vrf {vrf} " if vrf else "") + str(ip)
    txt, st = _read(rt, cmd)
    if st != "ok":
        return {"available": st != "failed", "state": st, "error": "the switch does not support this lookup" if st == "unsupported" else "could not be read"}
    r = E.parse_route_lookup(txt)
    return {"available": True, "vrf": vrf or "default", "ip": str(ip), "state": "ok" if r["found"] is not None else "unrecognised", "route": r, "source": cmd}


def access_view(rt, q) -> dict:
    """DHCP snooping bindings, device-tracking entries and 802.1X/MAB sessions (signed-in route; filter by mac or port)."""
    s = shared(rt)
    if s is None:
        return {"available": False, "error": "the switch tables could not be read"}
    if q.get("mac") and E.norm_mac(q.get("mac")) is None:
        return {"available": False, "error": "that is not a MAC address"}
    if q.get("port") and not re.fullmatch(r"[A-Za-z]{1,12}\d[\d/.]*", str(q.get("port"))):
        return {"available": False, "error": "that is not a port name"}
    return {"available": True, "sampled_at": s["snap"]["taken_at"], **E.access_view(s["snap"], q),
            "limits": ["These are the switch's own DHCP snooping, device-tracking and authentication tables at the sample time shown.",
                       "Missing sessions can mean the feature is not configured, not that no device is attached."]}

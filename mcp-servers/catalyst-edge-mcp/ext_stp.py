"""Spanning tree card (spec 9000): mode, per-VLAN root, port roles/states, topology changes, inconsistent ports. Read-only."""
from __future__ import annotations
import l2hw

ID, TITLE, WIDTH, EVERY = "stp", "Spanning tree", 6, 30

HTML = '<div id="stp_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('stp_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>Spanning tree data unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const chip=(t,c)=>'<span class="chip '+c+'">'+esc(t)+'</span>';
if(d.running===false){el.innerHTML=chip('Spanning tree is not running','warn')+'<p class=mut>No spanning tree instance exists on this switch.</p>';return}
let h='<div class=row>'+chip('mode '+(d.mode||'unknown'),'')+' '+chip((d.root_for||[]).length+' instance(s) rooted here',(d.root_for||[]).length?'warn':'ok')+
 ' '+chip((d.inconsistent||[]).length+' inconsistent',(d.inconsistent||[]).length?'bad':'ok')+'</div>';
if(d.errors&&d.errors.length)h+='<p class=mut>Unknown: '+d.errors.map(esc).join('; ')+'</p>';
if(d.sentence)h+='<p>'+esc(d.sentence)+'</p>';
if(d.vlans&&d.vlans.length){h+='<h3>VLANs</h3><table><tr><th>VLAN<th>Name<th>Spanning tree<th class=num>Ports<th class=num>Blocked</tr>';
 for(const v of d.vlans){h+='<tr><td><a href="/edge/viz#c-stp&vlan='+encodeURIComponent(v.id)+'">'+esc(v.id)+'</a><td>'+esc(v.name||'')+'<td>'+(v.stp?chip('tree running','ok'):'<span class=mut>no tree: no active ports in this VLAN</span>')+
  '<td class=num>'+esc(v.stp?v.ports:'-')+'<td class=num>'+esc(v.stp?v.blocking:'-')+'</tr>'}h+='</table>'}
if(d.roots&&d.roots.length){h+='<h3>Root bridges</h3><table><tr><th>Instance<th>Root ID<th class=num>Cost<th>Root port<th>Last topology change</tr>';
for(const r of d.roots){h+='<tr><td>'+esc(r.vlan)+'<td>'+esc(r.priority+' '+r.root_id)+'<td class=num>'+esc(r.cost)+'<td>'+(r.is_root?chip('this switch is root','warn'):esc(r.root_port))+
 '<td>'+esc(r.tc_count==null?'unknown':r.tc_count+' changes'+(r.tc_age?', '+r.tc_age+' ago'+(r.tc_from?' via '+r.tc_from:''):''))+'</tr>'}h+='</table>'}
if(d.port_counts&&Object.keys(d.port_counts).length){h+='<h3>Ports by role and state</h3><div class=row>'+Object.keys(d.port_counts).map(k=>chip(k+': '+d.port_counts[k],/blocking|discarding|broken/.test(k)?'warn':'')).join(' ')+'</div>'}
if(d.blocked&&d.blocked.length)h+='<h3>Blocked / discarding</h3><div class=row>'+d.blocked.map(p=>chip(p.port+' ('+p.vlan+')','warn')).join(' ')+'</div>';
if(d.inconsistent&&d.inconsistent.length)h+='<h3>Inconsistent ports</h3><table>'+d.inconsistent.map(p=>'<tr><td>'+esc(p.vlan)+'<td>'+esc(p.port)+'<td>'+chip(p.type,'bad')+'</tr>').join('')+'</table>';
h+='<p><a href="/edge/viz#c-stp">Open the STP tree</a> <span class=mut>(3D view: pick the VLAN, click a port)</span></p>';
if(d.scope)h+='<p class=mut>'+esc(d.scope)+'</p>';
el.innerHTML=h}"""


def _run(rt, cmd):
    try:
        return rt.device().t.run(cmd)
    except Exception as exc:  # noqa: BLE001
        return ""


def collect(rt):
    try:
        summ = l2hw.parse_stp_summary(_run(rt, "show spanning-tree summary"))
        if summ is None:
            return {"available": False, "error": "spanning-tree summary unreadable or not supported"}
        if not summ["running"]:
            return {"available": True, "running": False, "mode": ""}
        errors = []
        roots = l2hw.parse_stp_root(_run(rt, "show spanning-tree root"))
        det = l2hw.parse_stp_detail(_run(rt, "show spanning-tree detail"))
        inc = l2hw.parse_stp_inconsistent(_run(rt, "show spanning-tree inconsistentports"))
        if roots is None:
            errors.append("root bridges")
            roots = []
        if det is None:
            errors.append("topology changes and port roles")
            det = {"instances": [], "ports": []}
        if inc is None:
            errors.append("inconsistent ports")
            inc = []
        by = {i["vlan"]: i for i in det["instances"]}
        for r in roots:
            i = by.get(r["vlan"], {})
            r.update({"tc_count": i.get("tc_count"), "tc_age": i.get("tc_age", ""), "tc_age_s": i.get("tc_age_s"), "tc_from": i.get("tc_from", "")})
        ports = det["ports"]
        inc = inc + [{"vlan": p["vlan"], "port": p["port"], "type": p["broken"]} for p in ports if p["broken"]
                     and not any(x["port"] == p["port"] and x["vlan"] == p["vlan"] for x in inc)]
        blocked = [p for p in ports if p["state"] in ("blocking", "discarding")]
        extra = {}
        try:
            import ext_stptree
            t = ext_stptree.collect_with(rt, {})
            if t.get("available"):
                extra = {"vlans": t.get("vlans") or [], "sentence": t.get("sentence") or "", "scope": t.get("scope") or ""}
        except Exception:   # noqa: BLE001  the rich card never depends on the tree builder
            extra = {}
        return {**extra, "available": True, "running": True, "mode": summ["mode"], "root_for": summ["root_for"] or [r["vlan"] for r in roots if r["is_root"]],
                "roots": roots, "instances": det["instances"], "port_counts": l2hw.stp_port_counts(ports), "blocked": blocked[:60], "ports": ports[:200],
                "inconsistent": inc, "errors": errors}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False or data.get("running") is False:
        return out
    for i in data.get("instances") or []:
        age, n = i.get("tc_age_s"), i.get("tc_count")
        if age is not None and n:
            if age < 300:
                out.append({"severity": "attention", "title": f"Recent spanning-tree topology change in {i['vlan']}",
                            "detail": f"{n} changes, last {i['tc_age']} ago" + (f" from {i['tc_from']}" if i.get("tc_from") else "") + "."})
            elif age < 3600:
                out.append({"severity": "info", "title": f"Topology change in {i['vlan']} within the hour", "detail": f"{n} changes, last {i['tc_age']} ago."})
    for p in data.get("inconsistent") or []:
        out.append({"severity": "high", "title": f"STP inconsistent port {p['port']}", "detail": f"{p['vlan']}: {p['type']}."})
    for p in data.get("blocked") or []:
        out.append({"severity": "info", "title": f"{p['port']} {p['state']} in {p['vlan']}", "detail": "Blocked by spanning tree (normal for redundant links, check it is expected)."})
    for r in data.get("roots") or []:
        if r["is_root"] and r["priority"] - int("".join(c for c in r["vlan"] if c.isdigit()) or 0) >= 32768:
            out.append({"severity": "attention", "title": f"This switch is root for {r['vlan']} with default priority",
                        "detail": "Root was elected by lowest MAC, not by design. Set an explicit priority on the intended root."})
    return out

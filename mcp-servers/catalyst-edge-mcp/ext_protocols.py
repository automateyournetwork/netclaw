"""Protocols card for /edge (spec 9000): BGP, OSPF, IS-IS, EIGRP and LLDP in one place, read-only.

A section appears for each protocol that is configured on the switch. Everything comes from fixed `show` commands parsed by
protocols.py / routing_internal.py (tested on realistic IOS XE samples, not yet run on a live 26.02 switch). A read that fails
shows as `error` / unknown, never as zero neighbours or healthy. RIB-versus-FIB agreement is NOT checked: CEF holds receive and
special entries the RIB does not, so only the CEF prefix total is shown for context.
"""
from __future__ import annotations
import time

import protocols as P
import routing_internal as RI

ID = "protocols"
TITLE = "Routing protocols and LLDP"
WIDTH = 12
EVERY = 60

CHAT_HINT = (
    "Routing/LLDP on this switch: BGP, OSPF (area 0), EIGRP (named LAB, AS 100), IS-IS (LAB, L2), LLDP, VRFs RED/BLUE/GREEN "
    "(OSPF 11/12/13). Live tables: tools edge_posture (health and issues), device_show('show ip bgp summary' | 'show ip ospf neighbor' | "
    "'show isis neighbors' | 'show ip eigrp neighbors' | 'show lldp neighbors detail' | 'show vrf'). The Border's own view: bgp_get_peers, "
    "bgp_get_rib, ospf_get_neighbors, ospf_get_lsdb, isis_get_adjacencies, isis_get_lsdb, lldp_get_neighbors, lldp_get_status, "
    "protocol_summary. API: /edge/api/ext/protocols and /edge/api/ext/vrf."
)

NAMES = {"bgp": "BGP", "ospf": "OSPF", "isis": "IS-IS", "eigrp": "EIGRP"}


def run_cmd(t, cmd, allow_empty=False):
    """-> (text, None) or (None, reason). An IOS error or a transport failure is a reason, never an empty table."""
    try:
        text = t.run(cmd)
    except Exception as exc:   # noqa: BLE001
        return None, f"{type(exc).__name__}: {str(exc)[:100]}"
    if allow_empty and not (text or "").strip():
        return "", None
    err = P.cli_error(text)
    return (None, err) if err else (text, None)


def failed(name, why):
    return {"name": name, "error": why, "neighbours": None, "up": None, "total": None}


def _finish(block):
    n = block["neighbours"]
    block["total"], block["up"] = len(n), sum(1 for x in n if x["up"])
    return block


def read_bgp(t, rib):
    txt, err = run_cmd(t, "show ip bgp summary")
    if err:
        return failed("BGP", err)
    if "not active" in txt.lower():
        return failed("BGP", "BGP is not active")
    s = RI.parse_bgp_summary(txt)
    if s["as"] is None and not s["neighbours"]:
        return failed("BGP", "unrecognised output")
    return _finish({"name": "BGP", "router_id": s["router_id"], "as": s["as"], "neighbours": s["neighbours"],
                    "rib_prefixes": rib.get("bgp"), "database": {"label": "BGP table entries", "count": P.parse_bgp_table_count(txt)}})


def read_ospf(t, pid, rib, vrf=None):
    v = f" vrf {vrf}" if vrf else ""
    txt, err = run_cmd(t, f"show ip ospf {pid} neighbor", allow_empty=True)
    if err:
        return failed(f"OSPF {pid}", err)
    nb = RI.parse_ospf_neighbors(txt)
    if txt.strip() and not nb and "Neighbor ID" not in txt:
        return failed(f"OSPF {pid}", "unrecognised output")
    info, _ = run_cmd(t, f"show ip ospf {pid}")
    db, _ = run_cmd(t, f"show ip ospf {pid} database database-summary")
    dbs = P.parse_ospf_dbsummary(db or "")
    return _finish({"name": f"OSPF {pid}{v}", "pid": pid, "vrf": vrf, "router_id": RI.parse_ospf_router_id(info or ""), "neighbours": nb,
                    "rib_prefixes": rib.get("ospf"),
                    "database": ({"label": "LSAs per area", "areas": dbs["areas"], "count": dbs["total"]} if dbs else None)})


def read_isis(t, tag, rib):
    txt, err = run_cmd(t, "show isis neighbors", allow_empty=True)
    if err:
        return failed("IS-IS", err)
    nb = RI.parse_isis_neighbors(txt)
    db, _ = run_cmd(t, "show isis database")
    lsps = P.parse_isis_database(db or "")
    return _finish({"name": "IS-IS" + (f" {tag}" if tag else ""), "neighbours": nb, "rib_prefixes": rib.get("isis"),
                    "database": ({"label": "LSPs per level", "levels": lsps, "count": sum(lsps.values())} if lsps else None)})


def read_eigrp(t, rib):
    txt, err = run_cmd(t, "show ip eigrp neighbors", allow_empty=True)
    if err:
        return failed("EIGRP", err)
    s = RI.parse_eigrp_neighbors(txt)
    top, _ = run_cmd(t, "show ip eigrp topology summary")
    cnt = P.parse_eigrp_topology_summary(top or "")
    return _finish({"name": "EIGRP", "as": s["as"], "neighbours": s["neighbours"], "rib_prefixes": rib.get("eigrp"),
                    "database": ({"label": "topology routes", "count": cnt} if cnt is not None else None)})


def read_lldp(t):
    txt, err = run_cmd(t, "show lldp neighbors detail")
    if err:
        if "not enabled" in err.lower():
            return {"enabled": False, "neighbours": [], "error": None}
        return {"enabled": None, "neighbours": None, "error": err}
    return {"enabled": True, "neighbours": P.parse_lldp_detail(txt), "error": None}


def collect(rt):
    try:
        t = rt.device().t
        txt, err = run_cmd(t, "show running-config | include ^router ")
        if err and err != "empty reply":
            return {"available": False, "error": f"cannot read routing configuration: {err}"}
        cfg = P.parse_router_lines(txt or "")
        rsum, rerr = run_cmd(t, "show ip route summary")
        rib = P.parse_route_summary(rsum or "") if rsum else {}
        cef, _ = run_cmd(t, "show ip cef summary")
        prot = {}
        if "bgp" in cfg:
            prot["bgp"] = read_bgp(t, rib)
        procs = [o for o in cfg.get("ospf", []) if not o["vrf"]]
        if procs:
            blocks = [read_ospf(t, o["pid"], rib) for o in procs]
            prot["ospf"] = blocks[0] if len(blocks) == 1 else {"name": "OSPF", "multi": blocks, "neighbours": None, "up": None, "total": None}
        if "isis" in cfg:
            prot["isis"] = read_isis(t, cfg["isis"][0], rib)
        if "eigrp" in cfg:
            prot["eigrp"] = read_eigrp(t, rib)
        return {"available": True, "checked_at": time.time(), "none_configured": not prot, "protocols": prot,
                "rib": rib or None, "rib_error": rerr, "cef_prefixes": P.parse_cef_total(cef or ""),
                "rib_fib": "not compared (CEF includes receive/special entries the RIB does not)", "lldp": read_lldp(t)}
    except Exception as exc:   # noqa: BLE001  a card must never raise
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def _blocks(data):
    for k, b in (data.get("protocols") or {}).items():
        for x in (b.get("multi") or [b]):
            yield k, x


def ISSUES(data) -> list:
    out = []
    if not data or data.get("available") is False:
        return out
    for k, b in _blocks(data):
        name = b.get("name") or NAMES.get(k, k)
        if b.get("error"):
            out.append({"severity": "attention", "title": f"{name}: state unreadable", "detail": f"{name} is configured but could not be read ({b['error']}); its health is unknown."})
            continue
        if not b["neighbours"]:
            out.append({"severity": "attention", "title": f"{name} configured with no neighbours", "detail": f"{name} is configured but has no neighbours."})
        for n in b["neighbours"]:
            if n["up"]:
                continue
            soft = k == "ospf" and n["state"] == "2-Way"
            out.append({"severity": "attention" if soft else "high", "title": f"{name} neighbour {n['id']} is {n['state']}",
                        "detail": f"{name} neighbour {n['id']}" + (f" on {n['interface']}" if n.get("interface") else "") + f" is {n['state']}, not "
                                  + ("Full (2-Way is normal only between non-DR/BDR routers)." if k == "ospf" else "up.")})
    l = data.get("lldp") or {}
    if l.get("error"):
        out.append({"severity": "info", "title": "LLDP state unreadable", "detail": l["error"]})
    elif l.get("enabled") and not l["neighbours"]:
        out.append({"severity": "info", "title": "LLDP enabled with no neighbours", "detail": "LLDP is on but no neighbour has been heard."})
    return out


HTML = '<div id="protocols_body" class=mut>Loading\u2026</div>'

JS = r'''d=>{const b=document.getElementById('protocols_body');if(!b)return;
const E=esc,fm=s=>s==null?'':s<3600?Math.floor(s/60)+'m':s<86400?Math.floor(s/3600)+'h':Math.floor(s/86400)+'d';
if(!d||d.available===false){b.innerHTML='<div class=bad>Unavailable: '+E(d&&d.error||'unknown')+'</div>';return}
const sec=(x)=>{if(x.multi)return x.multi.map(sec).join('');
 const chip=x.error?'<span class="chip warn">unknown</span>':'<span class="chip '+(x.total&&x.up==x.total?'ok':x.total?'bad':'warn')+'">'+x.up+'/'+x.total+' up</span>';
 const meta=[x.router_id?'router-id '+E(x.router_id):'',x.as?'AS '+E(x.as):'',x.rib_prefixes!=null?E(x.rib_prefixes)+' RIB prefixes':'',
  x.database?E(x.database.label)+': '+(x.database.count==null?'?':E(x.database.count))+(x.database.areas?' ('+Object.keys(x.database.areas).map(a=>'area '+E(a)+': '+E(x.database.areas[a])).join(', ')+')':'')+(x.database.levels?' ('+Object.keys(x.database.levels).map(a=>E(a)+': '+E(x.database.levels[a])).join(', ')+')':''):''].filter(Boolean).join(' \u00b7 ');
 return '<h3>'+E(x.name)+' '+chip+'</h3>'+(x.error?'<div class=warn>Could not read: '+E(x.error)+'</div>':'<div class=mut>'+meta+'</div>'+
  (x.neighbours.length?'<table><tbody>'+x.neighbours.map(n=>'<tr><td class=mono>'+E(n.id)+'</td><td class="'+(n.up?'ok':'bad')+'">'+E(n.state)+'</td><td class=mut>'+E(n.address&&n.address!=n.id?n.address:'')+' '+E(n.interface||'')+'</td><td class=mut>'+E(fm(n.uptime_s))+'</td></tr>').join('')+'</tbody></table>':'<div class=warn>Configured, no neighbours.</div>'))};
const ks=Object.keys(d.protocols||{});
let h=ks.length?ks.map(k=>sec(d.protocols[k])).join(''):'<div class=mut>No protocols configured.</div>';
if(d.rib_error)h+='<div class=warn>RIB counts unreadable: '+E(d.rib_error)+'</div>';
h+='<div class=mut>'+(d.cef_prefixes!=null?'CEF prefixes: '+E(d.cef_prefixes)+' \u00b7 ':'')+'RIB/FIB agreement is not checked (CEF holds special entries the RIB does not).</div>';
const l=d.lldp||{};
h+='<h3>LLDP '+(l.error?'<span class="chip warn">unknown</span>':l.enabled===false?'<span class="chip warn">off</span>':'<span class="chip ok">'+(l.neighbours||[]).length+' neighbours</span>')+'</h3>';
h+=l.error?'<div class=warn>Could not read: '+E(l.error)+'</div>':l.enabled===false?'<div class=mut>LLDP is not enabled on this switch.</div>':
 '<table><tbody>'+(l.neighbours||[]).map(n=>'<tr><td class=mono>'+E(n.local_if)+'</td><td>'+E(n.system||n.chassis)+'</td><td class=mut>'+E(n.port_id||'')+' '+E(n.mgmt||'')+'</td><td class=mut>'+E(n.caps||'')+'</td></tr>').join('')+'</tbody></table>';
b.innerHTML=h}'''

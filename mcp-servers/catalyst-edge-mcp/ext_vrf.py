"""VRF card for /edge (spec 9000): per-VRF interfaces, OSPF neighbours and route counts. Read-only; fixtures-tested, not yet run on a live switch.

VRF-aware reads cover OSPF processes bound to the VRF (`router ospf N vrf X`) and the VRF route summary. BGP/EIGRP address-families
inside a VRF are not read (the card says so). Unreadable data is shown as unknown, never as a VRF with no neighbours.
"""
from __future__ import annotations
import time

import protocols as P
from ext_protocols import run_cmd, read_ospf

ID = "vrf"
TITLE = "VRFs"
WIDTH = 12
EVERY = 60
MGMT = ("mgmt-vrf", "mgmt", "management")


def collect(rt):
    try:
        t = rt.device().t
        vtxt, err = run_cmd(t, "show vrf")
        if err:
            return {"available": False, "error": f"cannot read VRFs: {err}"}
        cfg, cerr = run_cmd(t, "show running-config | include ^router ")
        procs = P.parse_router_lines(cfg or "").get("ospf", []) if cfg is not None else []
        vrfs = []
        for v in P.parse_vrf_table(vtxt):
            mgmt = v["name"].lower() in MGMT
            mine = [o for o in procs if o["vrf"] == v["name"]]
            ospf = [read_ospf(t, o["pid"], {}, v["name"]) for o in mine]
            rs, rerr = run_cmd(t, f"show ip route vrf {v['name']} summary")
            rib = P.parse_route_summary(rs) if rs else {}
            vrfs.append({"name": v["name"], "rd": v["rd"], "mgmt": mgmt, "interfaces": v["interfaces"], "ospf": ospf,
                         "ospf_known": cerr is None, "routes": rib.get("total") if rib else None,
                         "routes_by_source": {k: n for k, n in rib.items() if k != "total"} if rib else None,
                         "routes_error": None if rib else (rerr or "unrecognised output")})
        return {"available": True, "checked_at": time.time(), "vrfs": vrfs, "config_error": cerr,
                "note": "OSPF per VRF process only; BGP/EIGRP address-families inside a VRF are not read"}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def ISSUES(data) -> list:
    out = []
    if not data or data.get("available") is False:
        return out
    for v in data.get("vrfs", []):
        if v["mgmt"]:
            continue
        n = v["name"]
        bad = False
        for o in v["ospf"]:
            if o.get("error"):
                out.append({"severity": "attention", "title": f"VRF {n}: {o['name']} unreadable", "detail": f"{o['error']}; neighbour state unknown."})
                continue
            for x in o["neighbours"]:
                if not x["up"]:
                    bad = True
                    out.append({"severity": "high", "title": f"VRF {n}: {o['name']} neighbour {x['id']} is {x['state']}",
                                "detail": f"OSPF neighbour {x['id']} in VRF {n}" + (f" on {x['interface']}" if x.get("interface") else "") + f" is {x['state']}, not Full."})
        readable = [o for o in v["ospf"] if not o.get("error")]
        if readable and not any(o["neighbours"] for o in readable) and not bad:
            out.append({"severity": "attention", "title": f"VRF {n} has no neighbours", "detail": f"VRF {n} has an OSPF process but no neighbours."})
        elif not v["ospf"] and v.get("ospf_known") and not v["interfaces"]:
            out.append({"severity": "info", "title": f"VRF {n} has no interfaces", "detail": f"VRF {n} exists but no interface is bound to it."})
    return out


HTML = '<div id="vrf_body" class=mut>Loading\u2026</div>'

JS = r'''d=>{const b=document.getElementById('vrf_body');if(!b)return;const E=esc;
if(!d||d.available===false){b.innerHTML='<div class=bad>Unavailable: '+E(d&&d.error||'unknown')+'</div>';return}
if(!(d.vrfs||[]).length){b.innerHTML='<div class=mut>No VRFs configured.</div>';return}
b.innerHTML='<table><thead><tr><th>VRF</th><th>Interfaces</th><th>OSPF neighbours</th><th>Routes</th></tr></thead><tbody>'+d.vrfs.map(v=>{
 const o=v.ospf.map(x=>x.error?'<span class=warn>'+E(x.name)+': unknown ('+E(x.error)+')</span>':E(x.name)+': '+(x.total?'<span class="'+(x.up==x.total?'ok':'bad')+'">'+x.up+'/'+x.total+' up</span> '+x.neighbours.map(n=>E(n.id)+' '+E(n.state)).join(', '):'<span class=warn>none</span>')).join('<br>')||(v.mgmt?'<span class=mut>none (management VRF, no OSPF process)</span>':'<span class=mut>no OSPF process</span>');
 const r=v.routes==null?'<span class=warn>unknown</span>':E(v.routes)+(v.routes_by_source?' <span class=mut>('+(()=>{const m=v.routes_by_source,parts=Object.keys(m).filter(k=>m[k]).map(k=>E(k)+' '+E(m[k])),sum=Object.values(m).reduce((a,b)=>a+b,0);if(v.routes>sum)parts.push('other '+(v.routes-sum));return parts.join(', ')})()+')</span>':'');
 return '<tr><td class=mono>'+E(v.name)+'<div class=mut>'+E(v.rd||'')+'</div></td><td class=mono>'+E((v.interfaces||[]).join(', '))+'</td><td>'+o+'</td><td>'+r+'</td></tr>'}).join('')+'</tbody></table><div class=mut>'+E(d.note||'')+'</div>'}'''

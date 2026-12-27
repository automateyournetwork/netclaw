"""CDP neighbours card (spec 9000). Read-only. Note: FRR cannot speak CDP so it never appears here."""
from __future__ import annotations
import l2hw

ID, TITLE, WIDTH, EVERY = "cdp", "CDP neighbours", 6, 30

HTML = '<div id="cdp_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('cdp_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>CDP data unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
if(d.running===false){el.innerHTML='<span class="chip warn">CDP is not running</span><p class=mut>CDP is disabled on this switch, so neighbours are not being discovered.</p>';return}
const NB=d.neighbors||[];const short=x=>String(x||'').replace(/\(.*$/,'').split('.')[0];
let h='<div class=row><span class="chip ok">'+esc(NB.length)+' neighbour'+(NB.length==1?'':'s')+'</span><span class=chip>'+esc(new Set(NB.map(n=>n.platform)).size)+' platform(s)</span><span class=chip>'+esc(new Set(NB.map(n=>n.local)).size)+' local port(s)</span></div>';
if(!(d.neighbors||[]).length)h+='<p class=mut>CDP is running but no neighbours were heard. FRR routers cannot speak CDP, so they will not appear here.</p>';
else{h+='<div class=scroll style="max-height:14rem"><table><tr><th>Neighbour<th>Platform<th>Link<th>IP<th class=num>Hold</tr>';
for(const n of NB)h+='<tr title="'+esc(n.device)+'&#10;'+esc(n.caps)+'&#10;'+esc(n.version)+'"><td><b>'+esc(short(n.device))+'</b><br><span class=mut>'+esc(n.caps)+'</span><td>'+esc(n.platform)+'<td>'+esc(n.local)+' &harr; '+esc(n.remote)+'<td>'+esc(n.ip)+'<td class=num>'+esc(n.holdtime==null?'':n.holdtime)+' s</tr>';
h+='</table></div><p class=mut>FRR routers cannot speak CDP and will not be listed. Hover a row for the full name and software.</p>'}
el.innerHTML=h}"""


def _run(rt, cmd):
    try:
        return rt.device().t.run(cmd)
    except Exception as exc:  # noqa: BLE001
        return ""


def collect(rt):
    try:
        g = l2hw.parse_cdp_global(_run(rt, "show cdp"))
        if g is False:
            return {"available": True, "running": False, "neighbors": []}
        det = _run(rt, "show cdp neighbors detail")
        if l2hw.parse_cdp_global(det) is False:
            return {"available": True, "running": False, "neighbors": []}
        nb = l2hw.parse_cdp_detail(det)
        if nb is None:
            if g is True and not str(det).strip():
                nb = []
            else:
                return {"available": False, "error": "CDP output unreadable"}
        return {"available": True, "running": True, "neighbors": nb[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    if data and data.get("available") is not False and data.get("running") is False:
        return [{"severity": "attention", "title": "CDP is not running", "detail": "Neighbour discovery by CDP is disabled on this switch."}]
    return []

"""HSRP / VRRP card for /edge (spec 9000): the switch's groups beside the Border's own speaker, read-only.

Switch: `show standby brief` and `show vrrp brief`. Border: the snapshot <data>/neighbour-view/fhrp.json that protocol-mcp's exporter
writes. A failed read shows as unknown, never as 'no groups'."""
from __future__ import annotations
import json
import math
import os
import time
from pathlib import Path

import fhrp_switch as F
import protocols as P

ID, TITLE, WIDTH, EVERY = "fhrp", "First-hop redundancy (HSRP / VRRP)", 6, 20
SECTION = "routing"
STALE_S = 90

HTML = '<div id="fhrp_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('fhrp_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>FHRP data unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const chip=s=>'<span class="chip '+(/^(active|master)$/.test(s)?'ok':/^(standby|backup)$/.test(s)?'':'warn')+'">'+esc(s)+'</span>';
const S=d.switch||[],B=d.border||[];let h='';
if(d.switch_error)h+='<div class=warn>Switch read failed: '+esc(d.switch_error)+'</div>';
if(!S.length&&!d.switch_error&&!B.length)return void(el.innerHTML='<p class=mut>No switch groups reported. '+esc(d.border_error||'No Border groups reported.')+'</p>');
h+='<table><tr><th>Group<th>Switch<th>Border<th>Virtual IP</tr>';
const vip=r=>r.virtual_ip||(r.virtual_ips||[])[0],gid=r=>r.group??r.vrid;
const matches=(s,b)=>s.protocol===b.protocol&&gid(s)===gid(b)&&(!vip(s)||!vip(b)||vip(s)===vip(b));
const pairs=S.map(s=>[s,B.find(b=>matches(s,b))]);
for(const b of B)if(!S.some(s=>matches(s,b)))pairs.push([null,b]);
for(const [s,b] of pairs){
const p=(s||b).protocol.toUpperCase(),n=s?s.group:(b.group!=null?b.group:b.vrid);
h+='<tr><td><b>'+p+' '+esc(n)+'</b><br><span class=mut>'+esc(s?s.interface:'')+'</span><td>'+(s?chip(s.state)+'<br><span class=mut>prio '+esc(s.priority)+(s.preempt?' P':'')+'</span>':'<span class=mut>not in group</span>')
+'<td>'+(b?chip(b.state)+'<br><span class=mut>prio '+esc(b.priority)+(b.preempt?' P':'')+'</span>':'<span class=mut>'+(d.border_error?'unknown':'not in group')+'</span>')
+'<td>'+esc((s&&(s.virtual_ip||(s.virtual_ips||[]).join(', ')))||(b&&(b.virtual_ip||(b.virtual_ips||[]).join(', ')))||'')+'</tr>'}
h+='</table>';
if(d.border_age_s!=null&&d.border_age_s>90)h+='<p class=warn>The Border view is '+esc(Math.round(d.border_age_s))+' s old.</p>';
if(d.border_error)h+='<p class=mut>Border: '+esc(d.border_error)+'</p>';
el.innerHTML=h}"""


def _run(t, cmd):
    try:
        text = t.run(cmd)
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {str(exc)[:100]}"
    err = P.cli_error(text)
    return (None, err) if err else (text or "", None)


def border_groups(env=None, now=None):
    """-> (groups, age_s, error). Reads the exporter's fhrp.json."""
    env = os.environ if env is None else env
    directory = env.get("NETCLAW_NEIGHBOUR_EXPORT_DIR") or Path(env.get("NETCLAW_EDGE_DATA") or "/var/lib/netclaw") / "neighbour-view"
    f = Path(directory) / "fhrp.json"
    try:
        d = json.loads(f.read_text())
    except FileNotFoundError:
        return [], None, "the Border is not exporting an FHRP snapshot"
    except (OSError, ValueError) as exc:
        return [], None, f"unreadable snapshot: {type(exc).__name__}"
    try:
        raw = d["raw"]
        groups = raw["hsrp"] + raw["vrrp"]
        if not isinstance(groups, list) or any(not isinstance(g, dict) or g.get("protocol") not in ("hsrp", "vrrp")
                                              or not isinstance(g.get("state"), str) for g in groups):
            raise ValueError
        age = (time.time() if now is None else now) - float(d["taken_at"])
        if not math.isfinite(age) or age < -5:
            raise ValueError
    except (KeyError, ValueError, TypeError, OverflowError):
        return [], None, "invalid Border snapshot"
    if age > STALE_S:
        return [], age, "stale Border snapshot"
    return groups, max(0, age), None


def collect(rt):
    try:
        t = rt.device().t
        rows, errs = [], []
        for cmd, fn in (("show standby brief", F.parse_standby_brief), ("show vrrp brief", F.parse_vrrp_brief)):
            txt, err = _run(t, cmd)
            if err:
                errs.append(f"{cmd}: {err}")
            else:
                parsed = fn(txt)
                if not parsed and txt.strip() and not any(w in txt.lower() for w in ("interface", "no groups", "not configured")):
                    errs.append(f"{cmd}: unrecognized response")
                rows += parsed
        env = getattr(rt, "env", os.environ)
        bg, age, berr = border_groups(env)
        out = {"available": True, "switch": rows, "switch_error": "; ".join(errs) or None, "border": bg, "border_age_s": age,
               "border_error": berr, "checked_at": time.time()}
        out["agreement"] = F.agreement(rows, bg, env.get("NETCLAW_EDGE_SWITCH_IP", "172.31.254.1"), env.get("NETCLAW_EDGE_BORDER_IP", "172.31.254.2")) if not berr else []
        return out
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    if not data or data.get("available") is False:
        return []
    out = list(data.get("agreement") or [])
    if data.get("switch_error"):
        out.append({"severity": "info", "title": "Incomplete FHRP switch view", "detail": data["switch_error"]})
    if data.get("border_age_s") is not None and data["border_age_s"] > STALE_S:
        out.append({"severity": "info", "title": "Border FHRP view is stale", "detail": f"Last export {int(data['border_age_s'])} s ago."})
    return out

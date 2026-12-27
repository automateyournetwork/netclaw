"""IOx application health card (spec 9000 gap g3): the Border container itself as a first-class card with one red / yellow / green line.

Read-only: show app-hosting list / detail appid <id> / utilization appid <id>, show platform resources, show iox-service.
Honesty: this IOS XE release does not report app uptime or restart counts, and printed nothing for `utilization` on the lab switch; the card says so
instead of showing a number it does not have."""
from __future__ import annotations
import re
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "ioxapp", "Border container (IOx)", 6, 30
SECTION = "overview"
DEFAULT_APP = "netclaw_edge"
HTML = '<div id="ioxapp_body" class=mut>Loading...</div>'
JS = K.js("ioxapp", r"""
const col={green:'ok',yellow:'warn',red:'bad'};
html+='<div class=row>'+chip((d.status||'?').toUpperCase()+': '+(d.line||''),col[d.status]||'')+'</div>';
if(d.own){const o=d.own;
 html+=h3('Container '+o.id);
 html+=tab(['State','Type','Version','CPU reserved','Memory reserved','Disk reserved','Health probe'],[[{chip:[o.state,o.state==='RUNNING'?'ok':'bad']},o.type||'',o.version||'',(o.cpu_pct==null?'?':o.cpu_pct+'% ('+o.cpu_units+' units)'),(o.mem_mb==null?'?':o.mem_mb+' MB'),(o.disk_mb==null?'?':o.disk_mb+' MB'),(o.health_status==null?'not reported':o.health_status==='0'?'ok (0)':'status '+o.health_status)]]);
 const nets=Object.keys(o.nets||{});
 if(nets.length)html+=tab(['Interface','Address','Received','Sent','Rx / Tx errors'],nets.map(k=>[k,o.nets[k].ip,hb(o.nets[k].rx_bytes),hb(o.nets[k].tx_bytes),(o.nets[k].rx_errors||0)+' / '+(o.nets[k].tx_errors||0)]));
}
if((d.apps||[]).length)html+=h3('All applications')+tab(['App','State'],d.apps.map(a=>[a.id,{chip:[a.state,a.state==='RUNNING'?'ok':'warn']}]));
if(d.usage)html+='<p class=mut>Live use: '+esc(d.usage_text)+'</p>';
if((d.not_reported||[]).length)html+='<p class=mut>Not reported by this switch software: '+d.not_reported.map(esc).join('; ')+'</p>';
""")
_ID = re.compile(r"^[A-Za-z0-9_]{1,40}$")


def collect(rt):
    return K.ttl(K.key(rt, "ioxapp"), 10, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt):
    want = str((getattr(rt, "env", None) or {}).get("NETCLAW_EDGE_APP_ID") or DEFAULT_APP)
    if not _ID.match(want):
        want = DEFAULT_APP
    r = K.run_many(rt, ["show app-hosting list", "show platform resources", "show iox-service"])
    apps = D.parse_app_list(r["show app-hosting list"]) if r["show app-hosting list"] is not None else None
    if apps is None:
        return {"available": False, "error": "app-hosting list could not be read (is IOx enabled?)"}
    res = D.parse_platform_resources(r["show platform resources"]) if r["show platform resources"] else None
    svcs = D.parse_iox_service(r["show iox-service"]) if r["show iox-service"] else None
    own = None
    if any(a["id"] == want for a in apps):
        det = K.run(rt, f"show app-hosting detail appid {want}")
        own = D.parse_app_detail(det) if det else None
        if own is None:
            own = {"id": want, "state": next(a["state"] for a in apps if a["id"] == want), "nets": {}}
    if own:
        own["state"] = next(a["state"] for a in apps if a["id"] == want)       # the list is authoritative for state
    util_txt = K.run(rt, f"show app-hosting utilization appid {want}") if own else None
    util = D.parse_app_utilization(util_txt) if util_txt else None
    f, red, yellow = [], [], []
    if own is None:
        red.append(f"the Border container {want} is not installed")
        f.append(make("critical", f"The Border container {want} is not in the app list", f"apps present: {', '.join(a['id'] for a in apps) or 'none'}"))
    elif own["state"] != "RUNNING":
        red.append(f"the Border container is {own['state']}")
        f.append(make("critical", f"The Border container {want} is {own['state']}, not RUNNING", "show app-hosting list"))
    else:
        f.append(make("ok", f"The Border container {want} is RUNNING", f"{own.get('type') or 'app'} {own.get('version') or ''}".strip()))
    for s in svcs or []:
        if s["state"].lower() != "running":
            red.append(f"{s['name']} is {s['state']}")
            f.append(make("critical", f"IOx service {s['name']} is {s['state']}", "show iox-service"))
    if svcs is not None and all(s["state"].lower() == "running" for s in svcs):
        f.append(make("ok", "All IOx infrastructure services are running", f"{len(svcs)} services"))
    elif svcs is None:
        f.append(make("info", "IOx infrastructure services could not be read", "show iox-service"))
    for a in apps:
        if a["id"] != want and a["state"] != "RUNNING":
            yellow.append(f"app {a['id']} is {a['state']}")
            f.append(make("warning", f"Another IOx app, {a['id']}, is {a['state']}", "show app-hosting list"))
    if own:
        if own.get("health_status") not in (None, "0"):
            yellow.append("health probe is failing")
            f.append(make("warning", "The container's health probe is reporting a problem", f"status {own['health_status']} {own.get('health_error') or ''}".strip()))
        for k, n in (own.get("nets") or {}).items():
            e = (n.get("rx_errors") or 0) + (n.get("tx_errors") or 0)
            if e:
                yellow.append(f"{k} has errors")
                f.append(make("warning", f"The container's {k} network port has errors", f"{n.get('rx_errors')} receive, {n.get('tx_errors')} transmit"))
    app = (res or {}).get("app") or {}
    if app.get("disk_total_mb") and app.get("disk_avail_mb") is not None:
        free = K.pct(app["disk_avail_mb"], app["disk_total_mb"])
        if free < 10:
            yellow.append("app storage is nearly full")
            f.append(make("warning", "IOx application storage is nearly full", f"{app['disk_avail_mb']} MB free of {app['disk_total_mb']} MB ({free}%)"))
    if app.get("mem_quota_mb") and app.get("mem_avail_mb") == 0:
        f.append(make("info", "All of the app memory quota is reserved, so no further app can be added", f"{app['mem_quota_mb']} MB quota, 0 MB unreserved"))
    if util:
        if util.get("mem_used_kb") and own and own.get("mem_mb") and util["mem_used_kb"] / 1024 >= 0.9 * own["mem_mb"]:
            yellow.append("container memory is near its limit")
            f.append(make("warning", "The container is using over 90% of its memory limit", f"{util['mem_used_kb'] / 1024:.0f} MB of {own['mem_mb']} MB"))
    not_rep = ["uptime and restart count (not in this software's show output)"]
    if util is None and own:
        not_rep.append("live CPU and memory use of the container (show app-hosting utilization printed nothing)")
        f.append(make("info", "Live container CPU and memory use are not reported by this switch software", "reserved amounts are shown instead"))
    status = "red" if red else "yellow" if yellow else "green"
    line = ("; ".join(red + yellow) if (red or yellow) else (f"{want} is running" + (f", {own['cpu_pct']}% CPU and {own['mem_mb']} MB memory reserved" if own and own.get("cpu_pct") is not None and own.get("mem_mb") else "")))
    parts = []
    if util:
        parts = [x for x in (f"CPU {util['cpu_used_pct']}%" if util.get("cpu_used_pct") is not None else "",
                             f"memory {util['mem_used_kb'] / 1024:.0f} MB" if util.get("mem_used_kb") else "",
                             f"disk {util['disk_used_mb']:.0f} MB" if util.get("disk_used_mb") is not None else "") if x]
    return {"available": True, "status": status, "line": line, "app_id": want, "apps": apps, "own": own, "resources": res, "services": svcs,
            "usage": util, "usage_text": ", ".join(parts), "uptime": None, "restarts": None, "not_reported": not_rep, "findings": f,
            "explain": "This is the container that runs the NetClaw Edge Border on the switch: green means it is running and the IOx platform under it is healthy, "
                       "yellow means something near it needs a look, red means the Border is down or cannot run."}

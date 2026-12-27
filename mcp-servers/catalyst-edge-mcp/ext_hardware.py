"""Hardware card: flash usage, power supplies, fans, temperatures, stack members (spec 9000). Read-only show commands."""
from __future__ import annotations
import l2hw

ID, TITLE, WIDTH, EVERY = "hardware", "Hardware health", 6, 60

HTML = '<div id="hardware_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('hardware_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>Hardware data unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const chip=(t,c)=>'<span class="chip '+c+'">'+esc(t)+'</span>';
const okc=s=>/^(ok|good|normal|green|ready|active|standby|member)$/i.test(String(s).trim())?'ok':(/not present/i.test(s)?'':'bad');
const unk=n=>(d.errors&&d.errors[n])?'<p class=mut>Unknown: '+esc(d.errors[n])+'</p>':'';
let h='';
h+='<h3>Storage</h3>'+unk('disks');
if(d.disks&&d.disks.length){h+='<table><tr><th>Filesystem<th class=num>Used<th class=num>Free (MB)<th></tr>';
for(const f of d.disks){const lv=f.pct>=95?'bad':f.pct>=85?'warn':'ok';h+='<tr><td>'+esc(f.name)+'<td class=num>'+esc(f.pct)+'%<td class=num>'+esc(Math.round(f.free/1048576))+'<td>'+chip(lv==='ok'?'ok':lv==='warn'?'85%+':'95%+',lv)+'</tr>'}h+='</table>'}
else if(d.disks)h+='<p class=mut>No disk filesystems reported.</p>';
h+='<h3>Power supplies</h3>'+unk('psus');
if(d.psus&&d.psus.length){h+='<table><tr><th>Slot<th>Model<th>Status<th class=num>Watts</tr>';
for(const p of d.psus)h+='<tr><td>'+esc(p.slot)+'<td>'+esc(p.model)+'<td>'+chip(p.status,okc(p.status))+'<td class=num>'+esc(p.watts==null?'':p.watts)+'</tr>';
h+='</table><p class=mut>Redundancy: '+esc(d.psu_redundancy||'unknown')+'</p>'}
h+='<h3>Fans</h3>'+unk('fans');
if(d.fans&&d.fans.length){h+='<div class=row>'+d.fans.map(f=>chip(f.name+': '+f.status,okc(f.status))).join(' ')+'</div>'}
h+='<h3>Temperature</h3>'+unk('temps');
if(d.temps&&d.temps.length){h+='<table><tr><th>Sensor<th class=num>Value<th>State<th class=num>Yellow<th class=num>Red</tr>';
for(const t of d.temps)h+='<tr><td>'+esc(t.sensor)+'<td class=num>'+esc(t.value==null?'?':t.value+'C')+'<td>'+chip(t.state,okc(t.state))+'<td class=num>'+esc(t.yellow==null?'':t.yellow)+'<td class=num>'+esc(t.red==null?'':t.red)+'</tr>';h+='</table>'}
if(d.stack&&d.stack.length>0){h+='<h3>Stack</h3><table><tr><th>#<th>Role<th>MAC<th class=num>Prio<th>State</tr>';
for(const s of d.stack)h+='<tr><td>'+esc(s.num)+(s.local?'*':'')+'<td>'+esc(s.role)+'<td>'+esc(s.mac)+'<td class=num>'+esc(s.priority)+'<td>'+chip(s.state,okc(s.state))+'</tr>';h+='</table>'}
el.innerHTML=h}"""


def _run(rt, cmd):
    try:
        return rt.device().t.run(cmd)
    except Exception as exc:  # noqa: BLE001
        return ""


def _sec(errors, name, parsed):
    if parsed is None:
        errors[name] = "output unreadable or command not supported"
    return parsed


def collect(rt):
    try:
        errors = {}
        disks = _sec(errors, "disks", l2hw.parse_file_systems(_run(rt, "show file systems")))
        env = _run(rt, "show environment all")
        pwr = _run(rt, "show environment power all")
        psus = l2hw.parse_power(pwr)
        if psus is None:
            psus = l2hw.parse_power(env)
        psus = _sec(errors, "psus", psus)
        fans = l2hw.parse_fans(env)
        if not fans:
            fans = l2hw.parse_fans(_run(rt, "show environment fan")) or (fans if fans is not None else None)
        fans = _sec(errors, "fans", fans)
        temps = l2hw.parse_temps(env)
        if not temps:
            temps = l2hw.parse_temps(_run(rt, "show environment temperature")) or (temps if temps is not None else None)
        temps = _sec(errors, "temps", temps)
        stack = l2hw.parse_switch(_run(rt, "show switch"))
        present = [p for p in (psus or []) if p["present"]]
        red = "unknown" if psus is None else ("redundant" if len([p for p in present if l2hw.hw_status_ok(p["status"])]) >= 2 else "NOT redundant")
        if all(v is None for v in (disks, psus, fans, temps)):
            return {"available": False, "error": "no hardware data could be read"}
        return {"available": True, "disks": disks, "psus": psus, "psu_redundancy": red, "fans": fans, "temps": temps,
                "stack": stack, "errors": errors}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False:
        return out
    for f in data.get("disks") or []:
        lv = l2hw.disk_level(f["pct"])
        if lv != "ok":
            out.append({"severity": lv, "title": f"{f['name']} is {f['pct']}% full",
                        "detail": f"{f['free'] // 1048576} MB free of {f['size'] // 1048576} MB; clean old images or crashinfo."})
    for p in data.get("psus") or []:
        if p["present"] and not l2hw.hw_status_ok(p["status"]):
            out.append({"severity": "high", "title": f"Power supply {p['slot']} fault", "detail": f"Status {p['status']} ({p['model']})."})
    psus = data.get("psus") or []
    if psus and any(not p["present"] for p in psus) and sum(1 for p in psus if p["present"]) == 1:
        out.append({"severity": "info", "title": "Only one power supply installed", "detail": "No power redundancy."})
    for f in data.get("fans") or []:
        s = f["status"].strip().lower()
        if s in ("not present",):
            continue
        if not l2hw.hw_status_ok(s):
            out.append({"severity": "high", "title": f"{f['name']} failed", "detail": f"Fan status {f['status']}."})
    for t in data.get("temps") or []:
        s = str(t["state"]).strip().upper()
        if s in ("RED", "CRITICAL", "SHUTDOWN"):
            out.append({"severity": "critical", "title": f"{t['sensor']} temperature critical", "detail": f"{t['value']}C, state {s}."})
        elif s in ("YELLOW", "WARNING", "MAJOR", "MINOR"):
            out.append({"severity": "high", "title": f"{t['sensor']} temperature high", "detail": f"{t['value']}C, state {s}."})
        elif t["red"] is not None and t["value"] is not None and t["value"] >= t["red"]:
            out.append({"severity": "critical", "title": f"{t['sensor']} over red threshold", "detail": f"{t['value']}C >= {t['red']}C."})
    for s in data.get("stack") or []:
        if str(s["state"]).lower() != "ready":
            out.append({"severity": "high", "title": f"Stack member {s['num']} not ready", "detail": f"State {s['state']}."})
    return out

"""Layer 1 and power card (spec 9000 item i4): optics light levels and temperature (DOM) against their thresholds, ports with CRC / input errors,
PoE budget and per-port draw, stack member status. Read-only show commands.

The lab C9300-48T has no optics and no PoE, so those two sections report 'none installed' / 'not supported' honestly; their populated layouts follow
the documented IOS XE format and are UNVERIFIED on hardware."""
from __future__ import annotations
import cardkit as K
import devparse as D
import l2hw
from findings import make

ID, TITLE, WIDTH, EVERY = "physical", "Cables, optics and power", 6, 60
SECTION = "interfaces"
HTML = '<div id="physical_body" class=mut>Loading...</div>'
JS = K.js("physical", r"""
if(d.optics&&!d.optics.present)html+='<p class=mut>Optics: none installed.</p>';
if(d.optics&&(d.optics.readings||[]).length)html+=h3('Optics (light and temperature)')+tab(['Port','Reading','Value','Alarm range','Status'],d.optics.readings.map(r=>[r.port,r.metric,r.value==null?'?':r.value+' '+r.unit,(r.lo_alarm==null?'?':r.lo_alarm)+' to '+(r.hi_alarm==null?'?':r.hi_alarm),{chip:[r.level,r.level==='ok'?'ok':r.level==='warning'?'warn':'bad']}]));
if((d.errors||[]).length)html+=h3('Ports with errors (since boot)')+tab(['Port','CRC/align','Input errors','Oversize','Output discards','Trend'],d.errors.map(e=>[e.port,e.crc,e.input,e.oversize,e.out_discards,{chip:[e.growing?'increasing':'steady',e.growing?'warn':'']}]));
else html+='<p class=mut>No port has any error counters.</p>';
if(d.poe)html+=h3('PoE')+(d.poe.supported?'<p>'+esc(d.poe.used_w)+' W used of '+esc(d.poe.available_w)+' W</p>'+tab(['Port','State','Draw','Device'],(d.poe.ports||[]).map(p=>[p.port,p.oper,p.watts+' W',p.device])):'<p class=mut>This switch reports no PoE.</p>');
if((d.stack||[]).length)html+=h3('Stack')+tab(['Member','Role','State','Priority'],d.stack.map(s=>[s.num+(s.local?' (this)':''),s.role,{chip:[s.state,s.state==='Ready'?'ok':'bad']},s.priority]));
if((d.stack_power||[]).length)html+=tab(['Power stack','Total','Allocated','Available'],d.stack_power.map(p=>[p.name,p.total_w+' W',p.alloc_w+' W',p.avail_w+' W']));
""")
CMDS = ("show interfaces transceiver detail", "show interfaces counters errors", "show power inline", "show switch", "show stack-power")
POE_WARN, POE_CRIT = 80.0, 90.0
_MET = {"temperature": "Temperature", "voltage": "Voltage", "current": "Bias current", "tx_power": "Transmit light", "rx_power": "Receive light"}


def collect(rt):
    return K.ttl(K.key(rt, "physical"), 20, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt):
    r = K.run_many(rt, CMDS)
    if all(v is None for v in r.values()):
        return {"available": False, "error": "no physical-layer data could be read from the switch"}
    f = []
    opt = D.parse_transceivers(r[CMDS[0]]) if r[CMDS[0]] else None
    optics = None
    if opt is not None:
        readings = []
        for port, ms in sorted(opt["ports"].items()):
            for k, m in ms.items():
                lvl = D.dom_level(m)
                readings.append({"port": port, "metric": _MET.get(k, k), "level": lvl, **m})
                if lvl in ("critical", "warning"):
                    f.append(make(lvl, f"Optic on {port}: {_MET.get(k, k).lower()} is {'out of range' if lvl == 'critical' else 'near its limit'}", f"{m['value']} {m['unit']} (alarm {m['lo_alarm']} to {m['hi_alarm']})"))
        optics = {"present": opt["present"], "readings": readings}
        if not opt["present"]:
            f.append(make("info", "No optics (transceivers) are installed", "show interfaces transceiver detail: no transceiver present"))
        elif not any(x["severity"] in ("critical", "warning") for x in f):
            f.append(make("ok", "All optics are within their light and temperature limits", f"{len(opt['ports'])} port(s) read"))
    else:
        f.append(make("info", "Optics could not be read", CMDS[0]))
    ce = D.parse_counters_errors(r[CMDS[1]]) if r[CMDS[1]] else None
    errors = []
    if ce is not None:
        for port, c in ce.items():
            crc = c.get("fcs", 0) + c.get("align", 0)
            inp = crc + c.get("rcv", 0) + c.get("runts", 0) + c.get("undersize", 0)
            if not (inp or c.get("oversize") or c.get("out_discards") or c.get("xmit")):
                continue
            grew, _ = K.delta(K.key(rt, "err:" + port), inp + c.get("oversize", 0) + c.get("out_discards", 0) + c.get("xmit", 0))
            errors.append({"port": port, "crc": crc, "input": inp, "oversize": c.get("oversize", 0), "out_discards": c.get("out_discards", 0), "xmit": c.get("xmit", 0), "growing": bool(grew)})
        errors.sort(key=lambda e: -(e["input"] * 4 + e["oversize"] + e["out_discards"] + e["xmit"]))
        errors = errors[:8]
        for e in errors[:5]:
            if e["crc"]:
                f.append(make("warning", f"{e['port']} is receiving corrupted frames: suspect the cable, the optic or a duplex mismatch" + (" (still increasing)" if e["growing"] else ""), f"{e['crc']} CRC/alignment errors"))
            elif e["input"]:
                f.append(make("warning" if e["growing"] else "info", f"{e['port']} has input errors" + (" and they are still increasing" if e["growing"] else ""), f"{e['input']} runts/undersize/receive errors"))
            if e["oversize"]:
                f.append(make("info", f"{e['port']} has received frames larger than its MTU", f"{e['oversize']} oversize frames since boot" + (" (still increasing)" if e["growing"] else "")))
            if e["out_discards"]:
                f.append(make("warning" if e["growing"] else "info", f"{e['port']} is discarding outgoing packets (congestion)" + (", still increasing" if e["growing"] else ""), f"{e['out_discards']} output discards"))
        if not errors:
            f.append(make("ok", "No port has CRC, alignment, receive or discard counters", f"{len(ce)} ports checked; total input errors are on the Interface counters card"))
    else:
        f.append(make("info", "Port error counters could not be read", CMDS[1]))
    poe = D.parse_poe(r[CMDS[2]]) if r[CMDS[2]] is not None else None
    if poe is not None:
        if not poe["supported"]:
            f.append(make("info", "This switch reports no PoE (data-only model or PoE not present)", "show power inline printed nothing"))
        else:
            if poe["available_w"]:
                used = K.pct(poe["used_w"], poe["available_w"])
                poe["used_pct"] = used
                if used >= POE_WARN:
                    f.append(make("critical" if used >= POE_CRIT else "warning", f"The PoE power budget is {used}% used", f"{poe['used_w']} W of {poe['available_w']} W"))
                else:
                    f.append(make("ok", f"PoE budget is fine at {used}% used", f"{poe['used_w']} W of {poe['available_w']} W"))
            for p in poe["ports"]:
                if p["oper"] in ("faulty", "power-deny", "fault"):
                    f.append(make("warning", f"PoE port {p['port']} is {p['oper']}", f"{p['device']}"))
    stack = l2hw.parse_switch(r[CMDS[3]]) if r[CMDS[3]] else None
    if stack:
        bad = [s for s in stack if s["state"].lower() != "ready"]
        for s in bad:
            f.append(make("critical", f"Stack member {s['num']} is {s['state']}, not Ready", f"role {s['role']}"))
        if not bad:
            f.append(make("ok", f"All {len(stack)} stack member(s) are Ready", ", ".join(f"{s['num']}={s['role']}" for s in stack)))
    elif r[CMDS[3]] is not None:
        f.append(make("info", "Stack members could not be read", CMDS[3]))
    sp = D.parse_stack_power(r[CMDS[4]]) if r[CMDS[4]] else None
    for p in sp or []:
        if p["total_w"] and p["avail_w"] <= 0:
            f.append(make("warning", "The stack power pool has nothing left to allocate", f"{p['alloc_w']} W allocated of {p['total_w']} W"))
    return {"available": True, "optics": optics, "errors": errors, "poe": poe, "stack": stack or [], "stack_power": sp or [], "findings": f,
            "explain": "This checks the physical layer: whether optics have good light levels, whether any port is receiving damaged frames, "
                       "whether the PoE power budget is healthy, and whether every switch in the stack is ready."}

"""Layer 2 stability card (spec 9000 item i2): err-disabled ports (with reason), MAC flaps, spanning-tree topology changes and root changes,
storm-control hits, port-security violations. Read-only show commands only.

Root changes are tracked from this process's first read (the switch keeps no history of who the root was): the card says when its watch began."""
from __future__ import annotations
import time
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "l2stability", "Layer 2 stability", 6, 60
SECTION = "interfaces"
HTML = '<div id="l2stability_body" class=mut>Loading...</div>'
JS = K.js("l2stability", r"""
html+=tab(['Check','Result'],(d.summary||[]).map(r=>[r.check,{chip:[r.result,r.level]}]));
if((d.errdisabled||[]).length)html+=h3('Ports shut down by the switch')+tab(['Port','Reason','Auto-recovery'],d.errdisabled.map(p=>[p.port,p.reason,p.recovery]));
if((d.macflaps||[]).length)html+=h3('MAC addresses flapping')+tab(['MAC','VLAN','Between ports','Log lines'],d.macflaps.map(m=>[m.mac,m.vlan,m.ports.join(' and '),m.count]));
if((d.stp||[]).length)html+=h3('Spanning tree')+tab(['Instance','Root','Topology changes','Last change','From'],d.stp.map(s=>[s.vlan,s.root==='self'?'this switch':s.root,s.tc_count==null?'?':s.tc_count,s.tc_age?s.tc_age+' ago':'',s.tc_from||'']));
if((d.root_changes||[]).length)html+=h3('Root bridge changes seen')+tab(['Instance','From','To'],d.root_changes.map(r=>[r.vlan,r.old==='self'?'this switch':r.old,r.new==='self'?'this switch':r.new]));
html+='<p class=mut>Root changes are watched since '+esc(d.watching_since||'?')+'.</p>';
""")
_ROOTS: dict = {}
_CHANGES: list = []
_SINCE: dict = {}
CMDS = ("show interfaces status err-disabled", "show errdisable recovery", "show logging | include MACFLAP", "show logging | include ERR_DISABLE",
        "show mac address-table notification mac-move", "show spanning-tree detail", "show storm-control", "show port-security")


def reset():
    _ROOTS.clear()
    _CHANGES.clear()
    _SINCE.clear()


def collect(rt):
    return K.ttl(K.key(rt, "l2stability"), 20, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt, now=time.time):
    r = K.run_many(rt, CMDS)
    if all(v is None for v in r.values()):
        return {"available": False, "error": "no Layer 2 data could be read from the switch"}
    since = _SINCE.setdefault(id(rt), now())
    ed = D.parse_errdisabled(r[CMDS[0]])
    rec = D.parse_errdisable_recovery(r[CMDS[1]]) if r[CMDS[1]] is not None else None
    flaps = D.parse_macflap_log(r[CMDS[2]])
    edlog = D.parse_errdisable_log(r[CMDS[3]])
    stp = D.parse_stp_roots(r[CMDS[5]]) if r[CMDS[5]] is not None else None
    storm = D.parse_storm_control(r[CMDS[6]])
    psec = D.parse_port_security(r[CMDS[7]])
    f, unread, summary = [], [], []
    for name, val in (("err-disabled ports", ed), ("MAC flap log", flaps), ("spanning tree", stp), ("storm control", storm), ("port security", psec)):
        if val is None:
            unread.append(name)
    recov = set(rec["enabled"]) if rec else set()
    eds = []
    for p in ed or []:
        auto = "on (retries in %ss)" % rec["interval_s"] if rec and p["reason"] in recov and rec.get("interval_s") else ("off: stays down until someone re-enables it" if rec else "unknown")
        eds.append({"port": p["port"], "reason": p["reason"], "recovery": auto})
        f.append(make("warning", f"Port {p['port']} was shut down by the switch ({p['reason']})", f"auto-recovery {auto}"))
    summary.append({"check": "Err-disabled ports", "result": "unknown" if ed is None else (f"{len(ed)} port(s)" if ed else "none"), "level": "" if ed is None else ("warn" if ed else "ok")})
    groups: dict = {}
    for m in flaps or []:
        g = groups.setdefault((m["mac"], m["vlan"], tuple(m["ports"])), {"mac": m["mac"], "vlan": m["vlan"], "ports": m["ports"], "count": 0})
        g["count"] += 1
    macflaps = sorted(groups.values(), key=lambda g: -g["count"])[:10]
    for g in macflaps[:5]:
        f.append(make("warning", f"Host {g['mac']} keeps moving between {g['ports'][0]} and {g['ports'][1]} in VLAN {g['vlan']}: this usually means a loop or a duplicate address",
                      f"{g['count']} MACFLAP log line(s)"))
    summary.append({"check": "MAC flaps (in the log)", "result": "unknown" if flaps is None else (f"{len(macflaps)} host(s)" if macflaps else "none"), "level": "" if flaps is None else ("warn" if macflaps else "ok")})
    mv = D.parse_macmove_state(r[CMDS[4]])
    if mv is False:
        f.append(make("info", "MAC-move notification is switched off", "show mac address-table notification mac-move"))
    stp_rows, changes = [], []
    if stp is not None:
        for vlan, i in sorted(stp.items()):
            stp_rows.append({"vlan": vlan, **i})
            old = _ROOTS.get((id(rt), vlan))
            if old is not None and i["root"] and old != i["root"]:
                _CHANGES.append({"rt": id(rt), "vlan": vlan, "old": old, "new": i["root"], "at": now()})
            if i["root"]:
                _ROOTS[(id(rt), vlan)] = i["root"]
            age = D.age_seconds(i["tc_age"]) if i["tc_age"] else None
            if i["tc_count"] and age is not None:
                ev = f"{i['tc_count']} change(s) since boot, last {i['tc_age']} ago" + (f" from {i['tc_from']}" if i["tc_from"] else "")
                if age < 300:
                    f.append(make("warning", f"Spanning tree in {vlan} changed topology in the last 5 minutes", ev))
                elif age < 3600:
                    f.append(make("info", f"Spanning tree in {vlan} changed topology within the hour", ev))
        del _CHANGES[:-20]
        changes = [c for c in _CHANGES if c["rt"] == id(rt) and now() - c["at"] < 86400]
        for c in changes:
            f.append(make("warning", f"The root bridge for {c['vlan']} changed (to {'this switch' if c['new'] == 'self' else c['new']})", f"was {'this switch' if c['old'] == 'self' else c['old']}"))
        recent = [v for v, i in stp.items() if i["tc_count"] and (D.age_seconds(i["tc_age"]) or 1e9) < 3600]
        summary.append({"check": "Spanning-tree topology changes", "result": f"{len(recent)} instance(s) in the last hour" if recent else "none in the last hour", "level": "warn" if recent else "ok"})
        summary.append({"check": "Root bridge changes", "result": f"{len(changes)} since watching began" if changes else "none seen", "level": "warn" if changes else "ok"})
    else:
        summary.append({"check": "Spanning tree", "result": "unknown", "level": ""})
    hits = [s for s in storm or [] if s["state"] in ("blocking", "shutdown")]
    for s in hits:
        f.append(make("warning", f"Storm control is acting on {s['port']} ({s['type']} traffic)", f"state {s['state']}, current {s['current']}, limit {s['upper']}"))
    summary.append({"check": "Storm-control hits", "result": "unknown" if storm is None else (f"{len(hits)} port(s)" if hits else "none"), "level": "" if storm is None else ("warn" if hits else "ok")})
    viol = [p for p in psec or [] if p["violations"] > 0]
    for p in viol:
        f.append(make("warning", f"Port {p['port']} has port-security violations", f"{p['violations']} violation(s), action {p['action']}"))
    summary.append({"check": "Port-security violations", "result": "unknown" if psec is None else (f"{len(viol)} port(s)" if viol else "none"), "level": "" if psec is None else ("warn" if viol else "ok")})
    for u in unread:
        f.append(make("info", f"Could not read: {u}", "the command failed or its output was not understood"))
    if not [x for x in f if x["severity"] in ("warning", "critical")] and not unread:
        f.append(make("ok", "No Layer 2 problems found", "no err-disabled ports, MAC flaps, recent topology changes, storm-control hits or port-security violations"))
    return {"available": True, "summary": summary, "errdisabled": eds, "macflaps": macflaps, "stp": stp_rows, "root_changes": changes, "storm": hits,
            "port_security": viol, "watching_since": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(since)), "errdisable_log": (edlog or [])[:10],
            "findings": f, "unread": unread,
            "explain": "This looks for the things that make a Layer 2 network unstable: ports the switch shut down to protect itself, hosts that keep moving between ports, "
                       "spanning tree reshuffling, and traffic-storm or port-security protections that have fired."}

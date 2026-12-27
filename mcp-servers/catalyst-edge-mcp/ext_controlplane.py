"""Control-plane card (spec 9000 item i3): CoPP drops by class, which packet types are being sent up to the CPU, and how full the ACL / forwarding tables are.
Read-only: show policy-map control-plane, show platform software fed switch active punt cause summary, show platform hardware fed ... tcam utilization."""
from __future__ import annotations
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "controlplane", "Control plane and tables", 6, 60
SECTION = "security"
TCAM_WARN, TCAM_CRIT = 75.0, 90.0
HTML = '<div id="controlplane_body" class=mut>Loading...</div>'
JS = K.js("controlplane", r"""
if((d.copp||[]).length)html+=h3('CoPP (traffic to the CPU, by class)')+tab(['Class','Passed','Dropped','Drop %','Limit'],d.copp.map(c=>[c.name,hb(c.conformed),{chip:[hb(c.exceeded),c.exceeded?'warn':'ok']},c.drop_pct+'%',c.rate_pps==null?'':c.rate_pps+' pps']));
if((d.punt||[]).length)html+=h3('What is being sent to the CPU (top '+d.punt.length+')')+tab(['Cause','Packets','Share','Rate','Dropped'],d.punt.map(p=>[p.info,p.rcvd,p.share_pct+'%',p.pps==null?'(next read)':p.pps+' pps',{chip:[p.dropped,p.dropped?'warn':'ok']}]));
if((d.tcam||[]).length)html+=h3('Table utilisation (fullest first)')+tab(['Table','Dir','Used','Max','Full'],d.tcam.map(t=>[t.table+' '+t.kind,t.dir,t.used,t.max,{chip:[t.pct+'%',t.pct>=90?'bad':t.pct>=75?'warn':'ok']}]));
""")
CMDS = ("show policy-map control-plane", "show platform software fed switch active punt cause summary",
        "show platform hardware fed switch active fwd-asic resource tcam utilization")


def collect(rt):
    return K.ttl(K.key(rt, "controlplane"), 20, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt):
    r = K.run_many(rt, CMDS)
    copp = D.parse_copp(r[CMDS[0]]) if r[CMDS[0]] else None
    punt = D.parse_punt_causes(r[CMDS[1]]) if r[CMDS[1]] else None
    tcam = D.parse_tcam(r[CMDS[2]]) if r[CMDS[2]] else None
    if copp is None and punt is None and tcam is None:
        return {"available": False, "error": "no control-plane data could be read from the switch"}
    f = []
    copp_rows = []
    for c in copp or []:
        tot = c["conformed"] + c["exceeded"]
        c["drop_pct"] = K.pct(c["exceeded"], tot)
        grew, _ = K.delta(K.key(rt, "copp:" + c["name"]), c["exceeded"])
        c["growing"] = bool(grew)
        if c["exceeded"] or c["conformed"]:
            copp_rows.append(c)
        if c["exceeded"]:
            short = c["name"].replace("system-cpp-police-", "")
            sev = "critical" if c["drop_pct"] >= 10 else "warning"
            f.append(make(sev, f"The CPU protection policer is dropping {short} traffic" + (" right now" if grew or c["drop_bps"] else ""),
                          f"{K.human_bytes(c['exceeded'])} dropped of {K.human_bytes(tot)} ({c['drop_pct']}%), limit {c['rate_pps']} pps"))
    copp_rows.sort(key=lambda c: -c["exceeded"] * 1e12 - c["conformed"])
    if copp is not None and not any(c["exceeded"] for c in copp):
        f.append(make("ok", "No control-plane policer (CoPP) drops", f"{len(copp)} classes checked, none exceeded"))
    elif copp is None:
        f.append(make("info", "CoPP counters could not be read", CMDS[0]))
    punt_rows = []
    if punt is not None:
        tot = sum(p["rcvd"] for p in punt) or 1
        for p in sorted(punt, key=lambda p: -p["rcvd"])[:5]:
            grew, secs = K.delta(K.key(rt, "punt:%d" % p["cause"]), p["rcvd"])
            p["share_pct"] = K.pct(p["rcvd"], tot)
            p["pps"] = round(grew / secs, 1) if grew is not None and secs and secs > 1 else None
            punt_rows.append(p)
        drops = [p for p in punt if p["dropped"]]
        for p in drops:
            f.append(make("warning", f"Packets to the CPU were dropped for: {p['info']}", f"{p['dropped']} dropped of {p['rcvd']} received"))
        if punt_rows:
            top = punt_rows[0]
            f.append(make("info", f"Most traffic sent to the CPU is '{top['info']}'", f"{top['rcvd']} packets, {top['share_pct']}% of all punted traffic" + (f", now {top['pps']} pps" if top["pps"] is not None else "")))
    else:
        f.append(make("info", "CPU punt causes could not be read", CMDS[1]))
    tcam_rows = []
    if tcam:
        tcam_rows = sorted(tcam, key=lambda t: -t["pct"])[:8]
        for t in tcam:
            if t["pct"] >= TCAM_WARN and t["max"]:
                f.append(make("critical" if t["pct"] >= TCAM_CRIT else "warning", f"The {t['table']} table is {t['pct']}% full", f"{t['used']} of {t['max']} entries ({t['kind']}, {t['dir']})"))
        if tcam_rows[0]["pct"] < TCAM_WARN:
            f.append(make("ok", "Forwarding and ACL tables have plenty of room", f"fullest is {tcam_rows[0]['table']} at {tcam_rows[0]['pct']}%"))
    else:
        f.append(make("info", "Table utilisation could not be read", CMDS[2]))
    return {"available": True, "copp": copp_rows[:10], "punt": punt_rows, "tcam": tcam_rows, "findings": f,
            "explain": "This shows whether the switch's CPU is being protected from too much traffic (CoPP drops), what kinds of packets keep being sent to it, "
                       "and whether the hardware tables that hold ACLs, routes and MAC addresses are filling up."}

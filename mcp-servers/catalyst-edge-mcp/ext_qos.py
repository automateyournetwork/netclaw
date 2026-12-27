"""QoS card (spec 9000 T106): MQC policies per interface, per-class counters with drop %, queue drops, uplinks with no policy, DSCP marking. Read-only."""
from __future__ import annotations
import policy
import qos as Q

ID, TITLE, WIDTH, EVERY = "qos", "Quality of service", 12, 30

CHAT_HINT = (
    "QoS on this switch is MQC (class-map / policy-map / service-policy, 8 egress queues per port). Live: edge_posture issues in area qos, "
    "device_show('show policy-map interface <if>' | 'show class-map' | 'show policy-map'). API: /edge/api/ext/qos. "
    "RFC 4954 is NOT QoS (SMTP AUTH); look up RFC 2474/2475 (DiffServ), 4594 (class guidelines), 3168 (ECN) with the rfc-mcp tool. Skill: edge-qos."
)

DROP_ATTENTION, DROP_HIGH = 1.0, 5.0
MAX_QUEUE_IFS = 4

HTML = '<div id="qos_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('qos_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>QoS data unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
const chip=(t,c)=>'<span class="chip '+c+'">'+esc(t)+'</span>';
const pols=d.policies||[];
const N=v=>v==null?'':Number(v).toLocaleString('en-US');
const hasRate=p=>p.classes.some(c=>c.offered_bps||c.drop_bps);
const hasQ=p=>p.classes.some(c=>c.bandwidth||c.police);
const hb=n=>n>=1e9?(n/1e9).toFixed(2)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':n>=1e3?(n/1e3).toFixed(1)+' kB':n+' B';
let h='<div class=row>'+chip(pols.length+' policy attachment'+(pols.length==1?'':'s'),pols.length?'ok':'warn')+' '+chip((d.uplinks_without_policy||[]).length+' uplink'+((d.uplinks_without_policy||[]).length==1?'':'s')+' without policy',(d.uplinks_without_policy||[]).length?'warn':'ok')+
 (d.mls_qos?' '+chip('mls qos '+(d.mls_qos.enabled?'enabled':'disabled'),''):'')+'</div>';
if(d.errors&&d.errors.length)h+='<p class=mut>Unknown: '+d.errors.map(esc).join('; ')+'</p>';
if(!pols.length)h+='<p class=mut>No service-policy is attached to any interface.</p>';
for(const p of pols){
 h+='<h3>'+esc(p.interface)+' '+esc(p.direction)+' '+esc(p.policy)+'</h3>'+((p.shared_with||[]).length?'<p class=mut>Shared counters: the switch counts per policy and class, not per port, so these numbers are the same for '+p.shared_with.map(esc).join(', ')+' (all ports with this '+esc(p.direction)+' policy). Use the interface counters for per-port traffic.</p>':'')+'<table><tr><th>Class<th class=num>Packets<th class=num>Drops<th>Drop %<th class=num>'+(hasRate(p)?'Rate (switch, offered / drop bps)':'Rate (packets/s, from two readings)')+'</th>'+(hasQ(p)?'<th>Queue</th>':'')+'</tr>';
 for(const c of p.classes){const pc=Math.min(100,c.drop_pct||0);
  h+='<tr><td>'+esc(c.name)+(c.priority?' '+chip('priority','ok'):'')+'<td class=num>'+N(c.packets)+'<td class=num>'+N(c.drops)+
   '<td><div style="background:#2a2f3a;width:90px;height:8px;display:inline-block;border-radius:3px;vertical-align:middle"><div style="width:'+pc+'%;height:8px;border-radius:3px;background:'+(pc>=5?'#e5534b':pc>=1?'#d4a72c':'#3fb950')+'"></div></div> '+esc(pc)+'%'+
   '<td class=num>'+(hasRate(p)?N(c.offered_bps)+' / '+N(c.drop_bps):(c.rate_pps==null?'<span class=mut>measuring\u2026</span>':N(c.rate_pps)+' pkt/s'))+'</td>'+(hasQ(p)?'<td>'+esc(c.bandwidth||c.police||'')+'</td>':'')+'</tr>'}
 h+='</table>'}
if(d.queue_stats&&Object.keys(d.queue_stats).length){h+='<h3>Hardware queue counters (bytes, best effort)</h3>';
 for(const k in d.queue_stats){h+='<div class=row>'+esc(k)+': '+d.queue_stats[k].map(q=>chip('Q'+q.queue+' '+hb(q.enqueued)+' enqueued / '+hb(q.dropped)+' dropped',q.dropped?'warn':'')).join(' ')+'</div>'}}
if(d.uplinks_without_policy&&d.uplinks_without_policy.length)h+='<h3>Uplinks with no service-policy</h3><div class=row>'+d.uplinks_without_policy.map(u=>chip(u,'warn')).join(' ')+'</div>';
if(d.dscp&&d.dscp.length){h+='<h3>DSCP matching and marking</h3><table><tr><th>Policy<th>Class<th>Match<th>Set</tr>'+d.dscp.map(r=>'<tr><td>'+esc(r.policy)+'<td>'+esc(r.class)+'<td>'+esc(r.match)+'<td>'+esc(r.set)+'</tr>').join('')+'</table>'}
el.innerHTML=h}"""


def _run(rt, cmd, errs=None, label=""):
    if not policy.qos_show(cmd):
        return ""
    try:
        return rt.device().t.run(cmd)
    except Exception:  # noqa: BLE001
        return ""


_PREV = {}        # (interface, direction, class) -> (monotonic seconds, packets): the previous reading, for a rate


def _add_rates(pols):
    """This policy prints no 'offered rate' lines, so work the packets/s out from two counter readings (needs the previous reading, 10 s or more old)."""
    import time
    now = time.monotonic()
    for p in pols:
        for c in p["classes"]:
            k = (p["interface"], p["direction"], c["name"])
            prev = _PREV.get(k)
            c["rate_pps"] = None
            if prev and now - prev[0] >= 10 and c["packets"] >= prev[1]:
                c["rate_pps"] = round((c["packets"] - prev[1]) / (now - prev[0]), 1)
                c["rate_window_s"] = round(now - prev[0])
            if not prev or now - prev[0] >= 10:
                _PREV[k] = (now, c["packets"])


def _mark_shared(pols):
    """Verified on the real switch (2026-12-27): `show policy-map interface` prints the SAME class counters for two ports that carry the same policy in the
    same direction, although their interface counters differ by a factor of 100 (Gi1/0/1 114 k packets in, Ap1/0/1 12.9 M). The switch counts per policy
    and class, not per port. When the printed counters of two or more ports are identical, say so instead of letting them read as per-port figures."""
    groups = {}
    for p in pols:
        groups.setdefault((p["direction"], p["policy"]), []).append(p)
    for (_d, _pol), g in groups.items():
        for p in g:
            same = [q["interface"] for q in g if q is not p and [(c["name"], c["packets"], c["drops"]) for c in q["classes"]] == [(c["name"], c["packets"], c["drops"]) for c in p["classes"]]
                    and any(c["packets"] for c in p["classes"])]
            p["shared_with"] = same


def collect(rt):
    try:
        errors = []
        pols = Q.parse_policy_interface(_run(rt, "show policy-map interface"))
        if pols is None:
            # No policies at all prints nothing on some trains: confirm the QoS CLI exists before calling it "none".
            if Q.parse_policy_maps(_run(rt, "show policy-map")) is None:
                return {"available": False, "error": "policy-map output unreadable or QoS not supported"}
            pols = []
        _add_rates(pols)
        _mark_shared(pols)
        cmaps = Q.parse_class_maps(_run(rt, "show class-map"))
        if cmaps is None:
            errors.append("class-maps")
        status = Q.parse_if_status(_run(rt, "show interfaces status"))
        if status is None:
            errors.append("interface status (uplink check)")
        attached = {Q.short_name(p["interface"]) for p in pols if p["direction"] == "output"} | {Q.short_name(p["interface"]) for p in pols}
        missing = [u for u in Q.uplinks(status) if Q.short_name(u) not in attached]
        qstats = {}
        for p in [x for x in pols if x["direction"] == "output"][:MAX_QUEUE_IFS]:   # best effort: command differs between trains
            qs = Q.parse_queue_stats(_run(rt, f"show platform hardware fed switch active qos queue stats interface {p['interface']}"))
            if qs:
                qstats[p["interface"]] = qs
        return {"available": True, "policies": pols, "class_maps": len(cmaps or []), "uplinks_without_policy": missing, "queue_stats": qstats,
                "mls_qos": Q.parse_mls_qos(_run(rt, "show mls qos")), "dscp": Q.dscp_summary(pols), "errors": errors,
                "status_known": status is not None}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False:
        return out
    for p in data.get("policies") or []:
        where = f"{p['interface']} {p['direction']} {p['policy']}"
        cl = p["classes"]
        for c in cl:
            pct = c.get("drop_pct") or 0
            if pct >= DROP_HIGH:
                out.append({"severity": "high", "title": f"QoS drops {pct}% in class {c['name']} ({p['interface']})", "detail": f"{where}: {c['drops']} drops of {c['packets']} packets."})
            elif pct >= DROP_ATTENTION:
                out.append({"severity": "attention", "title": f"QoS drops {pct}% in class {c['name']} ({p['interface']})", "detail": f"{where}: {c['drops']} drops of {c['packets']} packets."})
            if c.get("priority") and c.get("drops"):
                out.append({"severity": "attention", "title": f"Priority class {c['name']} is dropping on {p['interface']}",
                            "detail": f"{where}: the priority queue exceeds its policer; check the priority share against the voice load."})
        prio = [c for c in cl if c.get("priority") and c["packets"] > 0]
        starved = [c for c in cl if not c.get("priority") and c["packets"] > 100 and c["drops"] >= c["packets"] * 0.99]
        if prio and starved:
            out.append({"severity": "high", "title": f"Possible priority starvation on {p['interface']}",
                        "detail": f"{where}: class {', '.join(c['name'] for c in starved)} loses nearly every packet while priority class {prio[0]['name']} is active."})
        if cl and all(c["packets"] == 0 for c in cl):
            out.append({"severity": "info", "title": f"Policy {p['policy']} on {p['interface']} has matched no packets",
                        "detail": f"{where}: every class counter is zero (idle port, wrong direction or classification never matches)."})
    for ifn, qs in (data.get("queue_stats") or {}).items():
        for q in qs:
            tot = q["enqueued"] + q["dropped"]
            pct = 100.0 * q["dropped"] / tot if tot else 0.0
            if q["dropped"] and pct >= DROP_ATTENTION:
                out.append({"severity": "high" if pct >= DROP_HIGH else "attention", "title": f"Hardware queue {q['queue']} drops on {ifn}",
                            "detail": f"{q['dropped']} of {tot} packets dropped ({pct:.1f}%)."})
    for u in data.get("uplinks_without_policy") or []:
        out.append({"severity": "attention", "title": f"Uplink {u} has no QoS service-policy", "detail": "Connected uplink with no input or output policy: traffic is best effort."})
    return out

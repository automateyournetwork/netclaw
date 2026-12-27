"""Hardware queue statistics card (spec 9000 gap g1): per-port, per-queue enqueued and dropped traffic straight from the forwarding ASIC.

Works with NO QoS policy configured (the 8 egress queues always exist), which the QoS card cannot show. Read-only: `show interfaces status`
and `show platform hardware fed switch active qos queue stats interface <port>`. 26.02 reports BYTES since boot, so this card says bytes."""
from __future__ import annotations
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "qosq", "Queue statistics (hardware)", 6, 30
SECTION = "interfaces"
MAX_PORTS = 4
DROP_WARN, DROP_CRIT = 1.0, 5.0
HTML = '<div id="qosq_body" class=mut>Loading...</div>'
JS = K.js("qosq", r"""
for(const p of (d.ports||[])){
 html+=h3(p.port+' ('+p.unit+' since boot)');
 html+=tab(['Queue','Enqueued','Dropped','Drop %','Share of traffic'],p.queues.map(q=>[ 'Q'+q.queue, hb(q.enqueued), {chip:[hb(q.dropped),q.dropped?'warn':'ok']}, q.drop_pct+'%', q.share_pct+'%']));
}
if(d.skipped)html+='<p class=mut>'+esc(d.skipped)+'</p>';
if(!(d.ports||[]).length)html+='<p class=mut>No connected port to read.</p>';
""")


def _pick(status, own_first="Ap"):
    conn = [p["port"] for p in status or [] if p["status"] == "connected"]
    conn.sort(key=lambda n: (not n.startswith(own_first), n))
    return conn


def collect(rt):
    return K.ttl(K.key(rt, "qosq"), 15, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt):
    st = K.run(rt, "show interfaces status")
    status = D.parse_if_status(st) if st is not None else None
    if status is None:
        return {"available": False, "error": "interface list could not be read"}
    conn = _pick(status)
    chosen = conn[:MAX_PORTS]
    res = K.run_many(rt, [f"show platform hardware fed switch active qos queue stats interface {K.long_name(p)}" for p in chosen])
    ports, findings, unread = [], [], []
    for p in chosen:
        parsed = D.parse_fed_queues(res.get(f"show platform hardware fed switch active qos queue stats interface {K.long_name(p)}"))
        if not parsed:
            unread.append(p)
            continue
        qs = parsed["queues"]
        tot_enq = sum(q["enqueued"] for q in qs)
        tot_drop = sum(q["dropped"] for q in qs)
        for q in qs:
            q["drop_pct"] = K.pct(q["dropped"], q["enqueued"] + q["dropped"])
            q["share_pct"] = K.pct(q["enqueued"], tot_enq)
        grew, _ = K.delta(K.key(rt, "qosq:" + p), tot_drop)
        ports.append({"port": p, "unit": parsed["unit"], "queues": qs, "total_enqueued": tot_enq, "total_dropped": tot_drop, "drops_growing": bool(grew)})
        worst = max(qs, key=lambda q: q["drop_pct"])
        if tot_drop and worst["drop_pct"] >= DROP_WARN:
            findings.append(make("critical" if worst["drop_pct"] >= DROP_CRIT else "warning", f"Queue {worst['queue']} on {p} is dropping traffic" + (" and still is" if grew else ""),
                                 f"{K.human_bytes(worst['dropped'])} dropped of {K.human_bytes(worst['enqueued'] + worst['dropped'])} ({worst['drop_pct']}%)"))
        elif tot_drop:
            findings.append(make("warning" if grew else "info", f"{p} has dropped a little traffic in its queues" + (" (still increasing)" if grew else " (not increasing)"),
                                 f"{K.human_bytes(tot_drop)} dropped in total, {K.human_bytes(tot_enq)} sent"))
        elif tot_enq:
            if qs and qs[0]["share_pct"] >= 99:
                findings.append(make("info", f"All traffic on {p} uses the default queue (Q0): no QoS marking is steering traffic into other queues", f"Q0 carried {qs[0]['share_pct']}% of {K.human_bytes(tot_enq)}"))
            else:
                findings.append(make("ok", f"No queue drops on {p}", f"{K.human_bytes(tot_enq)} sent across the queues"))
    if not ports and chosen:
        return {"available": False, "error": "queue statistics could not be read for " + ", ".join(chosen)}
    for p in unread:
        findings.append(make("info", f"Queue statistics for {p} could not be read", "command failed or printed nothing"))
    if not chosen:
        findings.append(make("info", "No connected port to read queue statistics from", f"{len(status)} ports listed, none connected"))
    skipped = f"Showing {len(chosen)} of {len(conn)} connected ports (the app-hosting port first)." if len(conn) > len(chosen) else ""
    return {"available": True, "ports": ports, "skipped": skipped, "findings": findings,
            "explain": "Each port has eight hardware queues; this shows how much traffic each queue carried and how much it had to throw away since the switch booted, with or without a QoS policy."}

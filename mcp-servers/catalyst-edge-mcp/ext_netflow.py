"""NetFlow / IPFIX local collector card (spec 9000, T107). Read-only: shows what the on-Border collector (flowstore.py) has aggregated."""
import os

ID = "netflow"
TITLE = "NetFlow / IPFIX flows"
WIDTH = 12
EVERY = 20
GAP_MIN = 5          # minutes without records, after exports had started, before "collector gap"
SUMMARY_TOP = 16      # rows per top-N list in the card (the river diagram needs more than the table)
SERIES_MIN = 60       # per-minute flows/bytes history returned as `series` (bounded: the store keeps at most 120 rows of it)
TOP_PCT = 80         # one source above this share of the window's bytes is flagged
HTML = '<style>#netflow_body td+td,#netflow_body th+th{white-space:nowrap;text-align:right}#netflow_body td+td{font-variant-numeric:tabular-nums}</style><div id="netflow_body" class="mut">loading...</div>'
JS = r"""d => {
  const b = document.getElementById('netflow_body'); if (!b) return;
  if (d.available === false) { b.innerHTML = '<span class=mut>' + esc(d.error || 'unavailable') + '</span>'; return; }
  const hb = n => n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB' : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : n >= 1e3 ? (n / 1e3).toFixed(1) + ' kB' : n + ' B';
  const age = s => s == null ? 'never' : (s < 120 ? Math.round(s) + 's' : s < 7200 ? Math.round(s / 60) + 'm' : Math.round(s / 3600) + 'h') + ' ago';
  const bar = (n, t) => '<div style="background:#2a3a55;height:6px;width:100%"><div style="background:#4aa3ff;height:6px;width:' + (t ? Math.min(100, 100 * n / t) : 0).toFixed(1) + '%"></div></div>';
  const PORTS = {22:'SSH',443:'RESTCONF/HTTPS',830:'NETCONF',9339:'gNMI',179:'BGP',123:'NTP',53:'DNS',161:'SNMP',162:'SNMP trap',514:'syslog',2055:'NetFlow',80:'HTTP',8443:'CatClaw HTTPS',1812:'RADIUS',49:'TACACS+'};
  const HOSTS = d.roles || {};
  const host = a => HOSTS[a] ? a + ' (' + HOSTS[a] + ')' : a;
  const port = p => { const m = /^(\w+)\/(\d+)$/.exec(p); return m && PORTS[m[2]] ? p + ' ' + PORTS[m[2]] : p; };
  const nm = k => { if (k === '~other') return '(other)'; k = String(k);
    if (k.indexOf('>') > 0) { const m = /^(\S+?)>(\S+)(?:\s+(\S+))?$/.exec(k); if (m) return esc(host(m[1]) + ' > ' + host(m[2]) + (m[3] ? ' ' + port(m[3]) : '')); }
    return esc(/^\w+\/\d+$/.test(k) ? port(k) : host(k)); };
  const s = d.summary, h = d.health;
  const rows = (a, f) => (a || []).map(f).join('') || '<tr><td class=mut>no flows yet</td></tr>';
  const tk = rows(s.talkers, x => '<tr><td>' + nm(x.key) + '</td><td>' + hb(x.bytes) + '</td><td style="width:35%">' + bar(x.bytes, s.bytes) + '</td></tr>');
  const pm = rows(s.ports, x => '<tr><td>' + nm(x.key) + '</td><td>' + hb(x.bytes) + '</td><td>' + (s.bytes ? (100 * x.bytes / s.bytes).toFixed(1) : 0) + '%</td></tr>');
  const cv = rows(s.conversations, x => '<tr><td>' + nm(x.key) + '</td><td>' + hb(x.bytes) + '</td><td style="white-space:nowrap">' + x.flows.toLocaleString('en-US') + '</td></tr>');
  const ds = rows(s.dscp, x => '<tr><td>DSCP ' + esc(x.dscp) + '</td><td>' + hb(x.bytes) + '</td><td>' + (s.bytes ? (100 * x.bytes / s.bytes).toFixed(1) : 0) + '%</td></tr>');
  const ex = Object.keys(h.exporters || {});
  const dis = d.enabled === false ? '<div><b>Collector disabled</b> (NETCLAW_EDGE_FLOW_PORT=0)</div>' : (d.disabled ? '<div><b>Collector not listening:</b> ' + esc(d.disabled) + '</div>' : '');
  b.innerHTML = dis + '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px">' +
    '<div><h3>Top talkers (last ' + s.window_min + ' min)</h3><table>' + tk + '</table></div>' +
    '<div><h3>Protocol / port mix</h3><table>' + pm + '</table></div>' +
    '<div><h3>Top conversations</h3><table><tr><th>src&gt;dst proto/port</th><th>bytes</th><th style="white-space:nowrap;min-width:4.5em">flows</th></tr>' + cv + '</table></div>' +
    '<div><h3>DSCP mix (QoS)</h3><table>' + ds + '</table></div>' +
    '<div><h3>Collector</h3><table><tr><td>total</td><td>' + hb(s.bytes) + ', ' + s.flows + ' flows</td></tr>' +
    '<tr><td>flow rate</td><td>' + s.flows_per_min.toFixed(1) + '/min</td></tr>' +
    '<tr><td>exporters</td><td>' + (ex.length ? ex.map(esc).join(', ') : 'none') + '</td></tr>' +
    '<tr><td>templates</td><td>' + h.templates + ' (+' + h.options_templates + ' options)</td></tr>' +
    '<tr><td>last record</td><td>' + age(h.last_record_age_s) + '</td></tr>' +
    '<tr><td>shed</td><td>' + h.shed_keys + ' keys, ' + h.shed_minutes + ' minutes</td></tr>' +
    '<tr><td>drops</td><td>' + h.unknown_template_drops + ' unknown-template, ' + h.decode_errors + ' bad</td></tr></table></div></div>';
}"""

CHAT_HINT = ("NetFlow/IPFIX: the Border collects flow exports from the switch on UDP 2055 (card 'netflow', 24 h of 1-minute aggregates; "
             "top talkers, protocol/port mix, conversations, DSCP mix). Use skill edge-netflow to interpret it; the switch-side export config is a staged lab change.")


def collect(rt):
    try:
        fs = getattr(rt, "flows", None)
        if fs is None:
            return {"available": True, "enabled": False, "summary": _empty(), "series": [], "health": _hempty(), "disabled": None, "gap_min": GAP_MIN}
        sm = fs.summary(15, SUMMARY_TOP)
        return {"available": True, "enabled": True, "disabled": fs.disabled or None, "summary": sm, "roles": _roles(rt, sm), "series": fs.series(SERIES_MIN), "health": fs.health(), "gap_min": GAP_MIN,
                "top_pct": int(os.environ.get("NETCLAW_EDGE_FLOW_TOP_PCT", TOP_PCT))}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def _roles(rt, summary):
    """Who is who, from what the Border already knows: its own interface addresses = CatClaw; C9K_HOST and the switch link address = the switch;
    senders of routing-protocol traffic (OSPF/IS-IS/EIGRP/BGP) seen in the flows and not already named = routing neighbour. Anything else stays a plain address."""
    import re
    import subprocess
    roles = {}
    try:
        out = subprocess.run(["ip", "-o", "-4", "addr"], capture_output=True, text=True, timeout=3).stdout
        for m in re.finditer(r"inet (\d+\.\d+\.\d+\.\d+)/", out):
            if not m[1].startswith("127."):
                roles[m[1]] = "CatClaw"
    except Exception:   # noqa: BLE001
        try:                      # no `ip` in the image: the kernel's own list of local addresses
            txt = open("/proc/net/fib_trie").read()
            for m in re.finditer(r"\|-- (\d+\.\d+\.\d+\.\d+)\n\s+/32 host LOCAL", txt):
                if not m[1].startswith("127."):
                    roles[m[1]] = "CatClaw"
        except Exception:   # noqa: BLE001
            pass
    env = getattr(rt, "env", None) or os.environ
    for k in ("C9K_HOST", "NETCLAW_EDGE_SWITCH_LINK_IP"):
        v = (env.get(k) or ("172.31.254.1" if k.endswith("LINK_IP") else "")) if hasattr(env, "get") else ""
        if v:
            roles[v] = "the switch"
    for c in (summary or {}).get("conversations") or []:
        m = re.match(r"^(\S+?)>(\S+)\s+(\S+)$", str(c.get("key", "")))
        if m and re.match(r"^(OSPF|ISIS|IS-IS|EIGRP|PIM)$|^\w+/(179)$", m[3], re.I) and m[1] not in roles:
            roles[m[1]] = "routing neighbour"
    return roles


def _empty():
    return {"window_min": 15, "bytes": 0, "packets": 0, "flows": 0, "talkers": [], "conversations": [], "ports": [], "dscp": [], "in_if": [], "out_if": [],
            "flows_per_min": 0, "flows_last_min": 0}


def _hempty():
    return {"templates": 0, "options_templates": 0, "exporters": {}, "unknown_template_drops": 0, "decode_errors": 0, "shed_keys": 0, "shed_minutes": 0,
            "shed_templates": 0, "records_total": 0, "last_record_age_s": None}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False or data.get("enabled") is False:
        return out
    h, s = data["health"], data["summary"]
    if data.get("disabled"):
        out.append({"severity": "attention", "title": "NetFlow collector is not listening", "detail": str(data["disabled"])})
    age = h.get("last_record_age_s")
    gap = int(data.get("gap_min", GAP_MIN)) * 60
    if h.get("records_total") and age is not None and age > gap:
        out.append({"severity": "attention", "title": "NetFlow collector gap",
                    "detail": f"No flow records for {int(age // 60)} min although exports had started; check the flow exporter/monitor on the switch and the link to the Border."})
    top_pct = int(data.get("top_pct", TOP_PCT))
    if s["bytes"] >= 1_000_000 and s["talkers"]:
        t = s["talkers"][0]
        if t["key"] != "~other" and 100 * t["bytes"] / s["bytes"] > top_pct:
            out.append({"severity": "attention", "title": f"One source carries {100 * t['bytes'] / s['bytes']:.0f}% of flow bytes",
                        "detail": f"{t['key']} is above {top_pct}% of the last {s['window_min']} min; check for a heavy transfer, scan or loop."})
    if h.get("unknown_template_drops", 0) > 0 and h.get("templates", 0) == 0 or h.get("unknown_template_drops", 0) > 50:
        out.append({"severity": "attention", "title": "NetFlow data dropped for unknown templates",
                    "detail": f"{h['unknown_template_drops']} data sets arrived before their template; raise the exporter's template refresh rate or wait for the next refresh."})
    if h.get("shed_keys", 0) or h.get("shed_minutes", 0) or h.get("shed_templates", 0):
        out.append({"severity": "info", "title": "NetFlow collector is shedding",
                    "detail": f"{h['shed_keys']} keys folded into 'other', {h['shed_minutes']} minutes dropped, {h['shed_templates']} templates refused (memory caps)."})
    return out

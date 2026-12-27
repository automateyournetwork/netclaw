"""Monitors, telemetry subscriptions and decoded SNMP traps card (spec 9000). Read-only: shows state, changes nothing."""
import time

ID = "monitors"
TITLE = "Monitors, subscriptions and traps"
WIDTH = 12
EVERY = 20
HTML = '<div id="monitors_body" class="mut">loading...</div>'
JS = r"""d => {
  const b = document.getElementById('monitors_body'); if (!b) return;
  if (d.available === false) { b.innerHTML = '<span class=mut>' + esc(d.error || 'unavailable') + '</span>'; return; }
  const age = s => s == null ? 'never' : (s < 120 ? Math.round(s) + 's' : s < 7200 ? Math.round(s / 60) + 'm' : Math.round(s / 3600) + 'h') + ' ago';
  const mon = (d.monitors || []).map(m => '<tr><td>' + esc(m.title) + '</td><td>' + (m.enabled ? 'on' : '<b>off</b>') + '</td><td>' + m.hits_24h +
    '</td><td>' + (m.last_hit ? age(d.now - m.last_hit) : '-') + '</td><td>' + m.suppressed + '</td></tr>').join('');
  const sub = (d.subscriptions || []).map(s => '<tr><td>' + esc(s.id) + '</td><td>' + esc(s.kind) + '</td><td>' + esc(s.mode) + (s.interval_s ? ' ' + s.interval_s + 's' : '') +
    '</td><td title="' + esc(s.path || '') + '">' + esc((s.path || '').slice(-56)) + '</td><td>' + esc(s.state) + (s.error ? ' <span class=mut>' + esc(s.error) + '</span>' : '') +
    '</td><td>' + (s.enabled ? age(s.last_age_s) : '-') + '</td></tr>').join('');
  const trp = (d.traps || []).map(t => '<tr><td>' + age(d.now - t.at) + '</td><td>' + esc(t.name || t.oid) + '</td><td>' + esc(t.mib || 'raw') +
    '</td><td>' + esc(t.source || '') + '</td></tr>').join('') || '<tr><td colspan=4 class=mut>no traps received</td></tr>';
  b.innerHTML = '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:12px">' +
    '<div><h3>Syslog monitors</h3><table><tr><th>monitor</th><th>state</th><th>24h</th><th>last</th><th>dedup</th></tr>' + mon + '</table></div>' +
    '<div><h3>Subscriptions</h3><table><tr><th>id</th><th>kind</th><th>mode</th><th>path</th><th>state</th><th>last</th></tr>' + sub + '</table></div>' +
    '<div><h3>Recent traps</h3><table><tr><th>when</th><th>trap</th><th>MIB</th><th>from</th></tr>' + trp + '</table></div></div>';
}"""


def collect(rt):
    try:
        import mibs, subscriptions
        now = time.time()
        mon = getattr(rt, "monitors", None)
        entries = getattr(rt, "sub_catalog", None) or subscriptions.catalog()
        subs = subscriptions.status(entries, rt, getattr(rt, "netconf", None), now)
        grace = now - getattr(rt, "started", now) > 180
        for s in subs:
            s["never_data"] = bool(grace and s["enabled"] and s["last_age_s"] is None and s["state"] in ("no data", "error", "unavailable", "not running"))
        return {"available": True, "now": now, "monitors": mon.status() if mon else [], "monitors_running": mon is not None,
                "subscriptions": subs, "traps": mibs.recent(15)}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def ISSUES(data):
    out = []
    if not data or data.get("available") is False:
        return out
    off = [m["title"] for m in data.get("monitors", []) if not m["enabled"]]
    if off:
        out.append({"severity": "attention", "title": f"{len(off)} syslog monitor(s) disabled",
                    "detail": "Disabled: " + ", ".join(off[:6]) + ". Events of those kinds raise no structured alert."})
    if data.get("monitors") == [] and not data.get("monitors_running", True):
        out.append({"severity": "attention", "title": "Syslog monitors are not running", "detail": "No monitor engine is attached to the syslog feed."})
    for s in data.get("subscriptions", []):
        if s.get("never_data"):
            out.append({"severity": "attention", "title": f"Subscription {s['id']} has never produced data",
                        "detail": f"{s['kind']} {s['path']} is enabled but state is '{s['state']}'" + (f" ({s['error']})" if s.get("error") else "") + "."})
    return out

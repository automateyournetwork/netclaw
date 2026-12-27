"""Time card (spec 9000): the switch clock, NTP state and servers, the Border's own clock against the switch's, and the Border time bridge.

Read-only: `show clock`, `show ntp status`, `show ntp associations`, plus the bridge status file <data>/run/timebridge.json (written by timebridge.py).
NTP is reported exactly as the switch says: not configured / unsynchronized (how many servers, whether any answer) / synchronized with stratum, reference, offset.
Skew is measured as (Border clock - switch clock) at the moment of the read; the read itself takes ~1 s, so under a few seconds is noise."""
from __future__ import annotations
import json
import time
from pathlib import Path

import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "time", "Time and NTP", 6, 30
SECTION = "overview"
SKEW_WARN_S = 5.0
SKEW_CRIT_S = 60.0
BRIDGE_STALE_S = 900
HTML = '<div id="time_body" class=mut>Loading...</div>'
JS = K.js("time", r"""
html+=tab(['','Value'],[['Switch clock',d.switch_clock||'unknown'],['Border clock',d.border_clock||''],['Skew (Border minus switch)',d.skew_s==null?'unknown':d.skew_s+' s'],
 ['NTP',d.ntp?d.ntp.text:'unknown'],['Poll interval',d.ntp&&d.ntp.poll_s?d.ntp.poll_s+' s':'']]);
if((d.servers||[]).length)html+=h3('NTP servers')+tab(['Server','Reference','Stratum','Poll','Reach (octal)','Offset ms','State'],d.servers.map(s=>[s.server,s.ref,s.stratum,s.poll,s.reach_octal,s.offset_ms,{chip:[s.selected?'selected':s.configured?'configured':'peer',s.selected?'ok':'']}]));
if(d.bridge){const b=d.bridge;html+=h3('Border time bridge')+tab(['','Value'],[['Synced',b.synced?'yes':'no'],['Offset from true time',b.offset_s==null?'?':b.offset_s+' s'],['Last sync',b.last_sync_ago||'never'],['Requests served',b.served],['Errors',b.errors],['Last error',b.last_error||''],['Listening on',b.bind||''],['Accuracy',b.accuracy||'']])}
else html+='<p class=mut>Border time bridge: not running (no status file).</p>';
""")


def _bridge(rt, now):
    p = Path((getattr(rt, "env", None) or {}).get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "run" / "timebridge.json"
    try:
        raw = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    ls = raw.get("last_sync")
    ago = None
    try:
        ago = max(0, int(now - float(ls))) if ls else None
    except (TypeError, ValueError):
        pass
    return {"synced": bool(raw.get("synced")), "offset_s": raw.get("offset_s"), "last_sync": ls, "last_sync_ago": (f"{ago} s ago" if ago is not None and ago < 120 else f"{ago // 60} min ago" if ago is not None else None),
            "last_sync_age_s": ago, "served": raw.get("served", 0), "errors": raw.get("errors", 0), "last_error": str(raw.get("last_error") or "")[:160],
            "bind": str(raw.get("bind") or "")[:60], "accuracy": str(raw.get("accuracy") or "")[:80]}


def collect(rt):
    return K.ttl(K.key(rt, "time"), 10, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt, now=time.time):
    r = K.run_many(rt, ["show clock", "show ntp status", "show ntp associations"])
    clk = D.parse_show_clock(r["show clock"]) if r["show clock"] else None
    st = D.parse_ntp_status(r["show ntp status"]) if r["show ntp status"] is not None else None
    assoc = D.parse_ntp_assoc(r["show ntp associations"]) if r["show ntp associations"] is not None else None
    if clk is None and st is None and assoc is None:
        return {"available": False, "error": "the switch clock and NTP state could not be read"}
    t0 = now()
    bridge = _bridge(rt, t0)
    skew = round(t0 - clk["epoch"], 1) if clk else None
    f = []
    n = len(assoc or [])
    reach = [a for a in assoc or [] if a["reach"] > 0]
    sel = next((a for a in assoc or [] if a["selected"]), None)
    pe = st.get("poll_exp") if st else None
    # `show ntp status` reports the poll as a power of two; an unset value prints as 64 (2^64), which is not a real interval
    poll_s = 2 ** int(pe) if isinstance(pe, (int, float)) and 3 <= int(pe) <= 17 else None
    if st and st["state"] == "synchronized":
        off = st["offset_ms"]
        text = f"synchronized, stratum {st['stratum']}" + (f", offset {off} ms" if off is not None else "") + (f", reference {st['reference']}" if st["reference"] else "")
        state = "synchronized"
    elif (st and st["state"] == "not_configured") or (assoc is not None and not n and (st is None or st["state"] != "synchronized")):
        text, state = "not configured (no NTP servers on the switch)", "not_configured"
    elif st is None and assoc is None:
        text, state = "unknown", "unknown"
    else:
        text = f"unsynchronized, stratum {st['stratum'] if st else 16}: " + (f"{n} server(s) configured, none has answered yet" if n and not reach else f"{len(reach)} of {n} server(s) answering" if n else "no servers")
        state = "unsynchronized"
    ntp = {"state": state, "text": text, "poll_s": poll_s}
    via_bridge = bool(bridge and bridge["synced"] and sel and sel["server"].startswith("172.31.254."))
    big = skew is not None and abs(skew) > SKEW_CRIT_S
    if state == "synchronized":
        if st["offset_ms"] is not None and abs(st["offset_ms"]) > (5000 if via_bridge else 1000):   # the Border time bridge is only good to about a second
            f.append(make("warning", "The switch clock is synchronized but its NTP offset is large", text))
        else:
            acc = " (about 1 s accuracy)" if via_bridge else ""
            f.append(make("ok", f"Switch clock is synchronized to {'the Border time bridge' if via_bridge else 'NTP'}{acc}", text))
    elif state == "unknown":
        f.append(make("info", "NTP state could not be read", "show ntp status"))
    else:
        why = "NTP is not configured" if state == "not_configured" else "The switch has not synchronized to any time source"
        msg = f"Clock is unsynchronized: logs and certificates may be wrong. {why}."
        f.append(make("critical" if big else "warning", msg, text + (f"; clock is {skew} s from the Border's" if skew is not None else "")))
    if skew is not None and abs(skew) > SKEW_WARN_S and not big:
        f.append(make("warning", f"The switch clock differs from the Border's by {skew} s", f"switch {time.strftime('%H:%M:%S', time.gmtime(clk['epoch']))} UTC"))
    elif big and state == "synchronized":
        f.append(make("critical", f"The switch clock differs from the Border's by {skew} s even though it reports synchronized", "check the time source"))
    elif skew is not None and abs(skew) <= SKEW_WARN_S:
        f.append(make("ok", "The switch clock agrees with the Border's clock", f"skew {skew} s"))
    if clk and not clk["trusted"] and state == "synchronized":
        f.append(make("info", "The switch marks its own time as not authoritative", "show clock begins with * or ."))
    if bridge is None:
        f.append(make("info", "The Border time bridge is not running", "no timebridge.json status file"))
    elif not bridge["synced"]:
        f.append(make("warning", "The Border time bridge has no good time source, so it cannot serve the switch", bridge["last_error"] or "not synced"))
    elif (bridge["last_sync_age_s"] or 0) > BRIDGE_STALE_S:
        f.append(make("warning", "The Border time bridge has not refreshed its time recently", f"last sync {bridge['last_sync_ago']}"))
    elif bridge["errors"]:
        f.append(make("info", "The Border time bridge has logged errors", (f"{bridge['errors']} error(s), last: {bridge['last_error']}" if bridge.get("last_error") else f"{bridge['errors']} error(s) since the bridge started; the bridge kept no message for them, so the cause is unknown")))
    servers = [{"server": a["server"], "ref": a["ref"], "stratum": a["stratum"], "poll": a["poll"], "reach": a["reach"], "reach_octal": format(a["reach"], "o") if isinstance(a["reach"], int) else a["reach"],
                "offset_ms": a["offset_ms"], "selected": a["selected"], "configured": a["configured"]} for a in assoc or []]
    if clk:
        sc = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(clk["epoch"]))
    else:
        sc = None
    return {"available": True, "switch_clock": sc, "border_clock": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(t0)), "skew_s": skew, "ntp": ntp, "servers": servers,
            "bridge": bridge, "via_bridge": via_bridge, "findings": f,
            "explain": ("Switch clock is synchronized" + (" to the Border time bridge (about 1 s accuracy)" if via_bridge else "") + ": logs and certificates can be trusted."
                        if state == "synchronized" else "Time state could not be read from the switch." if state == "unknown" else "Clock is unsynchronized: logs and certificates may be wrong.")}

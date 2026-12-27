"""Comparison engine (spec 9000): NEIGHBOUR view (NetClaw as a real neighbour) vs INTERNAL view (the switch's own tables).

Pure functions: no I/O, no clock (time is passed in), no globals. Every finding has
  {"severity": healthy|warning|critical|unknown, "type": <one of FINDING_TYPES>, "view": neighbour|internal|both,
   "summary": one line, "detail": longer text}.
A verdict is the worst finding with the order critical > warning > unknown > healthy. A missing view never yields "healthy":
it yields an `unknown` finding, so a protocol can only be healthy when both views were read and agree.
"""
from __future__ import annotations

RANK = {"healthy": 0, "unknown": 1, "warning": 2, "critical": 3}
FINDING_TYPES = ("view_unavailable", "partial_read", "neighbour_state", "missing_neighbour", "flap", "rib_fib_gap",
                 "prefix_mismatch", "prefix_drop", "hold_timer", "identity_mismatch", "originated_missing",
                 "vtep_lost", "evpn_route_drop")
DOWNISH = {"idle (admin)", "idle", "active", "connect", "down", "admin down", "init", "opensent", "openconfirm", "pending"}
WINDOW_S = 600
SAMPLE = 8


def F(sev, typ, view, summary, detail=""):
    return {"severity": sev, "type": typ, "view": view, "summary": summary, "detail": detail}


def _ids(n):
    return {str(x).lower() for x in (n.get("id"), n.get("address"), n.get("name")) if x}


def find(view, idents):
    want = {str(i).lower() for i in idents if i}
    for n in (view or {}).get("neighbours", []):
        if _ids(n) & want:
            return n
    return None


def _sample(items, n=SAMPLE):
    items = sorted(items)
    return ", ".join(items[:n]) + (f" (+{len(items) - n} more)" if len(items) > n else "")


def _sev_state(state):
    return "critical" if str(state).lower() in DOWNISH else "warning"


# ---- observation / history ------------------------------------------------------------------------------------------
def observe(proto, nview, iview, ident, now):
    """Compact record of one tick, kept (bounded) for flap and drop detection."""
    def tab(v):
        return {n["id"]: {"up": n["up"], "state": n["state"], "uptime_s": n.get("uptime_s")} for n in (v or {}).get("neighbours", [])} \
            if (v or {}).get("available") else None
    sw = find(nview, ident.get("switch", []) + [(iview or {}).get("router_id")]) if (nview or {}).get("available") else None
    recv = None
    if (nview or {}).get("available") and (nview.get("routes") or {}).get("by_neighbour") is not None and sw:
        recv = len(nview["routes"]["by_neighbour"].get(sw["id"], []))
    elif (nview or {}).get("available") and (nview.get("routes") or {}).get("count") is not None:
        recv = nview["routes"]["count"]
    return {"t": now, "n": tab(nview), "i": tab(iview), "netclaw_received": recv,
            "switch_rib": ((iview or {}).get("routes") or {}).get("count") if (iview or {}).get("available") else None,
            "bgp_prefixes": {n["id"]: n.get("prefixes") for n in (iview or {}).get("neighbours", []) if n.get("prefixes") is not None},
            "mac": (iview or {}).get("mac_count"), "mac_ip": (iview or {}).get("mac_ip_count")}


def _flap_events(series):
    """series: [(up, uptime_s)] oldest first (None = neighbour absent). Returns (transitions, resets)."""
    tr = rs = 0
    prev = None
    for cur in series:
        up = bool(cur and cur[0])
        if prev is not None:
            pup, pupt = bool(prev and prev[0]), (prev[1] if prev else None)
            if up != pup:
                tr += 1
            elif up and cur[1] is not None and pupt is not None and cur[1] + 1 < pupt:
                rs += 1
        prev = cur
    return tr, rs


def _flaps(history, cur, window_s, now):
    out = []
    hist = [h for h in history if now - h["t"] <= window_s] + [cur]
    if len(hist) < 2:
        return out
    for key, label in (("n", "neighbour"), ("i", "internal")):
        ids = set()
        for h in hist:
            ids |= set((h[key] or {}).keys())
        for nid in sorted(ids):
            series = [((h[key] or {}).get(nid) and ((h[key][nid]["up"]), h[key][nid]["uptime_s"])) or None for h in hist if h[key] is not None]
            if len(series) < 2:
                continue
            tr, rs = _flap_events(series)
            ev = tr + rs
            if ev == 0 or (ev == 1 and tr == 1 and rs == 0):
                continue          # one plain up/down transition is a state change (visible as last-change), not a flap
            sev = "critical" if ev >= 4 else "warning"
            what = "state changes" if rs == 0 else "state changes / uptime resets"
            out.append(F(sev, "flap", label, f"{nid} is flapping ({ev} {what} in {int(window_s / 60)} min, {label} view)",
                         f"{tr} up/down transitions and {rs} uptime resets seen in the {label} view within the last {int(window_s)}s."))
    return out


# ---- the comparison -------------------------------------------------------------------------------------------------
def compare(proto, nview, iview, ident, history=(), now=0.0, window_s=WINDOW_S):
    """-> {"verdict","reason","findings":[...]} for one protocol. `history` = earlier `observe()` records, oldest first."""
    nview, iview = nview or {"available": False, "reason": "not read"}, iview or {"available": False, "reason": "not read"}
    f = []
    prev = history[-1] if history else None
    cur = observe(proto, nview, iview, ident, now)
    n_ok = nview.get("available")
    i_ok = iview.get("available")
    if not n_ok:
        f.append(F("unknown", "view_unavailable", "neighbour", f"{proto.upper()} neighbour view unavailable",
                   f"NetClaw's own view could not be read: {nview.get('reason')}. This is not a healthy result."))
    if not i_ok:
        f.append(F("unknown", "view_unavailable", "internal", f"{proto.upper()} internal view unavailable",
                   f"The switch's own tables could not be read: {iview.get('reason')}. This is not a healthy result."))
    if i_ok:
        for e in iview.get("errors") or []:
            f.append(F("unknown", "partial_read", "internal", f"{proto.upper()}: {e}", "A supporting read failed, so the related check was skipped."))
    if proto == "evpn":
        if i_ok:
            f += _evpn(iview, prev)
            f += _flaps(history, cur, window_s, now)
        return _verdict(proto, f, nview, iview)

    applicable = nview.get("applicable", True)
    switch_ids = list(ident.get("switch", [])) + ([iview.get("router_id")] if i_ok else [])
    sw = find(nview, switch_ids) if n_ok and applicable else None
    nc = find(iview, ident.get("border", [])) if i_ok else None
    P = proto.upper()

    # NetClaw <-> switch session, from each side
    if i_ok and n_ok:
        if sw is None and nc is None:
            f.append(F("critical", "missing_neighbour", "both", f"No {P} adjacency between NetClaw and the switch on either side",
                       "Neither NetClaw's speaker lists the switch nor does the switch list NetClaw."))
        elif sw is None:
            f.append(F("critical", "missing_neighbour", "neighbour", f"{P}: the switch sees NetClaw ({nc['id']}, {nc['state']}) but NetClaw does not list the switch",
                       "One-sided view: NetClaw's speaker has no neighbour matching the switch's link address or router id."))
        elif nc is None:
            f.append(F("critical", "missing_neighbour", "internal", f"{P}: NetClaw sees the switch ({sw['id']}, {sw['state']}) but the switch does not list NetClaw",
                       "One-sided view: the switch has no neighbour matching NetClaw's link address, router id or hostname."))
    elif i_ok and nc is None:
        f.append(F("critical", "missing_neighbour", "internal", f"{P}: the switch has no neighbour for NetClaw", "NetClaw is absent from the switch's table."))
    elif n_ok and applicable and sw is None:
        f.append(F("critical", "missing_neighbour", "neighbour", f"{P}: NetClaw does not list the switch as a neighbour", "The speaker has no neighbour for the switch."))
    for nb, label, who in ((sw, "neighbour", "NetClaw's view of the switch"), (nc, "internal", "the switch's view of NetClaw")):
        if nb is not None and not nb["up"]:
            f.append(F(_sev_state(nb["state"]), "neighbour_state", label, f"{P}: {who} is {nb['state']} ({nb['id']})",
                       f"Expected Established/Full/Up; {label} view reports {nb['state']}."))

    # other neighbours
    if i_ok:
        for n in iview["neighbours"]:
            if n is nc or n["up"]:
                continue
            f.append(F(_sev_state(n["state"]) if proto != "ospf" or n["state"] != "2-Way" else "warning", "neighbour_state", "internal",
                       f"{P}: switch neighbour {n['id']} is {n['state']}", "Not Established/Full/Up on the switch."))
    if n_ok and applicable:
        for n in nview["neighbours"]:
            if n is sw or n["up"] or (proto == "ospf" and n["state"] == "2-Way"):
                continue
            f.append(F(_sev_state(n["state"]), "neighbour_state", "neighbour", f"{P}: NetClaw's neighbour {n['id']} is {n['state']}", "Not Established/Full/Up at NetClaw."))
    if i_ok and n_ok and applicable and proto != "bgp":     # IGPs share a segment: every router should be in both tables
        internal_ids = {key for peer in iview["neighbours"] for key in _ids(peer)}
        neighbour_ids = {key for peer in nview["neighbours"] for key in _ids(peer)}
        for n in nview["neighbours"]:
            if n is sw:
                continue
            if internal_ids.isdisjoint(_ids(n)):
                f.append(F("warning", "missing_neighbour", "neighbour", f"{P}: NetClaw sees {n['id']} but the switch does not", "Known to NetClaw only."))
        for n in iview["neighbours"]:
            if n is nc:
                continue
            if neighbour_ids.isdisjoint(_ids(n)):
                f.append(F("warning", "missing_neighbour", "internal", f"{P}: the switch sees {n['id']} but NetClaw does not", "Known to the switch only."))

    # hold timers
    if n_ok and applicable:
        for n in nview["neighbours"]:
            t, r = n.get("hold_total_s"), n.get("hold_remaining_s")
            if n["up"] and t and r is not None and r < 0.25 * t:
                f.append(F("warning", "hold_timer", "neighbour", f"{P}: hold timer for {n['id']} nearly expired at NetClaw ({round(r)}s of {t}s)", "Hellos/keepalives may be missing."))
    if i_ok:
        for n in iview["neighbours"]:
            r = n.get("hold_remaining_s")
            if n["up"] and r is not None and r <= 3:
                f.append(F("warning", "hold_timer", "internal", f"{P}: hold/dead timer for {n['id']} nearly expired on the switch ({r}s)", "Hellos may be missing."))

    # identity
    if sw and nc:
        if proto == "bgp":
            if iview.get("as") and sw.get("as") and iview["as"] != sw["as"]:
                f.append(F("critical", "identity_mismatch", "both", f"BGP AS mismatch: NetClaw expects the switch in AS {sw['as']}, switch is AS {iview['as']}", ""))
            exp = nview.get("as") or ident.get("netclaw_as")
            if exp and nc.get("as") and nc["as"] != exp:
                f.append(F("critical", "identity_mismatch", "both", f"BGP AS mismatch: switch expects NetClaw in AS {nc['as']}, NetClaw is AS {exp}", ""))
        elif proto == "ospf":
            if iview.get("router_id") and sw["id"] != iview["router_id"]:
                f.append(F("warning", "identity_mismatch", "both", f"OSPF router-id mismatch: NetClaw sees the switch as {sw['id']}, the switch reports {iview['router_id']}", ""))
            if nview.get("router_id") and nc["id"] != nview["router_id"]:
                f.append(F("warning", "identity_mismatch", "both", f"OSPF router-id mismatch: the switch sees NetClaw as {nc['id']}, NetClaw reports {nview['router_id']}", ""))
        elif proto == "eigrp" and iview.get("as") and nview.get("as") and iview["as"] != nview["as"]:
            f.append(F("critical", "identity_mismatch", "both", f"EIGRP AS mismatch: switch AS {iview['as']}, NetClaw AS {nview['as']}", ""))

    # prefixes (only meaningful when the NetClaw<->switch session is up on both sides)
    both_up = bool(sw and nc and sw["up"] and nc["up"])
    orig = set(nview.get("originated") or []) if n_ok else set()
    if both_up:
        rib = set((iview.get("routes") or {}).get("prefixes") or [])
        if proto == "bgp":
            recv = set(((nview.get("routes") or {}).get("by_neighbour") or {}).get(sw["id"], []))
            exp = iview.get("advertised_to_netclaw")
            exp = None if exp is None else set(exp)
        else:
            recv = set((nview.get("routes") or {}).get("prefixes") or []) if nview.get("routes") else None
            exp = (rib - orig) if iview.get("routes") is not None else None
            recv = None if recv is None else recv - orig
        if exp is not None and recv is not None:
            missing = exp - recv
            if missing:
                f.append(F("critical" if not recv else "warning", "prefix_mismatch", "both",
                           f"{P}: {len(missing)} prefix(es) the switch advertises/holds were not received by NetClaw",
                           "Missing at NetClaw: " + _sample(missing)))
            extra = recv - exp - set(iview.get("connected") or []) - orig
            if extra:
                f.append(F("warning", "prefix_mismatch", "both", f"{P}: NetClaw holds {len(extra)} prefix(es) the switch does not advertise/hold",
                           "Only at NetClaw: " + _sample(extra)))
        if orig:
            seen = set(iview.get("originated_seen") or []) if proto == "bgp" else rib
            known = iview.get("originated_seen") is not None if proto == "bgp" else iview.get("routes") is not None
            lost = orig - seen if known else set()
            if lost:
                f.append(F("warning", "originated_missing", "both", f"{P}: NetClaw originates {_sample(lost)} but the switch does not have it",
                           "NetClaw's own prefix did not arrive in the switch's table."))

    # RIB vs FIB
    fib = iview.get("fib") if i_ok else None
    if fib and fib.get("missing"):
        total = (iview.get("routes") or {}).get("count") or 0
        miss = fib["missing"]
        f.append(F("critical" if total and len(miss) * 2 >= total else "warning", "rib_fib_gap", "internal",
                   f"{P}: {len(miss)} of {total} RIB prefix(es) have no FIB (CEF) entry", "In RIB, not in FIB: " + _sample(miss)))

    # prefix-count drops versus the last tick
    if prev:
        pairs = []
        if cur["netclaw_received"] is not None and prev.get("netclaw_received") is not None:
            pairs.append(("neighbour", "prefixes received by NetClaw", prev["netclaw_received"], cur["netclaw_received"]))
        if cur["switch_rib"] is not None and prev.get("switch_rib") is not None:
            pairs.append(("internal", f"{P} routes in the switch RIB", prev["switch_rib"], cur["switch_rib"]))
        for k, v in cur["bgp_prefixes"].items():
            if prev.get("bgp_prefixes", {}).get(k) is not None:
                pairs.append(("internal", f"prefixes received from {k} on the switch", prev["bgp_prefixes"][k], v))
        for view, what, a, b in pairs:
            if b < a:
                f.append(F("critical" if a >= 4 and b * 2 <= a else "warning", "prefix_drop", view, f"{P}: {what} dropped {a} -> {b}", "Compared with the previous tick."))

    f += _flaps(history, cur, window_s, now)
    return _verdict(proto, f, nview, iview)


def _evpn(iview, prev):
    f = []
    peers = iview["neighbours"]
    for n in peers:
        if not n["up"]:
            f.append(F("critical", "neighbour_state", "internal", f"EVPN: remote VTEP {n['id']} is {n['state']}", "NVE peer not UP."))
    for n in iview.get("bgp_evpn_neighbours") or []:
        if not n["up"]:
            f.append(F(_sev_state(n["state"]), "neighbour_state", "internal", f"EVPN: BGP l2vpn-evpn neighbour {n['id']} is {n['state']}", "Not Established."))
    if not peers:
        f.append(F("warning", "missing_neighbour", "internal", "EVPN: no remote VTEPs learned", "`show nve peers` lists none."))
    if prev and prev.get("i") is not None:
        was = {k for k, v in prev["i"].items() if v["up"]}
        now_up = {n["id"] for n in peers if n["up"]}
        for v in sorted(was - now_up):
            f.append(F("critical", "vtep_lost", "internal", f"EVPN: remote VTEP {v} lost since the last tick", "It was UP on the previous tick."))
        for key, label in (("mac", "MAC"), ("mac_ip", "MAC/IP")):
            a, b = prev.get(key), iview.get("mac_count" if key == "mac" else "mac_ip_count")
            if a is not None and b is not None and b < a:
                f.append(F("critical" if a >= 4 and b * 2 <= a else "warning", "evpn_route_drop", "internal", f"EVPN: {label} route count dropped {a} -> {b}", "Compared with the previous tick."))
    return f


def _verdict(proto, findings, nview, iview):
    findings = sorted(findings, key=lambda x: -RANK[x["severity"]])
    worst = findings[0]["severity"] if findings else "healthy"
    crit = sum(1 for x in findings if x["severity"] == "critical")
    warn = sum(1 for x in findings if x["severity"] == "warning")
    if worst == "healthy":
        up = sum(1 for n in (iview or {}).get("neighbours", []) if n["up"])
        reason = f"views agree; {up} neighbour(s) up" if (nview or {}).get("applicable", True) else f"{up} remote VTEP(s) up"
    elif worst in ("critical", "warning"):
        reason = f"{crit} critical, {warn} warning: {findings[0]['summary']}"
    else:
        reason = findings[0]["summary"]
    return {"verdict": worst, "reason": reason, "findings": findings}

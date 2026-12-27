"""Spanning-tree TREE card (spec 9000): per VLAN, where this switch sits in the tree and the role/state of every port, with the neighbour on each port.

This is ONE switch's view. A switch only knows its own ports and the root bridge it was told about (plus the upstream bridge on its root port); it cannot see
how other switches' ports are set. The card says so in its output (`scope`), never draws a guess as fact, and marks what it could not see as unknown.

Reads (all read-only `show`, each its own SSH session, cached): `show spanning-tree summary` + `show vlan brief` + CDP + LLDP (shared, 30 s), and for the
requested VLAN only `show spanning-tree vlan N` + `show spanning-tree vlan N detail` (15 s). `collect(rt)` = the default VLAN; `collect_with(rt, {"vlan": N})`
= VLAN N (validated 1..4094 by `valid_vlan`; nothing else from the request ever reaches a command)."""
from __future__ import annotations
import time
import cardkit as K
import devparse as D
import l2hw
from findings import make

ID, TITLE, WIDTH, EVERY = "stptree", "Spanning-tree tree", 6, 120
SECTION = "interfaces"
DASHBOARD = False   # the dashboard shows this inside the Spanning tree card (ext_stp); /edge/viz reads this card directly
HTML = '<div id="stptree_body" class=mut>Loading...</div>'
JS = K.js("stptree", r"""
const vs=(d.vlans||[]).filter(v=>v.stp).length;
html+='<div class=row>'+chip('VLAN '+(d.vlan==null?'?':d.vlan),'')+' '+chip(vs+' VLAN(s) with spanning tree','')+' '+(d.tree&&d.tree.we_are_root?chip('this switch is the root','warn'):'')+'</div>';
if(d.sentence)html+='<p>'+esc(d.sentence)+'</p>';
html+='<p><a href="/edge/viz#c-stp">Open the STP tree</a> <span class=mut>(3D view, pick the VLAN, click a port)</span></p>';
html+='<p class=mut>'+esc(d.scope||'')+'</p>';
""")
VLAN_MIN, VLAN_MAX = 1, 4094
SHARED_TTL, VLAN_TTL = 30, 15
SCOPE = "This is this switch's view of the tree; other switches' ports are not visible from here."
_ROOTS: dict = {}       # (id(rt), vlan) -> last root address seen
_TC: dict = {}          # (id(rt), vlan) -> last topology-change count seen
_SINCE: dict = {}
_ROLE_WORDS = {
    "root": "the root port: this is the best path from this switch toward the root bridge, so traffic for the root goes out here",
    "designated": "a designated port: this switch is the best path toward the root for the segment on this port, so it forwards traffic there",
    "alternate": "an alternate port: it hears a better path to the root on another port, so it stays blocked as a standby for the root port",
    "backup": "a backup port: it is a second connection to a segment this switch already serves, so it is blocked to prevent a loop",
    "master": "the master port of an MST region boundary",
    "boundary": "a boundary port at the edge of an MST region",
    "disabled": "disabled for spanning tree",
}


def valid_vlan(v):
    """int 1..4094 or None. Accepts an int or a plain decimal string; rejects bools, signs, spaces, hex, floats, anything else."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        n = v
    elif isinstance(v, str) and v.isascii() and v.isdigit() and len(v) <= 4:
        n = int(v)
    else:
        return None
    return n if VLAN_MIN <= n <= VLAN_MAX else None


def reset():
    _ROOTS.clear()
    _TC.clear()
    _SINCE.clear()


def _vlan_id(name):
    digits = "".join(c for c in str(name) if c.isdigit())
    return int(digits) if digits else None


def _short_neighbour(name):
    s = str(name or "")
    s = s.split("(")[0]
    return s.split(".")[0] if "." in s and not s.replace(".", "").isdigit() else s


def neighbours_by_port(cdp, lldp):
    """{long port name: [{name, full, port, via, platform, mgmt}]} from CDP detail and LLDP detail (either may be None = unreadable)."""
    out: dict = {}
    for n in cdp or []:
        if n.get("local"):
            out.setdefault(K.long_name(n["local"]), []).append({"name": _short_neighbour(n["device"]), "full": n["device"].split("(")[0], "port": n.get("remote") or "", "via": "CDP",
                                                                 "platform": n.get("platform") or "", "mgmt": n.get("ip") or "", "caps": n.get("caps") or ""})
    for n in lldp or []:
        if not n.get("local_if"):
            continue
        lst = out.setdefault(K.long_name(n["local_if"]), [])
        name = n.get("system") or n.get("chassis") or "unknown"
        if any(x["name"] == _short_neighbour(name) and x["via"] == "CDP" for x in lst):
            continue
        lst.append({"name": _short_neighbour(name), "full": name, "port": n.get("port_id") or "", "via": "LLDP", "platform": "", "mgmt": n.get("mgmt") or "",
                    "caps": n.get("caps") or ""})
    return out


def is_switch(n):
    """A neighbour that takes part in spanning tree: CDP 'Switch' capability or LLDP 'B' (bridge). Unknown capabilities count as 'maybe' (True)."""
    caps = str((n or {}).get("caps") or "")
    if not caps:
        return True
    return bool("Switch" in caps or "Bridge" in caps or (n.get("via") == "LLDP" and "B" in caps.replace(",", " ").split()) or ("Switch" in caps))


def _port_why(p, vlan, root_is_us):
    role, state = p["role"], p["state"]
    base = _ROLE_WORDS.get(role, "in an unrecognised role")
    if state in ("blocking", "discarding"):
        s = f"This port is {state} for VLAN {vlan} because it is {base}."
        if role == "alternate":
            s += " It will take over if the root port fails."
        return s
    if state in ("learning", "listening"):
        return f"This port is {state} for VLAN {vlan}: it is moving toward forwarding and will carry traffic in a few seconds. It is {base}."
    if state == "broken":
        return f"Spanning tree marked this port inconsistent for VLAN {vlan} ({p.get('broken') or 'reason not shown'}), so it carries no traffic for this VLAN."
    if state == "disabled":
        return f"Spanning tree is disabled on this port for VLAN {vlan}."
    return f"This port is {state or 'in an unknown state'} for VLAN {vlan} and is {base}."


def build_tree(vlan, vtext, dtext, cdp=None, lldp=None, summary=None, now=time.time, rtkey=None):
    """Pure: the two per-VLAN command outputs (+ neighbours) -> the tree dict. `vtext`/`dtext` None = could not be read."""
    v = D.parse_stp_vlan(vtext) if vtext is not None else None
    d = D.parse_stp_vlan_detail(dtext) if dtext is not None else None
    if v is not None and not v.get("exists") or d is not None and not d.get("exists"):
        return {"exists": False, "vlan": vlan, "sentence": f"Spanning tree is not running for VLAN {vlan} on this switch (the VLAN has no active spanning-tree ports, or STP is disabled for it).",
                "ports": [], "findings": [make("info", f"STP is disabled or has no active ports on VLAN {vlan}", "show spanning-tree vlan %d: no instance" % vlan)]}
    if v is None and d is None:
        return None
    unread = [n for n, x in (("port table", v), ("port detail", d)) if x is None]
    v, d = v or {"root": {}, "bridge": {}, "ports": []}, d or {"ports": [], "bridge": {}, "root": {}}
    root = dict(v.get("root") or {})
    droot = d.get("root") or {}
    bridge = dict(v.get("bridge") or {}) or dict(d.get("bridge") or {})
    we_root = bool(root.get("is_root") or d.get("we_are_root"))
    rp_addr = root.get("address") or droot.get("address") or ""
    rp_prio = root.get("priority") if root.get("priority") is not None else droot.get("priority")
    root_port = root.get("port") or d.get("root_port") or ""
    cost = root.get("cost") if root.get("cost") else d.get("root_cost", 0)
    nbrs = neighbours_by_port(cdp, lldp)
    det = {p["port"]: p for p in d.get("ports", [])}
    names = {K.long_name(p["port"]): p for p in v.get("ports", [])}
    order = list(dict.fromkeys([K.long_name(p["port"]) for p in v.get("ports", [])] + list(det)))
    ports = []
    for long in order:
        t, e = names.get(long) or {}, det.get(long) or {}
        role, state = e.get("role") or t.get("role") or "", e.get("state") or t.get("state") or ""
        up = e.get("designated_bridge") or {}
        p = {"port": long, "short": (t.get("port") or long), "role": role, "state": state, "cost": e.get("cost") if e.get("cost") is not None else t.get("cost"),
             "prio": e.get("prio") if e.get("prio") is not None else t.get("prio"), "nbr": e.get("port_no") or t.get("nbr"), "type": t.get("type", ""),
             "edge": bool(t.get("edge") or e.get("edge")), "p2p": bool(t.get("p2p") or e.get("link_type", "").startswith("point")), "shared": bool(t.get("shared") or e.get("link_type") == "shared"),
             "bpdu_guard": bool(e.get("bpdu_guard")) if e else None, "root_guard": bool(e.get("root_guard")) if e else None, "loop_guard": bool(e.get("loop_guard")) if e else None,
             "designated_bridge": up, "designated_port": e.get("designated_port", ""), "designated_cost": e.get("designated_cost"),
             "bpdu_sent": e.get("bpdu_sent"), "bpdu_received": e.get("bpdu_received"), "broken": e.get("broken", ""),
             "neighbours": nbrs.get(long, [])}
        p["neighbour"] = p["neighbours"][0] if p["neighbours"] else None
        p["why"] = _port_why(p, vlan, we_root)
        ports.append(p)
    rport = next((p for p in ports if p["role"] == "root"), None)
    upstream = None
    if rport and rport["designated_bridge"].get("address"):
        ub = rport["designated_bridge"]
        upstream = {"priority": ub.get("priority"), "address": ub["address"], "is_root": ub["address"] == rp_addr, "path_cost_to_root": rport.get("designated_cost"),
                    "name": rport["neighbour"]["name"] if rport["neighbour"] else "", "port": rport["neighbour"]["port"] if rport["neighbour"] else ""}
    nfwd = sum(1 for p in ports if p["state"] == "forwarding")
    nblk = sum(1 for p in ports if p["state"] in ("blocking", "discarding"))
    base = (rp_prio or 0) - (rp_prio or 0) % 4096 if rp_prio is not None else None
    tc_age_s = d.get("tc_age_s")
    if we_root:
        sentence = f"VLAN {vlan}: this switch IS the root bridge (priority {rp_prio}). {nfwd} port(s) forward, {nblk} blocked; every port toward other switches is designated."
    elif rp_addr and root_port:
        who = f" ({rport['neighbour']['name']})" if rport and rport["neighbour"] else ""
        via = rport["short"] if rport else root_port
        hops = ("The neighbour on that port is the root itself." if upstream and upstream["is_root"] else
                "At least one more switch sits between them that this switch cannot see." if upstream else "")
        sentence = (f"VLAN {vlan}: the root bridge is {rp_addr} (priority {rp_prio}). This switch reaches it through {via}{who} with path cost {cost}. "
                    f"{hops} {nfwd} port(s) forward, {nblk} blocked.").replace("  ", " ")
    else:
        sentence = f"VLAN {vlan}: this switch is not seeing a root bridge yet (no root port and it is not the root). Spanning tree may still be converging."
    f = []
    key = (rtkey, vlan)
    if rtkey is not None:
        old = _ROOTS.get(key)
        if old is not None and rp_addr and old != rp_addr:
            f.append(make("warning", f"The root bridge for VLAN {vlan} changed (was {old}, now {rp_addr})", "seen between two reads by this process"))
        if rp_addr:
            _ROOTS[key] = rp_addr
        tc, oldtc = d.get("tc_count"), _TC.get(key)
        if oldtc is not None and tc is not None and tc > oldtc:
            f.append(make("warning", f"Topology changes in VLAN {vlan} are rising ({oldtc} to {tc} since the last read): something is flapping", f"last from {d.get('tc_from') or 'unknown'}"))
        if tc is not None:
            _TC[key] = tc
    if tc_age_s is not None and d.get("tc_count"):
        ev = f"{d['tc_count']} change(s) since boot, last {d['tc_age']} ago" + (f" from {d['tc_from']}" if d.get("tc_from") else "")
        if tc_age_s < 300:
            f.append(make("warning", f"Spanning tree in VLAN {vlan} changed topology in the last 5 minutes", ev))
        elif tc_age_s < 3600:
            f.append(make("info", f"Spanning tree in VLAN {vlan} changed topology within the hour", ev))
    if not we_root and not rp_addr:
        f.append(make("info", f"VLAN {vlan}: no root bridge is visible to this switch yet", "show spanning-tree vlan %d" % vlan))
    for p in ports:
        if p["state"] in ("blocking", "discarding") and p["neighbour"] and not p["edge"] and any(is_switch(n) for n in p["neighbours"]):
            f.append(make("warning", f"{p['short']} (toward {p['neighbour']['name']}) is {p['state']} in VLAN {vlan}: it carries no traffic for this VLAN",
                          f"role {p['role']}; expected only for a redundant link"))
        elif p["state"] in ("blocking", "discarding"):
            f.append(make("info", f"{p['short']} is {p['state']} in VLAN {vlan}", f"role {p['role']}"))
        if p["state"] == "broken":
            f.append(make("critical", f"{p['short']} is spanning-tree inconsistent in VLAN {vlan}", p["broken"]))
    if base == 32768 and not we_root and rp_addr:
        f.append(make("warning", f"The root bridge for VLAN {vlan} has the default priority (32768): it was elected by lowest MAC address, not by design",
                      f"root {rp_addr} priority {rp_prio}"))
    elif base == 32768 and we_root and any(is_switch(n) for p in ports for n in p["neighbours"]):
        f.append(make("warning", f"This switch is the root for VLAN {vlan} with the default priority and other switches are attached: set the priority on the intended root", f"priority {rp_prio}"))
    edge_open = [p["short"] for p in ports if p["edge"] and not p["bpdu_guard"] and not p["root_guard"]] if d.get("ports") else []
    if edge_open:
        f.append(make("info", f"{len(edge_open)} edge (PortFast) port(s) in VLAN {vlan} have neither BPDU guard nor root guard", ", ".join(edge_open[:6])))
    for u in unread:
        f.append(make("info", f"Could not read the {u} for VLAN {vlan}", "the command failed or its output was not understood"))
    if not [x for x in f if x["severity"] in ("warning", "critical")] and not unread:
        f.append(make("ok", f"Spanning tree for VLAN {vlan} looks normal from this switch", f"{nfwd} forwarding, {nblk} blocked"))
    return {"exists": True, "vlan": vlan, "instance": v.get("instance") or d.get("instance") or f"VLAN{vlan:04d}", "protocol": v.get("protocol") or d.get("protocol") or "",
            "we_are_root": we_root, "root": {"priority": rp_prio, "base_priority": base, "address": rp_addr, "port": root_port, "cost": cost},
            "bridge": bridge, "hello": root.get("hello") or d.get("hello"), "max_age": root.get("max_age") or d.get("max_age"), "forward_delay": root.get("forward_delay") or d.get("forward_delay"),
            "tc": {"count": d.get("tc_count"), "age_s": tc_age_s, "age": d.get("tc_age", ""), "from": d.get("tc_from", ""), "flag": bool(d.get("tc_flag"))},
            "upstream": upstream, "ports": ports, "counts": {"forwarding": nfwd, "blocking": nblk, "total": len(ports)},
            "sentence": sentence, "findings": f, "unread": unread}


def _shared(rt):
    def go():
        r = K.run_many(rt, ("show spanning-tree summary", "show vlan brief", "show cdp neighbors detail", "show lldp neighbors detail"), workers=2)
        return r if any(v is not None for v in r.values()) else None
    return K.ttl(K.key(rt, "stptree:shared"), SHARED_TTL, go)


def collect(rt):
    return collect_with(rt, {})


def collect_with(rt, params):
    try:
        shared = _shared(rt)
        if shared is None:
            return {"available": False, "error": "spanning-tree data could not be read from the switch"}
        summ = l2hw.parse_stp_summary(shared["show spanning-tree summary"]) if shared["show spanning-tree summary"] is not None else None
        if summ is None:
            return {"available": False, "error": "spanning-tree summary unreadable or not supported"}
        if not summ["running"]:
            return {"available": True, "running": False, "mode": "", "vlans": [], "vlan": None, "tree": None, "findings": [make("warning", "Spanning tree is not running on this switch", "show spanning-tree summary")],
                    "sentence": "Spanning tree is not running on this switch, so there is no tree to draw.", "scope": SCOPE}
        names = D.parse_vlan_names(shared["show vlan brief"]) or {}
        active = {}
        for v in summ["vlans"]:
            n = _vlan_id(v["name"])
            if n is not None:
                active[n] = v
        every = sorted(set(active) | {n for n in names if n < 1002})
        vlans = [{"id": n, "name": names.get(n, ""), "stp": n in active,
                  "ports": active[n]["active"] if n in active else 0, "blocking": active[n]["blocking"] if n in active else 0} for n in every]
        asked = valid_vlan((params or {}).get("vlan")) if (params or {}).get("vlan") not in (None, "") else None
        if (params or {}).get("vlan") not in (None, "") and asked is None:
            return {"available": False, "error": "vlan must be a whole number from 1 to 4094"}
        sel = asked if asked is not None else next((v["id"] for v in vlans if v["stp"]), (vlans[0]["id"] if vlans else 1))
        cdp = None
        if shared.get("show cdp neighbors detail") is not None:
            cdp = l2hw.parse_cdp_detail(shared["show cdp neighbors detail"])
        lldp = None
        if shared.get("show lldp neighbors detail") is not None:
            import protocols as P
            try:
                lldp = P.parse_lldp_detail(shared["show lldp neighbors detail"])
            except Exception:   # noqa: BLE001
                lldp = None
        rtkey = id(rt)
        _SINCE.setdefault(rtkey, time.time())

        def read():
            a = K.run(rt, f"show spanning-tree vlan {sel}")
            b = K.run(rt, f"show spanning-tree vlan {sel} detail")
            return {"v": a, "d": b} if (a is not None or b is not None) else None
        raw = K.ttl(K.key(rt, f"stptree:{sel}"), VLAN_TTL, read)
        tree = build_tree(sel, raw["v"], raw["d"], cdp, lldp, summ, rtkey=rtkey) if raw else None
        if tree is None:
            return {"available": False, "error": f"VLAN {sel} spanning-tree data could not be read"}
        out = {"available": True, "running": True, "mode": summ["mode"], "vlans": vlans, "vlan": sel, "tree": tree, "sentence": tree["sentence"], "findings": tree["findings"],
               "neighbour_sources": {"cdp": cdp is not None, "lldp": lldp is not None}, "watching_since": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(_SINCE[rtkey])),
               "scope": SCOPE,
               "explain": "Spanning tree keeps a switched network loop-free by electing one root bridge per VLAN and blocking the redundant paths. "
                          "This shows where this switch sits in that tree and what every port is doing, as far as one switch can see."}
        if asked is not None and asked not in {v["id"] for v in vlans}:
            out["vlans"] = vlans + [{"id": asked, "name": "", "stp": False, "ports": 0, "blocking": 0}]
        return out
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


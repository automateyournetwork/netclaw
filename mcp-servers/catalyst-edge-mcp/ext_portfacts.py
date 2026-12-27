"""Per-port facts for the /edge/viz faceplate layers (spec 9000): VLAN / access-or-trunk / native VLAN, duplex and negotiated speed, err-disabled,
learned-MAC count, 802.1X / MAB session state, port-security. Read-only `show` commands, one cached read for every viewer:
`show interfaces status`, `show interfaces trunk`, `show mac address-table dynamic`, `show authentication sessions`, `show port-security`, `show snmp mib ifmib ifindex` (ifIndex to port name, for the NetFlow layer).

Privacy: NO port description (the Name column is free text), NO MAC address and NO session id ever leaves this card; only counts and states.
Every section is independent: one that could not be read is listed in `unread` and the layer shows 'no data', never a healthy default.
The `show interfaces status` layout is the real C9300 capture in tests/catalyst_edge/fixtures_cards; the trunk, MAC-table and authentication
layouts follow the documented IOS XE format and are UNVERIFIED on hardware (the lab switch has no trunk partner, learned hosts or 802.1X)."""
from __future__ import annotations
import re
import cardkit as K
import devparse as D
from findings import make

ID, TITLE, WIDTH, EVERY = "portfacts", "Port facts (faceplate layers)", 6, 60
SECTION = "interfaces"
HTML = '<div id="portfacts_body" class=mut>Loading...</div>'
JS = K.js("portfacts", r"""
html+='<p><a href="/edge/viz#c-face">Open the faceplate</a> <span class=mut>(layers: VLAN, speed/duplex, learned MACs, 802.1X, NetFlow, and more)</span></p>';
html+=tab(['Port','Status','VLAN / mode','Duplex','Speed','MACs'],(d.ports||[]).slice(0,60).map(p=>[p.port,p.status,p.mode==='trunk'?'trunk (native '+(p.native==null?'?':p.native)+')':(p.vlan==null?'?':p.vlan),p.duplex||'?',p.speed||'?',p.macs==null?'no data':p.macs]));
""")
CMDS = ("show interfaces status", "show interfaces trunk", "show mac address-table dynamic", "show authentication sessions", "show port-security", "show snmp mib ifmib ifindex")
_PORT = r"(\S+\d/\d+(?:/\d+)*)"
_MAC = r"[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}"


def parse_status(text):
    """`show interfaces status` -> [{port, status, vlan, duplex, speed, type}] (None when unreadable). The Name column is dropped on purpose."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^" + _PORT + r"\s+(.*?)\s*\b(connected|notconnect|err-disabled|disabled|inactive|suspended|monitoring|routed)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*?)\s*$", line)
        if m:
            out.append({"port": m[1], "status": m[3], "vlan": m[4], "duplex": m[5], "speed": m[6], "type": m[7]})
    return out


def parse_trunks(text):
    """First table of `show interfaces trunk` -> {port: {"status", "native"}} ({} when no trunks; None when unreadable)."""
    if text is None:
        return None
    out = {}
    for line in str(text).splitlines():
        m = re.match(r"^" + _PORT + r"\s+(\S+)\s+(\S+)\s+(trunking|not-trunking|other|\S+)\s+(\d+)\s*$", line)
        if m:
            out[m[1]] = {"status": m[4], "native": int(m[5])}
    return out


def parse_mac_counts(text):
    """`show mac address-table dynamic` -> {port: learned MAC count} (counts only, no addresses; None when unreadable)."""
    if text is None:
        return None
    out = {}
    for line in str(text).splitlines():
        m = re.match(r"^\s*(?:\d+|All)\s+(" + _MAC + r")\s+\S+\s+(\S+)\s*$", line, re.I)
        if m and m[2].lower() not in ("cpu", "drop", "router"):
            out[m[2]] = out.get(m[2], 0) + 1
    return out


def parse_auth(text):
    """`show authentication sessions` -> {port: {"sessions", "method", "domain", "status"}} (state of the first session; None when unreadable)."""
    if text is None:
        return None
    out = {}
    for line in str(text).splitlines():
        m = re.match(r"^" + _PORT + r"\s+" + _MAC + r"\s+(\S+)\s+(\S+)\s+(\S+)", line, re.I)
        if m:
            cur = out.setdefault(m[1], {"sessions": 0, "method": m[2].lower(), "domain": m[3], "status": m[4].lower()})
            cur["sessions"] += 1
    return out


def parse_ifindex(text):
    """`show snmp mib ifmib ifindex` -> {port long name: ifIndex}, so NetFlow's ifIndex keys can be put on a port (None when unreadable)."""
    if text is None:
        return None
    return {m[1]: int(m[2]) for m in re.finditer(r"^\s*(\S+\d/\d+(?:/\d+)*):\s*Ifindex\s*=\s*(\d+)", str(text), re.M | re.I)}


def collect(rt):
    return K.ttl(K.key(rt, "portfacts"), 25, lambda: _collect(rt)) or {"available": False, "error": "could not read the switch"}


def _collect(rt):
    r = K.run_many(rt, CMDS)
    status = parse_status(r[CMDS[0]])
    if not status:
        return {"available": False, "error": "the interface list (show interfaces status) could not be read"}
    trunks, macs, auth = parse_trunks(r[CMDS[1]]), parse_mac_counts(r[CMDS[2]]), parse_auth(r[CMDS[3]])
    psec = D.parse_port_security(r[CMDS[4]])
    idx = parse_ifindex(r[CMDS[5]])
    if not idx:      # SNMP agent off (this switch): the YANG interface model carries if-index; the RESTCONF poller keeps it
        try:
            rc = (getattr(rt, "restconf", None) and rt.restconf.latest.get("interfaces")) or {}
            idx = {K.long_name(n): int(v["if_index"]) for n, v in rc.items() if isinstance(v, dict) and str(v.get("if_index") or "").isdigit()} or idx
        except Exception:   # noqa: BLE001
            pass
    unread = [n for n, v in (("trunk table", trunks), ("MAC table", macs), ("802.1X sessions", auth), ("port-security", psec), ("ifIndex table", idx)) if v is None]
    psec_by = {p["port"]: p for p in psec or []}
    ports = []
    for s in status:
        p = s["port"]
        tr = (trunks or {}).get(p)
        v = s["vlan"]
        mode = "trunk" if (v == "trunk" or (tr and tr["status"] == "trunking")) else "routed" if v == "routed" else "access"
        ports.append({"port": p, "status": s["status"], "vlan": int(v) if v.isdigit() else None, "mode": mode, "native": tr["native"] if tr else None,
                      "duplex": s["duplex"], "speed": s["speed"], "type": s["type"],
                      "macs": None if macs is None else macs.get(p, 0),
                      "auth": None if auth is None else auth.get(p),
                      "psec": None if psec is None else psec_by.get(p),
                      "ifindex": None if idx is None else idx.get(K.long_name(p))})
    f = []
    for s in status:
        if s["status"] == "err-disabled":
            f.append(make("warning", f"Port {s['port']} is err-disabled", "show interfaces status"))
    for p in psec or []:
        if p["violations"] > 0:
            f.append(make("warning", f"Port {p['port']} has port-security violations", f"{p['violations']} violation(s)"))
    for u in unread:
        f.append(make("info", f"Could not read: {u}", "the layer that needs it shows 'no data'"))
    if not f:
        f.append(make("ok", "No err-disabled ports or port-security violations", f"{len(status)} ports read"))
    return {"available": True, "ports": ports, "unread": unread, "findings": f,
            "explain": "This reads each port's VLAN, trunk/access mode, negotiated speed and duplex, how many MAC addresses it has learned and its 802.1X state, "
                       "so the faceplate can colour ports by them. Port descriptions and MAC addresses are never sent."}

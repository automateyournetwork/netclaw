"""Endpoint explorer logic for CatClaw (spec 9002): IOS XE MAC, ARP and IPv6 neighbour tables, the joins between them, a trace from an
address to a port, move and duplicate-IP evidence, and deterministic local answers. PURE: no device or network I/O lives here, so every
rule is testable offline from sanitised fixtures. The collector (ext_endpoints.py) feeds it the output of plain `show` commands.

Rules this module enforces (owner brief 2026-12-30):
* Every join carries the VRF and the VLAN. The same IP in two VRFs, or the same MAC in two VLANs, are different endpoints.
* Only a resolved, non-self, unicast ARP/ND entry whose MAC is dynamically learned on a non-CPU port is a `host`. Incomplete, static,
  multicast, gateway (the switch's own address or CPU MAC) and ARP-without-an-L2-entry rows get their own kind and are never counted as learned hosts.
* A port, trunk or bundle alone never proves where a device is plugged in: the verdict says what the evidence supports and keeps every candidate.
* A move is a (VLAN, MAC) present in two samples on a different port. A row that merely disappeared is NOT a move.
* Table state is explicit: ok, empty (read fine, nothing there), truncated, failed, unsupported. Unknown is never shown as empty.
"""
from __future__ import annotations
import re
import time

MAC_ANY = re.compile(r"^[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}$")
STATES = ("ok", "empty", "truncated", "failed", "unsupported")
MAX_ROWS = 4000            # rows kept per table; the true total is always reported
PAGE_MAX = 200
HISTORY_KEEP = 12
_LONG = {"Gi": "GigabitEthernet", "Te": "TenGigabitEthernet", "Ap": "AppGigabitEthernet", "Twe": "TwentyFiveGigE", "Tw": "TwoGigabitEthernet",
         "Fi": "FiveGigabitEthernet", "Fo": "FortyGigabitEthernet", "Hu": "HundredGigE", "Fa": "FastEthernet", "Po": "Port-channel", "Vl": "Vlan"}


# ------------------------------------------------------------------ small helpers
def norm_mac(value) -> str | None:
    """dotted (aaaa.bbbb.cccc), dashed, colon-delimited or bare 12 hex digits -> aaaa.bbbb.cccc, else None."""
    s = re.sub(r"[\s.:\-]", "", str(value or "").lower())
    if not re.fullmatch(r"[0-9a-f]{12}", s):
        return None
    return f"{s[0:4]}.{s[4:8]}.{s[8:12]}"


def mac_kind(mac) -> str:
    m = norm_mac(mac)
    if m is None:
        return "invalid"
    if m == "ffff.ffff.ffff":
        return "broadcast"
    if m == "0000.0000.0000":
        return "zero"
    return "multicast" if int(m[0:2], 16) & 1 else "unicast"


def long_name(name) -> str:
    m = re.match(r"^([A-Za-z]+)(\d[\d/.]*)$", str(name or ""))
    return _LONG.get(m[1], m[1]) + m[2] if m else str(name or "")


def canon(name) -> str:
    return long_name(name).lower()


def vlan_of(interface) -> int | None:
    m = re.match(r"^(?:vlan|vl)(\d{1,4})$", str(interface or ""), re.I)
    return int(m[1]) if m else None


def valid_vrf(vrf) -> str | None:
    return vrf if isinstance(vrf, str) and re.fullmatch(r"[A-Za-z0-9_.\-]{1,32}", vrf) else None


# ------------------------------------------------------------------ parsers (IOS XE grammar, verified on 26.02.01)
def parse_mac_table(text) -> list | None:
    """`show mac address-table [dynamic|static]` -> [{vlan (int or None for All), mac, type, port, ports}]. None when unreadable."""
    t = str(text or "")
    if re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    out = []
    for line in t.splitlines():
        m = re.match(r"^\s*(\d{1,4}|All)\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+(\S+)\s+(\S.*?)\s*$", line, re.I)
        if m:
            ports = [p for p in re.split(r"[,\s]+", m[4]) if p]
            out.append({"vlan": None if m[1] == "All" else int(m[1]), "mac": m[2].lower(), "type": m[3].lower(), "port": ports[0], "ports": ports})
    return out


def parse_arp(text, vrf="default") -> list | None:
    """`show ip arp [vrf X]` -> [{vrf, ip, age_min, mac, interface, state, self}]. `-` in the age column is the switch's own address."""
    t = str(text or "")
    if re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    out = []
    for line in t.splitlines():
        m = re.match(r"^Internet\s+(\d+\.\d+\.\d+\.\d+)\s+(-|\d+)\s+(Incomplete|[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+(\S+)(?:\s+(\S+))?\s*$", line, re.I)
        if m:
            inc = m[3].lower() == "incomplete"
            out.append({"vrf": vrf, "ip": m[1], "age_min": None if m[2] == "-" else int(m[2]), "mac": None if inc else m[3].lower(),
                        "interface": m[5], "state": "incomplete" if inc else "resolved", "self": m[2] == "-"})
    return out


def parse_nd(text, vrf="default") -> list | None:
    """`show ipv6 neighbors [vrf X]` -> [{vrf, ip, age_min, mac, state, interface}]."""
    t = str(text or "")
    if re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    out = []
    for line in t.splitlines():
        m = re.match(r"^([0-9a-f:.]+:[0-9a-f:.]*)\s+(-|\d+)\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}|Incomplete)\s+([A-Za-z]+)\s+(\S+)\s*$", line.strip(), re.I)
        if m:
            inc = m[3].lower() == "incomplete" or m[4].upper() == "INCMP" or m[3].lower() == "0000.0000.0000"
            out.append({"vrf": vrf, "ip": m[1].lower(), "age_min": None if m[2] == "-" else int(m[2]), "mac": None if inc else m[3].lower(),
                        "state": "incomplete" if inc else m[4].lower(), "interface": m[5], "self": False})
    return out


def parse_etherchannel(text) -> dict | None:
    """`show etherchannel summary` -> {"Po1": {"protocol", "members": [{"port", "flags"}], "flags"}}. {} when there are no channel-groups."""
    t = str(text or "")
    if not t.strip() or re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    out, cur = {}, None
    for line in t.splitlines():
        m = re.match(r"^\s*(\d+)\s+(Po\d+)\((\w+)\)\s+(\S+)\s*(.*)$", line)
        if m:
            cur = out.setdefault(m[2], {"group": int(m[1]), "flags": m[3], "protocol": m[4], "members": []})
            line = m[5]
        elif cur is None or not re.match(r"^\s{4,}\S", line):
            cur = cur if re.match(r"^\s{4,}\S", line) else None
            if cur is None:
                continue
        for p in re.finditer(r"([A-Za-z]+\d[\d/]*)\((\w+)\)", line):
            cur["members"].append({"port": p[1], "flags": p[2]})
    return out


# ------------------------------------------------------------------ table state
def table(rows, *, ok=True, supported=True, total=None, sampled_at=None, error=None) -> dict:
    """One table's evidence: its rows, how it was read and when. `rows` None means the read failed."""
    if not supported:
        return {"state": "unsupported", "rows": [], "total": 0, "sampled_at": sampled_at, "error": error}
    if rows is None or not ok:
        return {"state": "failed", "rows": [], "total": 0, "sampled_at": sampled_at, "error": error or "could not be read"}
    n = len(rows) if total is None else total
    state = "empty" if n == 0 else "truncated" if len(rows) > MAX_ROWS else "ok"
    return {"state": state, "rows": rows[:MAX_ROWS], "total": n, "sampled_at": sampled_at, "error": None}


# ------------------------------------------------------------------ joins
def _port_index(snap) -> dict:
    return {canon(p): v for p, v in (snap.get("ports") or {}).items()}


def classify_port(snap, port) -> dict:
    """What the evidence says about one egress port: access / trunk / bundle / neighbour, with the facts behind it."""
    c = canon(port)
    info = {"port": port, "kind": "unknown", "facts": []}
    if str(port).lower() in ("cpu", "router", "drop") or re.match(r"^(vl|vlan)\d+$", str(port), re.I):
        return {"port": port, "kind": "cpu", "facts": ["the switch itself"]}
    bundles = snap.get("bundles") or {}
    if str(port).lower().startswith("po"):
        b = bundles.get(port) or bundles.get(re.sub(r"(?i)^po", "Po", str(port)))
        info["kind"] = "bundle"
        if b:
            up = [m["port"] for m in b["members"] if "P" in m["flags"]]
            info["facts"].append(f"{b['protocol']} bundle, {len(up)} of {len(b['members'])} members bundled")
            info["members"] = [m["port"] for m in b["members"]]
        else:
            info["facts"].append("port-channel, membership not read")
    p = _port_index(snap).get(c) or (_port_index(snap).get(canon(port)))
    if p:
        info["status"] = p.get("status")
        if p.get("mode") == "trunk":
            info["kind"] = "trunk" if info["kind"] == "unknown" else info["kind"]
            info["facts"].append("802.1q trunk" + (f", native VLAN {p['native']}" if p.get("native") is not None else ""))
        elif p.get("mode") == "access" and info["kind"] == "unknown":
            info["kind"] = "access"
            info["facts"].append(f"access port, VLAN {p.get('vlan')}")
        if p.get("macs") is not None:
            info["macs_on_port"] = p["macs"]
    tr = (snap.get("trunks") or {}).get(port) or (snap.get("trunks") or {}).get(c)
    if tr and tr.get("status") == "trunking" and not p:       # e.g. AppGigabitEthernet is a trunk but is not in `show interfaces status`
        info["kind"] = "trunk" if info["kind"] == "unknown" else info["kind"]
        info["facts"].append(f"802.1q trunk, native VLAN {tr.get('native')}")
    err = (snap.get("errors") or {}).get(c) or (snap.get("errors") or {}).get(canon(port))
    if err:
        info["errors"] = err
        info["facts"].append("interface error counters are non-zero: " + ", ".join(f"{k} {v}" for k, v in sorted(err.items())))
    stp = (snap.get("stp") or {}).get(c)
    if stp:
        info["stp"] = stp[:16]
        bad = [f"VLAN {x['vlan']} {x['role']}/{x['state']}" for x in stp if x["state"] != "FWD"]
        info["facts"].append("spanning tree not forwarding: " + ", ".join(bad[:6]) if bad else f"spanning tree forwarding in {len(stp)} VLAN instance(s)")
    acc = snap.get("access") or {}
    sn = ((acc.get("snooping") or {}).get("data") or {})
    if c in (sn.get("trusted") or []):
        info["facts"].append("DHCP snooping trusted port")
    au = [r for r in ((acc.get("auth") or {}).get("rows") or []) if canon(r["port"]) == c]
    if au:
        info["facts"].append(f"{len(au)} access-control session(s): " + ", ".join(sorted({f"{r['method']} {r['status']}" for r in au}))[:120])
    nb = (snap.get("neighbours") or {}).get(c)
    if nb:
        info["neighbour"] = nb
        info["facts"].append(f"{nb.get('protocol', 'CDP/LLDP')} neighbour {nb.get('device') or 'unknown'}")
        if info["kind"] in ("access", "unknown"):
            info["kind"] = "neighbour"
    return info


def attachment(snap, cands) -> dict:
    """Verdict from the candidate ports. Never claims physical attachment behind a trunk, bundle or neighbour."""
    if not cands:
        return {"verdict": "no_l2_entry", "text": "No MAC-table entry for this VLAN and MAC: the switch cannot say which port it is behind (entry aged out, or the path is not Layer 2 here).", "candidates": []}
    infos = [classify_port(snap, p) for p in cands]
    if len(infos) > 1:
        return {"verdict": "ambiguous", "text": "The MAC is learned on more than one port in this VLAN (" + ", ".join(i["port"] for i in infos) + "); all candidates are kept.", "candidates": infos}
    i = infos[0]
    k = i["kind"]
    if k == "cpu":
        return {"verdict": "switch", "text": "This MAC belongs to the switch itself (CPU), so it is the switch's own address, not an endpoint.", "candidates": infos}
    if k in ("trunk", "bundle", "neighbour"):
        via = f" toward {i['neighbour']['device']}" if i.get("neighbour", {}).get("device") else ""
        return {"verdict": "behind_" + k, "text": f"Learned through {k} {i['port']}{via}. The device is behind it; this port is not where it is plugged in, and physical attachment is not proven.", "candidates": infos}
    if k == "access":
        n = i.get("macs_on_port")
        if n is not None and n > 1:
            return {"verdict": "access_shared", "text": f"Learned on access port {i['port']} together with {n - 1} other MAC(s): something (an unmanaged switch, hub or virtual host) is behind that port.", "candidates": infos}
        return {"verdict": "access_direct", "text": f"Learned on access port {i['port']} and it is the only MAC there, so it is most likely attached directly. A device behind it that never transmits cannot be ruled out.", "candidates": infos}
    return {"verdict": "unknown_port", "text": f"Learned on {i['port']}, but this port's mode could not be read, so attachment is not stated.", "candidates": infos}


def build(snap) -> dict:
    """Join ARP/ND with the MAC table (VRF and VLAN kept) -> {"endpoints": [...], "mac_rows": [...], "counts": {...}}."""
    mac_t = snap["tables"]["mac"]
    by_vm: dict = {}
    for r in mac_t["rows"]:
        by_vm.setdefault((r["vlan"], r["mac"]), []).append(r)
    by_mac: dict = {}
    for r in mac_t["rows"]:
        by_mac.setdefault(r["mac"], []).append(r)
    eps, seen_vm = [], set()
    for fam, key in ((4, "arp"), (6, "nd")):
        t = snap["tables"][key]
        for a in t["rows"]:
            vlan = vlan_of(a["interface"])
            rows = by_vm.get((vlan, a["mac"]), []) if vlan is not None and a["mac"] else []
            if vlan is not None and a["mac"] and not rows:
                rows = [r for r in by_mac.get(a["mac"], []) if r["vlan"] is None]      # an 'All' entry applies to every VLAN
            mk = mac_kind(a["mac"]) if a["mac"] else None
            ports = [p for r in rows for p in r["ports"]]
            types = {r["type"] for r in rows}
            if a["self"]:
                kind = "gateway"
            elif a["state"] == "incomplete":
                kind = "unresolved"
            elif mk in ("multicast", "broadcast", "zero", "invalid"):
                kind = "multicast" if mk in ("multicast", "broadcast") else "invalid"
            elif any(classify_port(snap, p)["kind"] == "cpu" for p in ports):
                kind = "gateway"
            elif vlan is None:
                kind = "routed"
            elif not rows:
                kind = "arp_only"
            elif "dynamic" in types:
                kind = "host"
            else:
                kind = "static"
            if vlan is not None and a["mac"]:
                seen_vm.add((vlan, a["mac"]))
            ep = {"id": f"{a['vrf']}|{a['ip']}", "family": fam, "vrf": a["vrf"], "ip": a["ip"], "mac": a["mac"], "vlan": vlan, "l3_interface": a["interface"],
                  "kind": kind, "state": a["state"], "age_min": a["age_min"], "ports": ports, "type": ("static" if "static" in types and "dynamic" not in types else "dynamic") if rows else None,
                  "sampled_at": t["sampled_at"]}
            if kind in ("host", "static", "arp_only"):
                ep["attachment"] = attachment(snap, ports)
            eps.append(ep)
    macs = []
    for r in mac_t["rows"]:
        k = mac_kind(r["mac"])
        cpu = any(classify_port(snap, p)["kind"] == "cpu" for p in r["ports"])
        kind = "gateway" if cpu else "multicast" if k in ("multicast", "broadcast") else ("host" if r["type"] == "dynamic" else "static")
        macs.append({"vlan": r["vlan"], "mac": r["mac"], "type": r["type"], "ports": r["ports"], "port": r["port"], "kind": kind, "sampled_at": mac_t["sampled_at"],
                     "has_ip": (r["vlan"], r["mac"]) in seen_vm})
    counts = {"hosts": sum(1 for e in eps if e["kind"] == "host"), "unresolved": sum(1 for e in eps if e["kind"] == "unresolved"),
              "gateway": sum(1 for e in eps if e["kind"] == "gateway"), "arp_only": sum(1 for e in eps if e["kind"] == "arp_only"),
              "mac_total": mac_t["total"], "mac_learned": sum(1 for m in macs if m["kind"] == "host"), "l2_without_ip": sum(1 for m in macs if m["kind"] == "host" and not m["has_ip"])}
    return {"endpoints": eps, "mac_rows": macs, "counts": counts}


# ------------------------------------------------------------------ search, filter, sort, paginate
def _hexq(q):
    s = re.sub(r"[\s.:\-]", "", str(q or "").lower())
    return s if len(s) >= 4 and re.fullmatch(r"[0-9a-f]+", s) else None


def query(rows, params) -> dict:
    """Filter, sort and page a list of endpoint or MAC rows. Counts: total (all rows), matched (after filters), shown (this page)."""
    p = params or {}
    q = str(p.get("q") or "").strip()[:80]
    vrf, vlan, port, kind = p.get("vrf"), p.get("vlan"), str(p.get("port") or "").lower(), p.get("kind")
    full = norm_mac(q)
    hexq = _hexq(q) if not full else None

    def ok(r):
        if vrf and r.get("vrf", "default") != vrf:
            return False
        if vlan not in (None, "") and r.get("vlan") != int(vlan):
            return False
        if port and port not in [x.lower() for x in r.get("ports", [r.get("port")]) if x]:
            return False
        if kind and r.get("kind") != kind:
            return False
        if not q:
            return True
        if full:
            return r.get("mac") == full
        t = q.lower()
        if hexq and hexq in (r.get("mac") or "").replace(".", ""):
            return True        # a partial MAC in any delimiter style
        return (t in (r.get("ip") or "").lower() or t in " ".join(str(x) for x in r.get("ports") or [r.get("port")] if x).lower()
                or t == str(r.get("vlan")) or t in (r.get("vrf") or "").lower())
    out = [r for r in rows if ok(r)]
    key = p.get("sort") or ("ip" if rows and "ip" in rows[0] else "mac")
    rev = str(p.get("order") or "asc").lower() == "desc"

    def sk(r):
        v = r.get(key)
        if key == "ip" and v:
            return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.:]", v)[:8]) + (0,) * 8
        if key in ("vlan", "age_min"):
            return (v is None, v if v is not None else 0)
        return (v is None, str(v if v is not None else ""))
    out.sort(key=sk, reverse=rev)
    size = max(1, min(int(p.get("size") or 50), PAGE_MAX))
    pages = max(1, -(-len(out) // size))
    page = max(1, min(int(p.get("page") or 1), pages))
    shown = out[(page - 1) * size: page * size]
    return {"total": len(rows), "matched": len(out), "shown": len(shown), "page": page, "pages": pages, "size": size, "rows": shown}


# ------------------------------------------------------------------ trace
def trace(snap, built, *, ip=None, vrf=None, mac=None, port=None, vlan=None) -> dict:
    """IP -> ARP/ND (scoped by VRF) -> MAC and VLAN -> egress port -> mode / neighbour -> port facts. Reverse from a MAC, port or VLAN.
    Every candidate is kept; an IP seen in several VRFs yields one chain per VRF."""
    eps, macs = built["endpoints"], built["mac_rows"]
    chains = []
    if ip:
        for e in eps:
            if e["ip"] == ip.lower() and (not vrf or e["vrf"] == vrf):
                chains.append(_chain(snap, e))
        scope = f"IP {ip}" + (f" in VRF {vrf}" if vrf else " (all VRFs)")
    elif mac:
        m = norm_mac(mac)
        for e in eps:
            if e["mac"] == m and (vlan is None or e["vlan"] == vlan):
                chains.append(_chain(snap, e))
        listed = {(c["vlan"]) for c in chains}
        for r in macs:
            if r["mac"] == m and (vlan is None or r["vlan"] == vlan) and r["vlan"] not in listed:
                chains.append({"vrf": None, "ip": None, "mac": m, "vlan": r["vlan"], "kind": r["kind"], "l3_interface": None,
                               "attachment": attachment(snap, r["ports"]), "steps": [{"step": "MAC table", "detail": f"VLAN {r['vlan']} {m} {r['type']} on {', '.join(r['ports'])}", "source": "show mac address-table"}]})
        scope = f"MAC {m}"
    elif port:
        cp = canon(port)
        for r in macs:
            if cp in [canon(x) for x in r["ports"]] and (vlan is None or r["vlan"] == vlan):
                chains.append({"vrf": None, "ip": None, "mac": r["mac"], "vlan": r["vlan"], "kind": r["kind"], "l3_interface": None,
                               "attachment": attachment(snap, r["ports"]), "steps": [{"step": "MAC table", "detail": f"VLAN {r['vlan']} {r['mac']} on {', '.join(r['ports'])}", "source": "show mac address-table"}]})
        scope = f"port {port}"
    elif vlan is not None:
        for e in eps:
            if e["vlan"] == vlan:
                chains.append(_chain(snap, e))
        scope = f"VLAN {vlan}"
    else:
        scope = "nothing"
    return {"scope": scope, "chains": chains[:100], "count": len(chains), "truncated": len(chains) > 100,
            "ambiguous": len({(c.get("vrf"), c.get("ip")) for c in chains}) > 1 and bool(ip)}


def _chain(snap, e) -> dict:
    steps = [{"step": "ARP/ND", "detail": f"{e['ip']} -> {e['mac'] or 'unresolved'} on {e['l3_interface']} (VRF {e['vrf']}, {e['state']})", "source": "show ip arp" if e["family"] == 4 else "show ipv6 neighbors"}]
    if e["vlan"] is not None and e["mac"]:
        steps.append({"step": "MAC table", "detail": f"VLAN {e['vlan']} {e['mac']} -> " + (", ".join(e["ports"]) or "no entry"), "source": "show mac address-table"})
    vinfo = next((v for v in (snap.get("vlans") or []) if v["vlan"] == e["vlan"]), None) if e["vlan"] is not None else None
    if vinfo:
        svi = (snap.get("svis") or {}).get(e["vlan"])
        steps.append({"step": "VLAN", "detail": f"VLAN {e['vlan']} {vinfo['name']} ({vinfo['status']})" + (f", SVI {svi['status']}/{svi['protocol']}" if svi else ", no SVI read"), "source": "show vlan brief / show ip interface brief"})
    for p in e["ports"]:
        c = classify_port(snap, p)
        steps.append({"step": "port", "detail": f"{p}: {c['kind']}" + ("; " + "; ".join(c["facts"]) if c["facts"] else ""), "source": "show interfaces status / trunk / etherchannel / cdp / lldp"})
    return {"vrf": e["vrf"], "ip": e["ip"], "mac": e["mac"], "vlan": e["vlan"], "kind": e["kind"], "l3_interface": e["l3_interface"],
            "attachment": e.get("attachment") or {"verdict": e["kind"], "text": _kind_text(e), "candidates": []}, "steps": steps}


def _kind_text(e) -> str:
    return {"gateway": "This is the switch's own address or MAC (a configured gateway), not an endpoint.",
            "unresolved": "ARP/ND has no answer for this address yet (incomplete): the switch has not learned who it is.",
            "multicast": "A multicast or broadcast MAC, not a learned host.", "invalid": "Not a usable MAC address.",
            "routed": "On a routed (non-VLAN) interface: there is no Layer 2 table entry to follow."}.get(e["kind"], "")


# ------------------------------------------------------------------ history: moves and duplicate IPs
class History:
    """A short in-memory ring of compact samples. Retained history only: it starts when the app starts and is labelled as such."""
    def __init__(self, keep=HISTORY_KEEP):
        self.keep, self.samples, self.since = keep, [], None

    def add(self, snap, built, now=None):
        t = now if now is not None else time.time()
        self.since = self.since or t
        mac_t = snap["tables"]["mac"]
        usable = mac_t["state"] in ("ok", "empty")      # a failed or truncated read must never create or hide a move
        self.samples.append({"t": t, "mac_ok": usable,
                             "mac": {(r["vlan"], r["mac"]): tuple(sorted(r["ports"])) for r in mac_t["rows"] if r["type"] == "dynamic"} if usable else None,
                             "arp": {(e["vrf"], e["ip"]): e["mac"] for e in built["endpoints"] if e["mac"] and e["kind"] in ("host", "arp_only", "static")}})
        del self.samples[:-self.keep]

    def moves(self) -> dict:
        ok = [s for s in self.samples if s["mac_ok"]]
        if len(ok) < 2:
            return {"available": False, "reason": "needs two good samples of the MAC table", "moves": [], "new": 0, "gone": 0, "samples": len(self.samples)}
        a, b = ok[-2], ok[-1]
        moves = [{"vlan": k[0], "mac": k[1], "from": list(a["mac"][k]), "to": list(b["mac"][k])} for k in b["mac"] if k in a["mac"] and a["mac"][k] != b["mac"][k]]
        return {"available": True, "moves": moves, "new": len([k for k in b["mac"] if k not in a["mac"]]), "gone": len([k for k in a["mac"] if k not in b["mac"]]),
                "from": a["t"], "to": b["t"], "samples": len(self.samples), "retained_since": self.since,
                "note": "A row that appeared or disappeared is counted as new or gone, never as a move."}

    def duplicates(self) -> list:
        seen: dict = {}
        for s in self.samples:
            for k, m in s["arp"].items():
                seen.setdefault(k, set()).add(m)
        return [{"vrf": k[0], "ip": k[1], "macs": sorted(v)} for k, v in seen.items() if len(v) > 1]


# ------------------------------------------------------------------ local answers (no model)
_MACQ = re.compile(r"([0-9a-f]{4}[.\-:]?[0-9a-f]{4}[.\-:]?[0-9a-f]{4}|(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2})", re.I)
_IPQ = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7})\b", re.I)


def answer(q, snap, built, hist) -> dict:
    """Deterministic answers for the questions the explorer is built for. Returns {intent, text, evidence, limits}."""
    s = str(q or "").strip()[:200]
    low = s.lower()
    mm, ii = _MACQ.search(s), _IPQ.search(s)
    limits = ["Answers come only from the switch's current tables; nothing was sent to a model."]
    if "moved" in low or "move" in low:
        m = hist.moves()
        if not m["available"]:
            return {"intent": "moves", "text": f"I cannot tell what moved yet: {m['reason']} (samples kept: {m['samples']}).", "evidence": [], "limits": limits}
        txt = (f"{len(m['moves'])} MAC(s) changed port since the previous sample; {m['new']} are new and {m['gone']} are gone (new or gone is not a move)." if m["moves"] or m["new"] or m["gone"] else "Nothing changed between the last two samples.")
        return {"intent": "moves", "text": txt, "evidence": [f"VLAN {x['vlan']} {x['mac']}: {', '.join(x['from'])} -> {', '.join(x['to'])}" for x in m["moves"][:20]],
                "limits": limits + [f"Retained history since the app started, {m['samples']} sample(s)."]}
    if "unresolved" in low or "incomplete" in low:
        u = [e for e in built["endpoints"] if e["kind"] == "unresolved"]
        return {"intent": "unresolved", "text": f"{len(u)} address(es) are unresolved (ARP/ND incomplete)." if u else "No unresolved addresses in the ARP/ND tables I could read.",
                "evidence": [f"{e['ip']} (VRF {e['vrf']}) on {e['l3_interface']}" for e in u[:30]], "limits": limits + _gaps(snap)}
    if "differ" in low or "why are" in low or "mismatch" in low:
        c = built["counts"]
        return {"intent": "tables_differ", "text": (f"The tables are separate learning mechanisms. ARP/ND maps IP to MAC; the MAC table maps MAC to port. They differ when an entry ages out of one "
                f"first (ARP defaults to 4 hours, the MAC table to 5 minutes), for addresses that are never routed (Layer 2 only), and for the switch's own addresses. Right now {c['l2_without_ip']} "
                f"learned MAC(s) have no ARP/ND entry and {c['arp_only']} ARP/ND entr(y/ies) have no MAC-table entry."),
                "evidence": [f"{e['ip']} (VRF {e['vrf']}) has ARP but no MAC entry in VLAN {e['vlan']}" for e in built["endpoints"] if e["kind"] == "arp_only"][:20], "limits": limits + _gaps(snap)}
    if mm and ("port" in low or "where" in low or "from" in low):
        m = norm_mac(mm.group(1))
        t = trace(snap, built, mac=m)
        if not t["chains"]:
            return {"intent": "mac_port", "text": f"{m} is not in the MAC table right now (it may have aged out).", "evidence": [], "limits": limits + _gaps(snap)}
        return {"intent": "mac_port", "text": " ".join(f"VLAN {c['vlan']}: {c['attachment']['text']}" for c in t["chains"][:4]),
                "evidence": [f"{st['step']}: {st['detail']}" for c in t["chains"][:2] for st in c["steps"]], "limits": limits + _gaps(snap)}
    if ii and ("access" in low or "trunk" in low or "behind" in low or "port" in low):
        t = trace(snap, built, ip=ii.group(1))
        if not t["chains"]:
            return {"intent": "ip_attach", "text": f"{ii.group(1)} is not in the ARP/ND tables I read.", "evidence": [], "limits": limits + _gaps(snap)}
        return {"intent": "ip_attach", "text": " ".join((f"VRF {c['vrf']}: " if len({x['vrf'] for x in t['chains']}) > 1 else "") + c["attachment"]["text"] for c in t["chains"][:4]),
                "evidence": [f"{st['step']}: {st['detail']}" for c in t["chains"][:2] for st in c["steps"]], "limits": limits + _gaps(snap)}
    return {"intent": "unknown", "text": "I can answer: what port a MAC came from, whether an IP is on an access port or behind a trunk, what moved since the last sample, which addresses are unresolved, and why the tables differ.",
            "evidence": [], "limits": limits}


def _gaps(snap) -> list:
    return [f"The {k} table was {v['state']}" + (f" ({v['error']})" if v.get("error") else "") + "." for k, v in snap["tables"].items() if v["state"] in ("failed", "unsupported", "truncated")]


# ---- VLAN / SVI view, interface error counters, spanning-tree role per port, route lookup (spec 9003 T9-T11) ----
def parse_vlan_brief(text) -> list | None:
    """`show vlan brief` -> [{"vlan", "name", "status", "ports": [...]}]. Wrapped port lists continue on indented lines."""
    rows, cur = [], None
    for ln in str(text).splitlines():
        m = re.match(r"^(\d{1,4})\s+(\S+)\s+(active|act/unsup|act/lshut|suspend|sus/lshut)\s*(.*)$", ln)
        if m:
            cur = {"vlan": int(m.group(1)), "name": m.group(2), "status": m.group(3), "ports": [x.strip() for x in m.group(4).split(",") if x.strip()]}
            rows.append(cur)
        elif cur and re.match(r"^\s{10,}\S", ln):
            cur["ports"] += [x.strip() for x in ln.split(",") if x.strip()]
        else:
            cur = None
    return rows if rows or re.search(r"VLAN\s+Name\s+Status", str(text)) else None


def parse_svis(text) -> dict | None:
    """`show ip interface brief` -> {vlan_id: {"ip", "status", "protocol"}} for Vlan interfaces only."""
    out, seen = {}, False
    for ln in str(text).splitlines():
        if re.match(r"^Interface\s+IP-Address", ln):
            seen = True
        m = re.match(r"^Vlan(\d{1,4})\s+(\S+)\s+\S+\s+\S+\s+(.+?)\s+(up|down)\s*$", ln)
        if m:
            out[int(m.group(1))] = {"ip": None if m.group(2) == "unassigned" else m.group(2), "status": m.group(3).strip(), "protocol": m.group(4)}
    return out if out or seen else None


def parse_error_counters(text) -> dict | None:
    """`show interfaces counters errors` -> {port: {column: int}} for ports with at least one non-zero counter."""
    cols, out, seen = None, {}, False
    for ln in str(text).splitlines():
        if re.match(r"^Port\s+\S", ln):
            cols = ln.split()[1:]
            seen = True
            continue
        parts = ln.split()
        if cols and len(parts) == len(cols) + 1 and re.match(r"^[A-Za-z]", parts[0]):
            try:
                vals = {c: int(v) for c, v in zip(cols, parts[1:])}
            except ValueError:
                continue
            if any(vals.values()):
                out[parts[0]] = {c: v for c, v in vals.items() if v}
    return out if out or seen else None


def parse_stp(text) -> dict | None:
    """`show spanning-tree` -> {canon(port): [{"vlan", "role", "state"}]} for every VLAN instance the port is in."""
    out, vlan, seen = {}, None, False
    for ln in str(text).splitlines():
        m = re.match(r"^(?:VLAN|MST)0*(\d+)\s*$", ln.strip())
        if m:
            vlan, seen = int(m.group(1)), True
            continue
        m = re.match(r"^(\S+)\s+(Root|Desg|Altn|Back|Mstr|Dis)\s+(FWD|BLK|LRN|LIS|BKN\*?|DIS)\b", ln)
        if m and vlan is not None:
            out.setdefault(canon(m.group(1)), []).append({"vlan": vlan, "role": m.group(2), "state": m.group(3)})
    return out if out or seen else None


def parse_route_lookup(text) -> dict:
    """`show ip route [vrf X] <addr>` -> the switch's own longest-prefix answer. {"found": bool, "prefix", "via", "source"}."""
    t = str(text)
    if re.search(r"not in table|% Network not|% Subnet not|Network not in table", t, re.I):
        return {"found": False}
    m = re.search(r"Routing entry for\s+(\S+)", t)
    if not m:
        return {"found": None}
    src = re.search(r'Known via "([^"]+)"', t)
    via = re.findall(r"^\s*\*?\s*(?:directly connected, via\s+(\S+)|(\S+), from \S+.*?via\s+(\S+))", t, re.M)
    hops = [a or c or b for a, b, c in via][:8]
    return {"found": True, "prefix": m.group(1).rstrip(","), "source": src.group(1) if src else None, "via": hops}


def vlan_view(snap, vlan=None) -> dict:
    """VLAN list joined with SVIs, member ports and learned-MAC counts. No addresses of clients."""
    vl, svis = snap.get("vlans"), snap.get("svis") or {}
    if vl is None:
        return {"state": "failed", "vlans": []}
    per = {}
    for r in (snap["tables"]["mac"].get("rows") or []):
        per[r["vlan"]] = per.get(r["vlan"], 0) + 1
    out = [{**v, "svi": svis.get(v["vlan"]), "macs": per.get(v["vlan"], 0)} for v in vl if vlan is None or v["vlan"] == vlan]
    return {"state": "ok" if out else "empty", "vlans": out[:PAGE_MAX], "total": len(out), "svis_read": snap.get("svis") is not None}


# ---- DHCP snooping, device tracking and 802.1X / MAB sessions (spec 9003 T14). Read-only `show` output; client rows only on signed-in routes ----
_MACD = r"[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}"


def parse_dhcp_snooping(text) -> dict | None:
    """`show ip dhcp snooping` -> {"enabled", "vlans": [...], "trusted": [ports], "untrusted": [ports]}."""
    t = str(text)
    if not re.search(r"DHCP snooping is (enabled|disabled)", t, re.I) and "Switch DHCP snooping" not in t:
        return None
    enabled = bool(re.search(r"Switch DHCP snooping is enabled", t, re.I))
    vlans, trusted, untrusted, in_v, in_i = [], [], [], False, False
    for ln in t.splitlines():
        if re.search(r"configured on following VLANs", ln, re.I):
            in_v, in_i = True, False
            continue
        if re.match(r"^Interface\s+Trusted", ln):
            in_v, in_i = False, True
            continue
        if in_v:
            if re.fullmatch(r"\s*[\d,\-\s]+", ln) and ln.strip():
                for part in ln.replace(" ", "").split(","):
                    a, _, b = part.partition("-")
                    if a.isdigit() and (not b or b.isdigit()) and len(vlans) < 4096:
                        vlans += list(range(int(a), int(b or a) + 1))[:4094]
            elif ln.strip():
                in_v = False
        if in_i:
            m = re.match(r"^(\S+)\s+(yes|no)\b", ln)
            if m:
                (trusted if m.group(2) == "yes" else untrusted).append(canon(m.group(1)))
    return {"enabled": enabled, "vlans": sorted(set(vlans))[:4094], "trusted": trusted, "untrusted": untrusted}


def parse_dhcp_bindings(text) -> list | None:
    """`show ip dhcp snooping binding` -> [{"mac", "ip", "lease_s", "type", "vlan", "port"}]."""
    rows, seen = [], False
    for ln in str(text).splitlines():
        if re.match(r"^MacAddress\s+IpAddress", ln):
            seen = True
        m = re.match(r"^(" + _MACD + r"|(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2})\s+(\S+)\s+(\d+)\s+(\S+)\s+(\d+)\s+(\S+)\s*$", ln, re.I)
        if m and norm_mac(m.group(1)):
            rows.append({"mac": norm_mac(m.group(1)), "ip": m.group(2), "lease_s": int(m.group(3)), "type": m.group(4), "vlan": int(m.group(5)), "port": m.group(6)})
    return rows if rows or seen or re.search(r"Total number of bindings", str(text)) else None


def parse_device_tracking(text) -> list | None:
    """`show device-tracking database` -> [{"mac", "ip", "port", "vlan", "state", "source"}]."""
    rows, seen = [], not str(text).strip()      # an empty database prints nothing at all (seen on the lab switch)
    for ln in str(text).splitlines():
        if re.search(r"Network Layer Address", ln):
            seen = True
        m = re.match(r"^\s*([A-Z][A-Z0-9]{0,4})\s+(\S+)\s+(" + _MACD + r")\s+(\S+)\s+(\d+)\s+\S+\s+\S+\s+([A-Z][A-Z\-]+)", ln)
        if m:
            rows.append({"source": m.group(1), "ip": m.group(2), "mac": m.group(3), "port": m.group(4), "vlan": int(m.group(5)), "state": m.group(6)})
    return rows if rows or seen else None


def parse_auth_sessions(text) -> list | None:
    """`show authentication sessions` -> [{"port", "mac", "method", "domain", "status"}]. Session IDs are never kept."""
    rows, seen = [], False
    for ln in str(text).splitlines():
        if re.match(r"^Interface\s+MAC Address", ln):
            seen = True
        m = re.match(r"^(\S+)\s+(" + _MACD + r")\s+(dot1x|mab|webauth|N/A)\s+(\S+)\s+(Auth|Unauth|Running|Stopped|Authz Success|Authz Failed)\b", ln, re.I)
        if m:
            rows.append({"port": m.group(1), "mac": m.group(2).lower(), "method": m.group(3).lower(), "domain": m.group(4), "status": m.group(5)})
    return rows if rows or seen or re.search(r"No sessions currently exist", str(text), re.I) else None


def access_view(snap, q=None) -> dict:
    """Access-control view: per-table state plus rows. Client MACs/IPs appear here only (signed-in route)."""
    q = q or {}
    a = snap.get("access") or {}
    sn = a.get("snooping")
    out = {"snooping": ({"state": sn["state"], **(sn.get("data") or {})} if sn else {"state": "failed"}), "tables": {}}
    mac = norm_mac(q.get("mac")) if q.get("mac") else None
    port = canon(q["port"]) if q.get("port") else None
    for k in ("bindings", "tracking", "auth"):
        t = a.get(k) or table(None, error="not read")
        rows = [r for r in t["rows"] if (not mac or r.get("mac") == mac) and (not port or canon(r.get("port", "")) == port)]
        out["tables"][k] = {"state": t["state"], "total": t["total"], "error": t["error"], "sampled_at": t["sampled_at"], "rows": rows[:PAGE_MAX], "matched": len(rows)}
    return out


def access_counts(snap) -> dict:
    a = snap.get("access") or {}
    d = {k: {"state": (a.get(k) or {}).get("state", "failed"), "total": (a.get(k) or {}).get("total", 0)} for k in ("bindings", "tracking", "auth")}
    sn = a.get("snooping")
    d["snooping"] = {"state": sn["state"] if sn else "failed", "enabled": ((sn or {}).get("data") or {}).get("enabled") if sn else None}
    return d


_CHAT_PHRASES = ("what moved", "has moved", "have moved", "unresolved", "incomplete arp", "arp table", "mac table", "mac address table", "duplicate ip",
                 "neighbour table", "neighbor table", "tables differ", "why are the arp", "which port", "what port", "plugged in", "behind a trunk", "access port")


def is_endpoint_question(message) -> bool:
    """True when a chat message is about where an endpoint is or what the MAC/ARP/ND tables say. Such a question is answered from the switch's own tables
    and is never sent to a model. Deliberately narrow: a bare address or a general question still goes to the agent."""
    s = str(message or "")[:300]
    low = s.lower()
    has_addr = bool(_MACQ.search(s) or _IPQ.search(s))
    if any(k in low for k in _CHAT_PHRASES):
        return True
    return has_addr and any(k in low for k in ("where is", "where's", "where did", "trunk", "attached", "behind", "which switch port", "what is connected"))

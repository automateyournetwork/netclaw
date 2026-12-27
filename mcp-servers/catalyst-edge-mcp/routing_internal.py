"""INTERNAL view of the switch's routing protocols (spec 9000): the switch's own truth, read with fixed `show` commands.

Read-only. Parsers are written against documented IOS XE output and tested against samples; they have not been run against a
real switch. A failed or unparseable read is reported as `available: False` with a reason, never as an empty healthy table.

View shape (shared with neighbour_view.py):
  {"available": bool, "reason": str|None, "neighbours": [nbr], "router_id": str|None, "as": int|None,
   "routes": {"count": int, "prefixes": [..]}|None,           # this protocol's routes in the switch RIB
   "fib": {"checked": bool, "missing": [..]}|None,           # RIB prefixes with no CEF entry
   "advertised_to_netclaw": [..]|None, "originated_seen": [..]|None, "connected": [..]|None, "errors": [str]}
  nbr = {"id","address","state","up","uptime_s","hold_remaining_s","hold_total_s","as","name"}
"""
from __future__ import annotations
import re

IP = r"\d{1,3}(?:\.\d{1,3}){3}"
EVPN_DETECT = "show running-config | include ^l2vpn evpn|^interface nve"

_DUR = re.compile(r"^(?:(\d+)w)?(?:(\d+)d)?(?:(\d+)h)?$")


def parse_duration(s):
    """'00:05:01' | '1d02h' | '3w2d' | '5d04h' -> seconds; 'never'/unparseable -> None."""
    s = (s or "").strip()
    if not s or s.lower() in ("never", "n/a", "-"):
        return None
    m = re.match(r"^(\d+):(\d{2}):(\d{2})$", s)
    if m:
        return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    m = _DUR.match(s)
    if m and any(m.groups()):
        w, d, h = (int(x or 0) for x in m.groups())
        return w * 604800 + d * 86400 + h * 3600
    return None


def nbr(id_, state, up, **kw):
    out = {"id": id_, "address": kw.pop("address", None), "state": state, "up": bool(up), "uptime_s": None,
           "hold_remaining_s": None, "hold_total_s": None, "as": None, "name": None}
    out.update(kw)
    return out


# ---- neighbour tables -----------------------------------------------------------------------------------------------
def parse_bgp_summary(text: str) -> dict:
    hdr = re.search(r"BGP router identifier (%s), local AS number (\d+)" % IP, text)
    rows = []
    for m in re.finditer(r"^[ \t]*(%s)\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\S+)[ \t]+(\S+(?:[ \t]+\([^\r\n)]*\))?)[ \t]*\r?$" % IP, text, re.M):
        st = m[4]
        up = st.isdigit()
        rows.append(nbr(m[1], "Established" if up else st, up, address=m[1], uptime_s=parse_duration(m[3]), **{"as": int(m[2])},
                        prefixes=int(st) if up else None))
    return {"router_id": hdr[1] if hdr else None, "as": int(hdr[2]) if hdr else None, "neighbours": rows}


_OSPF_STATES = {"2WAY": "2-Way", "EXSTART": "ExStart", "EXCHANGE": "Exchange", "LOADING": "Loading", "INIT": "Init", "DOWN": "Down", "FULL": "Full", "ATTEMPT": "Attempt"}


def parse_ospf_neighbors(text: str) -> list:
    out = []
    for m in re.finditer(r"^[ \t]*(%s)\s+\d+\s+(\S+/\s+-|\S+)\s+(\S+)\s+(%s)\s+(\S+)" % (IP, IP), text, re.M):
        raw = m[2].split("/")[0].upper()
        st = _OSPF_STATES.get(raw, raw.title())
        out.append(nbr(m[1], st, raw == "FULL", address=m[4], hold_remaining_s=parse_duration(m[3]), interface=m[5]))
    return out


def parse_ospf_router_id(text: str):
    m = re.search(r'Routing Process "ospf \d+" with ID (%s)' % IP, text)
    return m[1] if m else None


def parse_isis_neighbors(text: str) -> list:
    out = []
    for m in re.finditer(r"^(\S+)\s+(L1|L2|L1L2)\s+(\S+)\s+(%s|\*PtoP\*|\S+)\s+(UP|INIT|DOWN)\s+(\d+)" % IP, text, re.M | re.I):
        st = m[5].upper()
        out.append(nbr(m[1], st, st == "UP", address=m[4] if re.match(IP, m[4]) else None, name=m[1], hold_remaining_s=int(m[6]), interface=m[3], level=m[2]))
    return out


def parse_eigrp_neighbors(text: str) -> dict:
    asn = re.search(r"AS\((\d+)\)|process (\d+)", text)
    rows = []
    for m in re.finditer(r"^\s*\d+\s+(%s)\s+(\S+)\s+(\d+)\s+(\S+)\s+\d+\s+\d+\s+\d+\s+\d+" % IP, text, re.M):
        rows.append(nbr(m[1], "Up", True, address=m[1], interface=m[2], hold_remaining_s=int(m[3]), uptime_s=parse_duration(m[4])))
    return {"as": int(asn[1] or asn[2]) if asn else None, "neighbours": rows}


def parse_nve_peers(text: str) -> list:
    """`show nve peers`: one row per (peer, VNI); a peer is up only if all its VNIs are UP."""
    peers = {}
    for m in re.finditer(r"^(nve\d+)\s+(\d+)\s+(\S+)\s+(%s)\s+\S+\s+\S+\s+(\S+)\s+\S+\s+(\S+)" % IP, text, re.M | re.I):
        p = peers.setdefault(m[4], {"vnis": [], "up": True, "uptime_s": None})
        p["vnis"].append(int(m[2]))
        p["up"] = p["up"] and m[5].upper() == "UP"
        up = parse_duration(m[6])
        if up is not None:
            p["uptime_s"] = up if p["uptime_s"] is None else min(p["uptime_s"], up)
    return [nbr(ip, "Up" if v["up"] else "Down", v["up"], address=ip, uptime_s=v["uptime_s"], vnis=sorted(v["vnis"])) for ip, v in peers.items()]


# ---- tables ---------------------------------------------------------------------------------------------------------
def parse_route_prefixes(text: str) -> list:
    """Prefixes from `show ip route [proto|connected]` (code column then prefix then [AD/metric] or 'is directly connected')."""
    out = set()
    for m in re.finditer(r"^\s*[A-Za-z][A-Za-z0-9*+%% ]{0,6}?\s+(%s/\d+)\s+(?:\[\d+/\d+\]|is directly connected)" % IP, text, re.M):
        out.add(m[1])
    return sorted(out)


def parse_cef_prefixes(text: str, limit=200000) -> set:
    prefixes = set()
    for m in re.finditer(r"^[ \t]*(%s/\d+)\s" % IP, text, re.M):
        if len(prefixes) >= limit and m[1] not in prefixes:
            raise ValueError("CEF prefix limit")
        prefixes.add(m[1])
    return prefixes


def parse_bgp_table_prefixes(text: str) -> list:
    return sorted(set(re.findall(r"^[ *>sdhirSmbfxRN]{1,5}\s*(%s/\d+)" % IP, text, re.M)))


_MAC = re.compile(r"[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}", re.I)


def count_mac_lines(text: str) -> int:
    return sum(1 for ln in text.splitlines() if _MAC.search(ln))


def unavailable(reason, **kw):
    v = {"available": False, "reason": reason, "neighbours": [], "router_id": None, "as": None, "routes": None, "fib": None,
         "advertised_to_netclaw": None, "originated_seen": None, "connected": None, "errors": []}
    v.update(kw)
    return v


# ---- reader ---------------------------------------------------------------------------------------------------------
class InternalReader:
    """Runs the fixed read-only commands through `run(cmd) -> str` (the same SSH/CLI path ProtocolWatch uses)."""

    def __init__(self, run, border_ip="172.31.254.2", cef_limit=200000):
        self.run, self.border_ip, self.cef_limit = run, border_ip, cef_limit

    def evpn_configured(self) -> bool:
        try:
            return bool(re.search(r"^(l2vpn evpn|interface nve)", self.run(EVPN_DETECT), re.M | re.I))
        except Exception:
            return False

    def read_all(self, protos) -> dict:
        """{proto: internal view} for the given configured protocols. One CEF read is shared."""
        # Each command is consumed once. Retain parsed data only.
        def sh(cmd):
            text = self.run(cmd)
            if re.search(r"^\s*%\s*(?:Invalid|Incomplete|Ambiguous|Authorization|Error)", text, re.M | re.I):
                raise ValueError("CLI refused routing read")
            return text
        out = {}
        connected, cef = None, None
        errors = []
        if any(p in protos for p in ("bgp", "ospf", "isis", "eigrp")):
            try:
                connected = parse_route_prefixes(sh("show ip route connected"))
            except Exception as e:
                errors.append(f"connected routes unreadable: {type(e).__name__}")
            try:
                cef = parse_cef_prefixes(sh("show ip cef"), self.cef_limit)
                if not cef:
                    cef = None
                    errors.append("CEF empty or unrecognised")
            except Exception as e:
                errors.append(f"CEF unreadable: {type(e).__name__}")
        for p in protos:
            try:
                out[p] = (self._evpn if p == "evpn" else self._igp)(p, sh, connected, cef, list(errors))
            except Exception as e:
                out[p] = unavailable(f"read failed: {type(e).__name__}: {str(e)[:100]}")
        return out

    def _igp(self, p, sh, connected, cef, errors):
        extra = {}
        if p == "bgp":
            d = parse_bgp_summary(sh("show ip bgp summary"))
            nbrs, rid, asn = d["neighbours"], d["router_id"], d["as"]
            try:
                extra["advertised_to_netclaw"] = parse_bgp_table_prefixes(sh(f"show ip bgp neighbors {self.border_ip} advertised-routes"))
            except Exception as e:
                errors.append(f"advertised-routes unreadable: {type(e).__name__}")
            try:
                extra["originated_seen"] = parse_bgp_table_prefixes(sh("show ip bgp"))
            except Exception as e:
                errors.append(f"BGP table unreadable: {type(e).__name__}")
        elif p == "ospf":
            nbrs, asn = parse_ospf_neighbors(sh("show ip ospf neighbor")), None
            try:
                rid = parse_ospf_router_id(sh("show ip ospf"))
            except Exception:
                rid = None
        elif p == "isis":
            nbrs, rid, asn = parse_isis_neighbors(sh("show isis neighbors")), None, None
        else:
            d = parse_eigrp_neighbors(sh("show ip eigrp neighbors"))
            nbrs, rid, asn = d["neighbours"], None, d["as"]
        rib = parse_route_prefixes(sh(f"show ip route {p}"))
        fib = None
        if cef is not None:
            fib = {"checked": True, "missing": [x for x in rib if x not in cef]}
        v = {"available": True, "reason": None, "neighbours": nbrs, "router_id": rid, "as": asn,
             "routes": {"count": len(rib), "prefixes": rib}, "fib": fib, "advertised_to_netclaw": None, "originated_seen": None,
             "connected": connected, "errors": errors}
        v.update(extra)
        if p == "bgp":      # a BGP route is in the RIB table by `show ip route bgp`; the BGP table is a separate, larger set
            v["originated_seen"] = extra.get("originated_seen")
        return v

    def _evpn(self, p, sh, connected, cef, errors):
        peers = parse_nve_peers(sh("show nve peers"))
        bgp = parse_bgp_summary(sh("show bgp l2vpn evpn summary"))
        macs = ips = None
        try:
            macs = count_mac_lines(sh("show l2route evpn mac all"))
            ips = count_mac_lines(sh("show l2route evpn mac ip all"))
        except Exception as e:
            errors.append(f"L2route unreadable: {type(e).__name__}")
        return {"available": True, "reason": None, "neighbours": peers, "router_id": bgp["router_id"], "as": bgp["as"],
                "bgp_evpn_neighbours": bgp["neighbours"], "routes": None, "fib": None, "mac_count": macs, "mac_ip_count": ips,
                "advertised_to_netclaw": None, "originated_seen": None, "connected": None, "errors": errors}

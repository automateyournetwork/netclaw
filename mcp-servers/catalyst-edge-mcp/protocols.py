"""Routing-protocol and health-test cards for the Edge dashboard (spec 9000).

Read-only. Each protocol card appears only once that protocol is configured on the switch; neighbour state is read with
fixed `show` commands and parsed here. The on-demand tests are small, named, read-only checks (the pyATS member's AEtest runner
replaces the engine when it is installed; the names and results stay the same).
"""
from __future__ import annotations
import re
import time
import threading

PROTOCOLS = ("bgp", "ospf", "isis", "eigrp")
_SHOW = {"bgp": "show ip bgp summary", "ospf": "show ip ospf neighbor", "isis": "show isis neighbors", "eigrp": "show ip eigrp neighbors"}


def configured(running_router_lines: str) -> set:
    return {m.group(1).lower() for m in re.finditer(r"^router\s+(bgp|ospf|isis|eigrp)\b", running_router_lines, re.M | re.I)}


def parse_bgp(text: str) -> list:
    out = []
    for m in re.finditer(r"^[ \t]*(\d{1,3}(?:\.\d{1,3}){3})\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\S+)[ \t]+(\S+(?:[ \t]+\([^\r\n)]*\))?)[ \t]*\r?$", text, re.M):
        state = m.group(4)
        up = state.isdigit()
        out.append({"id": m.group(1), "as": int(m.group(2)), "state": "Established" if up else state, "up": up,
                    "detail": f"{state} prefixes" if up else f"up/down {m.group(3)}"})
    return out


def parse_ospf(text: str) -> list:
    out = []
    for m in re.finditer(r"^[ \t]*(\d{1,3}(?:\.\d{1,3}){3})\s+\d+\s+(\S+/\s+-|\S+)\s+\S+\s+(\d{1,3}(?:\.\d{1,3}){3})\s+(\S+)", text, re.M):
        state = m.group(2)
        out.append({"id": m.group(1), "state": state, "up": state.upper().startswith("FULL"), "detail": f"{m.group(3)} on {m.group(4)}"})
    return out


def parse_isis(text: str) -> list:
    out = []
    for m in re.finditer(r"^(\S+)\s+(L1|L2|L1L2)\s+(\S+)\s+(\S+)\s+(UP|INIT|DOWN)\s+\S+", text, re.M | re.I):
        out.append({"id": m.group(1), "state": m.group(5).upper(), "up": m.group(5).upper() == "UP", "detail": f"{m.group(2)} {m.group(3)} {m.group(4)}"})
    return out


def parse_eigrp(text: str) -> list:
    out = []
    for m in re.finditer(r"^\s*(\d+)\s+(\d{1,3}(?:\.\d{1,3}){3})\s+(\S+)\s+(\d+)\s+(\S+)", text, re.M):
        out.append({"id": m.group(2), "state": "Up", "up": True, "detail": f"{m.group(3)} up {m.group(5)}"})
    return out


_PARSE = {"bgp": parse_bgp, "ospf": parse_ospf, "isis": parse_isis, "eigrp": parse_eigrp}


class ProtocolWatch:
    """Cached, read-only view of the switch's routing protocols (refreshes at most every `ttl` seconds)."""

    def __init__(self, run, ttl=20):
        self._refresh = threading.Lock()
        self.run, self.ttl, self._at, self._val = run, ttl, 0.0, {}

    def snapshot(self, force=False) -> dict:
        with self._refresh:
            return self._snapshot(force)

    def _snapshot(self, force=False) -> dict:
        if not force and time.time() - self._at < self.ttl:
            return self._val
        val = {}
        try:
            names = configured(self.run("show running-config | include ^router (bgp|ospf|isis|eigrp)"))
            for p in PROTOCOLS:
                if p in names:
                    nbrs = _PARSE[p](self.run(_SHOW[p]))
                    val[p] = {"configured": True, "neighbors": nbrs, "up": sum(1 for n in nbrs if n["up"]), "total": len(nbrs)}
        except Exception as exc:   # a failed read is shown as such, never as "no protocols"
            val = {"_error": f"{type(exc).__name__}: {str(exc)[:120]}"}
        self._at, self._val = time.time(), val
        return val


# ---- on-demand tests -------------------------------------------------------
def _t(ok, detail, warn=False):
    return {"status": "pass" if ok else ("warn" if warn else "fail"), "detail": detail}


def run_tests(rt, which=None) -> dict:
    """Run named, read-only checks against the live Border state. Returns {test_id: {status, detail}}."""
    st = (getattr(getattr(rt, "restconf", None), "latest", {}) or {})
    feeds = rt.feeds.status()
    cpu = (st.get("cpu") or {}).get("five-minutes")
    mem = (st.get("memory") or {}).get("used_pct")
    temps = st.get("temperature") or []
    ifs = st.get("interfaces") or {}
    tests = {
        "cpu": lambda: _t(cpu is not None and cpu < 70, f"5-minute CPU {cpu}% (limit 70%)") if cpu is not None else _t(False, "no CPU reading yet", True),
        "memory": lambda: _t(mem is not None and mem < 85, f"memory {mem}% used (limit 85%)") if mem is not None else _t(False, "no memory reading yet", True),
        "temperature": lambda: _t(all(str(t.get("state", "")).lower().startswith("norm") or str(t.get("state")) == "Green" for t in temps) if temps else False,
                                  ("all %d sensors normal" % len(temps)) if temps and all(str(t.get("state", "")).lower().startswith("norm") for t in temps)
                                  else "; ".join(f"{t['name']} {t['state']}" for t in temps if not str(t.get("state", "")).lower().startswith("norm")) or "no sensor data", warn=not temps),
        "feeds": lambda: _t(all(v["status"] == "ok" for v in feeds.values()), ", ".join(f"{k} {v['status']}" for k, v in feeds.items())),
        "interfaces": lambda: _t(bool(ifs), f"{sum(1 for v in ifs.values() if 'ready' in v['oper'])} of {len(ifs)} interfaces up", warn=not ifs),
    }
    ids = [w for w in (which or tests) if w in tests]
    return {i: tests[i]() for i in ids}


TEST_CATALOG = [
    {"id": "cpu", "title": "CPU under 70% (5 min)"}, {"id": "memory", "title": "Memory under 85%"},
    {"id": "temperature", "title": "All temperature sensors normal"}, {"id": "feeds", "title": "All four event feeds healthy"},
    {"id": "interfaces", "title": "Interface inventory readable"},
]


# ---- richer read-only parsers for the /edge protocol and VRF cards (spec 9000) ---------------------------------------
# Written against documented IOS XE output and tested on fixtures; not yet run against a live 26.02 switch.
_IP = r"\d{1,3}(?:\.\d{1,3}){3}"


def cli_error(text) -> str | None:
    """A reply that is an IOS error ('% Invalid input', '% ... not enabled') or empty is not data: return the message, else None."""
    t = (text or "").strip()
    if not t:
        return "empty reply"
    first = t.splitlines()[0].strip()
    if first.startswith("%") or t.lower().startswith(("invalid input", "ambiguous command", "incomplete command")):
        return first[:120]
    return None


def parse_router_lines(text: str) -> dict:
    """`show running-config | include ^router` -> {bgp: [asn], ospf: [{pid, vrf}], isis: [tag], eigrp: [name|asn]} (only what is present)."""
    out: dict = {}
    for m in re.finditer(r"^router\s+(bgp|ospf|isis|eigrp)\b(?:\s+(\S+))?(?:\s+vrf\s+(\S+))?", text or "", re.M | re.I):
        kind, arg, vrf = m.group(1).lower(), m.group(2), m.group(3)
        if kind == "ospf":
            out.setdefault("ospf", []).append({"pid": arg, "vrf": vrf})
        else:
            out.setdefault(kind, []).append(arg)
    return out


def parse_route_summary(text: str) -> dict:
    """`show ip route [vrf X] summary` -> {"bgp": n, "ospf": n, ..., "total": n}; n = networks + subnets of that source. {} if unreadable."""
    out: dict = {}
    for m in re.finditer(r"^(connected|static|ospf|eigrp|isis|bgp|rip|application|internal)(?:\s+(?!\d+\s+\d+\s+\d+\s+\d+\s+\d+\s*$)(\S+))?\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s+\d+\s*$",
                         text or "", re.M | re.I):
        out[m.group(1).lower()] = out.get(m.group(1).lower(), 0) + int(m.group(3)) + int(m.group(4))
    for m in re.finditer(r"^internal\s+(\d+)\s+\d+\s*$", text or "", re.M | re.I):     # the internal row has only two numbers, so the pattern above skips it
        out["internal"] = out.get("internal", 0) + int(m.group(1))
    t = re.search(r"^Total\s+(\d+)\s+(\d+)", text or "", re.M)
    if t:
        out["total"] = int(t.group(1)) + int(t.group(2))
    return out


def parse_ospf_dbsummary(text: str) -> dict:
    """`show ip ospf database database-summary` -> {"areas": {"0": lsa_count}, "total": n|None}. {} when nothing parses."""
    areas, total = {}, None
    cur = None
    for ln in (text or "").splitlines():
        a = re.match(r"^\s*Area\s+(\S+)\s+database summary", ln)
        if a:
            cur = a.group(1)
            continue
        if re.match(r"^\s*Process\s+\d+\s+database summary", ln):
            cur = "_process"
            continue
        s = re.match(r"^\s*(Subtotal|Total)\s+(\d+)", ln)
        if s and cur:
            if cur == "_process":
                if s.group(1) == "Total":
                    total = int(s.group(2))
            elif s.group(1) == "Subtotal":
                areas[cur] = int(s.group(2))
    return {"areas": areas, "total": total} if areas or total is not None else {}


def parse_isis_database(text: str) -> dict:
    """`show isis database` -> {"L1": n, "L2": n} LSP counts ({} if no database header or LSP rows)."""
    out, lvl = {}, None
    for ln in (text or "").splitlines():
        h = re.search(r"IS-IS Level-(\d) Link State Database", ln)
        if h:
            lvl = "L" + h.group(1)
            out.setdefault(lvl, 0)
            continue
        if lvl and re.match(r"^\S+\.\d\d-\d\d\*?\s+\*?\s*0x", ln):
            out[lvl] += 1
    return out


def parse_eigrp_topology_summary(text: str):
    """`show ip eigrp topology summary` -> number of routes in the topology table, or None."""
    m = re.search(r"(\d+)\s+routes?,\s+\d+\s+pending", text or "")
    return int(m.group(1)) if m else None


def parse_bgp_table_count(text: str):
    """`show ip bgp summary` -> number of network entries in the BGP table, or None."""
    m = re.search(r"(\d+)\s+network entries", text or "")
    return int(m.group(1)) if m else None


def parse_cef_total(text: str):
    m = re.search(r"(\d+)\s+prefixes", text or "")
    return int(m.group(1)) if m else None


def parse_lldp_detail(text: str) -> list:
    """`show lldp neighbors detail` -> [{local_if, chassis, port_id, port_desc, system, caps, mgmt, ttl_s}]."""
    out = []
    for blk in re.split(r"^-{10,}\s*$", text or "", flags=re.M):
        li = re.search(r"^Local Intf:\s*(\S+)", blk, re.M)
        if not li:
            continue
        g = lambda pat: (re.search(pat, blk, re.M) or [None, None])[1]
        ttl = g(r"^Time remaining:\s*(\d+)")
        mg = re.search(r"Management Addresses:\s*\n\s*(?:IP|IPv4|IPV4):\s*(\S+)", blk)
        out.append({"local_if": li.group(1), "chassis": g(r"^Chassis id:\s*(\S+)"), "port_id": g(r"^Port id:\s*(\S+)"),
                    "port_desc": (g(r"^Port Description:\s*(.*\S)") or None), "system": (g(r"^System Name:\s*(.*\S)") or None),
                    "caps": (g(r"^Enabled Capabilities:\s*(\S+)") or None), "mgmt": mg.group(1) if mg else None,
                    "ttl_s": int(ttl) if ttl else None})
    return out


def parse_vrf_table(text: str) -> list:
    """`show vrf` -> [{name, rd, protocols, interfaces: [..]}]; interface lists that wrap onto following lines are joined."""
    out = []
    for ln in (text or "").splitlines():
        if not ln.strip() or re.match(r"^\s*Name\s+Default RD", ln):
            continue
        m = re.match(r"^\s{0,4}(\S+)\s+(<not set>|\S+)\s+(\S+)\s*(.*)$", ln)
        if m and not ln.startswith("      "):
            out.append({"name": m.group(1), "rd": None if m.group(2) == "<not set>" else m.group(2), "protocols": m.group(3),
                        "interfaces": m.group(4).split()})
        elif out and ln.startswith("      "):
            out[-1]["interfaces"] += ln.split()
    return out

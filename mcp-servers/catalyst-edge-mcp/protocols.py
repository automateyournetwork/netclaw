"""Routing-protocol and health-test cards for the Edge dashboard (spec 9000).

Read-only. Each protocol card appears only once that protocol is configured on the switch; neighbour state is read with
fixed `show` commands and parsed here. The on-demand tests are small, named, read-only checks (the pyATS member's AEtest runner
replaces the engine when it is installed; the names and results stay the same).
"""
from __future__ import annotations
import re
import time

PROTOCOLS = ("bgp", "ospf", "isis", "eigrp")
_SHOW = {"bgp": "show ip bgp summary", "ospf": "show ip ospf neighbor", "isis": "show isis neighbors", "eigrp": "show ip eigrp neighbors"}


def configured(running_router_lines: str) -> set:
    return {m.group(1).lower() for m in re.finditer(r"^router\s+(bgp|ospf|isis|eigrp)\b", running_router_lines, re.M | re.I)}


def parse_bgp(text: str) -> list:
    out = []
    for m in re.finditer(r"^(\d{1,3}(?:\.\d{1,3}){3})\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\S+)\s+(\S+)\s*$", text, re.M):
        state = m.group(4)
        up = state.isdigit()
        out.append({"id": m.group(1), "as": int(m.group(2)), "state": "Established" if up else state, "up": up,
                    "detail": f"{state} prefixes" if up else f"up/down {m.group(3)}"})
    return out


def parse_ospf(text: str) -> list:
    out = []
    for m in re.finditer(r"^(\d{1,3}(?:\.\d{1,3}){3})\s+\d+\s+(\S+)\s+\S+\s+(\d{1,3}(?:\.\d{1,3}){3})\s+(\S+)", text, re.M):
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
        self.run, self.ttl, self._at, self._val = run, ttl, 0.0, {}

    def snapshot(self, force=False) -> dict:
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

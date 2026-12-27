"""Routing health (spec 9000): runs both views per running protocol, compares them, keeps a small bounded history.

`RoutingWatch.snapshot()` returns what /edge/api/state carries as `routing`:
  {protocol: {"verdict": healthy|warning|critical|unknown, "reason": str,
              "neighbour_view": {...}, "internal_view": {...},
              "findings": [{"severity","type","view","summary","detail"}], "checked_at": epoch}}
Only protocols that are running appear. Read-only: show commands and the speakers' read APIs, nothing else.
"""
from __future__ import annotations
import json
import os
import time
import threading
from collections import deque
from pathlib import Path

import routing_compare as rc
from routing_internal import InternalReader
from neighbour_view import NeighbourSource

ORDER = ("bgp", "ospf", "isis", "eigrp", "evpn")
HISTORY = 30            # observations kept per protocol (bounded)
LIST_CAP = 25           # prefixes / neighbours echoed to the API per view


def ident_from_env(env) -> dict:
    """How each side is recognised in the other's tables. Defaults follow docs/EDGE-LOCAL-PEERING.md."""
    g = lambda k, d: (env.get(k) or d)
    border = [g("NETCLAW_EDGE_BORDER_LINK_IP", "172.31.254.2"), g("NETCLAW_ROUTER_ID", "10.255.254.2"),
              g("NETCLAW_ISIS_SYSTEM_ID", "0000.0000.0002"), g("NETCLAW_ISIS_HOSTNAME", "netclaw-border")]
    try:
        asn = int(env.get("NETCLAW_LOCAL_AS") or 65001)
    except ValueError:
        asn = 65001
    return {"border": border, "switch": [g("NETCLAW_EDGE_SWITCH_LINK_IP", "172.31.254.1")], "netclaw_as": asn}


def _cap(view):
    """Trim big lists for the API; counts stay exact."""
    v = dict(view or {})
    r = v.get("routes")
    if isinstance(r, dict):
        r = dict(r)
        if r.get("prefixes") is not None:
            r["sample"], r["prefixes"] = r["prefixes"][:LIST_CAP], None
        if r.get("by_neighbour") is not None:
            r["by_neighbour"] = {k: {"count": len(x), "sample": x[:LIST_CAP]} for k, x in r["by_neighbour"].items()}
        v["routes"] = r
    for k in ("advertised_to_netclaw", "originated_seen", "connected"):
        if isinstance(v.get(k), list):
            v[k + "_count"], v[k] = len(v[k]), None
    fib = v.get("fib")
    if isinstance(fib, dict):
        v["fib"] = {"checked": fib.get("checked"), "missing_count": len(fib.get("missing") or []), "missing_sample": (fib.get("missing") or [])[:LIST_CAP]}
    v["neighbours"] = (v.get("neighbours") or [])[:LIST_CAP]
    return v


class RoutingWatch:
    def __init__(self, run, source=None, env=None, ttl=20, clock=time.time, window_s=rc.WINDOW_S):
        self.env = env if env is not None else os.environ
        self.reader = InternalReader(run, border_ip=(self.env.get("NETCLAW_EDGE_BORDER_LINK_IP") or "172.31.254.2"))
        self.source = source or NeighbourSource(self.env)
        self.ident = ident_from_env(self.env)
        self.ttl, self.clock, self.window_s = ttl, clock, window_s
        self.hist = {p: deque(maxlen=HISTORY) for p in ORDER}
        self._refresh = threading.Lock()
        self._at, self._val, self._configured, self._chg = None, {}, set(), {}

    def _stamp(self, p, side, view, now):
        """`state_since`: when this neighbour was first seen in (or last changed to) its present state, as far as this process knows."""
        for n in (view or {}).get("neighbours", []):
            key = (p, side, n["id"])
            old = self._chg.get(key)
            if old is None or old[0] != n["state"]:
                self._chg[key] = (n["state"], now)
            n["state_since"] = self._chg[key][1]

    def snapshot(self, protocols=None, force=False) -> dict:
        with self._refresh:
            return self._snapshot(protocols, force)

    def _snapshot(self, protocols=None, force=False) -> dict:
        """`protocols` = ProtocolWatch.snapshot() (which of bgp/ospf/isis/eigrp are configured; may carry `_error`)."""
        if not force and self._at is not None and self.clock() - self._at < self.ttl:
            return self._val
        now = self.clock()
        snap = protocols or {}
        if "_error" not in snap:
            self._configured = {p for p in ("bgp", "ospf", "isis", "eigrp") if (snap.get(p) or {}).get("configured")}
        want = [p for p in ORDER[:4] if p in self._configured]
        evpn = self.reader.evpn_configured()
        if evpn:
            want.append("evpn")
        out = {}
        try:
            internal = self.reader.read_all(want) if want else {}
        except Exception as e:
            internal = {p: {"available": False, "reason": f"{type(e).__name__}: {str(e)[:100]}", "neighbours": [], "errors": []} for p in want}
        seen = set()
        for p in want:
            nview = self.source.read(p)
            iview = internal.get(p) or {"available": False, "reason": "not read", "neighbours": []}
            res = rc.compare(p, nview, iview, self.ident, list(self.hist[p]), now, self.window_s)
            self.hist[p].append(rc.observe(p, nview, iview, self.ident, now))
            for side, view in (("n", nview), ("i", iview)):
                seen.update((p, side, n["id"]) for n in (view or {}).get("neighbours") or [])
            self._stamp(p, 'n', nview, now)
            self._stamp(p, 'i', iview, now)
            out[p] = {"verdict": res["verdict"], "reason": res["reason"], "neighbour_view": _cap(nview), "internal_view": _cap(iview),
                      "findings": res["findings"], "checked_at": now}
        # Forget disappeared neighbours so a returning peer gets a fresh state timestamp.
        self._chg = {k: v for k, v in self._chg.items() if k in seen}
        self._at, self._val = now, out
        if want:
            write_heartbeat_result(self.env, out, now)
        return out


def healthy_line(routing: dict) -> str:
    """'routing healthy: BGP 2 peers, OSPF 1 nbrs, ...' (only meaningful when every verdict is healthy)."""
    names = {"bgp": ("BGP", "peers"), "ospf": ("OSPF", "nbrs"), "isis": ("IS-IS", "nbrs"), "eigrp": ("EIGRP", "nbrs"), "evpn": ("EVPN", "VTEPs")}
    parts = []
    for p in ORDER:
        if p in routing:
            n = sum(1 for x in routing[p]["internal_view"].get("neighbours", []) if x.get("up"))
            parts.append(f"{names[p][0]} {n} {names[p][1]}")
    return "routing healthy: " + ", ".join(parts) if parts else ""


def write_heartbeat_result(env, routing: dict, now=None):
    """<data>/member-results/heartbeat.json (0600): the heartbeat's result file with the same `routing` data the dashboard shows."""
    now = now or time.time()
    worst = max((r["verdict"] for r in routing.values()), key=lambda v: rc.RANK[v], default="healthy")
    data = Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw") / "member-results"
    compact = {p: {"verdict": r["verdict"], "reason": r["reason"],
                   "findings": [{k: x[k] for k in ("severity", "type", "view", "summary")} for x in r["findings"]]} for p, r in routing.items()}
    status = {"healthy": "healthy", "unknown": "unknown", "warning": "attention", "critical": "attention"}[worst]
    doc = {"ran_at": now, "status": status, "summary": healthy_line(routing) if worst == "healthy" and routing else
           ("; ".join(f"{p}: {r['verdict']}" for p, r in routing.items()) or "no routing protocols running"),
           "interval_s": 900, "routing": compact}
    try:
        data.mkdir(parents=True, exist_ok=True)
        tmp = data / ".heartbeat.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(doc, f)
        os.replace(tmp, data / "heartbeat.json")
        return True
    except OSError:
        return False

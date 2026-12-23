"""Topology table and DUAL bookkeeping — RFC 7868 Sections 3 and 5.4.

This is the *neighbour-grade* subset of DUAL: it tracks every advertised path,
the Feasible Distance (FD), the Feasibility Condition (RD < FD, Section 3.3) and
the PASSIVE/ACTIVE route states (Section 3.2), and it runs diffusing
computations (QUERY/REPLY, SIA) for routes it has learned.  What it does *not*
do is re-advertise learned routes: the speaker originates only its configured
prefixes, so it answers QUERYs about anything else with "unreachable".

Pure logic: methods return :class:`Action` lists for the speaker to transmit.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple

from .constants import DEFAULT_K, DELAY_INFINITY, SIA_ACTIVE_TIME, SIA_MAX_ROUNDS
from .metric import INFINITE_METRIC, VectorMetric, composite

Key = Tuple[str, int]  # (network address, prefix length)


class RouteState(str, Enum):
    PASSIVE = "passive"
    ACTIVE = "active"


@dataclass
class Path:
    """One neighbour's advertisement for a destination (Section 5.4)."""
    neighbor: str
    advertised: VectorMetric   # as received
    rd: int                    # Reported Distance = composite(advertised)
    vector: VectorMetric       # advertised, after crossing our receiving link
    cd: int                    # Computed Distance = composite(vector)


@dataclass
class TopologyEntry:
    prefix: str
    prefix_len: int
    local: Optional[VectorMetric] = None
    paths: Dict[str, Path] = field(default_factory=dict)
    fd: int = INFINITE_METRIC
    state: RouteState = RouteState.PASSIVE
    successor: Optional[str] = None
    reply_pending: Set[str] = field(default_factory=set)
    active_since: Optional[float] = None
    sia_rounds: int = 0

    @property
    def key(self) -> Key:
        return (self.prefix, self.prefix_len)


@dataclass
class Action:
    """Something the speaker must transmit.

    kind: ``query`` | ``reply`` | ``update`` | ``sia-reply``.  ``neighbors`` empty on
    ``update`` means "every Up neighbour".
    """
    kind: str
    prefix: str
    prefix_len: int
    neighbors: List[str]
    metric: Optional[VectorMetric] = None
    active: bool = False


@dataclass
class LinkParams:
    """Cost of the interface the neighbours are reached through."""
    bandwidth: int  # wire-scaled
    delay: int      # wire-scaled
    mtu: int = 1500


class Dual:
    def __init__(self, link: LinkParams, k: tuple = DEFAULT_K,
                 active_time: float = SIA_ACTIVE_TIME):
        self.link = link
        self.k = k
        self.active_time = active_time
        self.entries: Dict[Key, TopologyEntry] = {}
        self.up_neighbors: Set[str] = set()

    # ------------------------------------------------------------ helpers
    def _entry(self, prefix: str, plen: int, create: bool = False) -> Optional[TopologyEntry]:
        net = ipaddress.ip_network(f"{prefix}/{plen}", strict=False)
        key = (str(net.network_address), plen)
        e = self.entries.get(key)
        if e is None and create:
            e = self.entries[key] = TopologyEntry(*key)
        return e

    def _set_path(self, e: TopologyEntry, nbr: str, adv: VectorMetric) -> None:
        if adv.unreachable:
            e.paths.pop(nbr, None)
            return
        vec = adv.through_link(self.link.bandwidth, self.link.delay, self.link.mtu)
        e.paths[nbr] = Path(nbr, adv, composite(adv, self.k), vec, composite(vec, self.k))

    def feasible(self, e: TopologyEntry, p: Path) -> bool:
        """Feasibility Condition, Section 3.3: RD strictly below FD."""
        return p.rd < e.fd

    # ------------------------------------------------------------ origination
    def originate(self, prefix: str, plen: int, vector: VectorMetric) -> List[Action]:
        e = self._entry(prefix, plen, create=True)
        e.local = vector
        e.state = RouteState.PASSIVE
        e.successor = None
        e.fd = composite(vector, self.k)
        return [Action("update", e.prefix, e.prefix_len, [], vector)]

    def withdraw(self, prefix: str, plen: int) -> List[Action]:
        e = self._entry(prefix, plen)
        if e is None or e.local is None:
            return []
        e.local = None
        out = [Action("update", e.prefix, e.prefix_len, [], VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))]
        if not e.paths:
            del self.entries[e.key]
        else:
            self._recompute(e, 0.0, out, trigger=None)
        return out

    def local_entries(self) -> List[TopologyEntry]:
        return [e for e in self.entries.values() if e.local is not None]

    # ------------------------------------------------------------ neighbours
    def neighbor_up(self, nbr: str) -> None:
        self.up_neighbors.add(nbr)

    def neighbor_down(self, nbr: str, now: float = 0.0) -> List[Action]:
        """Neighbour lost: every path via it vanishes; an unanswered QUERY counts
        as an unreachable REPLY (Section 4.4.1)."""
        self.up_neighbors.discard(nbr)
        out: List[Action] = []
        for e in list(self.entries.values()):
            if e.local is not None and nbr not in e.paths:
                continue
            e.paths.pop(nbr, None)
            if e.state is RouteState.ACTIVE:
                e.reply_pending.discard(nbr)
                if not e.reply_pending:
                    self._finish_active(e, out)
            else:
                self._recompute(e, now, out, trigger=nbr)
        return out

    # ------------------------------------------------------------ inbound
    def receive_update(self, nbr: str, prefix: str, plen: int, adv: VectorMetric,
                       now: float = 0.0) -> List[Action]:
        e = self._entry(prefix, plen, create=not adv.unreachable)
        if e is None or e.local is not None:
            return []  # nothing known / poison reverse of our own prefix
        self._set_path(e, nbr, adv)
        out: List[Action] = []
        if e.state is RouteState.PASSIVE:
            self._recompute(e, now, out, trigger=nbr)
        return out

    def receive_query(self, nbr: str, prefix: str, plen: int, adv: VectorMetric,
                      now: float = 0.0) -> List[Action]:
        """Section 3.4: a QUERY is an UPDATE that demands a REPLY."""
        out: List[Action] = []
        e = self._entry(prefix, plen)
        if e is not None and e.local is None:
            self._set_path(e, nbr, adv)
            if e.state is RouteState.PASSIVE:
                self._recompute(e, now, out, trigger=nbr)
        if e is not None and e.local is not None:
            out.append(Action("reply", e.prefix, e.prefix_len, [nbr], e.local))
        else:
            # Not originated here -> we are not a transit for it: unreachable.
            net = ipaddress.ip_network(f"{prefix}/{plen}", strict=False)
            out.append(Action("reply", str(net.network_address), plen, [nbr],
                              VectorMetric(0xFFFFFFFF, 0xFFFFFFFF),
                              active=bool(e and e.state is RouteState.ACTIVE)))
        if e is not None and e.local is None and not e.paths and e.state is RouteState.PASSIVE:
            self.entries.pop(e.key, None)
        return out

    def receive_reply(self, nbr: str, prefix: str, plen: int, adv: VectorMetric,
                      now: float = 0.0) -> List[Action]:
        e = self._entry(prefix, plen)
        if e is None or e.state is not RouteState.ACTIVE:
            return []
        self._set_path(e, nbr, adv)
        e.reply_pending.discard(nbr)
        out: List[Action] = []
        if not e.reply_pending:
            self._finish_active(e, out)
        return out

    def receive_sia_query(self, nbr: str, prefix: str, plen: int) -> Action:
        """Section 4.4.1.1: answer with SIA-REPLY, ACTIVE bit set if still active."""
        e = self._entry(prefix, plen)
        active = bool(e and e.state is RouteState.ACTIVE)
        net = ipaddress.ip_network(f"{prefix}/{plen}", strict=False)
        if e is not None and e.local is not None:
            metric = e.local
        else:
            metric = VectorMetric(0xFFFFFFFF, 0xFFFFFFFF)
        return Action("sia-reply", str(net.network_address), plen, [nbr], metric, active=active)

    # ------------------------------------------------------------ SIA timers
    def sia_check(self, now: float) -> Tuple[List[Action], List[str]]:
        """Return (SIA-QUERY actions, neighbours declared stuck-in-active).

        Section 4.4.1: SIA-QUERY at each half active-time, at most three rounds;
        past that the silent neighbour is "stuck" and (Cisco, option b) is reset.
        """
        half = self.active_time / 2
        actions: List[Action] = []
        stuck: Set[str] = set()
        for e in self.entries.values():
            if e.state is not RouteState.ACTIVE or e.active_since is None:
                continue
            due_rounds = int((now - e.active_since) // half)
            if due_rounds > e.sia_rounds:
                if e.sia_rounds >= SIA_MAX_ROUNDS:
                    stuck.update(e.reply_pending)
                    continue
                e.sia_rounds += 1
                actions.append(Action("sia-query", e.prefix, e.prefix_len,
                                      sorted(e.reply_pending),
                                      VectorMetric(DELAY_INFINITY, 0xFFFFFFFF), active=True))
        return actions, sorted(stuck)

    # ------------------------------------------------------------ core DUAL
    def _best(self, e: TopologyEntry) -> Optional[Path]:
        return min(e.paths.values(), key=lambda p: (p.cd, p.neighbor)) if e.paths else None

    def _recompute(self, e: TopologyEntry, now: float, out: List[Action],
                   trigger: Optional[str]) -> None:
        """PASSIVE-state local computation (Section 3.5)."""
        if e.local is not None:
            return
        best = self._best(e)
        if best is None:
            self.entries.pop(e.key, None)
            return
        if e.successor is None and e.fd == INFINITE_METRIC:
            # First path ever learned: no history, so the FD is its CD.
            e.fd, e.successor = best.cd, best.neighbor
            return
        feasible = [p for p in e.paths.values() if self.feasible(e, p)]
        fs = min(feasible, key=lambda p: (p.cd, p.neighbor)) if feasible else None
        if fs is not None and fs.cd == best.cd:
            e.successor = fs.neighbor
            e.fd = min(e.fd, fs.cd)
            return
        # Least-cost path is not provably loop-free: go ACTIVE (Section 3.2).
        e.state = RouteState.ACTIVE
        e.active_since = now
        e.sia_rounds = 0
        e.reply_pending = set(self.up_neighbors)
        # While ACTIVE the route is unusable (Section 3.2): the QUERY says so.
        out.append(Action("query", e.prefix, e.prefix_len, sorted(e.reply_pending),
                          VectorMetric(DELAY_INFINITY, 0xFFFFFFFF), active=True))
        if not e.reply_pending:
            self._finish_active(e, out)

    def _finish_active(self, e: TopologyEntry, out: List[Action]) -> None:
        """All REPLYs in: pick the least-cost path, reset FD, return to PASSIVE."""
        e.state = RouteState.PASSIVE
        e.active_since = None
        e.sia_rounds = 0
        e.reply_pending.clear()
        best = self._best(e)
        if best is None:
            e.successor = None
            self.entries.pop(e.key, None)
            return
        e.successor = best.neighbor
        e.fd = best.cd

    # ------------------------------------------------------------ views
    def installed_routes(self) -> List[dict]:
        """Routing-table view: PASSIVE entries with a successor (Section 3.2)."""
        rows = []
        for e in self.entries.values():
            if e.local is not None or e.state is not RouteState.PASSIVE or not e.successor:
                continue
            p = e.paths.get(e.successor)
            if p is None:
                continue
            rows.append({
                "prefix": f"{e.prefix}/{e.prefix_len}", "next_hop": p.neighbor,
                "metric": p.cd, "feasible_distance": e.fd, "hop_count": p.vector.hop_count,
            })
        return sorted(rows, key=lambda r: r["prefix"])

    def topology(self) -> List[dict]:
        rows = []
        for e in sorted(self.entries.values(), key=lambda x: x.key):
            rows.append({
                "prefix": f"{e.prefix}/{e.prefix_len}",
                "state": e.state.value,
                "origin": "local" if e.local is not None else "learned",
                "feasible_distance": e.fd,
                "successor": e.successor,
                "reply_pending": sorted(e.reply_pending),
                "paths": [{
                    "neighbor": p.neighbor, "reported_distance": p.rd, "computed_distance": p.cd,
                    "hop_count": p.vector.hop_count, "delay": p.vector.delay,
                    "bandwidth": p.vector.bandwidth,
                    "feasible": self.feasible(e, p),
                    "is_successor": p.neighbor == e.successor,
                } for p in sorted(e.paths.values(), key=lambda p: p.cd)],
            })
        return rows

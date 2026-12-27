"""Read-only SPF over the L2 LSDB: what routes *would* be computed.

Never installed into a FIB (this speaker is not a router).  Algorithm is the
plain Dijkstra of ISO 10589 §7.2.7 with the two-way connectivity check
(§7.2.8 step 0 / RFC 5305 TLV 22 semantics): an edge A->B is usable only when
B's LSP advertises A back.  Pseudonodes (LAN IDs) cost 0 on the way out.
"""

import heapq
from typing import Dict, List, Optional, Set, Tuple

from . import tlv as T
from .constants import *
from .lsdb import LSDB


def _node(lsp_id: bytes) -> bytes:
    return lsp_id[:7]


def build_graph(lsdb: LSDB, now: float):
    """Return (adjacency, prefixes, v6prefixes): per-node edges and prefixes."""
    edges: Dict[bytes, Dict[bytes, int]] = {}
    prefixes: Dict[bytes, List[T.IpReach]] = {}
    for e in lsdb:
        if e.remaining(now) == 0:
            continue
        n = _node(e.lsp_id)
        for t, v in e.tlvs:
            try:
                if t == TLV_EXT_IS_REACH:
                    for r in T.dec_ext_is_reach(v):
                        edges.setdefault(n, {})[r.neighbor] = min(edges.get(n, {}).get(r.neighbor, 1 << 30), r.metric)
                elif t == TLV_IS_NEIGHBORS_NARROW:
                    for r in T.dec_narrow_is_reach(v):
                        edges.setdefault(n, {}).setdefault(r.neighbor, r.metric)
                elif t == TLV_EXT_IP_REACH:
                    prefixes.setdefault(n, []).extend(T.dec_ext_ip_reach(v))
                elif t == TLV_IP_INTERNAL_REACH:
                    prefixes.setdefault(n, []).extend(T.dec_narrow_ip_reach(v))
                elif t == TLV_IP_EXTERNAL_REACH:
                    prefixes.setdefault(n, []).extend(T.dec_narrow_ip_reach(v, True))
                elif t == TLV_IPV6_REACH:
                    prefixes.setdefault(n, []).extend(T.dec_ipv6_reach(v))
            except T.TLVError:
                continue
    return edges, prefixes


def compute_routes(lsdb: LSDB, own_system_id: bytes, now: float,
                   neighbor_ips: Dict[bytes, Tuple[str, str]]) -> List[dict]:
    """``neighbor_ips`` maps adjacent system id -> (ipv4 next-hop, interface)."""
    edges, prefixes = build_graph(lsdb, now)
    src = own_system_id + b"\x00"
    dist: Dict[bytes, int] = {src: 0}
    first: Dict[bytes, Optional[bytes]] = {src: None}   # first-hop real system id
    pq = [(0, src)]
    done: Set[bytes] = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue
        done.add(u)
        for v, m in edges.get(u, {}).items():
            if u not in edges.get(v, {}):   # two-way check (also for pseudonodes)
                continue
            nd = d + (0 if u[6] != 0 else m)
            if nd < dist.get(v, 1 << 60):
                dist[v] = nd
                if u == src:
                    first[v] = v[:6] if v[6] == 0 else None
                elif u[6] != 0 and first.get(u) is None:
                    first[v] = v[:6]       # first real router after a pseudonode we sit on
                else:
                    first[v] = first[u]
                heapq.heappush(pq, (nd, v))
    names = {}
    for e in lsdb:
        if e.lsp_id[6:] == b"\x00\x00":
            for t, v in e.tlvs:
                if t == TLV_HOSTNAME:
                    names[e.lsp_id[:6]] = v.decode("ascii", "replace")
    routes: Dict[str, dict] = {}
    for node, d in dist.items():
        if node[6] != 0:
            continue
        for p in prefixes.get(node, []):
            total = d + p.metric
            cur = routes.get(p.prefix)
            if cur is None or total < cur["metric"]:
                fh = first.get(node)
                nh = neighbor_ips.get(fh) if fh else None
                routes[p.prefix] = {
                    "prefix": p.prefix, "metric": total,
                    "origin": T.sysid_to_str(node[:6]), "origin_hostname": names.get(node[:6], ""),
                    "next_hop": nh[0] if nh else None,
                    "interface": nh[1] if nh else None,
                    "local": node == src,
                    "up_down": p.updown,
                }
    return sorted(routes.values(), key=lambda r: (r["prefix"]))

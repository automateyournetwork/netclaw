"""
Routing table calculation (read-only; nothing is ever installed in a FIB).

RFC 2328 section 16: 16.1 intra-area SPF (Dijkstra over Router- and
Network-LSAs, with the two-way connectivity check of 16.1 step 2b), 16.2
inter-area routes from summary-LSAs, 16.4 AS-external routes (types E1/E2).

Simplifications (documented in docs/ospf-speaker.md): single area, so there is
no ABR/transit-area handling; ASBR summary-LSAs (type 4) are not consulted
because the advertising router of an AS-external LSA is always in our area.
"""

import heapq
from typing import Dict, List, Tuple

from .constants import *
from .lsa import LSA, i2ip, ip2i, mask_to_prefix, network_of


def _min_merge(table, prefix, cost, nhs, meta):
    cur = table.get(prefix)
    if cur is None or cost < cur["cost"]:
        table[prefix] = dict(meta, cost=cost, next_hops=set(nhs))
    elif cost == cur["cost"]:
        cur["next_hops"] |= set(nhs)


def compute_routes(lsas: List[LSA], root: str, iface_for_addr) -> List[dict]:
    """``lsas``: current non-MaxAge LSAs.  ``iface_for_addr(ip)`` maps one of our
    interface addresses to the interface name."""
    routers: Dict[str, LSA] = {}
    networks: Dict[str, LSA] = {}
    for l in lsas:
        if l.header.ls_type == LS_ROUTER:
            routers[l.header.adv_router] = l
        elif l.header.ls_type == LS_NETWORK:
            networks[l.header.ls_id] = l
    if root not in routers:
        return []

    links_of = {rid: l.router_links()[1] for rid, l in routers.items()}

    def router_has_link_to(rid, link_type, link_id):
        return [lk for lk in links_of.get(rid, []) if lk[2] == link_type and lk[0] == link_id]

    root_vertex = ("R", root)
    dist = {root_vertex: 0}
    nhs = {root_vertex: set()}
    heap = [(0, root_vertex)]
    done = set()
    while heap:
        d, v = heapq.heappop(heap)
        if v in done or d > dist.get(v, 1 << 60):
            continue
        done.add(v)
        cand = []     # (vertex, metric, next_hops)
        if v[0] == "R":
            for lid, ldata, ltype, metric in links_of[v[1]]:
                if ltype == LINK_P2P:
                    w = ("R", lid)
                    back = router_has_link_to(lid, LINK_P2P, v[1]) if lid in routers else []
                    if not back:
                        continue
                    if v == root_vertex:
                        nh = {(back[0][1], iface_for_addr(ldata))}
                    else:
                        nh = nhs[v]
                    cand.append((w, metric, nh))
                elif ltype == LINK_TRANSIT:
                    nl = networks.get(lid)
                    if nl is None or v[1] not in nl.network_info()[1]:
                        continue
                    nh = {(None, iface_for_addr(ldata))} if v == root_vertex else nhs[v]
                    cand.append((("N", lid), metric, nh))
        else:
            nl = networks[v[1]]
            for rid in nl.network_info()[1]:
                if rid not in routers:
                    continue
                back = router_has_link_to(rid, LINK_TRANSIT, v[1])
                if not back:
                    continue
                nh = set()
                for ip, ifn in nhs[v]:
                    nh.add((back[0][1], ifn) if ip is None else (ip, ifn))
                cand.append((("R", rid), 0, nh))
        for w, metric, nh in cand:
            if w in done:
                continue
            nd = d + metric
            if nd < dist.get(w, 1 << 60):
                dist[w], nhs[w] = nd, set(nh)
                heapq.heappush(heap, (nd, w))
            elif nd == dist[w]:
                nhs[w] |= set(nh)

    table: Dict[tuple, dict] = {}
    # 16.1 step 5/6: stub links of routers in the tree and transit networks
    for v, d in dist.items():
        if v[0] == "R":
            for lid, ldata, ltype, metric in links_of[v[1]]:
                if ltype == LINK_STUB:
                    plen = mask_to_prefix(ldata) if ldata != "255.255.255.255" else 32
                    pfx = (network_of(lid, ldata), plen)
                    nh = {(None, None)} if v == root_vertex else nhs[v]
                    if v == root_vertex:
                        nh = {(None, iface_for_addr(lid) or None)}
                    _min_merge(table, pfx, d + metric, nh,
                               {"type": "intra-area", "advertising_router": v[1]})
        else:
            mask = networks[v[1]].network_info()[0]
            pfx = (network_of(v[1], mask), mask_to_prefix(mask))
            _min_merge(table, pfx, d, nhs[v], {"type": "intra-area", "advertising_router": v[1]})

    def reachable_router(rid):
        return rid != root and ("R", rid) in dist

    # 16.2 inter-area routes
    inter: Dict[tuple, dict] = {}
    for l in lsas:
        h = l.header
        if h.ls_type != LS_SUMMARY_NET or not reachable_router(h.adv_router):
            continue
        mask, metric = l.summary_info()
        if metric >= LS_INFINITY:
            continue
        pfx = (network_of(h.ls_id, mask), mask_to_prefix(mask))
        if pfx in table:
            continue
        v = ("R", h.adv_router)
        _min_merge(inter, pfx, dist[v] + metric, nhs[v],
                   {"type": "inter-area", "advertising_router": h.adv_router})
    table.update(inter)

    def lookup(addr):
        best = None
        for (net, plen), r in table.items():
            if network_of(addr, i2ip(((0xFFFFFFFF << (32 - plen)) & 0xFFFFFFFF) if plen else 0)) == net:
                if best is None or plen > best[0]:
                    best = (plen, r)
        return best[1] if best else None

    # 16.4 AS-external routes
    ext: Dict[tuple, dict] = {}
    pref = {"external-1": 0, "external-2": 1}
    for l in lsas:
        h = l.header
        if h.ls_type != LS_AS_EXTERNAL or not reachable_router(h.adv_router):
            continue
        mask, e2, metric, fwd, tag = l.external_info()
        if metric >= LS_INFINITY:
            continue
        pfx = (network_of(h.ls_id, mask), mask_to_prefix(mask))
        if pfx in table:
            continue
        v = ("R", h.adv_router)
        if fwd == "0.0.0.0":
            base, nh = dist[v], nhs[v]
        else:
            r = lookup(fwd)
            if r is None or r["type"] not in ("intra-area", "inter-area"):
                continue
            base, nh = r["cost"], r["next_hops"]
        etype = "external-2" if e2 else "external-1"
        cost = metric if e2 else base + metric
        meta = {"type": etype, "advertising_router": h.adv_router, "tag": tag,
                "type2_cost": metric if e2 else None, "path_cost": base}
        cur = ext.get(pfx)
        rank = (pref[etype], metric if e2 else 0, base if e2 else cost)
        if cur is None or rank < cur["_rank"]:
            ext[pfx] = dict(meta, cost=cost, next_hops=set(nh), _rank=rank)
        elif rank == cur["_rank"]:
            cur["next_hops"] |= set(nh)
    for pfx, r in ext.items():
        r.pop("_rank")
        table[pfx] = r

    out = []
    for (net, plen), r in sorted(table.items(), key=lambda kv: (ip2i(kv[0][0]), kv[0][1])):
        nh_list = sorted(({"ip": ip, "interface": ifn} for ip, ifn in r.pop("next_hops")),
                         key=lambda x: (x["ip"] or "", x["interface"] or ""))
        out.append(dict(prefix="%s/%d" % (net, plen), **r, next_hops=nh_list,
                        connected=all(x["ip"] is None for x in nh_list) and r["type"] == "intra-area"))
    return out

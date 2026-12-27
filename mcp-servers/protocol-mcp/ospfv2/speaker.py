"""
OSPFv2 neighbour speaker (RFC 2328).

Holds one area's LSDB, one or more interfaces, originates *only* this router's
own Router-LSA (12.4.1: attached interfaces plus optional loopback stub links)
and answers read-only queries.  It never installs routes in a kernel FIB and
never redistributes, summarises or injects anything.
"""

import logging
import select
import threading
import time
from typing import Callable, Dict, List, Optional

from .constants import *
from .interface import Interface, InterfaceConfig
from .lsa import (LSA, LSAHeader, b2ip, build_router_lsa, build_router_lsa_body,
                  finalize_lsa, ip2i, mask_to_prefix)
from .lsdb import LSDB
from .neighbor import NState
from .spf import compute_routes

log = logging.getLogger("ospfv2")


class OSPFv2Speaker:
    def __init__(self, router_id: str, area_id: str = BACKBONE_AREA,
                 loopbacks: Optional[List[str]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.router_id = router_id
        self.area_id = area_id
        self.loopbacks = list(loopbacks or [])
        self.clock = clock
        self.lsdb = LSDB(clock)
        self.interfaces: Dict[str, Interface] = {}
        self.lock = threading.RLock()
        self._orig_pending = False
        self._last_orig = -1e9
        self._flushed = set()
        self._routes_cache: Optional[List[dict]] = None
        self._routes_dirty = True
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._started_at = clock()

    # ---------------------------------------------------------------- config
    @property
    def router_lsa_key(self):
        return (LS_ROUTER, self.router_id, self.router_id)

    def add_interface(self, cfg: InterfaceConfig, transport) -> Interface:
        iface = Interface(cfg, self, transport)
        self.interfaces[cfg.name] = iface
        if hasattr(transport, "handler"):
            transport.handler = lambda src, dst, data, i=iface: self._rx(i, src, dst, data)
        return iface

    def _rx(self, iface, src, dst, data):
        with self.lock:
            iface.receive(src, dst, data)

    def up(self) -> None:
        with self.lock:
            for i in self.interfaces.values():
                i.up()
            self.schedule_originate()
            self.tick()

    # ------------------------------------------------------ hooks for engine
    def schedule_originate(self) -> None:
        self._orig_pending = True

    def schedule_spf(self) -> None:
        self._routes_dirty = True

    def any_neighbor_exchanging(self) -> bool:
        return any(n.state in (NState.EXCHANGE, NState.LOADING)
                   for i in self.interfaces.values() for n in i.neighbors.values())

    def encode_for_send(self, key, delay: int, fallback: Optional[LSA] = None) -> Optional[bytes]:
        raw = self.lsdb.encode_lsa(key, delay)
        if raw is None and fallback is not None:
            raw = fallback.encode(fallback.header.age + delay)
        return raw

    def is_self_originated(self, lsa: LSA) -> bool:
        """13.4 (we own no interface addresses as DR, so Network-LSAs are never ours)."""
        return lsa.header.adv_router == self.router_id

    def install_and_flood(self, lsa: LSA, rx_iface, rx_nbr) -> None:
        for i in self.interfaces.values():
            i.drop_retrans(lsa.key)
        self.lsdb.install(lsa)
        self._flushed.discard(lsa.key)
        for i in self.interfaces.values():
            i.flood(lsa, rx_nbr if i is rx_iface else None)
        self.schedule_spf()

    def handle_self_originated(self, lsa: LSA) -> None:
        """13.4: a neighbor holds a (newer) copy of an LSA that we originated."""
        if lsa.key == self.router_lsa_key and self._links():
            log.info("ospfv2: neighbour holds our Router-LSA at seq %#x; re-originating above it",
                     lsa.header.seq)
            self._originate(min_seq=lsa.header.seq)
        else:
            log.info("ospfv2: flushing stale self-originated LSA %s", lsa.key)
            flushed = LSA(lsa.header.copy(age=MAX_AGE), lsa.body)
            self.install_and_flood(flushed, None, None)

    # ----------------------------------------------- Router-LSA origination
    def _links(self):
        links = []
        for i in self.interfaces.values():
            links += i.router_lsa_links()
        for lb in self.loopbacks:
            links.append((lb, "255.255.255.255", LINK_STUB, 0))   # 12.4.1.1 host route
        return links

    def _originate(self, min_seq: Optional[int] = None, force: bool = False) -> None:
        links = self._links()
        body = build_router_lsa_body(0, links)
        cur = self.lsdb.get(self.router_lsa_key)
        if cur is not None and cur.lsa.body == body and not force and min_seq is None \
                and self.lsdb.age_of(cur) < MAX_AGE:
            return
        if cur is not None:
            seq = (cur.lsa.header.seq + 1) & 0xFFFFFFFF
            if min_seq is not None and \
                    ((min_seq - 0x100000000 if min_seq & 0x80000000 else min_seq) >=
                     (seq - 0x100000000 if seq & 0x80000000 else seq)):
                seq = (min_seq + 1) & 0xFFFFFFFF
        else:
            seq = INITIAL_SEQ if min_seq is None else (min_seq + 1) & 0xFFFFFFFF
        lsa = build_router_lsa(self.router_id, seq, 0, links)
        for i in self.interfaces.values():
            i.drop_retrans(lsa.key)
        self.lsdb.install(lsa, local=True)
        self._last_orig = self.clock()
        self._orig_pending = False
        log.info("ospfv2: originated Router-LSA seq=%#x links=%d", seq, len(links))
        for i in self.interfaces.values():
            i.flood(lsa, None)
        self.schedule_spf()

    def _maybe_originate(self) -> None:
        now = self.clock()
        cur = self.lsdb.get(self.router_lsa_key)
        if cur is not None and self.lsdb.age_of(cur) >= LS_REFRESH_TIME and cur.local:
            self._orig_pending = True
            force = True
        else:
            force = False
        if not self._orig_pending:
            return
        if cur is not None and now - self._last_orig < MIN_LS_INTERVAL:
            return                                   # MinLSInterval (12.4)
        if not any(i.state != IF_DOWN for i in self.interfaces.values()):
            return
        self._originate(force=force)
        self._orig_pending = False

    # ------------------------------------------------------------------ tick
    def tick(self) -> None:
        with self.lock:
            for i in self.interfaces.values():
                i.tick()
            self._maybe_originate()
            self._age_database()

    def _age_database(self) -> None:
        for key in self.lsdb.maxage_keys():
            e = self.lsdb.get(key)
            if key not in self._flushed:                     # 14: reflood on reaching MaxAge
                self._flushed.add(key)
                for i in self.interfaces.values():
                    i.flood(e.lsa, None)
                self.schedule_spf()
            busy = self.any_neighbor_exchanging() or any(
                key in n.retrans for i in self.interfaces.values() for n in i.neighbors.values())
            if not busy:
                self.lsdb.remove(key)
                self._flushed.discard(key)
                self.schedule_spf()

    # ----------------------------------------------------- threaded runtime
    def start(self) -> None:
        """Open all transports and run the protocol in a background thread."""
        for i in self.interfaces.values():
            if hasattr(i.transport, "open"):
                i.transport.open()
        self.up()
        self._running = True
        self._thread = threading.Thread(target=self._run, name="ospfv2", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        socks = {i.transport.fileno(): i for i in self.interfaces.values()
                 if hasattr(i.transport, "fileno")}
        while self._running:
            try:
                ready, _, _ = select.select(list(socks), [], [], 0.25)
                for fd in ready:
                    iface = socks[fd]
                    for _ in range(64):
                        pkt = iface.transport.recv()
                        if pkt is None:
                            break
                        self._rx(iface, *pkt)
                self.tick()
            except Exception:                                # keep the speaker alive
                log.exception("ospfv2: error in protocol loop")
                time.sleep(0.5)

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        for i in self.interfaces.values():
            if hasattr(i.transport, "close"):
                i.transport.close()

    # ---------------------------------------------- read-only views (MCP)
    def get_neighbors(self) -> List[dict]:
        with self.lock:
            now = self.clock()
            out = []
            for i in self.interfaces.values():
                for n in i.neighbors.values():
                    out.append({
                        "neighbor_id": n.router_id, "address": n.ip, "interface": i.cfg.name,
                        "state": NState.name(n.state), "priority": n.priority,
                        "dr": n.dr, "bdr": n.bdr,
                        "our_dbd_role": (("master" if n.we_are_master else "slave")
                                         if n.state >= NState.EXCHANGE else None),
                        "dead_timer_remaining": max(0, round(n.inactivity_deadline - now, 1)),
                        "state_age": round(now - n.state_since, 1),
                        "request_list": len(n.ls_request), "retransmit_list": len(n.retrans),
                    })
            return out

    def get_interfaces(self) -> List[dict]:
        with self.lock:
            return [i.snapshot() for i in self.interfaces.values()]

    def get_lsdb(self, ls_type: Optional[int] = None, adv_router: Optional[str] = None) -> List[dict]:
        with self.lock:
            out = []
            for e in sorted(self.lsdb.lsas(), key=lambda e: e.lsa.key):
                h = e.lsa.header
                if ls_type is not None and h.ls_type != ls_type:
                    continue
                if adv_router and h.adv_router != adv_router:
                    continue
                item = {"type": h.ls_type, "type_name": LS_NAMES.get(h.ls_type, str(h.ls_type)),
                        "ls_id": h.ls_id, "advertising_router": h.adv_router,
                        "sequence": "0x%08x" % h.seq, "age": self.lsdb.age_of(e),
                        "checksum": "0x%04x" % h.checksum, "length": h.length,
                        "self_originated": e.local}
                try:
                    if h.ls_type == LS_ROUTER:
                        flags, links = e.lsa.router_links()
                        item["flags"] = flags
                        item["links"] = [{"id": a, "data": b, "type": {1: "point-to-point", 2: "transit",
                                          3: "stub", 4: "virtual"}.get(t, t), "metric": m}
                                         for a, b, t, m in links]
                    elif h.ls_type == LS_NETWORK:
                        m, r = e.lsa.network_info()
                        item.update(mask=m, attached_routers=r)
                    elif h.ls_type in (LS_SUMMARY_NET, LS_SUMMARY_ASBR):
                        m, metric = e.lsa.summary_info()
                        item.update(mask=m, metric=metric)
                    elif h.ls_type in (LS_AS_EXTERNAL, LS_NSSA):
                        m, e2, metric, fwd, tag = e.lsa.external_info()
                        item.update(mask=m, metric_type=2 if e2 else 1, metric=metric,
                                    forwarding_address=fwd, tag=tag)
                except Exception:
                    item["parse_error"] = True
                out.append(item)
            return out

    def get_routes(self) -> List[dict]:
        with self.lock:
            if self._routes_dirty or self._routes_cache is None:
                lsas = [e.lsa for e in self.lsdb.lsas() if self.lsdb.age_of(e) < MAX_AGE]
                by_addr = {}
                for n, i in self.interfaces.items():
                    by_addr[i.address] = n
                    by_addr.setdefault(i.network, n)       # stub link ids are the network number
                self._routes_cache = compute_routes(lsas, self.router_id, lambda a: by_addr.get(a))
                self._routes_dirty = False
            return list(self._routes_cache)

    def summary(self) -> dict:
        with self.lock:
            nb = self.get_neighbors()
            return {"router_id": self.router_id, "area": self.area_id,
                    "interfaces": len(self.interfaces), "neighbors": len(nb),
                    "full_neighbors": sum(1 for n in nb if n["state"] == "Full"),
                    "lsdb_size": len(self.lsdb.entries), "loopbacks": self.loopbacks,
                    "read_only": True}


def build_speaker_from_config(cfg: dict) -> OSPFv2Speaker:
    """Build a speaker with raw-socket transports from a JSON-style dict:

    {"router_id": "10.9.9.9", "area": "0.0.0.0", "loopbacks": ["10.9.9.9"],
     "interfaces": [{"name": "eth0", "network_type": "broadcast", "cost": 10,
                     "hello_interval": 10, "dead_interval": 40, "passive": false}]}

    Interface address, prefix length and MTU are discovered from the OS unless
    given explicitly as ``address`` / ``prefix_len`` / ``mtu``.
    """
    from .transport import RawSocketTransport, discover_interface
    sp = OSPFv2Speaker(cfg["router_id"], cfg.get("area", BACKBONE_AREA), cfg.get("loopbacks"))
    for ic in cfg["interfaces"]:
        addr, plen, mtu = ic.get("address"), ic.get("prefix_len"), ic.get("mtu")
        if not (addr and plen and mtu):
            d_addr, d_plen, d_mtu = discover_interface(ic["name"])
            addr, plen, mtu = addr or d_addr, plen or d_plen, mtu or d_mtu
        icfg = InterfaceConfig(
            name=ic["name"], address=addr, prefix_len=int(plen), mtu=int(mtu),
            network_type=ic.get("network_type", NET_BROADCAST),
            hello_interval=int(ic.get("hello_interval", DEFAULT_HELLO_INTERVAL)),
            dead_interval=int(ic.get("dead_interval", DEFAULT_DEAD_INTERVAL)),
            cost=int(ic.get("cost", DEFAULT_COST)), passive=bool(ic.get("passive", False)))
        sp.add_interface(icfg, RawSocketTransport(ic["name"], addr))
    return sp

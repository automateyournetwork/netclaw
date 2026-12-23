"""asyncio runner + read-only views around the sans-IO engine."""

import asyncio
import logging
import time
from typing import Callable, Dict, List, Optional

from . import tlv as T
from .constants import *
from .core import Circuit, CircuitConfig, Instance
from .spf import compute_routes

log = logging.getLogger("isis")

TICK = 0.2


class IsisSpeaker:
    """Level-2 IS-IS neighbour on one or more Ethernet interfaces."""

    def __init__(self, system_id: str, area: str, hostname: str = "",
                 loopbacks: Optional[List[str]] = None, clock: Callable[[], float] = time.monotonic,
                 loopback_metric: int = 0) -> None:
        self.clock = clock
        self.inst = Instance(T.sysid_from_str(system_id), [T.area_from_str(area)], hostname,
                             loopbacks or [], loopback_metric)
        self.transports: Dict[str, object] = {}
        self._task: Optional[asyncio.Task] = None
        self.running = False

    # -- configuration (before start) ---------------------------------------------------
    def add_interface(self, cfg: CircuitConfig, transport) -> Circuit:
        c = self.inst.add_circuit(cfg)
        c.send = transport.send
        self.transports[cfg.name] = transport
        return c

    # -- lifecycle ------------------------------------------------------------------------
    async def start(self) -> None:
        if self.running:
            return
        self.running = True
        loop = asyncio.get_running_loop()
        self.inst.start(self.clock())
        for name, tr in self.transports.items():
            loop.add_reader(tr.fileno(), self._readable, name)
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        loop = asyncio.get_running_loop()
        for tr in self.transports.values():
            loop.remove_reader(tr.fileno())
            tr.close()

    def _readable(self, name: str) -> None:
        tr, c = self.transports[name], self.inst.circuits[name]
        now = self.clock()
        for dst, src, pdu in tr.recv_all():
            try:
                c.receive(dst, src, pdu, now)
            except Exception:  # never let one bad PDU kill the reader
                log.exception("error processing PDU on %s", name)

    async def _run(self) -> None:
        while self.running:
            try:
                self.inst.tick(self.clock())
            except Exception:
                log.exception("tick failed")
            await asyncio.sleep(TICK)

    # -- read-only views (used by the MCP tools) ---------------------------------------------
    def adjacencies(self) -> List[dict]:
        now = self.clock()
        names = self.inst.hostnames()
        out = []
        for c in self.inst.circuits.values():
            for a in c.adjs.values():
                out.append({
                    "interface": c.cfg.name,
                    "network_type": c.cfg.network_type,
                    "system_id": T.sysid_to_str(a.system_id),
                    "hostname": names.get(a.system_id, ""),
                    "level": "L2",
                    "state": a.state,
                    "snpa": T.mac_to_str(a.mac),
                    "ipv4": a.ipv4, "ipv6": a.ipv6,
                    "areas": [T.area_to_str(x) for x in a.areas],
                    "priority": a.priority,
                    "is_dis": bool(not c.p2p and c.dis() is a),
                    "hold_time": a.hold_time,
                    "hold_remaining": max(0, int(a.expires - now)),
                    "uptime": int(now - a.up_since) if a.up_since is not None else None,
                    "three_way_handshake": a.uses_3way,
                })
        return out

    def lsdb(self, lsp_id: Optional[str] = None, detail: bool = False) -> List[dict]:
        now = self.clock()
        names = self.inst.hostnames()
        want = lsp_id.lower().strip() if lsp_id else None
        out = []
        for e in self.inst.lsdb:
            sid = T.lspid_to_str(e.lsp_id)
            if want and want != sid:
                continue
            row = {
                "lsp_id": sid,
                "hostname": names.get(e.lsp_id[:6], "") if e.lsp_id[6] == 0 else "",
                "pseudonode": e.lsp_id[6] != 0,
                "sequence": f"0x{e.seq:08x}",
                "checksum": f"0x{e.checksum:04x}",
                "remaining_lifetime": e.remaining(now),
                "flags": {"overload": bool(e.flags & 0x04), "attached": bool(e.flags & 0x78),
                          "is_type": e.flags & 0x03},
                "own": e.own,
            }
            if detail:
                row["tlvs"] = _describe_tlvs(e.tlvs)
            out.append(row)
        return out

    def routes(self) -> List[dict]:
        nh = {}
        for c in self.inst.circuits.values():
            for a in c.up_adjacencies():
                nh[a.system_id] = (a.ipv4[0] if a.ipv4 else None, c.cfg.name)
        return compute_routes(self.inst.lsdb, self.inst.system_id, self.clock(), nh)

    def summary(self) -> dict:
        return {
            "system_id": T.sysid_to_str(self.inst.system_id),
            "hostname": self.inst.hostname,
            "areas": [T.area_to_str(a) for a in self.inst.areas],
            "level": "L2", "running": self.running,
            "own_lsp_sequence": self.inst.own_seq,
            "lsdb_size": len(self.inst.lsdb),
            "circuits": {n: {"network_type": c.cfg.network_type, "stats": dict(c.stats),
                             "adjacencies_up": len(c.up_adjacencies())}
                         for n, c in self.inst.circuits.items()},
        }


def _describe_tlvs(tlvs) -> List[dict]:
    out = []
    for t, v in tlvs:
        try:
            if t == TLV_AREA_ADDRESSES:
                out.append({"type": t, "name": "area-addresses", "areas": [T.area_to_str(a) for a in T.dec_areas(v)]})
            elif t == TLV_PROTOCOLS_SUPPORTED:
                out.append({"type": t, "name": "protocols-supported", "nlpid": [f"0x{b:02x}" for b in v]})
            elif t == TLV_IP_INTERFACE_ADDR:
                out.append({"type": t, "name": "ipv4-interface-address", "addresses": T.dec_ipv4_addrs(v)})
            elif t == TLV_TE_ROUTER_ID:
                out.append({"type": t, "name": "te-router-id", "address": T.dec_ipv4_addrs(v)[0]})
            elif t == TLV_HOSTNAME:
                out.append({"type": t, "name": "hostname", "hostname": v.decode("ascii", "replace")})
            elif t == TLV_EXT_IS_REACH:
                out.append({"type": t, "name": "extended-is-reachability",
                            "neighbors": [{"id": T.sysid_to_str(r.neighbor[:6]) + f".{r.neighbor[6]:02x}",
                                           "metric": r.metric} for r in T.dec_ext_is_reach(v)]})
            elif t == TLV_EXT_IP_REACH:
                out.append({"type": t, "name": "extended-ip-reachability",
                            "prefixes": [{"prefix": r.prefix, "metric": r.metric, "up_down": r.updown}
                                         for r in T.dec_ext_ip_reach(v)]})
            elif t == TLV_IPV6_REACH:
                out.append({"type": t, "name": "ipv6-reachability",
                            "prefixes": [{"prefix": r.prefix, "metric": r.metric} for r in T.dec_ipv6_reach(v)]})
            elif t == TLV_IPV6_INTERFACE_ADDR:
                out.append({"type": t, "name": "ipv6-interface-address", "addresses": T.dec_ipv6_addrs(v)})
            else:
                out.append({"type": t, "name": "other", "length": len(v)})
        except T.TLVError as exc:
            out.append({"type": t, "name": "malformed", "error": str(exc)})
    return out

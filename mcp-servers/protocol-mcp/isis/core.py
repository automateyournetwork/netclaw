"""Sans-IO IS-IS engine: adjacencies, update process, own LSP.

Nothing here touches sockets or the clock: PDUs go in through
``Circuit.receive`` / ``Instance.tick(now)`` and frames come out through the
``Circuit.send`` callback.  That is what makes the state machines unit
testable without privileges, and lets two instances be wired back to back in
memory.

Specification map (docstrings cite section numbers):
  * ISO/IEC 10589:2002  §7.3 update process, §8.4 LAN/P2P adjacency, §9 PDUs
  * RFC 1195            IP routing (NLPID, TLV 128/129/132)
  * RFC 5303            point-to-point three-way handshake (TLV 240)
  * RFC 5305 / 5308     wide metrics, IPv6 reachability
"""

import ipaddress
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

from . import tlv as T
from .constants import *
from .lsdb import LSDB, NEWER, OLDER, SAME, LsdbEntry, compare
from .pdu import (Csnp, Hello, Lsp, PDUError, Psnp, build_csnp, build_lan_iih, build_lsp,
                  build_p2p_iih, build_psnp, parse_pdu, with_lifetime)

log = logging.getLogger("isis")

NET_BROADCAST = "broadcast"
NET_P2P = "point-to-point"
ID0 = b"\x00" * 8
IDF = b"\xff" * 8


class ConfigError(ValueError):
    pass


def three_way_action(local: int, received: int) -> str:
    """RFC 5303 §3.2 'Adjacency Three-Way State Table'.

    Rows: local three-way state, columns: state received in the IIH.
    """
    table = {
        THREEWAY_DOWN: {THREEWAY_DOWN: "Initialize", THREEWAY_INIT: "Up", THREEWAY_UP: "Down"},
        THREEWAY_INIT: {THREEWAY_DOWN: "Initialize", THREEWAY_INIT: "Up", THREEWAY_UP: "Up"},
        THREEWAY_UP: {THREEWAY_DOWN: "Initialize", THREEWAY_INIT: "Accept", THREEWAY_UP: "Accept"},
    }
    return table[local][received]


@dataclass
class CircuitConfig:
    name: str
    mac: bytes
    ipv4: List[str]
    network_type: str = NET_BROADCAST
    hello_interval: int = HELLO_INTERVAL
    hello_multiplier: int = HELLO_MULTIPLIER
    priority: int = 0
    metric: int = DEFAULT_METRIC
    local_circuit_id: int = 1
    ext_circuit_id: int = 1
    psnp_interval: float = 1.0

    def __post_init__(self) -> None:
        if self.network_type not in (NET_BROADCAST, NET_P2P):
            raise ConfigError(f"network_type must be {NET_BROADCAST!r} or {NET_P2P!r}")
        if self.priority != 0:
            # Becoming DIS needs pseudonode LSP origination and periodic CSNPs
            # (ISO 10589 §7.3.8-7.3.9); this speaker is a pure neighbour.
            raise ConfigError("DIS-capable priority is not implemented; priority must be 0")
        if not 1 <= self.hello_interval <= 600 or not 2 <= self.hello_multiplier <= 100:
            raise ConfigError("bad hello timers")


@dataclass
class Adjacency:
    system_id: bytes
    mac: bytes
    state: str = ADJ_INIT
    three_way: int = THREEWAY_DOWN
    ext_circuit_id: int = 0
    priority: int = 0
    lan_id: bytes = b""
    hold_time: int = 0
    expires: float = 0.0
    areas: List[bytes] = field(default_factory=list)
    ipv4: List[str] = field(default_factory=list)
    ipv6: List[str] = field(default_factory=list)
    circuit_type: int = CIRCUIT_L2
    protocols: List[int] = field(default_factory=list)
    up_since: Optional[float] = None
    uses_3way: bool = False


class Circuit:
    """One IS-IS interface (L2-only).  Broadcast and point-to-point."""

    def __init__(self, cfg: CircuitConfig, inst: "Instance") -> None:
        self.cfg = cfg
        self.inst = inst
        self.send: Callable[[bytes, bytes], None] = lambda dst, pdu: None
        self.adjs: Dict[bytes, Adjacency] = {}      # keyed by SNPA (MAC)
        self.srm: Dict[bytes, float] = {}            # lsp id -> last transmit time
        self.ssn: Dict[bytes, T.LspEntry] = {}       # lsp id -> entry to acknowledge/request
        self.next_hello = 0.0
        self.next_psnp = 0.0
        self.csnp_pending = False
        self.stats = {"iih_rx": 0, "iih_tx": 0, "lsp_rx": 0, "lsp_tx": 0, "csnp_rx": 0,
                      "csnp_tx": 0, "psnp_rx": 0, "psnp_tx": 0, "dropped": 0}

    # -- properties ---------------------------------------------------------------
    @property
    def p2p(self) -> bool:
        return self.cfg.network_type == NET_P2P

    @property
    def mcast_dst(self) -> bytes:
        # Ethernet: L2 LAN PDUs to AllL2ISs; P2P circuits use AllISs (§8.4.8).
        return MAC_ALL_IS if self.p2p else MAC_ALL_L2_IS

    def up_adjacencies(self) -> List[Adjacency]:
        return [a for a in self.adjs.values() if a.state == ADJ_UP]

    def dis(self) -> Optional[Adjacency]:
        """Designated IS among Up neighbours (ISO 10589 §8.4.5).

        We run priority 0 (never DIS-eligible) so the DIS is always a neighbour:
        highest priority, ties broken by highest SNPA.
        """
        cands = [a for a in self.up_adjacencies() if a.priority > 0]
        return max(cands, key=lambda a: (a.priority, a.mac)) if cands else None

    def lan_id(self) -> bytes:
        d = self.dis()
        if d is not None and len(d.lan_id) == 7:
            return d.lan_id
        return self.inst.system_id + bytes((self.cfg.local_circuit_id,))

    # -- transmit helpers ----------------------------------------------------------
    def _emit(self, dst: bytes, pdu: bytes, kind: str) -> None:
        self.stats[kind] += 1
        self.send(dst, pdu)

    def send_hello(self, now: float) -> None:
        hold = self.cfg.hello_interval * self.cfg.hello_multiplier
        tl = T.enc_areas(self.inst.areas) + T.enc_protocols(self.inst.nlpids)
        if self.cfg.ipv4:
            tl += T.enc_ipv4_addrs(self.cfg.ipv4)
        if self.p2p:
            adj = next(iter(self.adjs.values()), None)
            if adj is not None and adj.three_way != THREEWAY_DOWN:
                tw = T.ThreeWay(adj.three_way, self.cfg.ext_circuit_id, adj.system_id, adj.ext_circuit_id)
            else:
                tw = T.ThreeWay(THREEWAY_DOWN, self.cfg.ext_circuit_id)
            tl += T.enc_3way(tw)
            build = lambda t: build_p2p_iih(CIRCUIT_L2, self.inst.system_id, hold, self.cfg.local_circuit_id, t)
        else:
            tl += T.enc_lan_neighbors([a.mac for a in self.adjs.values()])
            build = lambda t: build_lan_iih(CIRCUIT_L2, self.inst.system_id, hold, self.cfg.priority, self.lan_id(), t)
        pdu = build(tl)
        # ISO 10589 s8.4.5: hellos are padded (TLV 8) to the full frame so an MTU mismatch shows up as no adjacency. IOS XE and FRR both
        # send ~1497-byte PDUs and IOS XE never accepted our 69-byte one (caught on eth1 against a Catalyst 9300, 2026-12-25).
        if getattr(self.cfg, "hello_padding", True):
            need = 1497 - len(pdu)
            pad = b""
            while need >= 2:
                n = min(255, need - 2)
                pad += T.tlv(TLV_PADDING, bytes(n)); need -= n + 2
            if pad:
                pdu = build(tl + pad)
        self._emit(self.mcast_dst, pdu, "iih_tx")
        self.next_hello = now + self.cfg.hello_interval

    # -- receive ------------------------------------------------------------------------
    def receive(self, dst_mac: bytes, src_mac: bytes, pdu: bytes, now: float) -> None:
        try:
            p = parse_pdu(pdu)
        except PDUError as exc:
            self.stats["dropped"] += 1
            log.debug("%s: drop malformed PDU from %s: %s", self.cfg.name, T.mac_to_str(src_mac), exc)
            return
        if isinstance(p, Hello):
            self._rx_hello(p, src_mac, now)
        elif isinstance(p, Lsp):
            self.stats["lsp_rx"] += 1
            self.inst.on_lsp(self, p, now)
        elif isinstance(p, Csnp):
            self.stats["csnp_rx"] += 1
            self.inst.on_csnp(self, p, now)
        elif isinstance(p, Psnp):
            self.stats["psnp_rx"] += 1
            self.inst.on_psnp(self, p, now)

    def _hello_common(self, h: Hello):
        """Parse the TLVs shared by both IIH flavours; None if unacceptable."""
        areas, protos, v4, v6, macs, tw = [], [], [], [], [], None
        for t, v in h.tlvs:
            if t == TLV_AREA_ADDRESSES:
                areas += T.dec_areas(v)
            elif t == TLV_PROTOCOLS_SUPPORTED:
                protos += list(v)
            elif t == TLV_IP_INTERFACE_ADDR:
                v4 += T.dec_ipv4_addrs(v)
            elif t == TLV_IPV6_INTERFACE_ADDR:
                v6 += T.dec_ipv6_addrs(v)
            elif t == TLV_IS_NEIGHBORS_LAN:
                macs += T.dec_lan_neighbors(v)
            elif t == TLV_P2P_3WAY:
                tw = T.dec_3way(v)
        return areas, protos, v4, v6, macs, tw

    def _rx_hello(self, h: Hello, src_mac: bytes, now: float) -> None:
        self.stats["iih_rx"] += 1
        if h.source_id == self.inst.system_id:
            return
        try:
            areas, protos, v4, v6, macs, tw = self._hello_common(h)
        except T.TLVError as exc:
            self.stats["dropped"] += 1
            log.debug("%s: bad IIH TLV: %s", self.cfg.name, exc)
            return
        if protos and not set(protos) & set(self.inst.nlpids):
            log.info("%s: %s rejected, no common NLPID", self.cfg.name, T.sysid_to_str(h.source_id))
            return
        if self.p2p:
            if h.pdu_type != PDU_P2P_IIH or not h.circuit_type & CIRCUIT_L2:
                return
            self._rx_p2p(h, src_mac, areas, protos, v4, v6, tw, now)
        else:
            if h.pdu_type != PDU_L2_LAN_IIH:   # L1 IIH ignored: we are level-2 only
                return
            self._rx_lan(h, src_mac, areas, protos, v4, v6, macs, now)

    # LAN (ISO 10589 §8.4.2, Table 'level 2 LAN IIH')
    def _rx_lan(self, h, src, areas, protos, v4, v6, macs, now) -> None:
        adj = self.adjs.get(src)
        new = adj is None or adj.system_id != h.source_id
        if adj is not None and new:
            self._adj_down(adj, "neighbor system id changed", now)
            adj = None
        if adj is None:
            adj = Adjacency(h.source_id, src)
            self.adjs[src] = adj
            self.next_hello = min(self.next_hello, now)   # answer a new neighbour promptly
        adj.priority, adj.lan_id = h.priority, h.lan_id
        adj.hold_time, adj.expires = h.holding_time, now + h.holding_time
        adj.areas, adj.protocols, adj.ipv4, adj.ipv6 = areas, protos, v4, v6
        adj.circuit_type = h.circuit_type
        listed = self.cfg.mac in macs
        if listed and adj.state != ADJ_UP:
            self._adj_up(adj, now)
        elif not listed and adj.state == ADJ_UP:
            self._adj_down(adj, "neighbor does not list us (one-way)", now)
            n = Adjacency(h.source_id, src, priority=h.priority, lan_id=h.lan_id, areas=areas,
                          ipv4=v4, ipv6=v6, hold_time=h.holding_time,
                          expires=now + h.holding_time, circuit_type=h.circuit_type)
            self.adjs[src] = n
        else:
            self.inst.mark_dirty()   # LAN ID / DIS may have changed

    # Point-to-point (ISO 10589 §8.2.4 + RFC 5303 §3.2)
    def _rx_p2p(self, h, src, areas, protos, v4, v6, tw, now) -> None:
        if tw is not None:
            if tw.state not in (THREEWAY_UP, THREEWAY_INIT, THREEWAY_DOWN):
                return
            if tw.neighbor_sysid is not None and (
                    tw.neighbor_sysid != self.inst.system_id
                    or tw.neighbor_ext_circuit_id != self.cfg.ext_circuit_id):
                log.debug("%s: IIH 3-way neighbour fields do not match us; discarded", self.cfg.name)
                return
        adj = next(iter(self.adjs.values()), None)
        if adj is not None and adj.system_id != h.source_id:
            self._adj_down(adj, "neighbor system id changed", now)
            adj = None
        if adj is None:
            adj = Adjacency(h.source_id, src)
            self.adjs[src] = adj
            self.next_hello = min(self.next_hello, now)
        adj.mac = src
        adj.hold_time, adj.expires = h.holding_time, now + h.holding_time
        adj.areas, adj.protocols, adj.ipv4, adj.ipv6 = areas, protos, v4, v6
        adj.circuit_type = h.circuit_type
        if tw is None:
            adj.uses_3way = False                 # two-way procedures (ISO 10589 §8.2.4.2)
            if adj.state != ADJ_UP:
                self._adj_up(adj, now)
            return
        adj.uses_3way = True
        adj.ext_circuit_id = tw.ext_circuit_id
        action = three_way_action(adj.three_way, tw.state)
        if action == "Down":
            self._adj_down(adj, "neighbor restarted", now)
        elif action == "Initialize":
            adj.three_way = THREEWAY_INIT
            adj.state = ADJ_INIT
        elif action == "Up":
            self._adj_up(adj, now)
        # "Accept": nothing changes

    def _adj_up(self, adj: Adjacency, now: float) -> None:
        was = adj.state
        adj.state, adj.three_way, adj.up_since = ADJ_UP, THREEWAY_UP, now
        if was != ADJ_UP:
            log.info("%s: adjacency Up with %s", self.cfg.name, T.sysid_to_str(adj.system_id))
            self.inst.on_adjacency_up(self, adj, now)

    def _adj_down(self, adj: Adjacency, reason: str, now: float) -> None:
        was_up = adj.state == ADJ_UP
        self.adjs.pop(adj.mac, None)
        log.info("%s: adjacency %s with %s deleted (%s)", self.cfg.name, adj.state,
                 T.sysid_to_str(adj.system_id), reason)
        if was_up:
            self.inst.on_adjacency_down(self, adj, now)

    # -- periodic ----------------------------------------------------------------------------
    def tick(self, now: float) -> None:
        for adj in list(self.adjs.values()):
            if now >= adj.expires:
                self._adj_down(adj, "hold time expired", now)
        if now >= self.next_hello:
            self.send_hello(now)
        if not self.up_adjacencies():
            self.srm.clear()
            self.ssn.clear()
            self.csnp_pending = False
            return
        if self.csnp_pending:
            self.csnp_pending = False
            self._send_csnp(now)
        self._send_lsps(now)
        if self.ssn and now >= self.next_psnp:
            self._send_psnp(now)

    def _send_lsps(self, now: float, budget: int = 25) -> None:
        for lid in sorted(self.srm):
            if budget <= 0:
                break
            last = self.srm[lid]
            e = self.inst.lsdb.get(lid)
            if e is None:
                del self.srm[lid]
                continue
            if last and now - last < LSP_RETRANSMIT_INTERVAL:
                continue
            self._emit(self.mcast_dst, e.wire(now), "lsp_tx")
            budget -= 1
            if self.p2p:
                self.srm[lid] = now          # keep until acknowledged (§7.3.15.3)
            else:
                del self.srm[lid]            # LAN: the DIS CSNP repairs losses (§7.3.17)

    def _send_psnp(self, now: float) -> None:
        entries = list(self.ssn.values())
        self.ssn.clear()
        self.next_psnp = now + self.cfg.psnp_interval
        for i in range(0, len(entries), 90):
            pdu = build_psnp(self.inst.system_id + bytes((self.cfg.local_circuit_id,)),
                             entries[i:i + 90])
            self._emit(self.mcast_dst, pdu, "psnp_tx")

    def _send_csnp(self, now: float) -> None:
        hdrs = [e.header(now) for e in self.inst.lsdb]
        src = self.inst.system_id + b"\x00"
        if not hdrs:
            self._emit(self.mcast_dst, build_csnp(src, ID0, IDF, []), "csnp_tx")
            return
        chunks = [hdrs[i:i + CSNP_ENTRIES_PER_PDU] for i in range(0, len(hdrs), CSNP_ENTRIES_PER_PDU)]
        for n, ch in enumerate(chunks):
            start = ID0 if n == 0 else ch[0].lsp_id
            end = IDF if n == len(chunks) - 1 else ch[-1].lsp_id
            self._emit(self.mcast_dst, build_csnp(src, start, end, ch), "csnp_tx")

    # -- reporting ---------------------------------------------------------------------------
    def reach(self) -> List[T.IsReach]:
        """IS neighbours to advertise in our LSP (RFC 5305 §3 TLV 22)."""
        out: List[T.IsReach] = []
        if self.p2p:
            for a in self.up_adjacencies():
                out.append(T.IsReach(a.system_id + b"\x00", self.cfg.metric))
        else:
            d = self.dis()
            if d is not None and len(d.lan_id) == 7:
                out.append(T.IsReach(d.lan_id, self.cfg.metric))
        return out


class Instance:
    """IS-IS instance: level-2 LSDB, own LSP and the update process."""

    def __init__(self, system_id: bytes, areas: List[bytes], hostname: str = "",
                 loopbacks: Optional[List[str]] = None, loopback_metric: int = 0,
                 ipv6: bool = False) -> None:
        if len(system_id) != 6:
            raise ConfigError("system id must be 6 octets")
        if not areas:
            raise ConfigError("at least one area address is required")
        self.system_id = system_id
        self.areas = areas
        self.hostname = hostname
        self.loopbacks = loopbacks or []   # CIDR strings, /32 expected
        self.loopback_metric = loopback_metric
        self.nlpids = [NLPID_IPV4]
        self.lsdb = LSDB()
        self.circuits: Dict[str, Circuit] = {}
        self.own_id = system_id + b"\x00\x00"
        self.own_seq = 0
        self.own_body = b""
        self.last_originated = 0.0
        self.dirty = True
        self.start_time = 0.0
        self.min_lsp_gen_interval = 1.0

    # -- wiring -------------------------------------------------------------------------------
    def add_circuit(self, cfg: CircuitConfig) -> Circuit:
        if cfg.name in self.circuits:
            raise ConfigError(f"duplicate circuit {cfg.name}")
        c = Circuit(cfg, self)
        self.circuits[cfg.name] = c
        self.mark_dirty()
        return c

    def mark_dirty(self) -> None:
        self.dirty = True

    def start(self, now: float) -> None:
        self.start_time = now
        self.originate(now)

    # -- own LSP (ISO 10589 §7.3.7, RFC 1195 §5, RFC 5305 §4) ---------------------------------
    def _lsp_body(self) -> bytes:
        tl = T.enc_areas(self.areas) + T.enc_protocols(self.nlpids)
        addrs = [str(ipaddress.ip_interface(lb).ip) for lb in self.loopbacks]
        if addrs:
            tl += T.enc_ipv4_addrs(addrs) + T.enc_te_router_id(addrs[0])
        if self.hostname:
            tl += T.enc_hostname(self.hostname)
        reach: List[T.IsReach] = []
        for c in self.circuits.values():
            reach += c.reach()
        if reach:
            tl += T.enc_ext_is_reach(reach)
        pfx = [T.IpReach(str(ipaddress.ip_interface(lb).network), self.loopback_metric)
               for lb in self.loopbacks]
        if pfx:
            tl += T.enc_ext_ip_reach(pfx)
        if len(tl) + LSP_FIXED > LSP_ORIGINATE_BUFFER:
            raise ConfigError("own LSP exceeds originatingL2LSPBufferSize (fragmentation unsupported)")
        return tl

    def originate(self, now: float, force: bool = False, min_seq: int = 0) -> bool:
        """(Re)generate our LSP 0.  Returns True when a new LSP was installed."""
        body = self._lsp_body()
        if not force and min_seq == 0 and body == self.own_body and self.own_seq:
            self.dirty = False
            return False
        self.own_seq = max(self.own_seq, min_seq) + 1
        self.own_body = body
        raw = build_lsp(self.own_id, self.own_seq, MAX_AGE, body)
        lsp = parse_pdu(raw)
        self.lsdb.install(lsp, now, own=True)
        self.last_originated = now
        self.dirty = False
        self._flood(self.own_id, None)
        log.info("originated own LSP seq=%d (%d octets)", self.own_seq, len(raw))
        return True

    def _flood(self, lsp_id: bytes, except_circuit: Optional[Circuit]) -> None:
        for c in self.circuits.values():
            if c is not except_circuit and c.up_adjacencies():
                c.srm[lsp_id] = 0.0

    # -- adjacency hooks ------------------------------------------------------------------------
    def on_adjacency_up(self, c: Circuit, adj: Adjacency, now: float) -> None:
        # §7.3.17: on a new adjacency, set SRM for every LSP; P2P also sends a CSNP.
        for lid in self.lsdb.entries:
            c.srm[lid] = 0.0
        if c.p2p:
            c.csnp_pending = True
        self.mark_dirty()

    def on_adjacency_down(self, c: Circuit, adj: Adjacency, now: float) -> None:
        self.mark_dirty()

    # -- update process (ISO 10589 §7.3.15) ---------------------------------------------------------
    def on_lsp(self, c: Circuit, lsp: Lsp, now: float) -> None:
        if lsp.pdu_type != PDU_L2_LSP:
            return
        if not lsp.checksum_ok:
            c.stats["dropped"] += 1
            log.warning("%s: LSP %s bad checksum, discarded", c.cfg.name, T.lspid_to_str(lsp.lsp_id))
            return
        if lsp.remaining_lifetime > MAX_AGE or (lsp.seq == 0):
            return
        if not c.up_adjacencies():
            return   # §7.3.15.1: only accept from neighbours in state Up
        ack = T.LspEntry(lsp.remaining_lifetime, lsp.lsp_id, lsp.seq, lsp.checksum)
        db = self.lsdb.get(lsp.lsp_id)

        if lsp.lsp_id[:6] == self.system_id:
            self._own_lsp_received(c, lsp, db, ack, now)
            return

        if db is None:
            if lsp.remaining_lifetime == 0:
                if c.p2p:
                    c.ssn[lsp.lsp_id] = ack   # purge for an LSP we lack: acknowledge only
                return
            self.lsdb.install(lsp, now)
            self._accepted(c, lsp.lsp_id, ack)
            return
        cmp = compare(lsp.seq, lsp.remaining_lifetime, db.seq, db.remaining(now))
        if cmp == NEWER:
            self.lsdb.install(lsp, now)
            self._accepted(c, lsp.lsp_id, ack)
        elif cmp == SAME:
            c.srm.pop(lsp.lsp_id, None)
            if c.p2p:
                c.ssn[lsp.lsp_id] = ack
        else:  # ours is newer: send it back, no ack (§7.3.15.1 e)
            c.srm[lsp.lsp_id] = 0.0
            c.ssn.pop(lsp.lsp_id, None)

    def _accepted(self, c: Circuit, lid: bytes, ack: T.LspEntry) -> None:
        self._flood(lid, c)
        c.srm.pop(lid, None)
        if c.p2p:
            c.ssn[lid] = ack

    def _own_lsp_received(self, c, lsp, db, ack, now) -> None:
        """§7.3.16.1: another IS holds a copy of an LSP that we originate."""
        if lsp.lsp_id == self.own_id and db is not None:
            cmp = compare(lsp.seq, lsp.remaining_lifetime, db.seq, db.remaining(now))
            if cmp == NEWER:   # stale copy of ours with a higher seq: leapfrog it
                self.originate(now, force=True, min_seq=lsp.seq)
            elif cmp == SAME:
                c.srm.pop(lsp.lsp_id, None)
                if c.p2p:
                    c.ssn[lsp.lsp_id] = ack
            else:
                c.srm[lsp.lsp_id] = 0.0
            return
        # An LSP with our system id that we do not generate (fragment, pseudonode):
        # purge it from the domain.
        if lsp.remaining_lifetime == 0:
            if c.p2p:
                c.ssn[lsp.lsp_id] = ack
            return
        self.lsdb.install(lsp, now)
        self.lsdb.purge(lsp.lsp_id, now)
        self._flood(lsp.lsp_id, None)
        log.info("purging foreign copy of our LSP %s", T.lspid_to_str(lsp.lsp_id))

    def on_csnp(self, c: Circuit, p: Csnp, now: float) -> None:
        if p.pdu_type != PDU_L2_CSNP or not c.up_adjacencies():
            return
        listed = set()
        for e in p.entries:
            listed.add(e.lsp_id)
            cmp = self.lsdb.compare_header(e, now)
            if cmp is None:
                if e.lifetime != 0:   # request it with a seq-0 entry (§7.3.15.2)
                    c.ssn[e.lsp_id] = T.LspEntry(e.lifetime, e.lsp_id, 0, 0)
            elif cmp == NEWER:
                c.ssn[e.lsp_id] = self.lsdb.get(e.lsp_id).header(now)
            elif cmp == OLDER:
                c.srm[e.lsp_id] = 0.0
            else:
                c.srm.pop(e.lsp_id, None)
        for lid, ent in self.lsdb.entries.items():   # in range but not listed: they lack it
            if p.start_lsp_id <= lid <= p.end_lsp_id and lid not in listed:
                c.srm[lid] = 0.0

    def on_psnp(self, c: Circuit, p: Psnp, now: float) -> None:
        if p.pdu_type != PDU_L2_PSNP or not c.up_adjacencies():
            return
        for e in p.entries:
            cmp = self.lsdb.compare_header(e, now)
            if cmp is None:
                continue          # unknown LSP in a PSNP: not requested here (known gap)
            if cmp == SAME:
                c.srm.pop(e.lsp_id, None)
            elif cmp == OLDER:
                c.srm[e.lsp_id] = 0.0
            else:
                c.ssn[e.lsp_id] = self.lsdb.get(e.lsp_id).header(now)

    # -- periodic ------------------------------------------------------------------------------------
    def tick(self, now: float) -> None:
        for lid in self.lsdb.age(now):
            if lid == self.own_id:
                self.dirty = True
                continue
            self._flood(lid, None)
        if self.dirty and now - self.last_originated >= self.min_lsp_gen_interval:
            self.originate(now)
        own = self.lsdb.get(self.own_id)
        if own is None or now - own.stored_at >= LSP_REFRESH_INTERVAL:
            self.originate(now, force=True)
        for c in self.circuits.values():
            c.tick(now)

    # -- views ----------------------------------------------------------------------------------------
    def hostnames(self) -> Dict[bytes, str]:
        out = {}
        for lid, e in self.lsdb.entries.items():
            if lid[6] == 0 and lid[7] == 0:
                for t, v in e.tlvs:
                    if t == TLV_HOSTNAME:
                        out[lid[:6]] = v.decode("ascii", "replace")
        return out

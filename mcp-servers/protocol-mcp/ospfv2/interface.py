"""
OSPFv2 interface and neighbor protocol logic.

RFC 2328:
  8.2   receiving protocol packets (validation)
  9     the interface data structure and state machine, 9.4 DR election
  10    the neighbor data structure, 10.3 state machine, 10.4 adjacency decision,
        10.5 Hello, 10.6 DBD receive, 10.7 LSR receive, 10.8 DBD send,
        10.9 LSR send
  12.4.1 Router-LSA contents
  13    the flooding procedure (13.2 LSU receive, 13.3 flooding, 13.4 self-
        originated LSAs, 13.5 acknowledgments, 13.6 retransmission)

The engine is I/O free: ``receive()`` is fed packets and ``tick()`` is driven
by a clock, so it can be unit tested without sockets or root.

Deliberate restrictions of this *neighbour* speaker:
  * broadcast and point-to-point networks only (no NBMA / point-to-multipoint /
    virtual links);
  * router priority is fixed at 0 on broadcast networks - it never becomes DR
    or BDR, so it never originates Network-LSAs (12.4.2);
  * null authentication only (D.3 not implemented).
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from .constants import *
from .lsa import (LSA, LSAHeader, compare_instances, ip2i, network_of,
                  prefix_to_mask, i2ip)
from .neighbor import Neighbor, NState
from .packets import (DBD, LSR, LSU, Hello, LSAck, PacketError, decode_packet,
                      encode_packet)

log = logging.getLogger("ospfv2")

MAX_DBD_HEADERS = 60      # keeps a DBD well inside a 1500 byte MTU
MAX_LSR_ENTRIES = 100


class RawBody:
    def __init__(self, b: bytes):
        self.b = b

    def encode(self) -> bytes:
        return self.b


@dataclass
class InterfaceConfig:
    name: str
    address: str
    prefix_len: int = 24
    network_type: str = NET_BROADCAST
    hello_interval: int = DEFAULT_HELLO_INTERVAL
    dead_interval: int = DEFAULT_DEAD_INTERVAL
    priority: int = 0
    cost: int = DEFAULT_COST
    rxmt_interval: int = DEFAULT_RXMT_INTERVAL
    inf_trans_delay: int = DEFAULT_INF_TRANS_DELAY
    mtu: int = DEFAULT_MTU
    passive: bool = False     # advertise as stub only, form no adjacencies

    def validate(self) -> None:
        if self.network_type not in (NET_BROADCAST, NET_P2P):
            raise ValueError("network_type must be 'broadcast' or 'point-to-point' "
                             "(NBMA, point-to-multipoint and virtual links are not implemented)")
        if self.priority != 0:
            raise ValueError("router priority must be 0: this speaker is a neighbour only and "
                             "never becomes DR/BDR (it does not originate Network-LSAs)")
        if not 1 <= self.cost <= 65535:
            raise ValueError("cost must be 1-65535")
        if not 1 <= self.prefix_len <= 32:
            raise ValueError("prefix_len must be 1-32")
        if self.dead_interval <= self.hello_interval:
            raise ValueError("dead_interval must exceed hello_interval")


class Interface:
    def __init__(self, cfg: InterfaceConfig, speaker, transport):
        cfg.validate()
        self.cfg = cfg
        self.speaker = speaker
        self.transport = transport
        self.address = cfg.address
        self.mask = prefix_to_mask(cfg.prefix_len)
        self.network = network_of(cfg.address, self.mask)
        self.state = IF_DOWN
        self.dr = "0.0.0.0"
        self.bdr = "0.0.0.0"
        self.neighbors: Dict[str, Neighbor] = {}
        self.next_hello = 0.0
        self._need_elect = False
        self.stats = {"rx": 0, "tx": 0, "rx_dropped": 0}

    # ------------------------------------------------------------------ utils
    @property
    def router_id(self): return self.speaker.router_id

    @property
    def now(self): return self.speaker.clock()

    @property
    def lsdb(self): return self.speaker.lsdb

    @property
    def p2p(self): return self.cfg.network_type == NET_P2P

    def _send(self, ptype: int, body, dst: str) -> None:
        data = encode_packet(ptype, self.router_id, self.speaker.area_id, body)
        self.stats["tx"] += 1
        self.transport.send(dst, data)

    def _drop(self, why: str) -> None:
        self.stats["rx_dropped"] += 1
        log.debug("%s: dropped packet: %s", self.cfg.name, why)

    # ------------------------------------------------------------- 9.3 states
    def up(self) -> None:
        """InterfaceUp event (9.3)."""
        if self.state != IF_DOWN:
            return
        if self.cfg.passive:
            self.state = IF_PASSIVE      # stub-only, no protocol traffic
            self.speaker.schedule_originate()
            return
        self.state = IF_P2P if self.p2p else IF_DR_OTHER   # priority is always 0 (9.3)
        self.next_hello = self.now
        self.speaker.schedule_originate()

    def down(self) -> None:
        """InterfaceDown event: reset all neighbors (9.3)."""
        for n in list(self.neighbors.values()):
            self._kill(n)
        self.neighbors.clear()
        self.state = IF_DOWN
        self.dr = self.bdr = "0.0.0.0"
        self.speaker.schedule_originate()

    # ------------------------------------------------------------ 9.4 election
    def _elect(self) -> None:
        old_dr, old_bdr = self.dr, self.bdr
        dr, bdr = self._calc(self.dr, self.bdr)
        self.dr, self.bdr = dr, bdr
        # 9.4 step 4 (re-run when this router's own role changed) only matters for a
        # DR-eligible router; the validated configuration is always priority 0, but
        # the logic is kept faithful because the unit tests use an eligible peer.
        me = self.address
        if (dr == me) != (old_dr == me) or (bdr == me) != (old_bdr == me):
            self.dr, self.bdr = dr, bdr
            dr, bdr = self._calc(dr, bdr)
            self.dr, self.bdr = dr, bdr
        self.state = IF_DR if dr == me else IF_BACKUP if bdr == me else IF_DR_OTHER
        if hasattr(self.transport, "join"):
            (self.transport.join if self.state in (IF_DR, IF_BACKUP) else self.transport.leave)(ALL_D_ROUTERS)
        if (dr, bdr) != (old_dr, old_bdr):
            log.info("%s: DR=%s BDR=%s", self.cfg.name, dr, bdr)
            for n in list(self.neighbors.values()):
                if n.state >= NState.TWO_WAY:
                    self._adj_ok(n)
            self.speaker.schedule_originate()

    def _calc(self, own_dr: str, own_bdr: str):
        cands = [(n.router_id, n.ip, n.priority, n.dr, n.bdr)
                 for n in self.neighbors.values()
                 if n.state >= NState.TWO_WAY and n.priority > 0]
        if self.cfg.priority > 0:
            cands.append((self.router_id, self.address, self.cfg.priority, own_dr, own_bdr))

        def best(cs):
            return max(cs, key=lambda c: (c[2], ip2i(c[0]))) if cs else None
        pool = [c for c in cands if c[3] != c[1]]
        declared = [c for c in pool if c[4] == c[1]]
        b = best(declared) or best(pool)
        bdr = b[1] if b else "0.0.0.0"
        drs = [c for c in cands if c[3] == c[1]]
        d = best(drs)
        dr = d[1] if d else bdr
        return dr, bdr

    # -------------------------------------------------------- 10.4 adjacency
    def _need_adj(self, n: Neighbor) -> bool:
        if self.p2p:
            return True
        return self.state in (IF_DR, IF_BACKUP) or n.ip in (self.dr, self.bdr)

    # ------------------------------------------------------ neighbor machine
    def _set_state(self, n: Neighbor, new: int) -> None:
        old = n.state
        if old == new:
            return
        n.state = new
        n.state_since = self.now
        n.state_changes += 1
        log.info("%s: neighbor %s (%s) %s -> %s", self.cfg.name, n.router_id, n.ip,
                 NState.name(old), NState.name(new))
        if new < NState.EXSTART:
            n.reset_exchange()
        if (old < NState.TWO_WAY) != (new < NState.TWO_WAY) and not self.p2p:
            self._need_elect = True
        if (old == NState.FULL) != (new == NState.FULL):
            self.speaker.schedule_originate()
        if new == NState.FULL:
            self.speaker.schedule_spf()

    def _kill(self, n: Neighbor) -> None:
        self._set_state(n, NState.DOWN)

    def _two_way(self, n: Neighbor) -> None:
        if n.state != NState.INIT:
            return
        if self._need_adj(n):
            self._set_state(n, NState.EXSTART)
            self._start_exstart(n)
        else:
            self._set_state(n, NState.TWO_WAY)

    def _adj_ok(self, n: Neighbor) -> None:
        if n.state == NState.TWO_WAY and self._need_adj(n):
            self._set_state(n, NState.EXSTART)
            self._start_exstart(n)
        elif n.state >= NState.EXSTART and not self._need_adj(n):
            self._set_state(n, NState.TWO_WAY)

    def _seq_mismatch(self, n: Neighbor, why: str) -> None:
        """SeqNumberMismatch / BadLSReq: back to ExStart (10.3)."""
        log.warning("%s: neighbor %s: %s - restarting database exchange",
                    self.cfg.name, n.router_id, why)
        n.reset_exchange()
        self._set_state(n, NState.EXSTART)
        self._start_exstart(n)

    # -------------------------------------------------------------- Hello 10.5
    def _send_hello(self) -> None:
        nbrs = [n.router_id for n in self.neighbors.values() if n.state >= NState.INIT]
        h = Hello("0.0.0.0" if self.p2p else self.mask, self.cfg.hello_interval, OPT_E,
                  self.cfg.priority, self.cfg.dead_interval, self.dr, self.bdr, nbrs)
        self._send(PKT_HELLO, h, ALL_SPF_ROUTERS)

    def _on_hello(self, rid: str, src: str, h: Hello) -> None:
        if not self.p2p and h.network_mask != self.mask:
            return self._drop("hello mask mismatch")
        if h.hello_interval != self.cfg.hello_interval or h.dead_interval != self.cfg.dead_interval:
            return self._drop("hello/dead interval mismatch")
        if (h.options & OPT_E) != (OPT_E):
            return self._drop("E-bit mismatch (we are not a stub area)")
        key = rid if self.p2p else src
        n = self.neighbors.get(key)
        if n is None:
            n = Neighbor(router_id=rid, ip=src, state=NState.DOWN, state_since=self.now)
            self.neighbors[key] = n
        n.ip = src
        n.router_id = rid
        old_prio, old_dr, old_bdr = n.priority, n.dr, n.bdr
        n.priority, n.dr, n.bdr, n.options = h.priority, h.dr, h.bdr, h.options
        n.last_hello = self.now
        n.inactivity_deadline = self.now + self.cfg.dead_interval        # HelloReceived
        if n.state == NState.DOWN:
            self._set_state(n, NState.INIT)
        if self.router_id in h.neighbors:
            self._two_way(n)
        elif n.state >= NState.TWO_WAY:                                  # 1-WayReceived
            n.reset_exchange()
            self._set_state(n, NState.INIT)
        if not self.p2p:
            if n.priority != old_prio:
                self._need_elect = True
            if (old_dr == src) != (n.dr == src) or (old_bdr == src) != (n.bdr == src):
                self._need_elect = True

    # --------------------------------------------------------- packet receive
    def receive(self, src: str, dst: str, data: bytes) -> None:
        """Entry point for every OSPF packet received on this interface (8.2)."""
        if self.state in (IF_DOWN, IF_PASSIVE):
            return
        self.stats["rx"] += 1
        if src == self.address:
            return
        if dst not in (ALL_SPF_ROUTERS, self.address) and not (
                dst == ALL_D_ROUTERS and self.state in (IF_DR, IF_BACKUP)):
            return self._drop("not addressed to us (dst %s)" % dst)
        if not self.p2p and network_of(src, self.mask) != self.network:
            return self._drop("source %s not on interface subnet" % src)
        try:
            pkt = decode_packet(data)
        except PacketError as e:
            return self._drop(str(e))
        if pkt.router_id == self.router_id:
            return self._drop("our own router id")
        if pkt.area_id != self.speaker.area_id:
            return self._drop("area mismatch %s" % pkt.area_id)
        try:
            if pkt.ptype == PKT_HELLO:
                self._on_hello(pkt.router_id, src, pkt.body)
            else:
                n = self.neighbors.get(pkt.router_id if self.p2p else src)
                if n is None or n.router_id != pkt.router_id or n.state < NState.INIT:
                    return self._drop("%s from unknown neighbor" % PKT_NAMES[pkt.ptype])
                if pkt.ptype == PKT_DBD:
                    self._on_dbd(n, pkt.body)
                elif pkt.ptype == PKT_LSR:
                    self._on_lsr(n, pkt.body)
                elif pkt.ptype == PKT_LSU:
                    self._on_lsu(n, pkt.body)
                elif pkt.ptype == PKT_LSACK:
                    self._on_ack(n, pkt.body)
        finally:
            self._process_pending()

    def _process_pending(self) -> None:
        guard = 0
        while self._need_elect and guard < 5:
            self._need_elect = False
            self._elect()
            guard += 1

    # ------------------------------------------------- DBD send (10.8, 10.6)
    def _start_exstart(self, n: Neighbor) -> None:
        n.we_are_master = True
        n.dd_seq = (int(self.now * 1000) ^ ip2i(self.router_id)) & 0xFFFFFFFF
        n.last_rx = None
        n.db_summary, n.ls_request = [], {}
        self._send_dbd_raw(n, DBD_I | DBD_M | DBD_MS, [])

    def _send_dbd_raw(self, n: Neighbor, flags: int, headers: List[LSAHeader]) -> None:
        body = DBD(self.cfg.mtu, OPT_E, flags, n.dd_seq, headers).encode()
        n.last_sent_dbd = body
        self._transmit_dbd(n)
        n.dbd_rxmt_deadline = self.now + self.cfg.rxmt_interval if n.we_are_master else None

    def _transmit_dbd(self, n: Neighbor) -> None:
        self._send(PKT_DBD, RawBody(n.last_sent_dbd), n.ip)

    def _send_next_dbd(self, n: Neighbor) -> None:
        batch, n.db_summary = n.db_summary[:MAX_DBD_HEADERS], n.db_summary[MAX_DBD_HEADERS:]
        flags = (DBD_M if n.db_summary else 0) | (DBD_MS if n.we_are_master else 0)
        self._send_dbd_raw(n, flags, batch)

    def _negotiation_done(self, n: Neighbor) -> None:
        self._set_state(n, NState.EXCHANGE)
        summary = []
        for e in self.lsdb.lsas():
            h = self.lsdb.header_of(e.lsa.key)
            if h.ls_type in (LS_OPAQUE_LINK, LS_OPAQUE_AREA, LS_OPAQUE_AS) and not (n.options & OPT_O):
                continue
            if h.age >= MAX_AGE:          # 10.3: MaxAge LSAs go to the retransmission list
                n.retrans[h.key] = e.lsa
                n.lsu_rxmt_deadline = self.now + self.cfg.rxmt_interval
            else:
                summary.append(h)
        n.db_summary = summary

    def _exchange_done(self, n: Neighbor) -> None:
        n.dbd_rxmt_deadline = None
        if n.ls_request:
            self._set_state(n, NState.LOADING)
            self._send_lsr(n)
        else:
            self._set_state(n, NState.FULL)

    # ------------------------------------------------------- DBD receive 10.6
    def _on_dbd(self, n: Neighbor, d: DBD) -> None:
        if d.mtu > self.cfg.mtu:
            return self._drop("neighbor MTU %d exceeds ours" % d.mtu)
        if n.state in (NState.DOWN, NState.ATTEMPT, NState.TWO_WAY):
            return
        if n.state == NState.INIT:
            self._two_way(n)
            if n.state != NState.EXSTART:
                return
        if n.state == NState.EXSTART:
            nid_higher = ip2i(n.router_id) > ip2i(self.router_id)
            if d.flags == (DBD_I | DBD_M | DBD_MS) and not d.headers and nid_higher:
                n.we_are_master = False
                n.dd_seq = d.seq
                n.options = d.options
                n.last_rx = (d.flags, d.options, d.seq)
                n.dbd_rxmt_deadline = None
                self._negotiation_done(n)
                self._send_next_dbd(n)                       # slave's first reply (10.8)
            elif not (d.flags & (DBD_I | DBD_MS)) and d.seq == n.dd_seq and not nid_higher:
                n.we_are_master = True
                n.options = d.options
                self._negotiation_done(n)
                n.last_rx = (d.flags, d.options, d.seq)
                self._accept_exchange_packet(n, d)
            return
        cur = (d.flags, d.options, d.seq)
        if n.state == NState.EXCHANGE:
            if cur == n.last_rx:                             # duplicate
                if not n.we_are_master and n.last_sent_dbd:
                    self._transmit_dbd(n)
                return
            if d.master == n.we_are_master:
                return self._seq_mismatch(n, "master/slave bit inconsistent")
            if d.init:
                return self._seq_mismatch(n, "unexpected I-bit")
            if d.options != n.options:
                return self._seq_mismatch(n, "options changed")
            expected = n.dd_seq if n.we_are_master else (n.dd_seq + 1) & 0xFFFFFFFF
            if d.seq != expected:
                return self._seq_mismatch(n, "unexpected DD sequence %d (want %d)" % (d.seq, expected))
            n.last_rx = cur
            self._accept_exchange_packet(n, d)
        else:                                                # Loading / Full
            if cur == n.last_rx:
                if not n.we_are_master and n.last_sent_dbd:
                    self._transmit_dbd(n)
                return
            self._seq_mismatch(n, "DBD in state %s" % NState.name(n.state))

    def _accept_exchange_packet(self, n: Neighbor, d: DBD) -> None:
        for h in d.headers:
            if h.ls_type not in KNOWN_LS_TYPES:
                return self._seq_mismatch(n, "unknown LS type %d" % h.ls_type)
            cur = self.lsdb.header_of(h.key)
            if cur is None or compare_instances(h, cur) > 0:
                n.ls_request[h.key] = h
        if n.we_are_master:
            last_m = bool(n.last_sent_dbd[3] & DBD_M)
            n.dd_seq = (n.dd_seq + 1) & 0xFFFFFFFF
            if not last_m and not d.more:
                self._exchange_done(n)
            else:
                self._send_next_dbd(n)
        else:
            n.dd_seq = d.seq
            self._send_next_dbd(n)
            if not d.more and not (n.last_sent_dbd[3] & DBD_M):
                self._exchange_done(n)

    # ---------------------------------------------------------- LSR 10.7/10.9
    def _send_lsr(self, n: Neighbor) -> None:
        keys = list(n.ls_request.keys())[:MAX_LSR_ENTRIES]
        n.lsr_sent = set(keys)
        self._send(PKT_LSR, LSR(keys), n.ip)
        n.lsr_rxmt_deadline = self.now + self.cfg.rxmt_interval

    def _on_lsr(self, n: Neighbor, lsr: LSR) -> None:
        if n.state < NState.EXCHANGE:
            return
        encoded = []
        for key in lsr.requests:
            raw = self.speaker.encode_for_send(key, self.cfg.inf_trans_delay)
            if raw is None:
                return self._seq_mismatch(n, "BadLSReq for %s" % (key,))
            encoded.append(raw)
        self._send_lsus(n.ip, encoded)

    def _send_lsus(self, dst: str, encoded: List[bytes]) -> None:
        """Pack LSAs into as few LSU packets as the MTU allows (13.3)."""
        budget = self.cfg.mtu - 20 - 24 - 4
        batch, size = [], 0
        for raw in encoded:
            if batch and size + len(raw) > budget:
                self._flush_lsu(dst, batch)
                batch, size = [], 0
            batch.append(raw)
            size += len(raw)
        if batch:
            self._flush_lsu(dst, batch)

    def _flush_lsu(self, dst: str, batch: List[bytes]) -> None:
        import struct
        self._send(PKT_LSU, RawBody(struct.pack("!I", len(batch)) + b"".join(batch)), dst)

    # ------------------------------------------------------------ LSU 13.2
    def _on_lsu(self, n: Neighbor, lsu: LSU) -> None:
        if n.state < NState.EXCHANGE:
            return
        acks: List[LSAHeader] = []
        for lsa in lsu.lsas:
            if lsa is None:                                   # step 1: bad checksum
                continue
            h = lsa.header
            if h.ls_type not in KNOWN_LS_TYPES:               # step 2
                continue
            cur = self.lsdb.get(h.key)
            if h.age >= MAX_AGE and cur is None and not self.speaker.any_neighbor_exchanging():
                acks.append(h)                                # step 4
                continue
            cur_h = self.lsdb.header_of(h.key) if cur else None
            cmp = 1 if cur is None else compare_instances(h, cur_h)
            if cmp > 0:                                       # step 5
                if cur is not None and self.now - cur.installed_at < MIN_LS_ARRIVAL:
                    continue
                if self.speaker.is_self_originated(lsa):
                    acks.append(h)
                    self.speaker.handle_self_originated(lsa)
                    continue
                acks.append(h)
                self.speaker.install_and_flood(lsa, self, n)
            elif h.key in n.ls_request:                       # step 6
                return self._seq_mismatch(n, "LSA %s already on request list" % (h.key,))
            elif cmp == 0:                                    # step 7
                if h.key in n.retrans:
                    del n.retrans[h.key]                      # implied acknowledgment
                else:
                    acks.append(h)
            else:                                             # step 8: our copy is newer
                if not (cur_h.age >= MAX_AGE and cur_h.seq == MAX_SEQ):
                    raw = self.speaker.encode_for_send(h.key, self.cfg.inf_trans_delay)
                    if raw:
                        self._send_lsus(n.ip, [raw])
        if acks:
            self._send(PKT_LSACK, LSAck(acks), n.ip)          # direct acknowledgment (13.5)
        if n.state == NState.LOADING:
            if not n.ls_request:
                n.lsr_rxmt_deadline = None
                self._set_state(n, NState.FULL)               # LoadingDone
            elif not (set(n.ls_request) & n.lsr_sent):
                self._send_lsr(n)

    # --------------------------------------------------------------- 13.5/13.6
    def _on_ack(self, n: Neighbor, ack: LSAck) -> None:
        if n.state < NState.EXCHANGE:
            return
        for h in ack.headers:
            l = n.retrans.get(h.key)
            if l is not None and (l.header.seq, l.header.checksum) == (h.seq, h.checksum):
                del n.retrans[h.key]
        if not n.retrans:
            n.lsu_rxmt_deadline = None

    # --------------------------------------------------------------- flooding
    def flood(self, lsa: LSA, rx_nbr: Optional[Neighbor]) -> bool:
        """13.3 for this interface.  ``rx_nbr`` is the neighbor the LSA arrived
        from when it arrived on this interface, else None."""
        added = False
        for n in self.neighbors.values():
            if n.state < NState.EXCHANGE:
                continue
            if n.state in (NState.EXCHANGE, NState.LOADING):
                req = n.ls_request.get(lsa.key)
                if req is not None:
                    c = compare_instances(lsa.header, req)
                    if c < 0:
                        continue
                    del n.ls_request[lsa.key]
                    if c == 0:
                        continue
            if n is rx_nbr:
                continue
            n.retrans[lsa.key] = lsa
            if n.lsu_rxmt_deadline is None:
                n.lsu_rxmt_deadline = self.now + self.cfg.rxmt_interval
            added = True
        if not added:
            return False
        if rx_nbr is not None and (rx_nbr.ip in (self.dr, self.bdr) and not self.p2p):
            return False                                       # step 3: from DR/BDR
        if self.state == IF_BACKUP and rx_nbr is not None and rx_nbr.ip != self.dr:
            return False                                       # step 4: BDR floods only DR's
        dst = ALL_SPF_ROUTERS if (self.p2p or self.state in (IF_DR, IF_BACKUP)) else ALL_D_ROUTERS
        raw = self.speaker.encode_for_send(lsa.key, self.cfg.inf_trans_delay, fallback=lsa)
        self._send_lsus(dst, [raw])
        return True

    def drop_retrans(self, key) -> None:
        for n in self.neighbors.values():
            n.retrans.pop(key, None)

    # ----------------------------------------------------------------- timers
    def tick(self) -> None:
        if self.state in (IF_DOWN, IF_PASSIVE):
            return
        now = self.now
        if now >= self.next_hello:
            self._send_hello()
            self.next_hello = now + self.cfg.hello_interval
        for key, n in list(self.neighbors.items()):
            if n.state != NState.DOWN and now >= n.inactivity_deadline:
                log.warning("%s: neighbor %s inactivity timer expired", self.cfg.name, n.router_id)
                self._kill(n)
            if n.state == NState.DOWN:
                del self.neighbors[key]
                continue
            if n.dbd_rxmt_deadline is not None and now >= n.dbd_rxmt_deadline and \
                    n.we_are_master and n.state in (NState.EXSTART, NState.EXCHANGE):
                self._transmit_dbd(n)
                n.dbd_rxmt_deadline = now + self.cfg.rxmt_interval
            if n.state == NState.LOADING and n.lsr_rxmt_deadline is not None and now >= n.lsr_rxmt_deadline:
                self._send_lsr(n)
            if n.retrans and n.lsu_rxmt_deadline is not None and now >= n.lsu_rxmt_deadline:
                enc = [self.speaker.encode_for_send(k, self.cfg.inf_trans_delay, fallback=l)
                       for k, l in n.retrans.items()]
                self._send_lsus(n.ip, enc)
                n.lsu_rxmt_deadline = now + self.cfg.rxmt_interval
        self._process_pending()

    # ------------------------------------------------------- Router-LSA links
    def router_lsa_links(self):
        """12.4.1.1 - 12.4.1.2: links this interface contributes."""
        if self.state == IF_DOWN:
            return []
        cost = self.cfg.cost
        stub = (self.network, self.mask, LINK_STUB, cost)
        if self.state == IF_PASSIVE:           # passive interface: stub only
            return [stub]
        full = [n for n in self.neighbors.values() if n.state == NState.FULL]
        if self.p2p:
            links = [(n.router_id, self.address, LINK_P2P, cost) for n in full]
            return sorted(links) + [stub]
        if self.dr != "0.0.0.0" and any(n.ip == self.dr for n in full):
            return [(self.dr, self.address, LINK_TRANSIT, cost)]
        return [stub]

    # ---------------------------------------------------------- introspection
    def snapshot(self) -> dict:
        return {
            "name": self.cfg.name, "address": self.address, "mask": self.mask,
            "network_type": self.cfg.network_type, "state": self.state,
            "cost": self.cfg.cost, "priority": self.cfg.priority,
            "hello_interval": self.cfg.hello_interval, "dead_interval": self.cfg.dead_interval,
            "dr": self.dr, "bdr": self.bdr, "passive": self.cfg.passive,
            "neighbor_count": len(self.neighbors),
            "adjacent_count": sum(1 for n in self.neighbors.values() if n.state == NState.FULL),
            "packets": dict(self.stats),
        }

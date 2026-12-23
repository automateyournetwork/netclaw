"""EIGRP speaker (IPv4, classic metrics) — RFC 7868.

Event-driven, clock-injected and transport-agnostic so every state transition is
testable without privileges.  ``handle_datagram`` feeds packets in, ``tick`` drives
timers; outbound packets leave through a :class:`Transport`.
"""

from __future__ import annotations

import ipaddress
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Protocol, Tuple

from .constants import *  # noqa: F401,F403
from .dual import Action, Dual, LinkParams
from .metric import VectorMetric, wire_bandwidth, wire_delay
from .neighbor import Neighbor, NeighborState
from .packets import (AuthenticationTlv, Ipv4RouteTlv, MulticastSequenceTlv, Packet,
                      PacketError, ParameterTlv, SequenceTlv, SoftwareVersionTlv,
                      decode_packet, encode_packet)
from .rtp import SequenceCounter

log = logging.getLogger("eigrp")

ROUTES_PER_PACKET = 40  # 40 x ~29 octets stays far below a 1500-octet MTU


class Transport(Protocol):
    def send(self, dst: str, data: bytes) -> None: ...


@dataclass
class Originated:
    """A prefix this speaker advertises (never a learned route)."""
    prefix: str
    prefix_len: int
    bandwidth_kbps: int = 8_000_000   # Cisco loopback defaults
    delay_usec: int = 5000

    def vector(self) -> VectorMetric:
        return VectorMetric(delay=wire_delay(self.delay_usec),
                            bandwidth=wire_bandwidth(self.bandwidth_kbps),
                            hop_count=0)


@dataclass
class EigrpConfig:
    asn: int
    router_id: str
    address: str                      # our IPv4 address on the EIGRP interface
    interface: str = "eth0"
    k: tuple = DEFAULT_K
    hello_interval: int = DEFAULT_HELLO_INTERVAL
    hold_time: int = DEFAULT_HOLD_TIME
    link_bandwidth_kbps: int = 1_000_000
    link_delay_usec: int = 10
    mtu: int = 1500
    active_time: float = SIA_ACTIVE_TIME
    originate: List[Originated] = field(default_factory=list)


class EIGRPSpeaker:
    def __init__(self, config: EigrpConfig, transport: Transport,
                 clock: Callable[[], float] = time.monotonic):
        self.cfg = config
        self.transport = transport
        self.clock = clock
        self.seq = SequenceCounter()
        self.neighbors: Dict[str, Neighbor] = {}
        self.dual = Dual(
            LinkParams(wire_bandwidth(config.link_bandwidth_kbps),
                       wire_delay(config.link_delay_usec), config.mtu),
            k=config.k, active_time=config.active_time)
        self._next_hello = 0.0
        self.started = clock()
        self.events: List[Tuple[float, str]] = []
        for o in config.originate:
            self.dual.originate(o.prefix, o.prefix_len, o.vector())

    # ------------------------------------------------------------------ utils
    def _event(self, msg: str) -> None:
        self.events.append((self.clock(), msg))
        del self.events[:-200]
        log.info(msg)

    def _tx(self, dst: str, pkt: Packet) -> None:
        pkt.asn = self.cfg.asn
        self.transport.send(dst, encode_packet(pkt))

    def _hello_tlvs(self, goodbye: bool = False):
        k = (255, 255, 255, 255, 255, 0) if goodbye else self.cfg.k
        return [ParameterTlv(k=k, hold_time=self.cfg.hold_time), SoftwareVersionTlv()]

    # ------------------------------------------------------------------ sending
    def send_hello(self) -> None:
        """Multicast HELLO, sequence 0, unreliable (Section 5.3.2)."""
        self._tx(EIGRP_MCAST_V4, Packet(OPC_HELLO, tlvs=self._hello_tlvs()))

    def send_goodbye(self) -> None:
        """Announce adjacency teardown (Section 6.7.7 implementation note)."""
        self._tx(EIGRP_MCAST_V4, Packet(OPC_HELLO, tlvs=self._hello_tlvs(goodbye=True)))

    def _send_ack(self, nbr: Neighbor, seq: int) -> None:
        """Unicast ACK: a HELLO with sequence 0 and ACK number set (Section 6.5)."""
        self._tx(nbr.address, Packet(OPC_HELLO, seq=0, ack=seq))

    def _send_reliable(self, nbr: Neighbor, opcode: int, tlvs, flags: int = 0) -> int:
        pkt = Packet(opcode, flags=flags, seq=self.seq.next(), tlvs=list(tlvs))
        nbr.tx.enqueue(pkt)
        self._pump(nbr)
        return pkt.seq

    def _pump(self, nbr: Neighbor) -> None:
        pkt = nbr.tx.poll(self.clock())
        if pkt is not None:
            self._tx(nbr.address, pkt)

    def _route_tlvs(self, e_key_vec) -> List[Ipv4RouteTlv]:
        return [Ipv4RouteTlv(p, l, m, "0.0.0.0") for p, l, m in e_key_vec]

    def _send_route_packets(self, nbr: Neighbor, opcode: int, routes, flags: int = 0) -> None:
        routes = list(routes)
        for i in range(0, len(routes), ROUTES_PER_PACKET):
            self._send_reliable(nbr, opcode, self._route_tlvs(routes[i:i + ROUTES_PER_PACKET]),
                                flags)

    def _send_init(self, nbr: Neighbor) -> None:
        """NULL UPDATE with INIT (Section 5.3.3), unicast, no topology information."""
        nbr.init_seq = self._send_reliable(nbr, OPC_UPDATE, [], FLAG_INIT)

    def _send_full_table(self, nbr: Neighbor) -> None:
        local = [(e.prefix, e.prefix_len, e.local) for e in self.dual.local_entries()]
        if local:
            self._send_route_packets(nbr, OPC_UPDATE, local)

    def _run_actions(self, actions: List[Action]) -> None:
        for a in actions:
            if a.kind == "update":
                targets = a.neighbors or [n for n, v in self.neighbors.items()
                                           if v.state is NeighborState.UP]
                opcode = OPC_UPDATE
            elif a.kind == "query":
                targets, opcode = a.neighbors, OPC_QUERY
            elif a.kind == "reply":
                targets, opcode = a.neighbors, OPC_REPLY
            elif a.kind == "sia-query":
                targets, opcode = a.neighbors, OPC_SIAQUERY
            elif a.kind == "sia-reply":
                targets, opcode = a.neighbors, OPC_SIAREPLY
            else:  # pragma: no cover
                continue
            metric = a.metric
            if metric is not None and a.active:
                from dataclasses import replace
                metric = replace(metric, flags=metric.flags | ROUTE_FLAG_ACTIVE)
            for t in targets:
                nbr = self.neighbors.get(t)
                if nbr is None:
                    continue
                tlv = Ipv4RouteTlv(a.prefix, a.prefix_len, metric, "0.0.0.0")
                self._send_reliable(nbr, opcode, [tlv])

    # ------------------------------------------------------------------ neighbours
    def _drop_neighbor(self, nbr: Neighbor, reason: str) -> None:
        self.neighbors.pop(nbr.address, None)
        nbr.last_event = reason
        self._event(f"neighbor {nbr.address} down: {reason}")
        self._run_actions(self.dual.neighbor_down(nbr.address, self.clock()))

    def _new_neighbor(self, src: str, hello_params: ParameterTlv, now: float) -> Neighbor:
        nbr = Neighbor(address=src, hold_time=hello_params.hold_time, created=now,
                       k=tuple(hello_params.k), last_heard=now)
        self.neighbors[src] = nbr
        self._event(f"neighbor {src} discovered (pending)")
        self.send_hello()                 # Section 5.3.4 step 2: expedited HELLO
        self._send_init(nbr)
        return nbr

    def _neighbor_up(self, nbr: Neighbor, now: float) -> None:
        nbr.state = NeighborState.UP
        nbr.up_since = now
        nbr.last_event = "adjacency established"
        self.dual.neighbor_up(nbr.address)
        self._event(f"neighbor {nbr.address} up")
        self._send_full_table(nbr)

    # ------------------------------------------------------------------ receive
    def handle_datagram(self, src: str, payload: bytes, now: Optional[float] = None) -> None:
        """Process one EIGRP packet (IP header already removed)."""
        now = self.clock() if now is None else now
        if src == self.cfg.address:
            return
        try:
            pkt = decode_packet(payload)
        except PacketError as exc:
            log.debug("discard from %s: %s", src, exc)
            return
        if pkt.asn != self.cfg.asn or pkt.vrid != VRID_UNICAST:
            return  # Section 6.5: AS mismatch is indirect authentication
        if pkt.find(AuthenticationTlv) is not None:
            return  # no authentication configured: mismatch -> discard (Section 6.7.2)
        try:
            ipaddress.IPv4Address(src)
        except ValueError:
            return
        if pkt.opcode == OPC_HELLO:
            self._on_hello(src, pkt, now)
        elif pkt.opcode in (OPC_UPDATE, OPC_QUERY, OPC_REPLY, OPC_SIAQUERY, OPC_SIAREPLY):
            self._on_reliable(src, pkt, now)

    def _on_hello(self, src: str, pkt: Packet, now: float) -> None:
        nbr = self.neighbors.get(src)
        if pkt.is_ack:
            if nbr is None:
                return
            self._on_ack_number(nbr, pkt.ack, now)
            nbr.last_heard = now
            return
        params = pkt.find(ParameterTlv)
        if params is None:
            return
        if params.goodbye:
            if nbr is not None:
                self._drop_neighbor(nbr, "peer sent goodbye (K-values 255)")
            return
        if tuple(params.k) != tuple(self.cfg.k):
            # Section 5.3.2: neighbours form only if K-values are identical.
            if nbr is not None:
                self._drop_neighbor(nbr, "K-value mismatch")
            else:
                self._event(f"hello from {src} ignored: K-value mismatch {tuple(params.k)}")
            return
        if nbr is None:
            nbr = self._new_neighbor(src, params, now)
        nbr.hold_time = params.hold_time
        nbr.last_heard = now
        sw = pkt.find(SoftwareVersionTlv)
        if sw is not None:
            nbr.software = f"{sw.vendor_major}.{sw.vendor_minor}/{sw.eigrp_major}.{sw.eigrp_minor}"
        seqtlv = pkt.find(SequenceTlv)
        if seqtlv is not None:
            # Section 5.2: enter CR mode unless our address is listed.
            nbr.cr_mode = self.cfg.address not in seqtlv.addresses
        else:
            nbr.cr_mode = False

    def _on_ack_number(self, nbr: Neighbor, ack: int, now: float) -> None:
        done = nbr.tx.on_ack(ack, now)
        if done is None:
            return
        if nbr.state is NeighborState.PENDING and done.seq == nbr.init_seq:
            self._neighbor_up(nbr, now)
        self._pump(nbr)

    def _on_reliable(self, src: str, pkt: Packet, now: float) -> None:
        nbr = self.neighbors.get(src)
        if nbr is None:
            return  # need a HELLO first (Section 5.3.5)
        nbr.last_heard = now
        nbr.packets_rx += 1
        if pkt.ack:
            self._on_ack_number(nbr, pkt.ack, now)
            if self.neighbors.get(src) is not nbr:
                return
        if pkt.seq == 0:
            return
        if pkt.flags & FLAG_CR and not nbr.cr_mode:
            return  # Section 5.2: discard, do not acknowledge
        if not nbr.rx.accept(pkt.seq):
            self._send_ack(nbr, pkt.seq)  # duplicate: ACK again, process once
            return
        self._send_ack(nbr, pkt.seq)
        if pkt.opcode == OPC_UPDATE and pkt.flags & FLAG_INIT and not pkt.flags & FLAG_RS:
            if nbr.state is NeighborState.UP:
                # Peer restarted before our hold timer fired (Section 5.3.3):
                # flush what we learned and answer with our own INIT UPDATE.
                self._event(f"neighbor {src} restarted (INIT while up)")
                self._run_actions(self.dual.neighbor_down(src, now))
                nbr.state = NeighborState.PENDING
                nbr.up_since = None
                nbr.tx.clear()
                self._send_init(nbr)
        self._process_tlvs(nbr, pkt, now)

    def _process_tlvs(self, nbr: Neighbor, pkt: Packet, now: float) -> None:
        actions: List[Action] = []
        for r in pkt.route_tlvs():
            m = r.metric
            if pkt.opcode == OPC_UPDATE:
                actions += self.dual.receive_update(nbr.address, r.prefix, r.prefix_len, m, now)
            elif pkt.opcode == OPC_QUERY:
                actions += self.dual.receive_query(nbr.address, r.prefix, r.prefix_len, m, now)
            elif pkt.opcode == OPC_REPLY:
                actions += self.dual.receive_reply(nbr.address, r.prefix, r.prefix_len, m, now)
            elif pkt.opcode == OPC_SIAQUERY:
                actions.append(self.dual.receive_sia_query(nbr.address, r.prefix, r.prefix_len))
            elif pkt.opcode == OPC_SIAREPLY:
                # Still-active SIA-REPLY simply confirms liveness (Section 4.4.1.2).
                if not (m.flags & ROUTE_FLAG_ACTIVE):
                    actions += self.dual.receive_reply(nbr.address, r.prefix, r.prefix_len, m, now)
        self._run_actions(actions)

    # ------------------------------------------------------------------ timers
    def tick(self, now: Optional[float] = None) -> None:
        now = self.clock() if now is None else now
        if now >= self._next_hello:
            self.send_hello()
            self._next_hello = now + self.cfg.hello_interval
        for nbr in list(self.neighbors.values()):
            if now - nbr.last_heard >= nbr.hold_time:
                self._drop_neighbor(nbr, "holding time expired")
                continue
            if nbr.tx.exhausted(now):
                self._drop_neighbor(nbr, "retransmission limit exceeded")
                continue
            before = nbr.tx.head().tries if nbr.tx.head() else 0
            self._pump(nbr)
            h = nbr.tx.head()
            if h and before and h.tries > before:
                nbr.retransmissions += 1
        sia, stuck = self.dual.sia_check(now)
        self._run_actions(sia)
        for addr in stuck:  # Section 4.4.1 option (b), as Cisco: reset the adjacency
            nbr = self.neighbors.get(addr)
            if nbr:
                self._drop_neighbor(nbr, "stuck in active")

    # ------------------------------------------------------------------ views
    def neighbor_table(self) -> List[dict]:
        now = self.clock()
        rows = []
        for n in sorted(self.neighbors.values(), key=lambda x: x.address):
            rows.append({
                "address": n.address, "interface": self.cfg.interface,
                "state": n.state.value, "hold_time": n.hold_time,
                "hold_remaining": max(round(n.hold_time - (now - n.last_heard), 1), 0),
                "uptime_seconds": round(now - n.up_since, 1) if n.up_since is not None else None,
                "k_values": list(n.k), "software": n.software,
                "srtt_ms": round(n.tx.srtt * 1000, 1) if n.tx.srtt is not None else None,
                "rto_ms": round(n.tx.rto * 1000, 1),
                "queue_count": len(n.tx), "retransmissions": n.retransmissions,
                "last_event": n.last_event,
            })
        return rows

    def topology_table(self) -> List[dict]:
        return self.dual.topology()

    def route_table(self) -> List[dict]:
        return self.dual.installed_routes()

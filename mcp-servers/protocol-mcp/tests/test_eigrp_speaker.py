"""EIGRP speaker state machine over a fake transport — RFC 7868 Sections 5.2-5.3."""
import pytest

from eigrp.constants import *
from eigrp.metric import VectorMetric, wire_bandwidth, wire_delay
from eigrp.neighbor import NeighborState
from eigrp.packets import (Ipv4RouteTlv, Packet, ParameterTlv, SequenceTlv, decode_packet,
                           encode_packet)
from eigrp.speaker import EigrpConfig, EIGRPSpeaker, Originated

ME, PEER, PEER2 = "10.0.0.2", "10.0.0.1", "10.0.0.3"
ASN = 100


class FakeTransport:
    def __init__(self):
        self.sent = []

    def send(self, dst, data):
        self.sent.append((dst, decode_packet(data)))

    def take(self, opcode=None, dst=None):
        out = [(d, p) for d, p in self.sent
               if (opcode is None or p.opcode == opcode) and (dst is None or d == dst)]
        self.sent = [x for x in self.sent if x not in out]
        return out


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def make(**kw):
    clk = Clock()
    cfg = EigrpConfig(asn=ASN, router_id=ME, address=ME,
                      originate=[Originated("192.0.2.2", 32)], **kw)
    tr = FakeTransport()
    return EIGRPSpeaker(cfg, tr, clk), tr, clk


def feed(sp, src, pkt, asn=ASN):
    pkt.asn = asn
    sp.handle_datagram(src, encode_packet(pkt))


def hello(k=DEFAULT_K, hold=15):
    return Packet(OPC_HELLO, tlvs=[ParameterTlv(k, hold)])


def ack(seq):
    return Packet(OPC_HELLO, ack=seq)


def bring_up(sp, tr, peer=PEER, peer_seq=500):
    feed(sp, peer, hello())
    ((dst, init),) = tr.take(OPC_UPDATE, peer)
    assert init.flags & FLAG_INIT
    feed(sp, peer, ack(init.seq))
    return init


def settle(sp, tr, peer=PEER):
    """ACK everything we have in flight to ``peer`` (one packet at a time, in order)."""
    n = sp.neighbors[peer]
    while n.tx.head() is not None:
        feed(sp, peer, ack(n.tx.head().seq))
    tr.take()


def test_hello_creates_pending_neighbor_and_unicast_init_update():
    sp, tr, _ = make()
    feed(sp, PEER, hello())
    n = sp.neighbors[PEER]
    assert n.state is NeighborState.PENDING
    ((dst, init),) = tr.take(OPC_UPDATE)
    # Section 5.3.3: unicast NULL UPDATE, INIT set, no topology information, reliable seq
    assert dst == PEER and init.flags == FLAG_INIT and init.tlvs == [] and init.seq != 0
    assert tr.take(OPC_HELLO, EIGRP_MCAST_V4)       # expedited multicast HELLO (Section 5.3.4)


def test_neighbor_up_only_after_init_acked_then_table_sent():
    sp, tr, _ = make()
    feed(sp, PEER, hello())
    ((_, init),) = tr.take(OPC_UPDATE)
    assert sp.neighbors[PEER].state is NeighborState.PENDING
    assert not tr.take(OPC_UPDATE)                   # nothing sequenced before the ACK (5.3.5)
    feed(sp, PEER, ack(init.seq))
    assert sp.neighbors[PEER].state is NeighborState.UP
    ((_, upd),) = tr.take(OPC_UPDATE)
    (r,) = upd.route_tlvs()
    assert (r.prefix, r.prefix_len) == ("192.0.2.2", 32) and r.metric.hop_count == 0
    assert upd.seq > init.seq and not upd.flags & FLAG_INIT


def test_wrong_asn_and_vrid_ignored():
    sp, tr, _ = make()
    feed(sp, PEER, hello(), asn=ASN + 1)
    p = hello(); p.vrid = 1
    feed(sp, PEER, p)
    assert not sp.neighbors and not tr.sent


def test_k_value_mismatch_prevents_adjacency():
    sp, tr, _ = make()
    feed(sp, PEER, hello(k=(1, 1, 1, 0, 0, 0)))
    assert not sp.neighbors and not tr.take(OPC_UPDATE)


def test_k_mismatch_tears_down_existing_neighbor():
    sp, tr, _ = make()
    bring_up(sp, tr)
    feed(sp, PEER, hello(k=(1, 1, 1, 0, 0, 0)))
    assert PEER not in sp.neighbors


def test_goodbye_hello_removes_neighbor_and_its_routes():
    sp, tr, _ = make()
    bring_up(sp, tr)
    feed(sp, PEER, Packet(OPC_UPDATE, seq=11, tlvs=[Ipv4RouteTlv(
        "10.99.0.1", 32, VectorMetric(wire_delay(5000), wire_bandwidth(8_000_000)))]))
    assert sp.route_table()
    feed(sp, PEER, hello(k=(255, 255, 255, 255, 255, 0)))
    assert PEER not in sp.neighbors and sp.route_table() == []


def test_reliable_packet_acked_with_unicast_hello_and_prefix_learned():
    sp, tr, _ = make()
    bring_up(sp, tr)
    tr.take()
    vm = VectorMetric(wire_delay(5000), wire_bandwidth(8_000_000), mtu=1514)
    feed(sp, PEER, Packet(OPC_UPDATE, seq=77, tlvs=[Ipv4RouteTlv("10.99.0.1", 32, vm)]))
    ((dst, a),) = tr.take(OPC_HELLO, PEER)
    assert dst == PEER and a.seq == 0 and a.ack == 77 and a.tlvs == []   # Section 6.5: ACK packet
    (row,) = sp.route_table()
    assert row["prefix"] == "10.99.0.1/32" and row["next_hop"] == PEER
    assert sp.topology_table()[0]["successor"] == PEER


def test_duplicate_acked_but_processed_once():
    sp, tr, _ = make()
    bring_up(sp, tr); tr.take()
    vm = VectorMetric(wire_delay(5000), wire_bandwidth(8_000_000))
    u = Packet(OPC_UPDATE, seq=9, tlvs=[Ipv4RouteTlv("10.99.0.1", 32, vm)])
    feed(sp, PEER, u)
    feed(sp, PEER, u)
    assert len(tr.take(OPC_HELLO, PEER)) == 2
    assert sp.neighbors[PEER].packets_rx >= 2 and len(sp.route_table()) == 1


def test_cr_flag_discarded_unless_in_cr_mode():
    sp, tr, _ = make()
    bring_up(sp, tr); tr.take()
    vm = VectorMetric(wire_delay(5000), wire_bandwidth(8_000_000))
    feed(sp, PEER, Packet(OPC_UPDATE, flags=FLAG_CR, seq=20, tlvs=[Ipv4RouteTlv("10.99.0.1", 32, vm)]))
    assert not tr.take(OPC_HELLO) and not sp.route_table()        # not acked either (Section 5.2)
    # SEQUENCE TLV that omits us => CR mode
    feed(sp, PEER, Packet(OPC_HELLO, tlvs=[ParameterTlv(DEFAULT_K, 15), SequenceTlv(["10.0.0.9"])]))
    feed(sp, PEER, Packet(OPC_UPDATE, flags=FLAG_CR, seq=21, tlvs=[Ipv4RouteTlv("10.99.0.1", 32, vm)]))
    assert tr.take(OPC_HELLO, PEER) and sp.route_table()


def test_retransmit_then_reset_after_sixteen_unacked():
    sp, tr, clk = make()
    feed(sp, PEER, hello())
    n = sp.neighbors[PEER]
    tr.take()
    sent = 1
    while PEER in sp.neighbors and clk.t < 1000 + 600:
        clk.t += 0.25
        # keep the neighbour alive with HELLOs but never ACK the INIT UPDATE
        if int(clk.t * 4) % 20 == 0:
            feed(sp, PEER, hello())
        sp.tick()
        sent += len(tr.take(OPC_UPDATE, PEER))
        if PEER in sp.neighbors and n.tx.head() is not None:
            pass
    assert PEER not in sp.neighbors
    assert sent == RTP_MAX_RETRANSMITS + 1   # initial send + 16 retransmissions (Section 5.2)
    assert "retransmission limit" in n.last_event


def test_hold_timer_expiry_drops_neighbor():
    sp, tr, clk = make()
    bring_up(sp, tr)
    clk.t += 14
    sp.tick()
    assert PEER in sp.neighbors
    clk.t += 2
    sp.tick()
    assert PEER not in sp.neighbors


def test_any_packet_refreshes_hold_time():
    sp, tr, clk = make()
    bring_up(sp, tr)
    clk.t += 10
    feed(sp, PEER, Packet(OPC_UPDATE, seq=5))
    clk.t += 10
    sp.tick()
    assert PEER in sp.neighbors


def test_init_from_up_neighbor_restarts_adjacency():
    sp, tr, _ = make()
    bring_up(sp, tr)
    tr.take()
    feed(sp, PEER, Packet(OPC_UPDATE, flags=FLAG_INIT, seq=1))
    assert sp.neighbors[PEER].state is NeighborState.PENDING
    ((_, init),) = tr.take(OPC_UPDATE)     # Section 5.3.3: must answer with its own INIT
    assert init.flags & FLAG_INIT


def test_tick_sends_periodic_multicast_hello_with_parameters():
    sp, tr, clk = make()
    sp.tick()
    ((dst, h),) = tr.take(OPC_HELLO)
    assert dst == EIGRP_MCAST_V4 and h.seq == 0 and h.ack == 0
    assert h.find(ParameterTlv).k == DEFAULT_K and h.find(ParameterTlv).hold_time == 15
    sp.tick(); assert not tr.take(OPC_HELLO)
    clk.t += 5
    sp.tick(clk.t); assert tr.take(OPC_HELLO)


def test_goodbye_uses_all_255_k_values():
    sp, tr, _ = make()
    sp.send_goodbye()
    ((_, h),) = tr.take(OPC_HELLO)
    assert h.find(ParameterTlv).goodbye


def test_query_for_originated_prefix_answered_with_reply():
    sp, tr, _ = make()
    bring_up(sp, tr); settle(sp, tr)
    feed(sp, PEER, Packet(OPC_QUERY, seq=31, tlvs=[Ipv4RouteTlv(
        "192.0.2.2", 32, VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))]))
    ((_, rep),) = tr.take(OPC_REPLY, PEER)
    assert rep.route_tlvs()[0].prefix == "192.0.2.2" and not rep.route_tlvs()[0].metric.unreachable


def test_successor_loss_triggers_query_to_other_neighbors_and_reply_completes():
    sp, tr, clk = make()
    bring_up(sp, tr, PEER)
    # second neighbour
    feed(sp, PEER2, hello())
    ((_, init2),) = tr.take(OPC_UPDATE, PEER2)
    feed(sp, PEER2, ack(init2.seq))
    settle(sp, tr, PEER); settle(sp, tr, PEER2)
    near = VectorMetric(wire_delay(100), wire_bandwidth(1_000_000))
    far = VectorMetric(wire_delay(9000), wire_bandwidth(1_000_000))
    feed(sp, PEER, Packet(OPC_UPDATE, seq=40, tlvs=[Ipv4RouteTlv("10.50.0.0", 24, near)]))
    feed(sp, PEER2, Packet(OPC_UPDATE, seq=41, tlvs=[Ipv4RouteTlv("10.50.0.0", 24, far)]))
    tr.take()
    settle(sp, tr, PEER2)
    feed(sp, PEER, hello(k=(255, 255, 255, 255, 255, 0)))       # successor leaves
    ((dst, q),) = tr.take(OPC_QUERY)
    assert dst == PEER2 and q.route_tlvs()[0].metric.flags & ROUTE_FLAG_ACTIVE
    assert sp.topology_table()[0]["state"] == "active"
    assert sp.route_table() == []                                 # ACTIVE routes are unusable
    feed(sp, PEER2, Packet(OPC_REPLY, seq=42, tlvs=[Ipv4RouteTlv("10.50.0.0", 24, far)]))
    assert sp.topology_table()[0]["state"] == "passive"
    assert sp.route_table()[0]["next_hop"] == PEER2


def test_sia_query_sent_and_stuck_neighbor_reset():
    sp, tr, clk = make(active_time=20.0)
    bring_up(sp, tr, PEER)
    feed(sp, PEER2, hello())
    ((_, i2),) = tr.take(OPC_UPDATE, PEER2); feed(sp, PEER2, ack(i2.seq)); tr.take()
    feed(sp, PEER, Packet(OPC_UPDATE, seq=40, tlvs=[Ipv4RouteTlv("10.50.0.0", 24, VectorMetric(wire_delay(100), wire_bandwidth(1_000_000)))]))
    feed(sp, PEER2, Packet(OPC_UPDATE, seq=41, tlvs=[Ipv4RouteTlv("10.50.0.0", 24, VectorMetric(wire_delay(9000), wire_bandwidth(1_000_000)))]))
    feed(sp, PEER, hello(k=(255, 255, 255, 255, 255, 0)))
    tr.take()
    for _ in range(100):
        clk.t += 1
        for p in (PEER2,):
            if p in sp.neighbors:
                feed(sp, p, hello())
                n = sp.neighbors[p]
                h = n.tx.head()
                if h is not None:
                    feed(sp, p, ack(h.seq))   # transport-level ACKs flow; REPLY never does
        sp.tick()
    kinds = [p.opcode for _, p in tr.sent]
    assert OPC_SIAQUERY in kinds
    assert PEER2 not in sp.neighbors
    assert any("stuck in active" in m for _, m in sp.events)


def test_neighbor_table_view():
    sp, tr, _ = make()
    bring_up(sp, tr)
    (row,) = sp.neighbor_table()
    assert row["address"] == PEER and row["state"] == "up" and row["k_values"] == list(DEFAULT_K)
    assert row["hold_time"] == 15 and row["queue_count"] >= 0

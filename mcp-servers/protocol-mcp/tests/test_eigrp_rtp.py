"""EIGRP Reliable Transport — RFC 7868 Section 5.2.  No privileges needed."""
import pytest

from eigrp.constants import *
from eigrp.packets import Packet
from eigrp.rtp import ReceiveState, ReliableQueue, SequenceCounter


def pkt(seq):
    return Packet(OPC_UPDATE, seq=seq, asn=1)


def test_sequence_zero_reserved_and_wraps_to_one():
    c = SequenceCounter(SEQ_MAX - 1)
    assert c.next() == SEQ_MAX
    assert c.next() == 1  # never 0 (unreliable marker)


def test_zero_sequence_cannot_be_queued():
    with pytest.raises(ValueError):
        ReliableQueue().enqueue(pkt(0))


def test_one_packet_in_flight_until_acked():
    q = ReliableQueue()
    q.enqueue(pkt(1)); q.enqueue(pkt(2))
    assert q.poll(0.0).seq == 1
    assert q.poll(0.01) is None            # head unacked, nothing else released
    assert q.on_ack(2, 0.02) is None       # ACK for a non-head seq is ignored
    assert q.on_ack(1, 0.05).seq == 1
    assert q.poll(0.06).seq == 2           # next released in order


def test_retransmit_after_rto():
    q = ReliableQueue()
    q.enqueue(pkt(5))
    assert q.poll(0.0).seq == 5
    assert q.poll(q.rto - 0.01) is None
    assert q.poll(q.rto + 0.01).seq == 5


def test_srtt_updates_and_rto_bounded():
    q = ReliableQueue()
    q.enqueue(pkt(1)); q.poll(0.0); q.on_ack(1, 0.01)
    assert q.srtt == pytest.approx(0.01)
    assert RTP_MIN_RTO <= q.rto <= RTP_MAX_RTO
    q.enqueue(pkt(2)); q.poll(1.0); q.poll(1.0 + q.rto + 0.01); q.on_ack(2, 5.0)
    assert q.srtt == pytest.approx(0.01)   # Karn: retransmitted sample not used


def test_sixteen_retransmissions_then_reset():
    """Section 5.2: tried 16 times, then the neighbour relationship is reset."""
    q = ReliableQueue()
    q.enqueue(pkt(1))
    t, sent = 0.0, 0
    while True:
        if q.poll(t):
            sent += 1
        if q.exhausted(t):
            break
        t += 0.05
        assert t < 600
    assert sent == RTP_MAX_RETRANSMITS + 1  # initial transmission + 16 retransmissions


def test_receive_side_duplicates_and_gaps():
    rx = ReceiveState()
    assert rx.accept(100)
    assert not rx.accept(100)  # duplicate: ACK again, process once
    assert rx.accept(103)      # gaps are normal (sender's counter is shared across neighbours)
    assert rx.accept(0)        # unreliable packets always pass

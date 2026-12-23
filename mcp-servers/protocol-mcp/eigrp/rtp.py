"""Reliable Transport Protocol bookkeeping — RFC 7868 Section 5.2.

Per neighbour: an ordered retransmission queue (one packet in flight, no
windowing), an RTO estimator, and duplicate detection for received sequence
numbers.  Pure state machine; the caller supplies the clock.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional

from .constants import (RTP_INITIAL_RTO, RTP_MAX_RETRANSMITS, RTP_MAX_RTO, RTP_MIN_RTO,
                        SEQ_MAX)
from .packets import Packet


class SequenceCounter:
    """Global sender sequence number.

    Section 5.2: wraps to one when the maximum is exceeded; zero is reserved for
    unreliable transmission.
    """

    def __init__(self, start: int = 0):
        self._value = start

    def next(self) -> int:
        self._value = 1 if self._value >= SEQ_MAX else self._value + 1
        return self._value

    @property
    def value(self) -> int:
        return self._value


@dataclass
class Outstanding:
    packet: Packet
    seq: int
    tries: int = 0
    first_sent: Optional[float] = None
    last_sent: Optional[float] = None


class ReliableQueue:
    """Transmit side for one neighbour."""

    def __init__(self, max_retransmits: int = RTP_MAX_RETRANSMITS):
        self.queue: Deque[Outstanding] = deque()
        self.max_retransmits = max_retransmits
        self.srtt: Optional[float] = None
        self.rto: float = RTP_INITIAL_RTO

    def __len__(self) -> int:
        return len(self.queue)

    def enqueue(self, packet: Packet) -> None:
        """``packet.seq`` must already hold the allocated non-zero sequence."""
        if packet.seq == 0:
            raise ValueError("reliable packets need a non-zero sequence number")
        self.queue.append(Outstanding(packet, packet.seq))

    def head(self) -> Optional[Outstanding]:
        return self.queue[0] if self.queue else None

    def poll(self, now: float) -> Optional[Packet]:
        """Return the head packet if it must be (re)transmitted now."""
        h = self.head()
        if h is None or h.tries > self.max_retransmits:
            return None
        if h.tries == 0 or now - (h.last_sent or 0.0) >= self.rto:
            if h.first_sent is None:
                h.first_sent = now
            h.last_sent = now
            h.tries += 1
            return h.packet
        return None

    def exhausted(self, now: float) -> bool:
        """Initial send + 16 retransmissions all unacknowledged (Section 5.2).

        The neighbour relationship must then be reset.
        """
        h = self.head()
        return bool(h and h.tries > self.max_retransmits
                    and now - (h.last_sent or 0.0) >= self.rto)

    def on_ack(self, ack: int, now: float) -> Optional[Outstanding]:
        """Process an acknowledgment number; ACKs are not cumulative."""
        h = self.head()
        if h is None or ack != h.seq:
            return None
        self.queue.popleft()
        if h.tries == 1 and h.first_sent is not None:  # Karn: skip retransmitted samples
            sample = max(now - h.first_sent, 0.0)
            self.srtt = sample if self.srtt is None else 0.875 * self.srtt + 0.125 * sample
            self.rto = min(max(6 * self.srtt, RTP_MIN_RTO), RTP_MAX_RTO)
        return h

    def clear(self) -> None:
        self.queue.clear()


class ReceiveState:
    """Receive side for one neighbour: duplicate detection (Section 5.2)."""

    def __init__(self):
        self.last_seq: int = 0

    def accept(self, seq: int) -> bool:
        """True if ``seq`` is new; False for a duplicate to be ACKed and dropped.

        Sequence numbers are per *sender* and shared across all its neighbours, so
        a receiver legitimately sees gaps; only an exact repeat is discarded.
        """
        if seq == 0:
            return True
        if seq == self.last_seq:
            return False
        self.last_seq = seq
        return True

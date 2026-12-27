"""EIGRP neighbour record — RFC 7868 Section 5.3."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .constants import DEFAULT_K
from .rtp import ReceiveState, ReliableQueue


class NeighborState(str, Enum):
    PENDING = "pending"  # Section 5.3.5: heard HELLO, INIT UPDATE not yet acknowledged
    UP = "up"


@dataclass
class Neighbor:
    address: str
    hold_time: int
    created: float
    k: tuple = DEFAULT_K
    state: NeighborState = NeighborState.PENDING
    last_heard: float = 0.0
    up_since: Optional[float] = None
    software: Optional[str] = None
    cr_mode: bool = False          # Section 5.2: Conditionally Received mode
    init_seq: Optional[int] = None  # sequence of our INIT UPDATE awaiting its ACK
    tx: ReliableQueue = field(default_factory=ReliableQueue)
    rx: ReceiveState = field(default_factory=ReceiveState)
    retransmissions: int = 0
    packets_rx: int = 0
    last_event: str = "hello received"

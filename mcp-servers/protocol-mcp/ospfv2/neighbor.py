"""
Neighbor data structure and states - RFC 2328 section 10.1 (states), 10.2
(events) and 10.3 (the neighbor data structure).  State transitions themselves
live in ``interface.py`` because they need interface context (DR election,
adjacency decisions, flooding).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .lsa import LSA, LSAHeader


class NState:
    DOWN, ATTEMPT, INIT, TWO_WAY, EXSTART, EXCHANGE, LOADING, FULL = range(8)
    NAMES = ["Down", "Attempt", "Init", "2-Way", "ExStart", "Exchange", "Loading", "Full"]

    @classmethod
    def name(cls, s: int) -> str:
        return cls.NAMES[s]


@dataclass
class Neighbor:
    router_id: str
    ip: str
    state: int = NState.DOWN
    priority: int = 0
    dr: str = "0.0.0.0"
    bdr: str = "0.0.0.0"
    options: int = 0
    inactivity_deadline: float = 0.0
    # Database exchange (10.6)
    we_are_master: bool = False
    dd_seq: int = 0
    last_rx: Optional[tuple] = None              # (flags, options, seq) of last accepted DBD
    last_sent_dbd: Optional[bytes] = None        # encoded OSPF body of our last DBD
    dbd_rxmt_deadline: Optional[float] = None
    db_summary: List[LSAHeader] = field(default_factory=list)
    ls_request: Dict[tuple, LSAHeader] = field(default_factory=dict)
    lsr_rxmt_deadline: Optional[float] = None
    lsr_sent: set = field(default_factory=set)
    retrans: Dict[tuple, LSA] = field(default_factory=dict)
    lsu_rxmt_deadline: Optional[float] = None
    # bookkeeping for the read-only view
    state_since: float = 0.0
    last_hello: float = 0.0
    state_changes: int = 0

    def reset_exchange(self) -> None:
        self.db_summary = []
        self.ls_request = {}
        self.lsr_sent = set()
        self.retrans = {}
        self.last_rx = None
        self.last_sent_dbd = None
        self.dbd_rxmt_deadline = None
        self.lsr_rxmt_deadline = None
        self.lsu_rxmt_deadline = None

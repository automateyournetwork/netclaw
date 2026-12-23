"""Topology table and DUAL feasibility bookkeeping — RFC 7868 Section 3."""
from eigrp.constants import DELAY_INFINITY
from eigrp.dual import Dual, LinkParams, RouteState
from eigrp.metric import VectorMetric, composite, wire_bandwidth, wire_delay

LINK = LinkParams(wire_bandwidth(1_000_000), wire_delay(10))
P, L = "192.0.2.0", 24
A, B, C = "10.0.0.1", "10.0.0.2", "10.0.0.3"


def adv(delay_usec, hops=0):
    return VectorMetric(delay=wire_delay(delay_usec), bandwidth=wire_bandwidth(1_000_000), hop_count=hops)


def dual(*up):
    d = Dual(LINK)
    for n in up:
        d.neighbor_up(n)
    return d


def entry(d):
    return d.entries[(P, L)]


def test_first_path_sets_fd_and_successor():
    d = dual(A)
    assert d.receive_update(A, P, L, adv(100)) == []
    e = entry(d)
    p = e.paths[A]
    assert e.state is RouteState.PASSIVE and e.successor == A and e.fd == p.cd
    assert p.cd > p.rd                       # CD = RD + link cost
    assert p.vector.hop_count == 1
    assert d.installed_routes()[0]["next_hop"] == A


def test_feasibility_condition_is_strict_rd_below_fd():
    d = dual(A, B, C)
    base = adv(100)
    d.receive_update(A, P, L, base)           # successor; FD = its CD
    e = entry(d)
    fd = e.fd
    assert fd == composite(base) + LINK.delay  # CD = RD + link delay (same-speed link)
    just_below = VectorMetric(delay=fd - composite(base) + base.delay - 1, bandwidth=base.bandwidth)
    equal = VectorMetric(delay=fd - base.bandwidth, bandwidth=base.bandwidth)
    d.receive_update(B, P, L, just_below)
    d.receive_update(C, P, L, equal)
    assert e.paths[B].rd == fd - 1 and d.feasible(e, e.paths[B])
    assert e.paths[C].rd == fd and not d.feasible(e, e.paths[C])   # RD == FD is NOT feasible


def test_successor_loss_with_feasible_successor_stays_passive():
    d = dual(A, B)
    d.receive_update(A, P, L, adv(100))
    d.receive_update(B, P, L, adv(300))      # RD(B) < FD? only if composite smaller than FD
    e = entry(d)
    fd0 = e.fd
    # make B feasible: its RD must be < FD.  Use a high-bandwidth, low-delay RD.
    d.receive_update(B, P, L, VectorMetric(delay=wire_delay(20), bandwidth=wire_bandwidth(1_000_000)))
    assert d.feasible(e, e.paths[B])
    actions = d.neighbor_down(A)
    assert actions == []                      # no QUERY needed: local computation only
    assert e.state is RouteState.PASSIVE and e.successor == B
    assert fd0 > 0


def test_successor_loss_without_feasible_successor_goes_active_and_queries():
    d = dual(A, B)
    d.receive_update(A, P, L, adv(100))
    d.receive_update(B, P, L, adv(5000))     # RD(B) >> FD: not feasible
    e = entry(d)
    acts = d.neighbor_down(A, now=10.0)
    assert e.state is RouteState.ACTIVE and e.active_since == 10.0
    assert [a.kind for a in acts] == ["query"] and acts[0].neighbors == [B]
    assert acts[0].metric.unreachable and acts[0].active
    # While ACTIVE, successor and FD are frozen (Section 3.2) and updates only touch CD.
    fd = e.fd
    d.receive_update(B, P, L, adv(4000))
    assert e.state is RouteState.ACTIVE and e.fd == fd
    # REPLY from the only queried neighbour completes the computation: FD is reset.
    d.receive_reply(B, P, L, adv(4000))
    assert e.state is RouteState.PASSIVE and e.successor == B
    assert e.fd == e.paths[B].cd and e.fd != fd


def test_active_route_with_no_other_neighbours_is_deleted():
    d = dual(A)
    d.receive_update(A, P, L, adv(100))
    d.neighbor_down(A)
    assert (P, L) not in d.entries


def test_unreachable_update_removes_path():
    d = dual(A)
    d.receive_update(A, P, L, adv(100))
    d.receive_update(A, P, L, VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))
    assert (P, L) not in d.entries


def test_active_neighbor_down_counts_as_unreachable_reply():
    d = dual(A, B, C)
    d.receive_update(A, P, L, adv(100))
    d.receive_update(B, P, L, adv(5000))
    d.neighbor_down(A)
    e = entry(d)
    assert e.reply_pending == {B, C}
    d.neighbor_down(C)
    assert e.state is RouteState.ACTIVE and e.reply_pending == {B}
    d.receive_reply(B, P, L, VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))
    assert (P, L) not in d.entries


def test_query_for_originated_prefix_gets_local_metric():
    d = dual(A)
    v = adv(5000)
    d.originate("198.51.100.1", 32, v)
    acts = d.receive_query(A, "198.51.100.1", 32, VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))
    assert acts[-1].kind == "reply" and acts[-1].metric == v and acts[-1].neighbors == [A]


def test_query_for_foreign_prefix_replies_unreachable_we_are_not_transit():
    d = dual(A)
    acts = d.receive_query(A, P, L, VectorMetric(DELAY_INFINITY, 0xFFFFFFFF))
    assert len(acts) == 1 and acts[0].kind == "reply" and acts[0].metric.unreachable


def test_originated_prefix_ignores_neighbor_update_of_same_prefix():
    d = dual(A)
    d.originate("198.51.100.1", 32, adv(5000))
    assert d.receive_update(A, "198.51.100.1", 32, adv(100)) == []
    assert d.entries[("198.51.100.1", 32)].paths == {}


def test_sia_query_rounds_then_stuck():
    d = Dual(LINK, active_time=180.0)
    d.neighbor_up(A); d.neighbor_up(B)
    d.receive_update(A, P, L, adv(100))
    d.receive_update(B, P, L, adv(5000))
    d.neighbor_down(A, now=0.0)
    assert d.sia_check(89.0) == ([], [])
    acts, stuck = d.sia_check(91.0)
    assert [a.kind for a in acts] == ["sia-query"] and acts[0].neighbors == [B] and not stuck
    assert d.sia_check(100.0) == ([], [])          # same round not repeated
    assert d.sia_check(181.0)[0][0].kind == "sia-query"
    assert d.sia_check(271.0)[0][0].kind == "sia-query"
    acts, stuck = d.sia_check(361.0)               # fourth half-interval: three rounds used
    assert acts == [] and stuck == [B]


def test_sia_query_reply_flags_active():
    d = dual(A, B)
    d.receive_update(A, P, L, adv(100)); d.receive_update(B, P, L, adv(5000))
    d.neighbor_down(A)
    assert d.receive_sia_query(B, P, L).active is True
    assert d.receive_sia_query(B, "203.0.113.0", 24).active is False


def test_topology_view_marks_successor_and_feasibility():
    d = dual(A)
    d.receive_update(A, P, L, adv(100))
    row = d.topology()[0]
    assert row["prefix"] == "192.0.2.0/24" and row["state"] == "passive"
    assert row["paths"][0]["is_successor"] and row["paths"][0]["feasible"] in (True, False)

"""Adjacency, database exchange, flooding and Router-LSA behaviour between two
engine instances on an in-memory segment (RFC 2328 sections 8-13). No sockets, no root."""
import pytest

from ospfv2.constants import *
from ospfv2.lsa import *
from ospfv2.neighbor import NState
from tests.ospfv2_harness import Lab, states


def p2p_pair(**kw):
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1", loopbacks=["1.1.1.1"])
    b = lab.add("2.2.2.2", "10.0.0.2", loopbacks=["2.2.2.2"], **kw)
    return lab, a, b


def test_point_to_point_reaches_full_both_sides_and_syncs_lsdb():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(30)
    assert states(a) == {"2.2.2.2": "Full"} and states(b) == {"1.1.1.1": "Full"}
    keys_a = {(x["type"], x["ls_id"], x["advertising_router"]) for x in a.get_lsdb()}
    keys_b = {(x["type"], x["ls_id"], x["advertising_router"]) for x in b.get_lsdb()}
    assert keys_a == keys_b == {(1, "1.1.1.1", "1.1.1.1"), (1, "2.2.2.2", "2.2.2.2")}


def test_master_slave_by_router_id_and_roles_reported():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(10)
    # higher router id (2.2.2.2) is master: A is slave of B
    ra = a.get_neighbors()[0]["our_dbd_role"]; rb = b.get_neighbors()[0]["our_dbd_role"]
    assert {ra, rb} == {"master", "slave"}
    nbr_a = next(iter(a.interfaces["eth0"].neighbors.values()))
    nbr_b = next(iter(b.interfaces["eth0"].neighbors.values()))
    assert nbr_b.we_are_master is True and nbr_a.we_are_master is False


def test_router_lsa_contents_p2p_link_stub_and_loopback():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(30)
    lsa = next(x for x in a.get_lsdb(ls_type=1, adv_router="1.1.1.1"))
    links = {(l["type"], l["id"], l["data"], l["metric"]) for l in lsa["links"]}
    assert ("point-to-point", "2.2.2.2", "10.0.0.1", 10) in links
    assert ("stub", "10.0.0.0", "255.255.255.252", 10) in links
    assert ("stub", "1.1.1.1", "255.255.255.255", 0) in links
    assert lsa["self_originated"] is True and lsa["flags"] == 0   # never ABR/ASBR


def test_only_own_router_lsa_is_ever_originated():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(60)
    mine = [x for x in a.get_lsdb() if x["self_originated"]]
    assert [(x["type"], x["advertising_router"]) for x in mine] == [(1, "1.1.1.1")]


def test_routes_computed_from_lsdb_read_only():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(30)
    routes = {r["prefix"]: r for r in a.get_routes()}
    assert routes["2.2.2.2/32"]["cost"] == 10 and routes["2.2.2.2/32"]["next_hops"][0]["ip"] == "10.0.0.2"
    assert routes["10.0.0.0/30"]["connected"] is True
    assert routes["1.1.1.1/32"]["cost"] == 0


def test_large_database_multi_packet_dbd_lsr_lsu():
    lab, a, b = p2p_pair()
    for i in range(300):                                  # forces several DBDs and LSU packets
        b.lsdb.install(build_summary_or_external(LS_AS_EXTERNAL, "172.16.%d.0" % (i % 250), "2.2.2.2" if i < 250 else "2.2.2.2",
                                                 INITIAL_SEQ, "255.255.255.0", 20) if i < 250 else
                       build_summary_or_external(LS_SUMMARY_NET, "192.168.%d.0" % (i - 250), "2.2.2.2",
                                                 INITIAL_SEQ, "255.255.255.0", 5))
    lab.start(); lab.run(60)
    assert states(a) == {"2.2.2.2": "Full"}
    assert len(a.lsdb.entries) == len(b.lsdb.entries) == 302
    assert any(r["type"] == "external-2" for r in a.get_routes())


def test_dbd_retransmission_recovers_from_loss():
    lab, a, b = p2p_pair()
    dropped = {"n": 0}

    def drop(src, dst, data):
        if data[1] in (PKT_DBD, PKT_LSU) and dropped["n"] < 4:
            dropped["n"] += 1
            return True
        return False
    lab.seg.drop = drop
    lab.start(); lab.run(60)
    assert dropped["n"] == 4 and states(a) == {"2.2.2.2": "Full"} and states(b) == {"1.1.1.1": "Full"}


def test_hello_parameter_mismatch_prevents_adjacency():
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1")
    b = lab.add("2.2.2.2", "10.0.0.2", hello_interval=5, dead_interval=20)
    lab.start(); lab.run(60)
    assert states(a) == {} and states(b) == {}
    assert a.interfaces["eth0"].stats["rx_dropped"] > 0


def test_dead_interval_expiry_removes_neighbor_and_withdraws_link():
    lab, a, b = p2p_pair()
    lab.start(); lab.run(30)
    lab.seg.drop = lambda *x: True                          # cut the wire
    lab.run(60)
    assert states(a) == {} and states(b) == {}
    lsa = next(x for x in a.get_lsdb(ls_type=1, adv_router="1.1.1.1"))
    assert all(l["type"] != "point-to-point" for l in lsa["links"])   # re-originated without the link
    lab.seg.drop = None
    lab.run(60)
    assert states(a) == {"2.2.2.2": "Full"}                 # recovers


def test_stale_self_originated_lsa_is_reoriginated_above_neighbours_copy():
    """13.4: a restarted router finds a neighbour holding a newer copy of its own LSA."""
    lab, a, b = p2p_pair()
    stale = build_router_lsa("1.1.1.1", 0x80000F00, 0, [("9.9.9.9", "10.0.0.1", LINK_P2P, 1)])
    b.lsdb.install(stale)                                   # B "remembers" A at seq 0x80000f00
    lab.start(); lab.run(40)
    mine = next(x for x in a.get_lsdb(ls_type=1, adv_router="1.1.1.1"))
    assert int(mine["sequence"], 16) > 0x80000F00
    theirs = next(x for x in b.get_lsdb(ls_type=1, adv_router="1.1.1.1"))
    assert theirs["sequence"] == mine["sequence"] and theirs["links"] == mine["links"]


def test_unknown_foreign_lsa_claiming_our_id_is_flushed_not_adopted():
    lab, a, b = p2p_pair()
    bogus = build_summary_or_external(LS_AS_EXTERNAL, "203.0.113.0", "1.1.1.1", INITIAL_SEQ + 5, "255.255.255.0", 1)
    b.lsdb.install(bogus)
    lab.start(); lab.run(60)
    assert not any(x["type"] == 5 for x in a.get_lsdb())    # never adopted, premature-aged and gone
    assert not any(x["type"] == 5 and x["age"] < MAX_AGE for x in b.get_lsdb())


def test_packet_filters_wrong_area_and_foreign_subnet():
    lab, a, b = p2p_pair()
    lab.start()
    a_if = a.interfaces["eth0"]
    from ospfv2.packets import encode_packet, Hello
    hello = Hello("0.0.0.0", 10, OPT_E, 0, 40, "0.0.0.0", "0.0.0.0")
    a_if.receive("10.0.0.2", ALL_SPF_ROUTERS, encode_packet(PKT_HELLO, "5.5.5.5", "0.0.0.1", hello))
    a_if.receive("10.0.0.2", "224.0.0.6", encode_packet(PKT_HELLO, "5.5.5.5", "0.0.0.0", hello))
    a_if.receive("10.0.0.1", ALL_SPF_ROUTERS, encode_packet(PKT_HELLO, "5.5.5.5", "0.0.0.0", hello))
    assert "5.5.5.5" not in states(a)
    a_if.receive("10.0.0.2", ALL_SPF_ROUTERS, encode_packet(PKT_HELLO, "5.5.5.5", "0.0.0.0", hello))
    assert states(a)["5.5.5.5"] == "Init"                   # accepted once valid


def test_priority_must_be_zero_and_types_restricted():
    from ospfv2.interface import InterfaceConfig
    with pytest.raises(ValueError):
        InterfaceConfig("e", "10.0.0.1", priority=1).validate()
    with pytest.raises(ValueError):
        InterfaceConfig("e", "10.0.0.1", network_type="nbma").validate()


def test_passive_interface_forms_no_adjacency_but_is_advertised_as_stub():
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1", passive=True)
    b = lab.add("2.2.2.2", "10.0.0.2")
    lab.start(); lab.run(60)
    assert states(a) == {} and a.interfaces["eth0"].stats["tx"] == 0
    lsa = next(x for x in a.get_lsdb(ls_type=1))
    assert [l["type"] for l in lsa["links"]] == ["stub"]


def test_broadcast_dr_election_and_adjacency_only_with_dr_bdr():
    """A (priority 0, our speaker) next to a DR-eligible peer: the peer is elected DR
    and A becomes fully adjacent with it (10.4)."""
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1", net=NET_BROADCAST, plen=24)
    dr = lab.add("2.2.2.2", "10.0.0.2", net=NET_BROADCAST, plen=24, eligible=True)
    lab.start(); lab.run(60)
    ia = a.interfaces["eth0"]
    assert ia.state == IF_DR_OTHER and ia.dr == "10.0.0.2"
    assert dr.interfaces["eth0"].state == IF_DR
    assert states(a) == {"2.2.2.2": "Full"} and states(dr) == {"1.1.1.1": "Full"}
    assert len(a.lsdb.entries) == len(dr.lsdb.entries) == 2
    lsa = next(x for x in a.get_lsdb(ls_type=1, adv_router="1.1.1.1"))
    assert [l["type"] for l in lsa["links"]] == ["transit"] and lsa["links"][0]["id"] == "10.0.0.2"


def test_broadcast_mask_mismatch_rejected():
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1", net=NET_BROADCAST, plen=24)
    b = lab.add("2.2.2.2", "10.0.0.2", net=NET_BROADCAST, plen=25, eligible=True)
    lab.start(); lab.run(30)
    assert states(a) == {}

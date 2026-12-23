"""Route calculation (RFC 2328 section 16) on hand-built LSDBs. No sockets."""
from ospfv2.constants import *
from ospfv2.lsa import *
from ospfv2.spf import compute_routes


def rl(rid, links):
    return build_router_lsa(rid, INITIAL_SEQ, 0, links)


def net_lsa(dr_ip, adv, mask, routers):
    body = ip2b(mask) + b"".join(ip2b(r) for r in routers)
    return finalize_lsa(LSAHeader(0, OPT_E, LS_NETWORK, dr_ip, adv, INITIAL_SEQ, 0, 0), body)


IFN = lambda a: "eth0"


def test_p2p_chain_costs_and_next_hops():
    lsas = [
        rl("1.1.1.1", [("2.2.2.2", "10.0.12.1", LINK_P2P, 10), ("10.0.12.0", "255.255.255.252", LINK_STUB, 10)]),
        rl("2.2.2.2", [("1.1.1.1", "10.0.12.2", LINK_P2P, 10), ("3.3.3.3", "10.0.23.1", LINK_P2P, 5),
                        ("10.0.12.0", "255.255.255.252", LINK_STUB, 10), ("10.0.23.0", "255.255.255.252", LINK_STUB, 5)]),
        rl("3.3.3.3", [("2.2.2.2", "10.0.23.2", LINK_P2P, 5), ("3.3.3.3", "255.255.255.255", LINK_STUB, 0)]),
    ]
    routes = {r["prefix"]: r for r in compute_routes(lsas, "1.1.1.1", IFN)}
    assert routes["3.3.3.3/32"]["cost"] == 15
    assert routes["3.3.3.3/32"]["next_hops"] == [{"ip": "10.0.12.2", "interface": "eth0"}]
    assert routes["10.0.23.0/30"]["cost"] == 15


def test_one_way_link_is_ignored():
    lsas = [rl("1.1.1.1", [("2.2.2.2", "10.0.12.1", LINK_P2P, 10)]),
            rl("2.2.2.2", [("3.3.3.3", "10.0.23.1", LINK_P2P, 5)]),
            rl("3.3.3.3", [("3.3.3.3", "255.255.255.255", LINK_STUB, 0)])]
    assert compute_routes(lsas, "1.1.1.1", IFN) == []


def test_transit_network_and_equal_cost_paths():
    lsas = [
        rl("1.1.1.1", [("10.0.0.2", "10.0.0.1", LINK_TRANSIT, 10)]),
        rl("2.2.2.2", [("10.0.0.2", "10.0.0.2", LINK_TRANSIT, 10), ("9.9.9.0", "255.255.255.0", LINK_STUB, 1)]),
        rl("3.3.3.3", [("10.0.0.2", "10.0.0.3", LINK_TRANSIT, 10), ("9.9.9.0", "255.255.255.0", LINK_STUB, 1)]),
        net_lsa("10.0.0.2", "2.2.2.2", "255.255.255.0", ["1.1.1.1", "2.2.2.2", "3.3.3.3"]),
    ]
    routes = {r["prefix"]: r for r in compute_routes(lsas, "1.1.1.1", IFN)}
    assert routes["10.0.0.0/24"]["cost"] == 10 and routes["10.0.0.0/24"]["connected"]
    assert routes["9.9.9.0/24"]["cost"] == 11
    assert {h["ip"] for h in routes["9.9.9.0/24"]["next_hops"]} == {"10.0.0.2", "10.0.0.3"}


def test_inter_area_and_external_routes():
    lsas = [rl("1.1.1.1", [("2.2.2.2", "10.0.12.1", LINK_P2P, 10)]),
            rl("2.2.2.2", [("1.1.1.1", "10.0.12.2", LINK_P2P, 10)]),
            build_summary_or_external(LS_SUMMARY_NET, "172.16.0.0", "2.2.2.2", INITIAL_SEQ, "255.255.0.0", 7),
            build_summary_or_external(LS_AS_EXTERNAL, "203.0.113.0", "2.2.2.2", INITIAL_SEQ, "255.255.255.0", 100, e2=True),
            build_summary_or_external(LS_AS_EXTERNAL, "198.51.100.0", "2.2.2.2", INITIAL_SEQ, "255.255.255.0", 100, e2=False),
            build_summary_or_external(LS_AS_EXTERNAL, "192.0.2.0", "2.2.2.2", INITIAL_SEQ, "255.255.255.0", LS_INFINITY)]
    routes = {r["prefix"]: r for r in compute_routes(lsas, "1.1.1.1", IFN)}
    assert routes["172.16.0.0/16"]["type"] == "inter-area" and routes["172.16.0.0/16"]["cost"] == 17
    assert routes["203.0.113.0/24"]["type"] == "external-2" and routes["203.0.113.0/24"]["cost"] == 100
    assert routes["198.51.100.0/24"]["type"] == "external-1" and routes["198.51.100.0/24"]["cost"] == 110
    assert "192.0.2.0/24" not in routes

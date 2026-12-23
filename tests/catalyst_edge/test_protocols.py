import protocols as p


BGP = """Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd
172.31.254.3    4        65100      12      14        5    0    0 00:05:01        2
172.31.254.2    4        65001       0       0        1    0    0 never    Idle
"""
OSPF = """Neighbor ID     Pri   State           Dead Time   Address         Interface
10.255.100.1      1   FULL/DR         00:00:33    172.31.254.3    Vlan3999
"""
ISIS = """Tag LAB:
System Id      Type Interface     IP Address      State Holdtime Circuit Id
frr-lab        L2   Vl3999        172.31.254.3    UP    27       0000.0000.0001.01
"""
EIGRP = """EIGRP-IPv4 VR(LAB) Address-Family Neighbors for AS(100)
H   Address                 Interface              Hold Uptime   SRTT   RTO  Q  Seq
                                                   (sec)         (ms)       Cnt Num
0   172.31.254.3            Vl3999                   13 00:02:10    1  100  0  5
"""


def test_parsers():
    b = p.parse_bgp(BGP)
    assert [(n["id"], n["up"]) for n in b] == [("172.31.254.3", True), ("172.31.254.2", False)] and b[1]["state"] == "Idle"
    assert p.parse_ospf(OSPF)[0]["up"] and p.parse_ospf(OSPF)[0]["id"] == "10.255.100.1"
    assert p.parse_isis(ISIS)[0]["up"] and p.parse_isis(ISIS)[0]["id"] == "frr-lab"
    assert p.parse_eigrp(EIGRP)[0]["id"] == "172.31.254.3"


def test_cards_only_for_configured_protocols():
    answers = {"show running-config | include ^router (bgp|ospf|isis|eigrp)": "router ospf 1\nrouter bgp 65010\n",
               "show ip ospf neighbor": OSPF, "show ip bgp summary": BGP}
    w = p.ProtocolWatch(lambda c: answers[c], ttl=0)
    s = w.snapshot()
    assert set(s) == {"ospf", "bgp"} and s["bgp"]["up"] == 1 and s["bgp"]["total"] == 2 and s["ospf"]["up"] == 1


def test_a_failed_read_is_an_error_not_an_empty_list():
    def boom(c): raise RuntimeError("ssh down")
    assert "_error" in p.ProtocolWatch(boom, ttl=0).snapshot()

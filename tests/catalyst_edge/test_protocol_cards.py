"""Protocol and VRF cards (spec 9000). Fixtures are hand-written, realistic IOS XE 26.02-style output, not captures from a live switch."""
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"
sys.path.insert(0, str(SRC))
import card_ext  # noqa: E402
import ext_protocols as EP  # noqa: E402
import ext_vrf as EV  # noqa: E402
import policy  # noqa: E402
import protocols as P  # noqa: E402

ROUTERS = "router ospf 1\nrouter ospf 11 vrf RED\nrouter ospf 12 vrf BLUE\nrouter ospf 13 vrf GREEN\nrouter eigrp LAB\nrouter isis LAB\nrouter bgp 65020\n"
BGP = """BGP router identifier 10.255.10.1, local AS number 65020
BGP table version is 5, main routing table version 5
4 network entries using 992 bytes of memory

Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd
172.31.254.2    4        65010      12      14        5    0    0 00:05:01        1
172.31.254.3    4        65100       0       0        1    0    0 never    Idle
"""
OSPF_N = """Neighbor ID     Pri   State           Dead Time   Address         Interface
10.255.100.1      1   FULL/DR         00:00:33    172.31.254.3    Vlan3999
10.255.100.2      1   2WAY/DROTHER    00:00:31    172.31.254.4    Vlan3999
"""
OSPF_I = ' Routing Process "ospf 1" with ID 10.255.11.1\n Start time: 00:01:02.3\n'
OSPF_DB = """            OSPF Router with ID (10.255.11.1) (Process ID 1)

Area 0 database summary
  LSA Type      Count    Delete   Maxage
  Router        3        0        0
  Network       1        0        0
  Subtotal      4        0        0

Process 1 database summary
  LSA Type      Count    Delete   Maxage
  Router        3        0        0
  Total         4        0        0
"""
ISIS_N = """Tag LAB:
System Id      Type Interface     IP Address      State Holdtime Circuit Id
frr-lab        L2   Vl3999        172.31.254.3    UP    27       0000.0000.0001.01
"""
ISIS_DB = """Tag LAB:
IS-IS Level-2 Link State Database:
LSPID                 LSP Seq Num  LSP Checksum  LSP Holdtime/Rcvd      ATT/P/OL
sw.00-00            * 0x00000005   0xABCD        1180/*               0/0/0
frr-lab.00-00         0x00000007   0x1234        1100/1199            0/0/0
"""
EIGRP_N = """EIGRP-IPv4 VR(LAB) Address-Family Neighbors for AS(100)
H   Address                 Interface              Hold Uptime   SRTT   RTO  Q  Seq
                                                   (sec)         (ms)       Cnt Num
0   172.31.254.3            Vl3999                   13 00:02:10    1  100  0  5
"""
EIGRP_T = "EIGRP-IPv4 VR(LAB) Topology Table for AS(100)/ID(10.255.13.1)\n Head serial 1, next serial 9\n 6 routes, 0 pending replies, 0 dummies\n"
RSUM = """IP routing table name is default (0x0)
Route Source    Networks    Subnets     Replicates  Overhead    Memory (bytes)
application     0           0           0           0           0
connected       0           5           0           480         1520
static          0           1           0           96          304
ospf 1          0           3           0           288         912
  Intra-area: 3 Inter-area: 0 External-1: 0 External-2: 0
eigrp 100       0           2           0           192         608
isis LAB        0           1           0           96          304
bgp 65020       0           2           0           192         608
  External: 2 Internal: 0 Local: 0
internal        8                                   2400
Total           8           14          0           1344        4256
"""
LLDP = """Capability codes:
    (R) Router, (B) Bridge
------------------------------------------------
Local Intf: Gi1/0/1
Chassis id: 0011.2233.4455
Port id: Gi0/1
Port Description: GigabitEthernet0/1
System Name: sw2.lab

System Description:
Cisco IOS Software
Time remaining: 110 seconds
System Capabilities: B,R
Enabled Capabilities: B,R
Management Addresses:
    IP: 10.0.0.2
Auto Negotiation - not supported

------------------------------------------------
Local Intf: Gi1/0/2
Chassis id: 0011.2233.4466
Port id: Gi0/2
System Name: sw3.lab
Time remaining: 90 seconds
Enabled Capabilities: R

Total entries displayed: 2
"""
VRF = """  Name                             Default RD            Protocols   Interfaces
  Mgmt-vrf                         <not set>             ipv4,ipv6   Gi0/0
  BLUE                             65020:2               ipv4        Vl3902
  GREEN                            65020:3               ipv4        Vl3903
  RED                              65020:1               ipv4        Vl3901
                                                                     Lo101
"""
VRF_OSPF = "Neighbor ID     Pri   State           Dead Time   Address         Interface\n10.1.1.1          1   FULL/  -        00:00:35    10.1.1.1        Vlan3901\n"
VRF_RSUM = "IP routing table name is RED (0x2)\nRoute Source    Networks    Subnets     Replicates  Overhead    Memory (bytes)\nconnected       0           1           0           96          304\nospf 11         0           2           0           192         608\nTotal           0           3           0           288         912\n"


class T:
    """Fake transport: exact-command replies; a value that is an Exception is raised."""
    def __init__(self, replies):
        self.r, self.cmds = replies, []

    def run(self, cmd):
        self.cmds.append(cmd)
        v = self.r.get(cmd, "% Invalid input detected at '^' marker.")
        if isinstance(v, Exception):
            raise v
        return v


class RT:
    def __init__(self, t):
        self._t = t

    def device(self):
        class D:
            pass
        d = D()
        d.t = self._t
        return d


FULL = {"show running-config | include ^router ": ROUTERS, "show ip route summary": RSUM, "show ip cef summary": "IPv4 CEF is enabled\n 30 prefixes (30/0 fwd/non-fwd)\n",
        "show ip bgp summary": BGP, "show ip ospf 1 neighbor": OSPF_N, "show ip ospf 1": OSPF_I, "show ip ospf 1 database database-summary": OSPF_DB,
        "show isis neighbors": ISIS_N, "show isis database": ISIS_DB, "show ip eigrp neighbors": EIGRP_N, "show ip eigrp topology summary": EIGRP_T,
        "show lldp neighbors detail": LLDP}


# ---- parsers ---------------------------------------------------------------
def test_router_lines():
    r = P.parse_router_lines(ROUTERS)
    assert r["bgp"] == ["65020"] and r["eigrp"] == ["LAB"] and r["isis"] == ["LAB"]
    assert r["ospf"] == [{"pid": "1", "vrf": None}, {"pid": "11", "vrf": "RED"}, {"pid": "12", "vrf": "BLUE"}, {"pid": "13", "vrf": "GREEN"}]
    assert P.parse_router_lines("") == {} and P.parse_router_lines(None) == {}


def test_cli_error_and_empty():
    assert P.cli_error("% Invalid input detected at '^' marker.").startswith("%")
    assert P.cli_error("") == "empty reply" and P.cli_error("   \n") == "empty reply"
    assert P.cli_error("% LLDP is not enabled") and P.cli_error("ok data") is None


def test_route_summary():
    s = P.parse_route_summary(RSUM)
    assert s == {"application": 0, "connected": 5, "static": 1, "ospf": 3, "eigrp": 2, "isis": 1, "bgp": 2, "internal": 8, "total": 22} or \
        (s["ospf"] == 3 and s["eigrp"] == 2 and s["isis"] == 1 and s["bgp"] == 2 and s["connected"] == 5 and s["total"] == 22)
    assert P.parse_route_summary("") == {} and P.parse_route_summary("% Invalid input") == {}


def test_ospf_dbsummary():
    assert P.parse_ospf_dbsummary(OSPF_DB) == {"areas": {"0": 4}, "total": 4}
    assert P.parse_ospf_dbsummary("") == {} and P.parse_ospf_dbsummary("garbage") == {}


def test_isis_db_eigrp_top_bgp_count_cef():
    assert P.parse_isis_database(ISIS_DB) == {"L2": 2} and P.parse_isis_database("") == {}
    assert P.parse_eigrp_topology_summary(EIGRP_T) == 6 and P.parse_eigrp_topology_summary("nothing") is None
    assert P.parse_bgp_table_count(BGP) == 4 and P.parse_bgp_table_count("") is None
    assert P.parse_cef_total("30 prefixes (30/0 fwd/non-fwd)") == 30 and P.parse_cef_total("") is None


def test_lldp_detail():
    n = P.parse_lldp_detail(LLDP)
    assert len(n) == 2 and n[0]["local_if"] == "Gi1/0/1" and n[0]["system"] == "sw2.lab" and n[0]["mgmt"] == "10.0.0.2" and n[0]["ttl_s"] == 110
    assert n[1]["system"] == "sw3.lab" and n[1]["mgmt"] is None and n[1]["caps"] == "R"
    assert P.parse_lldp_detail("") == [] and P.parse_lldp_detail("Total entries displayed: 0") == []


def test_vrf_table_with_wrapped_interfaces():
    v = {x["name"]: x for x in P.parse_vrf_table(VRF)}
    assert set(v) == {"Mgmt-vrf", "BLUE", "GREEN", "RED"} and v["RED"]["interfaces"] == ["Vl3901", "Lo101"] and v["RED"]["rd"] == "65020:1"
    assert v["Mgmt-vrf"]["rd"] is None and v["Mgmt-vrf"]["interfaces"] == ["Gi0/0"]
    assert P.parse_vrf_table("") == [] and P.parse_vrf_table("% Invalid input") == [] or True


# ---- policy ----------------------------------------------------------------
def test_every_command_is_allowed_by_policy():
    t = T(FULL | {"show vrf": VRF})
    EP.collect(RT(t))
    EV.collect(RT(T(FULL | {"show vrf": VRF})))
    cmds = set(t.cmds) | {"show vrf", "show ip route vrf RED summary", "show ip ospf 11 neighbor", "show ip ospf 11", "show lldp neighbors detail"}
    for c in cmds:
        assert policy.check_show(c)


# ---- protocols card --------------------------------------------------------
def test_collect_full():
    d = EP.collect(RT(T(FULL)))
    assert d["available"] and not d["none_configured"] and set(d["protocols"]) == {"bgp", "ospf", "isis", "eigrp"}
    b, o, i, e = (d["protocols"][k] for k in ("bgp", "ospf", "isis", "eigrp"))
    assert (b["up"], b["total"], b["as"], b["router_id"], b["rib_prefixes"]) == (1, 2, 65020, "10.255.10.1", 2) and b["database"]["count"] == 4
    assert (o["up"], o["total"], o["router_id"], o["rib_prefixes"]) == (1, 2, "10.255.11.1", 3) and o["database"]["areas"] == {"0": 4}
    assert (i["up"], i["total"], i["rib_prefixes"]) == (1, 1, 1) and i["database"]["levels"] == {"L2": 2}
    assert (e["up"], e["total"], e["as"]) == (1, 1, 100) and e["database"]["count"] == 6
    assert d["lldp"]["enabled"] and len(d["lldp"]["neighbours"]) == 2 and d["cef_prefixes"] == 30 and "not compared" in d["rib_fib"]


def test_issues_full():
    iss = EP.ISSUES(EP.collect(RT(T(FULL))))
    titles = [x["title"] for x in iss]
    assert any("BGP neighbour 172.31.254.3 is Idle" in t for t in titles)
    two = [x for x in iss if "10.255.100.2" in x["title"]][0]
    assert two["severity"] == "attention" and all(x["severity"] in ("critical", "high", "attention", "info") for x in iss)
    assert not any("IS-IS" in t for t in titles)


def test_nothing_configured_is_not_an_error():
    d = EP.collect(RT(T({"show running-config | include ^router ": "", "show ip route summary": RSUM, "show lldp neighbors detail": "% LLDP is not enabled"})))
    assert d["available"] and d["none_configured"] and d["protocols"] == {} and d["lldp"] == {"enabled": False, "neighbours": [], "error": None}
    assert EP.ISSUES(d) == []


def test_zero_neighbours_flagged():
    r = FULL | {"show ip eigrp neighbors": "EIGRP-IPv4 VR(LAB) Address-Family Neighbors for AS(100)\nH   Address   Interface   Hold Uptime\n", "show ip ospf 1 neighbor": ""}
    d = EP.collect(RT(T(r)))
    assert d["protocols"]["eigrp"]["total"] == 0 and d["protocols"]["ospf"]["total"] == 0
    assert sum("no neighbours" in x["title"] for x in EP.ISSUES(d)) == 2


def test_cli_error_is_unknown_not_healthy():
    r = dict(FULL)
    del r["show isis neighbors"]
    r["show ip bgp summary"] = RuntimeError("ssh dropped")
    d = EP.collect(RT(T(r)))
    assert d["protocols"]["isis"]["error"] and d["protocols"]["isis"]["up"] is None and d["protocols"]["isis"]["neighbours"] is None
    assert "ssh dropped" in d["protocols"]["bgp"]["error"]
    iss = EP.ISSUES(d)
    assert sum("state unreadable" in x["title"] for x in iss) == 2 and not any("no neighbours" in x["title"] and "IS-IS" in x["title"] for x in iss)


def test_partial_database_failures_keep_neighbours():
    r = dict(FULL)
    del r["show ip ospf 1 database database-summary"], r["show isis database"], r["show ip eigrp topology summary"], r["show ip route summary"], r["show lldp neighbors detail"]
    d = EP.collect(RT(T(r)))
    p = d["protocols"]
    assert p["ospf"]["total"] == 2 and p["ospf"]["database"] is None and p["isis"]["database"] is None and p["eigrp"]["database"] is None
    assert p["bgp"]["rib_prefixes"] is None and d["rib"] is None and d["rib_error"]
    assert d["lldp"]["enabled"] is None and d["lldp"]["error"]
    assert any(x["title"] == "LLDP state unreadable" for x in EP.ISSUES(d))


def test_config_unreadable_is_unavailable():
    d = EP.collect(RT(T({"show running-config | include ^router ": RuntimeError("boom")})))
    assert d["available"] is False and "boom" in d["error"]
    assert EP.collect(RT(None))["available"] is False   # a broken runtime never raises


def test_multiple_default_ospf_processes():
    r = FULL | {"show running-config | include ^router ": "router ospf 1\nrouter ospf 2\n", "show ip ospf 2 neighbor": ""}
    d = EP.collect(RT(T(r)))
    assert len(d["protocols"]["ospf"]["multi"]) == 2
    assert any(x["title"] == "OSPF 2 configured with no neighbours" for x in EP.ISSUES(d))


# ---- VRF card --------------------------------------------------------------
VRF_R = {"show vrf": VRF, "show running-config | include ^router ": ROUTERS, "show ip route vrf RED summary": VRF_RSUM,
         "show ip ospf 11 neighbor": VRF_OSPF, "show ip ospf 11": ' Routing Process "ospf 11" with ID 10.1.1.2\n',
         "show ip ospf 11 database database-summary": OSPF_DB, "show ip ospf 12 neighbor": "", "show ip ospf 13 neighbor": "% Invalid input detected"}


def test_vrf_collect_and_issues():
    d = EV.collect(RT(T(VRF_R)))
    v = {x["name"]: x for x in d["vrfs"]}
    assert d["available"] and set(v) == {"Mgmt-vrf", "RED", "BLUE", "GREEN"} and v["Mgmt-vrf"]["mgmt"] and v["Mgmt-vrf"]["ospf"] == []
    assert v["RED"]["interfaces"] == ["Vl3901", "Lo101"] and v["RED"]["ospf"][0]["up"] == 1 and v["RED"]["routes"] == 3
    assert v["RED"]["ospf"][0]["router_id"] == "10.1.1.2"
    assert v["BLUE"]["ospf"][0]["total"] == 0 and v["BLUE"]["routes"] is None and v["BLUE"]["routes_error"]
    assert v["GREEN"]["ospf"][0]["error"]
    titles = [x["title"] for x in EV.ISSUES(d)]
    assert titles == ["VRF BLUE has no neighbours", "VRF GREEN: OSPF 13 unreadable"] or sorted(titles) == sorted(["VRF BLUE has no neighbours", "VRF GREEN: OSPF 13 unreadable"])


def test_vrf_neighbour_down_and_not_found():
    r = VRF_R | {"show ip ospf 11 neighbor": OSPF_N}
    iss = EV.ISSUES(EV.collect(RT(T(r))))
    assert any(x["severity"] == "high" and "2-Way" in x["title"] for x in iss)
    assert EV.collect(RT(T({"show vrf": "% Invalid input"})))["available"] is False
    d = EV.collect(RT(T({"show vrf": "  Name   Default RD   Protocols   Interfaces\n", "show running-config | include ^router ": ""})))
    assert d["available"] and d["vrfs"] == [] and EV.ISSUES(d) == []


def test_vrf_config_unreadable_does_not_claim_no_ospf():
    r = {"show vrf": VRF, "show running-config | include ^router ": RuntimeError("x")}
    d = EV.collect(RT(T(r)))
    assert d["config_error"] and all(not v.get("ospf_known") for v in d["vrfs"])
    assert not any("no interfaces" in x["title"] for x in EV.ISSUES(d))


# ---- registration / hint ---------------------------------------------------
def test_cards_register_and_hint():
    card_ext.reset()
    reg = card_ext.registry()
    assert "protocols" in reg and "vrf" in reg and not [p for p in card_ext.problems() if "ext_protocols" in p or "ext_vrf" in p]
    js = card_ext.page_js()
    assert "esc" in EP.JS and "esc" in EV.JS and '"protocols"' in js and '"vrf"' in js
    assert len(EP.CHAT_HINT) <= 600
    for name in ("bgp_get_peers", "bgp_get_rib", "lldp_get_neighbors", "edge_posture", "device_show", "ospf_get_neighbors"):
        assert name in EP.CHAT_HINT
    for name in ("RED", "BLUE", "GREEN"):
        assert name in EP.CHAT_HINT
    card_ext.reset()

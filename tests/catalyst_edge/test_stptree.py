"""Spec 9000 STP tree card. Parsers and the card run against REAL captured output from the lab C9300-48T (fixtures_cards/, IOS XE 26.02.01, MACs/serials scrubbed).
That switch is a leaf with ONE spanning-tree port per VLAN, so every multi-switch shape below (blocked alternate port, shared segment, learning, guards,
several roots) is SYNTHETIC and marked so: it follows the documented IOS XE layout and exercises the same code paths."""
import pytest

from cardfake import FakeRT, fixture
import cardkit
import card_ext
import devparse as D
import ext_stptree as E


@pytest.fixture(autouse=True)
def fresh():
    cardkit.RETRY_PAUSE_S = 0
    cardkit.reset_cache()
    E.reset()
    yield


def clean(name):
    return cardkit.clean(fixture(name))


# ------------------------------------------------------------------ REAL output
def test_real_vlan1_port_table_and_detail():
    v = D.parse_stp_vlan(clean("show_spanning_tree_vlan_1"))
    assert v["exists"] and v["instance"] == "VLAN0001" and v["protocol"] == "rstp"
    assert v["root"]["priority"] == 4255 and v["root"]["cost"] == 20003 and v["root"]["port"] == "GigabitEthernet1/0/1" and not v["root"]["is_root"]
    assert v["bridge"]["priority"] == 32769 and v["bridge"]["base_priority"] == 32768 and v["bridge"]["sysid"] == 1
    assert [(p["port"], p["role"], p["state"], p["cost"], p["prio"], p["p2p"]) for p in v["ports"]] == [("Gi1/0/1", "root", "forwarding", 20000, 128, True)]
    d = D.parse_stp_vlan_detail(clean("show_spanning_tree_vlan_1_detail"))
    assert d["exists"] and not d["we_are_root"] and d["root_port"] == "GigabitEthernet1/0/1" and d["root_cost"] == 20003
    assert d["tc_count"] == 2 and d["tc_age_s"] == 22 * 3600 + 23 * 60 + 10 and d["tc_from"] == "GigabitEthernet1/0/1"
    p = d["ports"][0]
    assert p["role"] == "root" and p["state"] == "forwarding" and p["designated_cost"] == 3 and p["designated_bridge"]["priority"] == 32927
    assert p["bpdu_received"] == 40297 and not p["bpdu_guard"] and not p["root_guard"]


def test_real_vlan3999_is_rooted_here():
    v = D.parse_stp_vlan(clean("show_spanning_tree_vlan_3999"))
    assert v["root"]["is_root"] and v["root"]["priority"] == 36767 and v["ports"][0]["role"] == "designated" and v["ports"][0]["port"] == "Ap1/0/1"
    d = D.parse_stp_vlan_detail(clean("show_spanning_tree_vlan_3999_detail"))
    assert d["we_are_root"] and d["root_port"] == "" and d["ports"][0]["role"] == "designated"


def test_real_vlan_without_stp_is_not_an_error():
    assert D.parse_stp_vlan(clean("show_spanning_tree_vlan_100")) == {"exists": False, "ports": []}
    assert D.parse_stp_vlan_detail(clean("show_spanning_tree_vlan_100_detail"))["exists"] is False
    assert D.parse_stp_vlan("") is None and D.parse_stp_vlan("% Invalid input detected at '^' marker.") is None
    assert D.parse_stp_vlan_detail(None) is None


def test_real_vlan_names():
    n = D.parse_vlan_names(clean("show_vlan_brief"))
    assert n[1] == "default" and n[3999] == "netclaw-edge-link" and n[100] == "sandboxtest" and 99 in n
    assert D.parse_vlan_names("") is None


def test_real_card_default_vlan_and_neighbours():
    d = E.collect(FakeRT())
    assert d["available"] and d["mode"] == "rapid-pvst" and d["vlan"] == 1 and d["scope"].startswith("This is this switch's view")
    ids = {v["id"]: v for v in d["vlans"]}
    assert ids[1]["stp"] and ids[3999]["stp"] and not ids[100]["stp"] and 1002 not in ids
    t = d["tree"]
    assert not t["we_are_root"] and t["root"]["address"] == "0000.5e00.0002" and t["root"]["base_priority"] == 4096
    p = t["ports"][0]
    assert p["port"] == "GigabitEthernet1/0/1" and p["role"] == "root" and p["neighbour"]["name"] == "usw1-leaf02-2" and p["neighbour"]["port"] == "Ethernet1/45" and p["neighbour"]["via"] == "CDP"
    assert t["upstream"]["is_root"] is False and t["upstream"]["path_cost_to_root"] == 3 and t["upstream"]["name"] == "usw1-leaf02-2"
    assert "root bridge is 0000.5e00.0002" in d["sentence"] and "cannot see" in d["sentence"]
    assert "root port" in p["why"] or "root" in p["why"]
    assert not [f for f in d["findings"] if f["severity"] in ("warning", "critical")]


def test_real_card_vlan3999_root_here_with_lldp_neighbours():
    d = E.collect_with(FakeRT(), {"vlan": 3999})
    t = d["tree"]
    assert d["vlan"] == 3999 and t["we_are_root"] and "IS the root" in d["sentence"]
    p = t["ports"][0]
    assert p["role"] == "designated" and {n["name"] for n in p["neighbours"]} == {"frr-isis", "frr-ospf", "netclaw-edge"} and all(n["via"] == "LLDP" for n in p["neighbours"])
    assert not any(f["severity"] == "warning" and "other switches" in f["text"] for f in t["findings"]), "FRR routers/stations are not switches"


def test_real_card_vlan_without_stp_says_so():
    d = E.collect_with(FakeRT(), {"vlan": 100})
    assert d["available"] and d["tree"]["exists"] is False and "not running for VLAN 100" in d["sentence"]


def test_only_the_requested_vlan_is_read_and_sessions_are_few():
    rt = FakeRT()
    E.collect_with(rt, {"vlan": 3999})
    assert sorted(rt.calls) == sorted(["show spanning-tree summary", "show vlan brief", "show cdp neighbors detail", "show lldp neighbors detail",
                                       "show spanning-tree vlan 3999", "show spanning-tree vlan 3999 detail"])
    n = len(rt.calls)
    E.collect_with(rt, {"vlan": 3999})
    assert len(rt.calls) == n, "a second read inside the TTL is served from the cache"
    E.collect_with(rt, {"vlan": 1})
    assert len(rt.calls) == n + 2, "another VLAN costs only its own two commands"


@pytest.mark.parametrize("bad", ["0", "4095", "-1", "1;reload", " 5", "5 ", "0x10", "1.5", "١٢", "99999", "abc", "", None, True, 3.5, [1], {"a": 1}])
def test_valid_vlan_rejects_everything_but_plain_1_to_4094(bad):
    assert E.valid_vlan(bad) is None


@pytest.mark.parametrize("ok,n", [("1", 1), ("4094", 4094), (7, 7), ("0100", 100)])
def test_valid_vlan_accepts(ok, n):
    assert E.valid_vlan(ok) == n


def test_bad_vlan_param_never_reaches_a_command():
    rt = FakeRT()
    d = E.collect_with(rt, {"vlan": "1;reload"})
    assert d["available"] is False and not any("reload" in c for c in rt.calls)


def test_card_ext_passes_params_only_to_collect_with():
    rt = FakeRT()
    out = card_ext.collect(rt, "stptree", {"vlan": 3999})
    assert out["vlan"] == 3999
    assert card_ext.collect(rt, "stp", {"vlan": 3999})["available"] in (True, False)   # a card without collect_with ignores the params


def test_card_is_registered_and_commands_are_policy_clean():
    import policy
    reg = card_ext.registry()
    assert "stptree" in reg and "stptree" not in card_ext.problems()
    for c in ("show spanning-tree vlan 4094", "show spanning-tree vlan 1 detail", "show vlan brief", "show lldp neighbors detail"):
        policy.check_show(c)


def test_unreadable_switch_is_unavailable_not_healthy():
    rt = FakeRT({c: RuntimeError("down") for c in ("show spanning-tree summary", "show vlan brief", "show cdp neighbors detail", "show lldp neighbors detail")})
    assert E.collect(rt)["available"] is False


def test_stp_not_running():
    rt = FakeRT({"show spanning-tree summary": "No spanning tree instance exists."})
    d = E.collect(rt)
    assert d["available"] and d["running"] is False and "not running" in d["sentence"]


# ------------------------------------------------------------------ SYNTHETIC multi-switch shapes (documented layout, not captured)
SYN_TABLE = """
VLAN0010
  Spanning tree enabled protocol rstp
  Root ID    Priority    32778
             Address     0000.5e00.00aa
             Cost        4
             Port        1 (GigabitEthernet1/0/1)
             Hello Time   2 sec  Max Age 20 sec  Forward Delay 15 sec

  Bridge ID  Priority    32778  (priority 32768 sys-id-ext 10)
             Address     0000.5e00.00bb
             Hello Time   2 sec  Max Age 20 sec  Forward Delay 15 sec
             Aging Time  300 sec

Interface           Role Sts Cost      Prio.Nbr Type
------------------- ---- --- --------- -------- --------------------------------
Gi1/0/1             Root FWD 4         128.1    P2p
Gi1/0/2             Altn BLK 4         128.2    P2p
Gi1/0/10            Desg FWD 19        128.10   P2p Edge
Gi1/0/11            Desg LRN 19        128.11   P2p
Gi1/0/12            Desg FWD 19        128.12   Shr
"""
SYN_DETAIL = """
 VLAN0010 is executing the rstp compatible Spanning Tree protocol
  Bridge Identifier has priority 32768, sysid 10, address 0000.5e00.00bb
  Configured hello time 2, max age 20, forward delay 15, transmit hold-count 6
  Current root has priority 32778, address 0000.5e00.00aa
  Root port is 1 (GigabitEthernet1/0/1), cost of root path is 4
  Topology change flag not set, detected flag not set
  Number of topology changes 7 last change occurred 00:01:10 ago
          from GigabitEthernet1/0/11

 Port 1 (GigabitEthernet1/0/1) of VLAN0010 is root forwarding
   Port path cost 4, Port priority 128, Port Identifier 128.1.
   Designated root has priority 32778, address 0000.5e00.00aa
   Designated bridge has priority 32778, address 0000.5e00.00aa
   Designated port id is 128.5, designated path cost 0
   Link type is point-to-point by default
   BPDU: sent 5, received 900

 Port 2 (GigabitEthernet1/0/2) of VLAN0010 is alternate blocking
   Port path cost 4, Port priority 128, Port Identifier 128.2.
   Designated root has priority 32778, address 0000.5e00.00aa
   Designated bridge has priority 32778, address 0000.5e00.00cc
   Designated port id is 128.7, designated path cost 0
   Link type is point-to-point by default
   BPDU: sent 1, received 880

 Port 10 (GigabitEthernet1/0/10) of VLAN0010 is designated forwarding
   Port path cost 19, Port priority 128, Port Identifier 128.10.
   The port is in the portfast edge mode by default
   Link type is point-to-point by default
   Bpdu guard is enabled
   BPDU: sent 100, received 0

 Port 11 (GigabitEthernet1/0/11) of VLAN0010 is designated learning
   Port path cost 19, Port priority 128, Port Identifier 128.11.
   Link type is point-to-point by default
   BPDU: sent 3, received 0

 Port 12 (GigabitEthernet1/0/12) of VLAN0010 is designated forwarding
   Port path cost 19, Port priority 128, Port Identifier 128.12.
   Root guard is enabled on the port
   Link type is shared by default
   BPDU: sent 3, received 0
"""
SYN_CDP = """-------------------------
Device ID: core-a.lab.local(SER1)
Entry address(es):
  IP address: 10.0.0.1
Platform: cisco WS-C9500,  Capabilities: Router Switch IGMP
Interface: GigabitEthernet1/0/1,  Port ID (outgoing port): TenGigabitEthernet1/0/5
Holdtime : 140 sec

-------------------------
Device ID: core-b.lab.local(SER2)
Entry address(es):
  IP address: 10.0.0.2
Platform: cisco WS-C9500,  Capabilities: Router Switch IGMP
Interface: GigabitEthernet1/0/2,  Port ID (outgoing port): TenGigabitEthernet1/0/5
Holdtime : 140 sec

Total cdp entries displayed : 2
"""
SYN_SUMMARY = "Switch is in rapid-pvst mode\nRoot bridge for: none\nName                   Blocking Listening Learning Forwarding STP Active\n---------------------- -------- --------- -------- ---------- ----------\nVLAN0010                     1         0        1          3          5\n"


def syn_rt(**extra):
    over = {"show spanning-tree summary": SYN_SUMMARY, "show spanning-tree vlan 10": "show spanning-tree vlan 10\n" + SYN_TABLE + "\ncat9300#",
            "show spanning-tree vlan 10 detail": "show spanning-tree vlan 10 detail\n" + SYN_DETAIL + "\ncat9300#", "show cdp neighbors detail": SYN_CDP}
    over.update(extra)
    return FakeRT(over)


def test_synthetic_roles_states_and_flags():
    t = D.parse_stp_vlan_detail(SYN_DETAIL)
    by = {p["port"]: p for p in t["ports"]}
    assert by["GigabitEthernet1/0/2"]["role"] == "alternate" and by["GigabitEthernet1/0/2"]["state"] == "blocking"
    assert by["GigabitEthernet1/0/10"]["edge"] and by["GigabitEthernet1/0/10"]["bpdu_guard"]
    assert by["GigabitEthernet1/0/11"]["state"] == "learning" and by["GigabitEthernet1/0/12"]["root_guard"] and by["GigabitEthernet1/0/12"]["link_type"] == "shared"
    tab = {p["port"]: p for p in D.parse_stp_vlan(SYN_TABLE)["ports"]}
    assert tab["Gi1/0/10"]["edge"] and tab["Gi1/0/12"]["shared"] and tab["Gi1/0/2"]["role"] == "alternate"


def test_synthetic_blocked_uplink_is_explained_and_flagged():
    d = E.collect_with(syn_rt(), {"vlan": 10})
    t = d["tree"]
    by = {p["short"]: p for p in t["ports"]}
    assert by["Gi1/0/2"]["state"] == "blocking" and by["Gi1/0/2"]["neighbour"]["name"] == "core-b"
    assert "blocking" in by["Gi1/0/2"]["why"] and "alternate" in by["Gi1/0/2"]["why"] and "take over" in by["Gi1/0/2"]["why"]
    assert by["Gi1/0/11"]["state"] == "learning" and "learning" in by["Gi1/0/11"]["why"]
    texts = [f["text"] for f in t["findings"]]
    assert any("Gi1/0/2 (toward core-b) is blocking" in x for x in texts)
    assert any("default priority" in x for x in texts), "root with priority 32768 base elected by MAC"
    assert any("changed topology in the last 5 minutes" in x or "within the hour" in x for x in texts) or t["tc"]["age_s"] == 70
    assert t["upstream"]["is_root"] and t["upstream"]["name"] == "core-a" and "root itself" in d["sentence"]
    assert t["counts"] == {"forwarding": 3, "blocking": 1, "total": 5}


def test_synthetic_topology_change_counter_rising_between_reads():
    rt = syn_rt()
    E.collect_with(rt, {"vlan": 10})
    cardkit.reset_cache()
    rt.over["show spanning-tree vlan 10 detail"] = "x\n" + SYN_DETAIL.replace("topology changes 7", "topology changes 9") + "\ncat9300#"
    d = E.collect_with(rt, {"vlan": 10})
    assert any("rising (7 to 9" in f["text"] for f in d["tree"]["findings"])


def test_synthetic_root_change_between_reads():
    rt = syn_rt()
    E.collect_with(rt, {"vlan": 10})
    cardkit.reset_cache()
    rt.over["show spanning-tree vlan 10"] = "x\n" + SYN_TABLE.replace("0000.5e00.00aa", "0000.5e00.0099") + "\ncat9300#"
    d = E.collect_with(rt, {"vlan": 10})
    assert any("root bridge for VLAN 10 changed" in f["text"] for f in d["tree"]["findings"])


def test_synthetic_no_root_visible_yet():
    t = E.build_tree(10, "x\nVLAN0010\n  Spanning tree enabled protocol rstp\n  Bridge ID  Priority    32778  (priority 32768 sys-id-ext 10)\n             Address     0000.5e00.00bb\n"
                         "\nInterface           Role Sts Cost      Prio.Nbr Type\n---- \nGi1/0/3             Desg LIS 19        128.3    P2p\n", None)
    assert t["exists"] and "not seeing a root bridge" in t["sentence"] and t["ports"][0]["state"] == "listening"


def test_one_command_unreadable_still_draws_with_a_note():
    d = E.collect_with(syn_rt(**{"show spanning-tree vlan 10 detail": RuntimeError("drop")}), {"vlan": 10})
    assert d["available"] and d["tree"]["unread"] == ["port detail"] and any("Could not read the port detail" in f["text"] for f in d["tree"]["findings"])


def test_stp_card_links_to_the_tree():
    import ext_stp
    assert "/edge/viz#c-stp" in ext_stp.JS and "Open the STP tree" in ext_stp.JS

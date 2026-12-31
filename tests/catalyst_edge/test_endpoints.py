"""Endpoint explorer logic (spec 9002): parsers on the real IOS XE 26.02 layouts (sanitised), VRF/VLAN-scoped joins, honest attachment verdicts,
moves vs disappearance, duplicate IPs, paging counts, escaping-safe input and the local answers. No device is touched."""
import endpoints as E

MAC_DYN = """          Mac Address Table
-------------------------------------------

Vlan    Mac Address       Type        Ports
----    -----------       --------    -----
   1    aaaa.0000.0001    DYNAMIC     Gi1/0/1
   1    aaaa.0000.0002    DYNAMIC     Gi1/0/1
  10    aaaa.0000.0010    DYNAMIC     Gi1/0/2
  10    aaaa.0000.0011    DYNAMIC     Po1
  20    aaaa.0000.0010    DYNAMIC     Gi1/0/3
  30    aaaa.0000.0030    DYNAMIC     Gi1/0/4
 All    0100.0ccc.cccc    STATIC      CPU
  10    aaaa.0000.00fe    STATIC      CPU
  10    aaaa.0000.0099    STATIC      Gi1/0/9
Total Mac Addresses for this criterion: 9
"""
ARP_DEFAULT = """Protocol  Address          Age (min)  Hardware Addr   Type   Interface
Internet  10.0.10.1               -   aaaa.0000.00fe  ARPA   Vlan10
Internet  10.0.10.20             12   aaaa.0000.0010  ARPA   Vlan10
Internet  10.0.10.21              3   aaaa.0000.0011  ARPA   Vlan10
Internet  10.0.10.99              0   Incomplete      ARPA
Internet  10.0.10.77              5   aaaa.0000.0099  ARPA   Vlan10
Internet  10.0.30.5               8   aaaa.0000.0abc  ARPA   Vlan30
Internet  10.0.10.50              2   0100.5e00.0001  ARPA   Vlan10
"""
ARP_RED = """Protocol  Address          Age (min)  Hardware Addr   Type   Interface
Internet  10.0.10.20             4   aaaa.0000.0010  ARPA   Vlan20
"""
ND = """IPv6 Address                              Age Link-layer Addr State Interface
2001:DB8:10::20                             0 aaaa.0000.0010  REACH Vl10
FE80::A8AA:FF:FE00:10                       1 aaaa.0000.0010  STALE Vl10
2001:DB8:10::99                             0 0000.0000.0000  INCMP Vl10
"""
PORTS = {"Gi1/0/1": {"status": "connected", "vlan": 1, "mode": "access", "macs": 2},
         "Gi1/0/2": {"status": "connected", "vlan": 10, "mode": "access", "macs": 1},
         "Gi1/0/3": {"status": "notconnect", "vlan": 20, "mode": "access", "macs": 1},
         "Gi1/0/4": {"status": "connected", "vlan": None, "mode": "trunk", "native": 1, "macs": 1},
         "Gi1/0/9": {"status": "connected", "vlan": 10, "mode": "access", "macs": 1}}
ETHERCHANNEL = """Group  Port-channel  Protocol    Ports
------+-------------+-----------+-----------------------------------------------
1      Po1(SU)         LACP        Gi1/0/5(P)  Gi1/0/6(P)
"""


def snap(mac=MAC_DYN, arp=ARP_DEFAULT, red=ARP_RED, nd=ND, mac_state=None, now=1000.0):
    mrows = E.parse_mac_table(mac)
    rows4 = E.parse_arp(arp, "default") + (E.parse_arp(red, "RED") if red else [])
    t = {"mac": E.table(mrows, sampled_at=now), "arp": E.table(rows4, sampled_at=now), "nd": E.table(E.parse_nd(nd, "default"), sampled_at=now)}
    if mac_state:
        t["mac"]["state"] = mac_state
    return {"tables": t, "ports": PORTS, "bundles": E.parse_etherchannel(ETHERCHANNEL),
            "neighbours": {"gigabitethernet1/0/4": {"device": "dist-sw", "protocol": "CDP"}}}


def built(**kw):
    s = snap(**kw)
    return s, E.build(s)


def ep(b, ip, vrf="default"):
    return next(e for e in b["endpoints"] if e["ip"] == ip and e["vrf"] == vrf)


# ---- parsing
def test_mac_formats_all_normalise_the_same():
    for f in ("aaaa.0000.0010", "AA-AA-00-00-00-10", "aa:aa:00:00:00:10", "aaaa00000010"):
        assert E.norm_mac(f) == "aaaa.0000.0010"
    assert E.norm_mac("aa:aa:00:00:00") is None and E.norm_mac("<script>") is None


def test_mac_table_parses_vlan_all_cpu_and_types():
    rows = E.parse_mac_table(MAC_DYN)
    assert len(rows) == 9
    assert next(r for r in rows if r["mac"] == "0100.0ccc.cccc") == {"vlan": None, "mac": "0100.0ccc.cccc", "type": "static", "port": "CPU", "ports": ["CPU"]}
    assert E.parse_mac_table("% Invalid input detected at '^' marker.") is None


def test_arp_self_incomplete_and_resolved():
    rows = {r["ip"]: r for r in E.parse_arp(ARP_DEFAULT)}
    assert rows["10.0.10.1"]["self"] and rows["10.0.10.1"]["age_min"] is None
    assert rows["10.0.10.99"]["state"] == "incomplete" and rows["10.0.10.99"]["mac"] is None
    assert rows["10.0.10.20"]["mac"] == "aaaa.0000.0010" and rows["10.0.10.20"]["age_min"] == 12


def test_nd_incomplete_and_link_local():
    rows = {r["ip"]: r for r in E.parse_nd(ND)}
    assert rows["2001:db8:10::99"]["state"] == "incomplete" and rows["2001:db8:10::99"]["mac"] is None
    assert rows["2001:db8:10::20"]["state"] == "reach"


def test_etherchannel_members_and_empty_summary():
    assert E.parse_etherchannel(ETHERCHANNEL)["Po1"]["members"] == [{"port": "Gi1/0/5", "flags": "P"}, {"port": "Gi1/0/6", "flags": "P"}]
    assert E.parse_etherchannel("Group  Port-channel  Protocol    Ports\n------+---\n\ncat9300#") == {}


# ---- joins: scope, kinds
def test_same_ip_in_two_vrfs_stays_two_endpoints():
    _, b = built()
    a, r = ep(b, "10.0.10.20"), ep(b, "10.0.10.20", "RED")
    assert a["vlan"] == 10 and r["vlan"] == 20 and a["ports"] == ["Gi1/0/2"] and r["ports"] == ["Gi1/0/3"]


def test_same_mac_in_two_vlans_not_merged():
    s, b = built()
    t = E.trace(s, b, mac="AA-AA-00-00-00-10")
    assert {c["vlan"] for c in t["chains"]} == {10, 20}
    assert {(c["vrf"], c["vlan"]) for c in t["chains"] if c["ip"] == "10.0.10.20"} == {("default", 10), ("RED", 20)}


def test_kinds_are_not_all_hosts():
    _, b = built()
    k = {e["ip"]: e["kind"] for e in b["endpoints"] if e["vrf"] == "default" and e["family"] == 4}
    assert k["10.0.10.1"] == "gateway" and k["10.0.10.99"] == "unresolved" and k["10.0.10.77"] == "static"
    assert k["10.0.30.5"] == "arp_only" and k["10.0.10.50"] == "multicast" and k["10.0.10.20"] == "host"
    assert b["counts"]["hosts"] == 3 and b["counts"]["unresolved"] == 2 or b["counts"]["unresolved"] >= 1


def test_cpu_mac_is_the_gateway_not_a_host():
    _, b = built(arp=ARP_DEFAULT.replace("10.0.10.1               -", "10.0.10.2              11"))
    assert ep(b, "10.0.10.2")["kind"] == "gateway"


def test_mac_rows_flag_l2_without_ip_and_never_call_cpu_a_host():
    _, b = built()
    kinds = {m["mac"]: m["kind"] for m in b["mac_rows"] if m["vlan"] in (1, 10, None)}
    assert kinds["0100.0ccc.cccc"] == "gateway" and kinds["aaaa.0000.0001"] == "host"
    assert b["counts"]["l2_without_ip"] >= 2


# ---- attachment verdicts
def test_access_direct_vs_shared_trunk_bundle():
    s, b = built()
    assert ep(b, "10.0.10.20")["attachment"]["verdict"] == "access_direct"
    assert ep(b, "10.0.10.21")["attachment"]["verdict"] == "behind_bundle"
    t = E.trace(s, b, mac="aaaa.0000.0001")
    assert t["chains"][0]["attachment"]["verdict"] == "access_shared"
    assert "physical attachment is not proven" in ep(b, "10.0.10.21")["attachment"]["text"]


def test_trunk_with_neighbour_never_claims_attachment():
    s, b = built()
    a = E.attachment(s, ["Gi1/0/4"])
    assert a["verdict"] == "behind_trunk" or a["verdict"] == "behind_neighbour"
    assert "dist-sw" in a["text"] and "not proven" in a["text"]


def test_down_port_is_still_reported_with_its_state():
    s, b = built()
    c = E.classify_port(s, "Gi1/0/3")
    assert c["status"] == "notconnect"


def test_two_candidate_ports_stay_ambiguous():
    s, _ = built()
    assert E.attachment(s, ["Gi1/0/2", "Gi1/0/3"])["verdict"] == "ambiguous"


# ---- trace directions
def test_trace_ip_across_vrfs_returns_one_chain_each_and_is_flagged_ambiguous():
    s, b = built()
    t = E.trace(s, b, ip="10.0.10.20")
    assert t["count"] == 2 and t["ambiguous"] is True
    assert E.trace(s, b, ip="10.0.10.20", vrf="RED")["count"] == 1


def test_trace_from_port_and_vlan():
    s, b = built()
    assert {c["mac"] for c in E.trace(s, b, port="Gi1/0/1")["chains"]} == {"aaaa.0000.0001", "aaaa.0000.0002"}
    assert E.trace(s, b, vlan=30)["count"] == 1


# ---- table state
def test_states_are_distinct():
    assert E.table([], sampled_at=1)["state"] == "empty"
    assert E.table(None, error="x")["state"] == "failed"
    assert E.table([], supported=False)["state"] == "unsupported"
    big = [{"vlan": 1, "mac": "a", "type": "dynamic", "port": "p", "ports": ["p"]}] * (E.MAX_ROWS + 5)
    t = E.table(big)
    assert t["state"] == "truncated" and t["total"] == E.MAX_ROWS + 5 and len(t["rows"]) == E.MAX_ROWS


# ---- search, sort, paging
def test_query_counts_and_mac_search_any_delimiter():
    _, b = built()
    r = E.query(b["endpoints"], {"q": "AA:AA:00:00:00:10"})
    assert r["matched"] == 4 and r["total"] == len(b["endpoints"]) and r["shown"] == 4      # IPv4 in two VRFs + two IPv6 neighbours
    assert E.query(b["endpoints"], {"q": "00-10"})["matched"] >= 2
    assert E.query(b["endpoints"], {"vrf": "RED"})["matched"] == 1
    assert E.query(b["endpoints"], {"vlan": "10", "kind": "host", "q": "10.0.10."})["matched"] == 2      # IPv4 hosts only (the IPv6 rows do not match the address text)
    assert E.query(b["endpoints"], {"vlan": "10", "kind": "host"})["matched"] == 4


def test_query_paging_and_sort_are_bounded():
    rows = [{"ip": f"10.0.0.{i}", "vrf": "default", "mac": f"aaaa.0000.{i:04x}", "vlan": 10, "ports": ["Gi1/0/1"], "kind": "host"} for i in range(1, 251)]
    r = E.query(rows, {"size": 10_000, "sort": "ip", "order": "desc"})
    assert r["size"] == E.PAGE_MAX and r["rows"][0]["ip"] == "10.0.0.250" and r["pages"] == 2
    assert E.query(rows, {"size": 20, "page": 99})["page"] == 13


def test_hostile_search_text_is_just_text():
    _, b = built()
    r = E.query(b["endpoints"], {"q": "<img src=x onerror=alert(1)>"})
    assert r["matched"] == 0


# ---- history: moves, new/gone, duplicates
def hist_for(*macs_texts):
    h = E.History()
    for i, txt in enumerate(macs_texts):
        s, b = built(mac=txt, now=1000.0 + i)
        h.add(s, b, now=1000.0 + i)
    return h


def test_move_needs_same_vlan_and_mac_on_a_different_port():
    moved = MAC_DYN.replace("  10    aaaa.0000.0010    DYNAMIC     Gi1/0/2", "  10    aaaa.0000.0010    DYNAMIC     Gi1/0/7")
    m = hist_for(MAC_DYN, moved).moves()
    assert [(x["vlan"], x["mac"], x["from"], x["to"]) for x in m["moves"]] == [(10, "aaaa.0000.0010", ["Gi1/0/2"], ["Gi1/0/7"])]


def test_disappearing_or_other_vlan_is_not_a_move():
    gone = MAC_DYN.replace("  10    aaaa.0000.0010    DYNAMIC     Gi1/0/2\n", "")
    m = hist_for(MAC_DYN, gone).moves()
    assert m["moves"] == [] and m["gone"] == 1
    other_vlan = MAC_DYN.replace("  20    aaaa.0000.0010    DYNAMIC     Gi1/0/3", "  21    aaaa.0000.0010    DYNAMIC     Gi1/0/3")
    m2 = hist_for(MAC_DYN, other_vlan).moves()
    assert m2["moves"] == [] and m2["new"] == 1 and m2["gone"] == 1


def test_one_sample_or_failed_read_gives_no_verdict():
    assert hist_for(MAC_DYN).moves()["available"] is False
    h = E.History()
    s, b = built(now=1)
    h.add(s, b, now=1)
    s2, b2 = built(mac_state="failed", now=2)
    h.add(s2, b2, now=2)
    assert h.moves()["available"] is False


def test_duplicate_ip_needs_two_macs_in_the_same_vrf():
    h = E.History()
    for i, mac in enumerate(("aaaa.0000.0010", "aaaa.0000.0abc")):
        arp = ARP_DEFAULT.replace("aaaa.0000.0010", mac)
        s, b = built(arp=arp, now=i)
        h.add(s, b, now=i)
    assert any(d["ip"] == "10.0.10.20" and d["vrf"] == "default" for d in h.duplicates())
    assert not any(d["vrf"] == "RED" for d in h.duplicates())


# ---- local answers
def test_answers_cover_the_five_questions():
    s, b = built()
    h = hist_for(MAC_DYN, MAC_DYN.replace("Gi1/0/2", "Gi1/0/7"))
    assert "access port Gi1/0/2" in E.answer("What port did aaaa.0000.0010 come from?", s, b, h)["text"] or "VLAN 10" in E.answer("What port did aaaa.0000.0010 come from?", s, b, h)["text"]
    ip = E.answer("Is 10.0.10.21 on an access port or behind a trunk?", s, b, h)
    assert "bundle" in ip["text"] and ip["evidence"]
    assert "changed port" in E.answer("What moved since the last sample?", s, b, h)["text"]
    assert "10.0.10.99" in " ".join(E.answer("Which addresses are unresolved?", s, b, h)["evidence"])
    assert "separate learning mechanisms" in E.answer("Why are these tables different?", s, b, h)["text"]
    assert E.answer("hello", s, b, h)["intent"] == "unknown"


def test_answer_states_a_failed_table():
    s, b = built()
    s["tables"]["nd"] = E.table(None, error="rejected")
    out = E.answer("Which addresses are unresolved?", s, b, E.History())
    assert any("nd table was failed" in x for x in out["limits"])


def test_trunk_missing_from_interface_status_and_svi_port():
    s, _ = built()
    s["trunks"] = {"Ap1/0/1": {"status": "trunking", "native": 1}}
    a = E.attachment(s, ["Ap1/0/1"])
    assert a["verdict"] == "behind_trunk" and "not proven" in a["text"]
    assert E.attachment(s, ["Vl3999"])["verdict"] == "switch"


# ---- spec 9003 T14: DHCP snooping, device tracking, 802.1X / MAB ----
SNOOP = """Switch DHCP snooping is enabled
DHCP snooping is configured on following VLANs:
10,20-22
Insertion of option 82 is enabled
Interface                  Trusted    Allow option    Rate limit (pps)
-----------------------    -------    ------------    ----------------
GigabitEthernet1/0/1       yes        yes             unlimited
GigabitEthernet1/0/5       no         no              15
"""
BIND = """MacAddress          IpAddress        Lease(sec)  Type           VLAN  Interface
------------------  ---------------  ----------  -------------  ----  --------------------
00:11:22:33:44:55   10.0.10.20       86000       dhcp-snooping  10    GigabitEthernet1/0/5
Total number of bindings: 1
"""
TRACK = """Network Layer Address                    Link Layer Address     Interface  vlan       prlvl      age        state      Time left
ARP 10.0.10.20                          0011.2233.4455         Gi1/0/5    10         0005       5s         REACHABLE  240 s
"""
AUTH = """Interface                MAC Address     Method  Domain  Status Fg  Session ID
--------------------------------------------------------------------------------------------
Gi1/0/5                  0011.2233.4455  dot1x   DATA    Auth       0A0A14B50000001A
Gi1/0/6                  0011.2233.4466  mab     DATA    Unauth     0A0A14B50000001B
"""


def test_t14_parsers():
    import endpoints as E
    s = E.parse_dhcp_snooping(SNOOP)
    assert s["enabled"] and s["vlans"] == [10, 20, 21, 22] and s["trusted"] == ["gigabitethernet1/0/1"] and s["untrusted"] == ["gigabitethernet1/0/5"]
    b = E.parse_dhcp_bindings(BIND)
    assert b == [{"mac": "0011.2233.4455", "ip": "10.0.10.20", "lease_s": 86000, "type": "dhcp-snooping", "vlan": 10, "port": "GigabitEthernet1/0/5"}]
    t = E.parse_device_tracking(TRACK)
    assert t and t[0]["state"] == "REACHABLE" and t[0]["mac"] == "0011.2233.4455" and t[0]["vlan"] == 10
    a = E.parse_auth_sessions(AUTH)
    assert [(r["port"], r["method"], r["status"]) for r in a] == [("Gi1/0/5", "dot1x", "Auth"), ("Gi1/0/6", "mab", "Unauth")]
    assert "0A0A14B5" not in repr(a)      # session ids are never kept
    assert E.parse_device_tracking("") == []
    assert E.parse_dhcp_snooping("% Invalid input") is None
    assert E.parse_auth_sessions("No sessions currently exist") == []


def test_t14_access_view_filters_and_states():
    import endpoints as E
    now = 1.0
    snap = {"access": {"bindings": E.table(E.parse_dhcp_bindings(BIND), sampled_at=now), "tracking": E.table(None, sampled_at=now, error="x"),
                       "auth": E.table(E.parse_auth_sessions(AUTH), sampled_at=now), "snooping": {"state": "ok", "data": E.parse_dhcp_snooping(SNOOP)}}}
    v = E.access_view(snap, {"mac": "0011.2233.4466"})
    assert v["tables"]["auth"]["matched"] == 1 and v["tables"]["bindings"]["matched"] == 0
    assert v["tables"]["tracking"]["state"] == "failed"
    c = E.access_counts(snap)
    assert c["bindings"]["total"] == 1 and "rows" not in str(c) and "0011" not in str(c)

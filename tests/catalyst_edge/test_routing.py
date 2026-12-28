"""Routing health (spec 9000): neighbour view vs internal view, comparison engine, API/HUD/heartbeat wiring. Offline only."""
import json
import re
import pathlib
import pytest
import routing_compare as rc
import routing_internal as ri
import neighbour_view as nv
import routing as rt_mod

ID = rt_mod.ident_from_env({})
PFX = ["10.0.0.0/24", "10.0.1.0/24"]
NOW = 1_000_000.0


def n(id_, state="Established", up=True, **kw):
    return ri.nbr(id_, state, up, address=kw.pop("address", id_), **kw)


def nview_bgp(state="Established", prefixes=PFX, peers=True, local_as=65001, peer_as=65101):
    pl = [{"peer": "172.31.254.1", "state": state, "as": peer_as}] if peers else []
    return nv.normalize_bgp({"peers": pl}, {"adj_rib_in": {"172.31.254.1": [{"prefix": p} for p in prefixes]}}, {"injected_routes": []}, local_as=local_as)


def iview_bgp(state="Established", up=True, adv=PFX, rib=PFX, missing=(), nc=True, as_=65101, nc_as=65001, uptime=300):
    nb = [n("172.31.254.2", state, up, uptime_s=uptime, **{"as": nc_as})] if nc else []
    return {"available": True, "reason": None, "neighbours": nb, "router_id": "10.255.100.1", "as": as_,
            "routes": {"count": len(rib), "prefixes": list(rib)}, "fib": {"checked": True, "missing": list(missing)},
            "advertised_to_netclaw": list(adv), "originated_seen": [], "connected": [], "errors": []}


def types(res):
    return {(f["type"], f["severity"]) for f in res["findings"]}


def cmp_bgp(nview, iview, hist=(), now=NOW):
    return rc.compare("bgp", nview, iview, ID, hist, now)


def ospf_views(state="Full", up=True, rib=("10.9.0.0/24",), recv=("10.9.0.0/24",)):
    nview = nv.normalize_ospf({"neighbors": [{"neighbor_id": "10.255.100.1", "address": "172.31.254.1", "interface": "eth1", "state": state,
                                              "state_age": 100, "dead_timer_remaining": 38}],
                               "summary": {"router_id": "10.255.254.2", "loopbacks": ["10.255.254.2"]}},
                              {"routes": [{"prefix": p} for p in recv] + [{"prefix": "10.255.254.2/32"}]},
                              {"interfaces": [{"name": "eth1", "dead_interval": 40}]})
    iview = {"available": True, "reason": None, "neighbours": [n("10.255.254.2", "Full" if up else state, up, address="172.31.254.2", hold_remaining_s=35)],
             "router_id": "10.255.100.1", "as": None, "routes": {"count": len(rib) + 1, "prefixes": list(rib) + ["10.255.254.2/32"]},
             "fib": {"checked": True, "missing": []}, "advertised_to_netclaw": None, "originated_seen": None, "connected": [], "errors": []}
    return nview, iview


# ---- parsers ---------------------------------------------------------------------------------------------------------
def test_duration_and_table_parsers():
    assert ri.parse_duration("00:05:01") == 301 and ri.parse_duration("1d02h") == 93600 and ri.parse_duration("3w2d") == 3 * 604800 + 2 * 86400
    assert ri.parse_duration("never") is None and ri.parse_duration("junk") is None
    b = ri.parse_bgp_summary("BGP router identifier 10.255.100.1, local AS number 65101\n"
                             "172.31.254.2    4        65001      12      14        5    0    0 00:05:01        2\n"
                             "172.31.254.3    4        65103       0       0        1    0    0 never    Idle\n")
    assert b["router_id"] == "10.255.100.1" and b["as"] == 65101 and b["neighbours"][0]["uptime_s"] == 301 and b["neighbours"][0]["up"]
    assert b["neighbours"][1]["state"] == "Idle" and not b["neighbours"][1]["up"]
    o = ri.parse_ospf_neighbors("10.255.254.2     1   FULL/DR         00:00:33    172.31.254.2    Vlan3999\n10.1.1.1  1  2WAY/DROTHER  00:00:30  172.31.254.3  Vlan3999\n")
    assert o[0]["state"] == "Full" and o[0]["up"] and o[0]["hold_remaining_s"] == 33 and o[1]["state"] == "2-Way" and not o[1]["up"]
    assert ri.parse_ospf_router_id('Routing Process "ospf 1" with ID 10.255.100.1\n') == "10.255.100.1"
    i = ri.parse_isis_neighbors("netclaw-border L2   Vl3999        172.31.254.2    UP    27       0000.0000.0001.01\n")
    assert i[0]["up"] and i[0]["name"] == "netclaw-border" and i[0]["hold_remaining_s"] == 27
    e = ri.parse_eigrp_neighbors("EIGRP-IPv4 VR(LAB) Address-Family Neighbors for AS(100)\n0   172.31.254.2   Vl3999   13 00:02:10    1  100  0  5\n")
    assert e["as"] == 100 and e["neighbours"][0]["uptime_s"] == 130 and e["neighbours"][0]["hold_remaining_s"] == 13
    r = ri.parse_route_prefixes("B        10.0.0.0/24 [20/0] via 172.31.254.2, 00:01:02\nO IA     10.5.0.0/16 [110/20] via 1.1.1.1\n"
                                "C        172.31.254.0/29 is directly connected, Vlan3999\n      10.0.0.0/8 is variably subnetted, 3 subnets\n")
    assert r == ["10.0.0.0/24", "10.5.0.0/16", "172.31.254.0/29"]
    assert ri.parse_cef_prefixes("0.0.0.0/0  no route\n10.0.0.0/24  172.31.254.2 Vlan3999\n  attached\n") == {"0.0.0.0/0", "10.0.0.0/24"}
    assert ri.parse_bgp_table_prefixes("   Network          Next Hop\n *>   10.0.0.0/24      172.31.254.1\n *>i  10.2.0.0/16  1.1.1.1\n") == ["10.0.0.0/24", "10.2.0.0/16"]
    p = ri.parse_nve_peers("Interface  VNI      Type Peer-IP          RMAC/Num       eVNI     state flags UP time\n"
                           "nve1       10010    L2CP 10.1.1.2         6              10010      UP   N/A  00:03:20\n"
                           "nve1       10020    L2CP 10.1.1.2         6              10020      DOWN N/A  00:00:10\n")
    assert len(p) == 1 and p[0]["vnis"] == [10010, 10020] and not p[0]["up"]


def test_internal_reader_runs_only_show_commands_and_shares_cef():
    calls = []
    out = {"show ip route connected": "C   172.31.254.0/29 is directly connected, Vlan1\n", "show ip cef": "10.0.0.0/24  x\n",
           "show ip bgp summary": "BGP router identifier 10.255.100.1, local AS number 65101\n172.31.254.2 4 65001 1 1 1 0 0 00:01:00 2\n",
           "show ip route bgp": "B   10.0.0.0/24 [20/0] via 1.1.1.1\nB   10.9.0.0/24 [20/0] via 1.1.1.1\n",
           "show ip route ospf": "O   10.0.0.0/24 [110/2] via 1.1.1.1\n",
           "show ip ospf neighbor": "10.255.254.2 1 FULL/DR 00:00:33 172.31.254.2 Vl1\n", "show ip ospf": 'Routing Process "ospf 1" with ID 10.255.100.1\n'}

    def run(c):
        calls.append(c)
        return out.get(c, "")
    v = ri.InternalReader(run).read_all(["bgp", "ospf"])
    assert all(c.startswith("show ") for c in calls) and calls.count("show ip cef") == 1
    assert v["bgp"]["fib"]["missing"] == ["10.9.0.0/24"] and v["ospf"]["fib"]["missing"] == []
    assert v["bgp"]["router_id"] == "10.255.100.1" and v["ospf"]["router_id"] == "10.255.100.1"


def test_internal_reader_failed_read_is_unavailable_not_empty():
    def run(c):
        if "bgp summary" in c:
            raise RuntimeError("ssh down")
        return ""
    v = ri.InternalReader(run).read_all(["bgp"])["bgp"]
    assert v["available"] is False and "RuntimeError" in v["reason"]


# ---- comparison: healthy and each failure type -----------------------------------------------------------------------
def test_bgp_healthy_when_both_views_agree():
    r = cmp_bgp(nview_bgp(), iview_bgp())
    assert r["verdict"] == "healthy" and r["findings"] == [] and "views agree" in r["reason"]


def test_ospf_healthy():
    assert rc.compare("ospf", *ospf_views(), ID, [], NOW)["verdict"] == "healthy"


@pytest.mark.parametrize("nview,iview,typ,sev", [
    (nview_bgp(state="Active"), iview_bgp(), "neighbour_state", "critical"),                       # not Established at NetClaw
    (nview_bgp(), iview_bgp(state="Idle", up=False), "neighbour_state", "critical"),               # not Established on the switch
    (nview_bgp(peers=False), iview_bgp(), "missing_neighbour", "critical"),                        # switch sees NetClaw, NetClaw does not see switch
    (nview_bgp(), iview_bgp(nc=False), "missing_neighbour", "critical"),                           # NetClaw sees switch, switch does not see NetClaw
    (nview_bgp(), iview_bgp(missing=["10.0.0.0/24"]), "rib_fib_gap", "warning"),                   # RIB but not FIB (1 of 2 -> critical)
    (nview_bgp(prefixes=PFX[:1]), iview_bgp(), "prefix_mismatch", "warning"),                      # advertised, not received
    (nview_bgp(prefixes=PFX + ["10.7.0.0/24"]), iview_bgp(), "prefix_mismatch", "warning"),        # received, not advertised (reverse)
    (nview_bgp(peer_as=65999), iview_bgp(), "identity_mismatch", "critical"),                      # AS mismatch
    (nview_bgp(), iview_bgp(nc_as=65777), "identity_mismatch", "critical"),
])
def test_bgp_failures(nview, iview, typ, sev):
    r = cmp_bgp(nview, iview)
    got = {t for t, s in types(r)}
    assert typ in got, r["findings"]
    assert r["verdict"] in ("warning", "critical") and r["verdict"] != "healthy"
    if typ != "rib_fib_gap":
        assert (typ, sev) in types(r)


def test_rib_fib_half_missing_is_critical_and_all_prefixes_lost_is_critical():
    assert ("rib_fib_gap", "critical") in types(cmp_bgp(nview_bgp(), iview_bgp(missing=["10.0.0.0/24"])))
    big = PFX + ["10.2.0.0/24", "10.3.0.0/24"]
    assert ("rib_fib_gap", "warning") in types(cmp_bgp(nview_bgp(prefixes=big), iview_bgp(rib=big, adv=big, missing=["10.2.0.0/24"])))
    assert ("prefix_mismatch", "critical") in types(cmp_bgp(nview_bgp(prefixes=[]), iview_bgp()))


def test_originated_prefix_missing_at_switch():
    nview = nview_bgp()
    nview["originated"] = ["10.255.254.2/32"]
    assert ("originated_missing", "warning") in types(cmp_bgp(nview, iview_bgp()))
    iv = iview_bgp()
    iv["originated_seen"] = ["10.255.254.2/32"]
    assert cmp_bgp(nview, iv)["verdict"] == "healthy"


def test_ospf_failures():
    nview, iview = ospf_views(state="ExStart", up=False)
    r = rc.compare("ospf", nview, iview, ID, [], NOW)
    assert ("neighbour_state", "warning") in types(r) and r["verdict"] == "warning"
    nview, iview = ospf_views(rib=("10.9.0.0/24", "10.8.0.0/24"))                     # switch has a route NetClaw did not learn
    assert ("prefix_mismatch", "warning") in types(rc.compare("ospf", nview, iview, ID, [], NOW))
    nview, iview = ospf_views()
    iview["router_id"] = "10.255.100.99"                                              # id mismatch
    assert ("identity_mismatch", "warning") in types(rc.compare("ospf", nview, iview, ID, [], NOW))
    nview, iview = ospf_views()
    iview["neighbours"].append(n("10.1.1.1", "Full", True, address="172.31.254.3"))   # switch sees a router NetClaw does not
    assert ("missing_neighbour", "warning") in types(rc.compare("ospf", nview, iview, ID, [], NOW))
    nview, iview = ospf_views()
    iview["neighbours"][0]["hold_remaining_s"] = 1
    assert ("hold_timer", "warning") in types(rc.compare("ospf", nview, iview, ID, [], NOW))
    nview, iview = ospf_views()
    nview["neighbours"][0]["hold_remaining_s"] = 5                                     # 5 of 40
    assert ("hold_timer", "warning") in types(rc.compare("ospf", nview, iview, ID, [], NOW))


def test_eigrp_as_mismatch_and_isis_sysid_match_by_hostname():
    en = nv.normalize_eigrp({"neighbors": [{"address": "172.31.254.1", "state": "up", "uptime_seconds": 50, "hold_remaining": 12, "hold_time": 15}],
                             "summary": {"asn": 100, "router_id": "10.255.254.2"}}, {"routes": []})
    ei = {"available": True, "reason": None, "neighbours": [n("172.31.254.2", "Up", True, hold_remaining_s=12, uptime_s=60)], "as": 200, "router_id": None,
          "routes": {"count": 0, "prefixes": []}, "fib": {"checked": True, "missing": []}, "connected": [], "errors": []}
    assert ("identity_mismatch", "critical") in types(rc.compare("eigrp", en, ei, ID, [], NOW))
    ei["as"] = 100
    assert rc.compare("eigrp", en, ei, ID, [], NOW)["verdict"] == "healthy"
    inn = nv.normalize_isis({"adjacencies": [{"system_id": "0000.0000.00aa", "state": "Up", "ipv4": ["172.31.254.1"], "uptime": 9, "hold_remaining": 25, "hold_time": 30}]},
                            {"routes": []}, {"system_id": "0000.0000.0002"})
    ii = {"available": True, "reason": None, "neighbours": [n("netclaw-border", "UP", True, address=None, name="netclaw-border", hold_remaining_s=25)],
          "routes": {"count": 0, "prefixes": []}, "fib": {"checked": True, "missing": []}, "connected": [], "errors": [], "router_id": None, "as": None}
    assert rc.compare("isis", inn, ii, ID, [], NOW)["verdict"] == "healthy"


def test_missing_view_is_unknown_never_healthy():
    gone = nv.unavailable("no snapshot")
    r = cmp_bgp(gone, iview_bgp())
    assert r["verdict"] == "unknown" and ("view_unavailable", "unknown") in types(r) and r["verdict"] != "healthy"
    r = cmp_bgp(nview_bgp(), ri.unavailable("ssh down"))
    assert r["verdict"] == "unknown" and "internal" in r["findings"][0]["view"]
    r = cmp_bgp(None, None)
    assert r["verdict"] == "unknown"
    # a real problem on the readable side still wins over unknown
    assert cmp_bgp(gone, iview_bgp(nc=False))["verdict"] == "critical"
    iv = iview_bgp()
    iv["errors"] = ["CEF unreadable: RuntimeError"]
    r = cmp_bgp(nview_bgp(), iv)
    assert r["verdict"] == "unknown" and ("partial_read", "unknown") in types(r)


def test_flap_detection_state_changes_resets_and_single_transition_ignored():
    def obs(up, uptime, t):
        return rc.observe("bgp", nview_bgp(), iview_bgp(state="Established" if up else "Idle", up=up, uptime=uptime), ID, t)
    h = [obs(True, 300, NOW - 60)]
    cur = iview_bgp(uptime=10)                                   # uptime went 300 -> 10 while up: a reset
    r = cmp_bgp(nview_bgp(), cur, h, NOW)
    assert ("flap", "warning") in types(r)
    h = [obs(True, 300, NOW - 40), obs(False, None, NOW - 30), obs(True, 5, NOW - 20)]
    r = cmp_bgp(nview_bgp(), iview_bgp(uptime=20), h, NOW)       # down then up = 2 transitions
    assert ("flap", "warning") in types(r)
    h = [obs(True, 100, NOW - 50), obs(False, None, NOW - 40), obs(True, 5, NOW - 30), obs(False, None, NOW - 20), obs(True, 2, NOW - 10)]
    assert ("flap", "critical") in types(cmp_bgp(nview_bgp(), iview_bgp(uptime=5), h, NOW))
    h = [obs(True, 300, NOW - 20)]
    assert not any(t == "flap" for t, _ in types(cmp_bgp(nview_bgp(), iview_bgp(uptime=320), h, NOW)))   # steady
    h = [obs(True, 300, NOW - 5000), obs(False, None, NOW - 4990)]
    assert not any(t == "flap" for t, _ in types(cmp_bgp(nview_bgp(), iview_bgp(uptime=320), h, NOW)))   # outside the window


def test_prefix_count_drop_versus_last_tick():
    big = [f"10.{i}.0.0/24" for i in range(8)]
    h = [rc.observe("bgp", nview_bgp(prefixes=big), iview_bgp(adv=big, rib=big), ID, NOW - 20)]
    r = cmp_bgp(nview_bgp(prefixes=big[:7]), iview_bgp(adv=big[:7], rib=big[:7]), h)
    assert ("prefix_drop", "warning") in types(r)
    r = cmp_bgp(nview_bgp(prefixes=big[:2]), iview_bgp(adv=big[:2], rib=big[:2]), h)
    assert ("prefix_drop", "critical") in types(r)
    r = cmp_bgp(nview_bgp(prefixes=big), iview_bgp(adv=big, rib=big), h)
    assert not any(t == "prefix_drop" for t, _ in types(r))


def evpn_view(peers=("10.1.1.2",), up=True, macs=10, ips=10, bgp_up=True):
    return {"available": True, "reason": None, "neighbours": [n(p, "Up" if up else "Down", up, uptime_s=500) for p in peers], "router_id": "1.1.1.1", "as": 65101,
            "bgp_evpn_neighbours": [n("10.1.1.2", "Established" if bgp_up else "Idle", bgp_up)], "mac_count": macs, "mac_ip_count": ips,
            "routes": None, "fib": None, "errors": []}


def test_evpn_healthy_vtep_lost_and_route_drop():
    na = nv.not_applicable("x")
    ok = rc.compare("evpn", na, evpn_view(), ID, [], NOW)
    assert ok["verdict"] == "healthy" and "VTEP" in ok["reason"]
    h = [rc.observe("evpn", na, evpn_view(peers=("10.1.1.2", "10.1.1.3")), ID, NOW - 20)]
    assert ("vtep_lost", "critical") in types(rc.compare("evpn", na, evpn_view(), ID, h, NOW))
    h = [rc.observe("evpn", na, evpn_view(macs=40, ips=40), ID, NOW - 20)]
    r = rc.compare("evpn", na, evpn_view(macs=30, ips=10), ID, h, NOW)
    assert ("evpn_route_drop", "warning") in types(r) and ("evpn_route_drop", "critical") in types(r)
    assert ("neighbour_state", "critical") in types(rc.compare("evpn", na, evpn_view(up=False), ID, [], NOW))
    assert ("neighbour_state", "critical") in types(rc.compare("evpn", na, evpn_view(bgp_up=False), ID, [], NOW))
    assert rc.compare("evpn", na, ri.unavailable("down"), ID, [], NOW)["verdict"] == "unknown"


def test_every_finding_type_is_reachable_from_the_engine_tests_above():
    assert set(rc.FINDING_TYPES) == {"view_unavailable", "partial_read", "neighbour_state", "missing_neighbour", "flap", "rib_fib_gap", "prefix_mismatch",
                                     "prefix_drop", "hold_timer", "identity_mismatch", "originated_missing", "vtep_lost", "evpn_route_drop"}


# ---- adapter (neighbour view) ----------------------------------------------------------------------------------------
def test_normalizers_use_the_speakers_real_field_names():
    o = nv.normalize_ospf({"neighbors": [{"neighbor_id": "1.1.1.1", "address": "172.31.254.1", "interface": "eth1", "state": "Full", "state_age": 5.0, "dead_timer_remaining": 39}],
                           "summary": {"router_id": "2.2.2.2", "loopbacks": ["2.2.2.2"]}}, {"routes": [{"prefix": "10.0.0.0/24"}]}, {"interfaces": [{"name": "eth1", "dead_interval": 40}]})
    assert o["neighbours"][0]["up"] and o["neighbours"][0]["hold_total_s"] == 40 and o["routes"]["prefixes"] == ["10.0.0.0/24"] and o["originated"] == ["2.2.2.2/32"]
    i = nv.normalize_isis({"adjacencies": [{"system_id": "0000.0000.0001", "hostname": "sw", "state": "Up", "ipv4": ["1.1.1.1"], "uptime": 4, "hold_remaining": 20, "hold_time": 30}]})
    assert i["neighbours"][0]["up"] and i["neighbours"][0]["address"] == "1.1.1.1" and i["neighbours"][0]["name"] == "sw" and i["routes"] is None
    b = nv.normalize_bgp({"peers": [{"peer": "1.1.1.1", "state": "Idle"}]}, {"adj_rib_in": {}}, {"injected_routes": ["10.0.0.0/8"]})
    assert not b["neighbours"][0]["up"] and b["originated"] == ["10.0.0.0/8"]


def test_source_file_snapshot_stale_missing_and_evpn(tmp_path):
    clock = [NOW]
    src = nv.NeighbourSource({"NETCLAW_EDGE_DATA": str(tmp_path)}, clock=lambda: clock[0])
    v = src.read("ospf")
    assert not v["available"] and "exporter" in v["reason"]
    class Sp:                              # fake speaker objects exposing only the documented read methods
        def get_neighbors(self): return [{"neighbor_id": "1.1.1.1", "address": "172.31.254.1", "interface": "eth1", "state": "Full", "state_age": 5, "dead_timer_remaining": 38}]
        def summary(self): return {"router_id": "2.2.2.2", "loopbacks": []}
        def get_routes(self): return [{"prefix": "10.0.0.0/24"}]
        def get_interfaces(self): return [{"name": "eth1", "dead_interval": 40}]
    nv.write_snapshot(tmp_path, nv.snapshot_from_speakers(ospfv2=Sp()), now=NOW)
    v = src.read("ospf")
    assert v["available"] and v["neighbours"][0]["up"]
    assert (tmp_path / "neighbour-view" / "ospf.json").stat().st_mode & 0o777 == 0o600
    clock[0] = NOW + 500
    assert "stale" in src.read("ospf")["reason"]
    e = src.read("evpn")
    assert e["available"] and e["applicable"] is False
    assert not src.read("bgp")["available"]          # no daemon key, no snapshot: unavailable, and no network call attempted


# ---- RoutingWatch + API + HUD + heartbeat ----------------------------------------------------------------------------
def make_watch(tmp_path, answers, fetchers, clock):
    env = {"NETCLAW_EDGE_DATA": str(tmp_path)}
    return rt_mod.RoutingWatch(lambda c: answers.get(c, ""), source=nv.NeighbourSource(env, fetchers=fetchers), env=env, ttl=0, clock=lambda: clock[0])


def test_watch_shape_history_and_heartbeat_file(tmp_path):
    clock = [NOW]
    ans = {"show ip bgp summary": "BGP router identifier 10.255.100.1, local AS number 65101\n172.31.254.2 4 65001 1 1 1 0 0 00:05:00 2\n",
           "show ip route bgp": "B 10.0.0.0/24 [20/0] via 1.1.1.1\nB 10.0.1.0/24 [20/0] via 1.1.1.1\n",
           "show ip cef": "10.0.0.0/24 x\n10.0.1.0/24 x\n",
           "show ip bgp neighbors 172.31.254.2 advertised-routes": " *> 10.0.0.0/24 0.0.0.0\n *> 10.0.1.0/24 0.0.0.0\n",
           "show running-config | include ^l2vpn evpn|^interface nve": "l2vpn evpn\n",
           "show nve peers": "nve1 10010 L2CP 10.1.1.2 6 10010 UP N/A 00:03:20\n",
           "show bgp l2vpn evpn summary": "BGP router identifier 10.255.100.1, local AS number 65101\n10.1.1.2 4 65101 1 1 1 0 0 00:05:00 4\n"}
    w = make_watch(tmp_path, ans, {"bgp": lambda: nview_bgp()}, clock)
    s = w.snapshot({"bgp": {"configured": True}})
    assert set(s) == {"bgp", "evpn"}                                    # only running protocols
    b = s["bgp"]
    assert set(b) == {"verdict", "reason", "neighbour_view", "internal_view", "findings", "checked_at"} and b["verdict"] == "healthy"
    assert b["internal_view"]["fib"]["missing_count"] == 0 and b["neighbour_view"]["neighbours"][0]["state_since"] == NOW
    assert s["evpn"]["verdict"] == "healthy" and s["evpn"]["neighbour_view"]["applicable"] is False
    hb = json.loads((tmp_path / "member-results" / "heartbeat.json").read_text())
    assert set(hb["routing"]) == {"bgp", "evpn"} and hb["status"] == "healthy" and hb["summary"].startswith("routing healthy: BGP 1 peers")
    assert (tmp_path / "member-results" / "heartbeat.json").stat().st_mode & 0o777 == 0o600
    # next tick: the switch loses a FIB entry and NetClaw's feed vanishes -> findings; history is bounded
    clock[0] += 30
    ans["show ip cef"] = "10.0.0.0/24 x\n"
    w.fetchers = None
    w.source.fetchers["bgp"] = lambda: nv.unavailable("daemon down")
    s2 = w.snapshot({"bgp": {"configured": True}})
    assert s2["bgp"]["verdict"] == "critical" and {f["type"] for f in s2["bgp"]["findings"]} >= {"rib_fib_gap", "view_unavailable"}
    for _ in range(60):
        clock[0] += 30
        w.snapshot({"bgp": {"configured": True}})
    assert len(w.hist["bgp"]) == rt_mod.HISTORY
    hb = json.loads((tmp_path / "member-results" / "heartbeat.json").read_text())
    assert hb["status"] == "attention" and hb["routing"]["bgp"]["findings"]


def test_watch_without_protocols_is_empty_and_keeps_last_config_on_error(tmp_path):
    clock = [NOW]
    w = make_watch(tmp_path, {}, {}, clock)
    assert w.snapshot({}) == {}
    assert not (tmp_path / "member-results" / "heartbeat.json").exists()
    w.snapshot({"ospf": {"configured": True}})
    s = w.snapshot({"_error": "x"})                      # a failed config read keeps the last known protocol set
    assert "ospf" in s and s["ospf"]["verdict"] != "healthy" and any(f["type"] == "view_unavailable" for f in s["ospf"]["findings"])


def test_api_state_and_routing_endpoint_shape(tmp_path):
    from test_edge_app import _caps_client
    c, rt = _caps_client(tmp_path, bgp=True)
    rt._nv = nv.NeighbourSource({"NETCLAW_EDGE_DATA": str(tmp_path)}, fetchers={"bgp": lambda: nview_bgp()})
    st = c.get("/edge/api/state").json()
    assert "routing" in st and set(st["routing"]) == {"bgp"} and st["capabilities"]["protocols"]["bgp"] and st["capabilities"]["routing"]
    b = st["routing"]["bgp"]
    assert b["verdict"] in ("healthy", "warning", "critical", "unknown") and isinstance(b["findings"], list)
    assert {"neighbour_view", "internal_view", "reason"} <= set(b)
    assert b["verdict"] != "healthy"                    # the fake switch returns empty tables: switch does not list NetClaw
    r = c.get("/edge/api/routing").json()
    assert set(r["routing"]) == {"bgp"} and r["line"] == ""
    c2, _ = _caps_client(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path)
    st2 = c2.get("/edge/api/state").json()
    assert st2["routing"] == {} and st2["capabilities"]["routing"] is False
    assert TestClientNoAuth(tmp_path).status_code == 401


def TestClientNoAuth(tmp_path):
    from test_edge_app import _caps_client
    from starlette.testclient import TestClient
    c, rt = _caps_client(tmp_path)
    return TestClient(c.app, follow_redirects=False).get("/edge/api/routing")


def test_hud_gates_routing_cards_on_capabilities():
    from hud_page import PAGE
    cards = re.findall(r'<div class="card[^>]*>', PAGE)
    assert cards and all("data-cap=" in t for t in cards)
    assert 'id=rhcard data-cap=routing' in PAGE and "Routing health" in PAGE
    for needle in ("NEIGHBOUR VIEW", "INTERNAL VIEW", "WHAT DISAGREES OR IS BAD", "ST.routing", "capOn('protocols.'+k)", "EVPN-VXLAN", "'<div class=\"card c12\" data-cap=\"protocols.'+k+'\">"):
        assert needle in PAGE, needle
    assert "No empty" not in PAGE and "if(!v)return ''" in PAGE        # protocols with no data render nothing


def test_heartbeat_md_references_every_finding_type_and_rules():
    md = (pathlib.Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge" / "catclaw-files" / "ROUTING.md").read_text()
    for t in rc.FINDING_TYPES:
        assert f"`{t}`" in md, t
    for needle in ("routing.<protocol>", "verdict", "BGP, OSPF, IS-IS, EIGRP and EVPN-VXLAN", "never healthy", "which view", "routing healthy:",
                   "heartbeat.json", "`routing`", "neighbour_view", "internal_view", "/edge/api/routing"):
        assert needle in md, needle

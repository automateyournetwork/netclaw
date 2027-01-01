"""Endpoint explorer parity (spec 9003 T9-T11): VLAN/SVI view, interface errors and spanning-tree facts in the trace, per-VRF route lookup.
Fixtures follow the documented IOS XE layouts; they have NOT been compared with live output from the lab switch (see specs/9003 tasks)."""
import endpoints as E
import ext_endpoints as X
from cardfake import FakeRT
from test_endpoint_card import over, fresh

VLAN = """VLAN Name                             Status    Ports
---- -------------------------------- --------- -------------------------------
1    default                          active    Gi1/0/1, Gi1/0/5
10   Users                            active    Gi1/0/2, Gi1/0/6, Gi1/0/7
                                                Gi1/0/8
20   Servers                          act/lshut Gi1/0/3
1002 fddi-default                     act/unsup
"""
SVI = """Interface              IP-Address      OK? Method Status                Protocol
Vlan1                  unassigned      YES unset  administratively down down
Vlan10                 10.0.10.1       YES NVRAM  up                    up
GigabitEthernet0/0     10.10.20.181    YES NVRAM  up                    up
"""
ERR = """Port        Align-Err     FCS-Err    Xmit-Err     Rcv-Err  UnderSize  OutDiscards
Gi1/0/1             0           0           0           0          0            0
Gi1/0/2             0          12           0           3          0            0
"""
STP = """VLAN0010
  Spanning tree enabled protocol rstp
  Root ID    Priority    32778

Interface           Role Sts Cost      Prio.Nbr Type
------------------- ---- --- --------- -------- --------------------------------
Gi1/0/2             Desg FWD 4         128.2    P2p
Gi1/0/4             Altn BLK 4         128.4    P2p

VLAN0020
Interface           Role Sts Cost      Prio.Nbr Type
------------------- ---- --- --------- -------- --------------------------------
Gi1/0/3             Desg FWD 4         128.3    P2p
"""


def test_parsers():
    v = E.parse_vlan_brief(VLAN)
    assert [x["vlan"] for x in v] == [1, 10, 20, 1002] and v[1]["ports"] == ["Gi1/0/2", "Gi1/0/6", "Gi1/0/7", "Gi1/0/8"] and v[2]["status"] == "act/lshut"
    s = E.parse_svis(VLAN and SVI)
    assert set(s) == {1, 10} and s[10]["ip"] == "10.0.10.1" and s[1]["ip"] is None and s[1]["protocol"] == "down"
    assert E.parse_error_counters(ERR) == {"Gi1/0/2": {"FCS-Err": 12, "Rcv-Err": 3}}
    st = E.parse_stp(STP)
    assert st[E.canon("Gi1/0/4")] == [{"vlan": 10, "role": "Altn", "state": "BLK"}] and len(st) == 3
    assert E.parse_vlan_brief("garbage") is None and E.parse_stp("garbage") is None and E.parse_svis("x") is None
    assert E.parse_error_counters("Port Align-Err FCS-Err\n") == {}


def test_route_lookup_parser():
    assert E.parse_route_lookup("% Network not in table") == {"found": False}
    r = E.parse_route_lookup('Routing entry for 10.0.10.0/24\n  Known via "connected", distance 0, metric 0 (connected, via interface)\n  Routing Descriptor Blocks:\n  * directly connected, via Vlan10\n      Route metric is 0, traffic share count is 1\n')
    assert r == {"found": True, "prefix": "10.0.10.0/24", "source": "connected", "via": ["Vlan10"]}
    assert E.parse_route_lookup("what")["found"] is None


def base(**kw):
    return over(**{"show vlan brief": VLAN, "show ip interface brief": SVI, "show interfaces counters errors": ERR, "show spanning-tree": STP, **kw})


def test_vlan_view_and_trace_carry_the_new_evidence():
    fresh()
    rt = FakeRT(base())
    v = X.vlans_view(rt, {})
    assert v["available"] and v["total"] == 4
    ten = next(x for x in v["vlans"] if x["vlan"] == 10)
    assert ten["svi"]["ip"] == "10.0.10.1" and ten["macs"] >= 2
    assert X.vlans_view(rt, {"vlan": "10"})["total"] == 1 and X.vlans_view(rt, {"vlan": "abc"})["total"] == 4
    t = X.trace_view(rt, {"ip": "10.0.10.20", "vrf": "default"})
    ch = t["chains"][0]
    assert any(s["step"] == "VLAN" and "Users" in s["detail"] for s in ch["steps"])
    port = next(c for c in ch["attachment"]["candidates"])
    assert port["port"] == "Gi1/0/2" and "FCS-Err 12" in " ".join(port["facts"]) and "forwarding" in " ".join(port["facts"])


def test_unreadable_vlan_or_missing_commands_are_stated_not_guessed():
    fresh()
    d = X.vlans_view(FakeRT(over(**{"show vlan brief": "% Invalid input detected at '^' marker."})), {})
    assert d["state"] == "failed" and d["vlans"] == []


def test_route_lookup_validates_input_and_runs_one_read_only_show():
    fresh()
    out = 'Routing entry for 10.0.10.0/24\n  Known via "connected", distance 0, metric 0\n  * directly connected, via Vlan10\n'
    rt = FakeRT(base(**{"show ip route vrf RED 10.0.10.20": out}))
    r = X.route_view(rt, {"ip": "10.0.10.20", "vrf": "RED"})
    assert r["available"] and r["route"]["prefix"] == "10.0.10.0/24" and r["vrf"] == "RED"
    assert rt.calls.count("show ip route vrf RED 10.0.10.20") == 1
    for bad in ({"ip": "10.0.10.20; reload"}, {"ip": "nope"}, {"ip": "10.0.0.1", "vrf": "a b"}, {"ip": "10.0.0.1", "vrf": "NOPE"}):
        assert X.route_view(rt, bad)["available"] is False
    assert not any("reload" in c for c in rt.calls)


def test_chat_routing_gate_is_narrow():
    yes = ["Which port is aaaa.0000.0010 on?", "what moved since the last sample", "Which addresses are unresolved?", "Is 10.0.10.20 behind a trunk?", "show me the arp table"]
    no = ["hello", "what is the CPU load", "10.0.10.20", "explain BGP", "reload the switch"]
    assert all(E.is_endpoint_question(m) for m in yes) and not any(E.is_endpoint_question(m) for m in no)


def test_chat_local_answer_uses_tables_and_falls_through_otherwise():
    from runtime import Runtime
    fresh()
    rt = FakeRT(base())
    out = Runtime.endpoint_local(rt, "Which addresses are unresolved?")
    assert out and "10.0.10.99" in out and "nothing was sent to a model" in out
    assert Runtime.endpoint_local(rt, "what is the CPU load") is None


def test_chat_route_answers_endpoint_questions_locally_and_never_calls_the_model(tmp_path, monkeypatch):
    from test_chat import signed
    fresh()
    c, rt, gw, h = signed(tmp_path)
    monkeypatch.setattr(X, "shared", lambda _rt: X._snapshot(FakeRT(base())))
    h = {**h, "origin": "http://testserver", "sec-fetch-site": "same-origin"}
    r = c.post("/api/chat", json={"message": "Which addresses are unresolved?", "hudThread": "t-ep"}, headers=h)
    j = r.json()
    assert r.status_code == 200 and j["source"] == "endpoint-explorer" and j["fromGateway"] is False and "10.0.10.99" in j["response"]
    assert not [x for x in gw.calls if x["url"].endswith("/chat/completions")]
    r = c.post("/api/chat", json={"message": "hello there", "hudThread": "t-ep2"}, headers=h)
    assert r.json()["fromGateway"] is True and [x for x in gw.calls if x["url"].endswith("/chat/completions")]

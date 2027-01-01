"""Endpoint explorer collector and routes (spec 9002): read-only commands, honest table states, counts-only card route, guarded rows, bounded input."""
import json

import endpoints as E
import ext_endpoints as X
import cardkit as K
import policy
from cardfake import FakeRT
from test_endpoints import MAC_DYN, ARP_DEFAULT, ARP_RED, ND, ETHERCHANNEL

VRF = """  Name                             Default RD            Protocols   Interfaces
  Mgmt-vrf                         <not set>             ipv4,ipv6   Gi0/0
  RED                              <not set>             ipv4        Vl20
"""
STATUS = """Port         Name               Status       Vlan       Duplex  Speed Type
Gi1/0/1                         connected    1          a-full a-1000 10/100/1000BaseTX
Gi1/0/2                         connected    10         a-full a-1000 10/100/1000BaseTX
Gi1/0/3                         notconnect   20           auto   auto 10/100/1000BaseTX
Gi1/0/4                         connected    trunk      a-full a-1000 10/100/1000BaseTX
"""
TRUNK = """Port           Mode             Encapsulation  Status        Native vlan
Gi1/0/4        on               802.1q         trunking      1
"""


def over(**extra):
    o = {"show mac address-table": MAC_DYN, "show vrf": VRF, "show ip arp": ARP_DEFAULT, "show ip arp vrf Mgmt-vrf": "Protocol  Address\n",
         "show ip arp vrf RED": ARP_RED, "show ipv6 neighbors": ND, "show ipv6 neighbors vrf Mgmt-vrf": "", "show ipv6 neighbors vrf RED": "",
         "show etherchannel summary": ETHERCHANNEL, "show interfaces status": STATUS, "show interfaces trunk": TRUNK,
         "show mac address-table dynamic": MAC_DYN}
    o.update(extra)
    return {k: v if isinstance(v, Exception) or v.startswith("show ") else f"{k}\n{v}\ncat9300#" for k, v in o.items()}


def fresh():
    K.reset_cache()
    X._HIST.clear()


def test_collect_is_read_only_counts_only_and_leaks_no_address():
    fresh()
    rt = FakeRT(over())
    d = X.collect(rt)
    assert d["available"] and d["counts"]["hosts"] >= 2 and d["tables"]["mac"]["state"] == "ok"
    assert all(c.startswith("show ") for c in rt.calls)
    for c in rt.calls:
        policy.check_show(c)
    blob = json.dumps(d).lower()
    for secret in ("aaaa.0000.0010", "10.0.10.20", "10.0.10.99", "aaaa.0000.00fe"):
        assert secret not in blob


def test_rejected_ipv6_command_is_unsupported_not_empty():
    fresh()
    bad = "% Invalid input detected at '^' marker."
    d = X.collect(FakeRT(over(**{"show ipv6 neighbors": bad, "show ipv6 neighbors vrf Mgmt-vrf": bad, "show ipv6 neighbors vrf RED": bad})))
    assert d["tables"]["nd"]["state"] == "unsupported"


def test_empty_table_is_empty_and_failed_is_failed():
    fresh()
    d = X.collect(FakeRT(over(**{"show mac address-table": "Mac Address Table\n----\nVlan    Mac Address       Type        Ports\n----    -----------       --------    -----\nTotal Mac Addresses for this criterion: 0"})))
    assert d["tables"]["mac"]["state"] == "empty"
    fresh()
    d = X.collect(FakeRT(over(**{"show mac address-table": RuntimeError("session closed")})))
    assert d["tables"]["mac"]["state"] == "failed"
    assert any("mac table unreadable" in i["title"] for i in X.ISSUES(d))


def test_large_table_is_truncated_and_the_total_is_reported():
    fresh()
    rows = "\n".join(f"  10    aaaa.{i // 65536:04x}.{i % 65536:04x}    DYNAMIC     Gi1/0/2" for i in range(E.MAX_ROWS + 300))
    d = X.collect(FakeRT(over(**{"show mac address-table": rows})))
    assert d["tables"]["mac"]["state"] == "truncated" and d["tables"]["mac"]["total"] == E.MAX_ROWS + 300


def test_view_paging_filters_and_hostile_input():
    fresh()
    rt = FakeRT(over())
    p = X.clean_params({"q": "x" * 500, "vlan": "99999", "size": "999999", "table": "../../etc", "sort": "drop table", "kind": "<b>", "vrf": "a b;c"})
    assert len(p["q"]) == 80 and p["vlan"] == -1 and p["size"] == E.PAGE_MAX and p["table"] == "endpoints" and "sort" not in p and "kind" not in p and "vrf" not in p
    assert X.view(rt, p)["available"] is False
    v = X.view(rt, X.clean_params({"table": "mac", "size": "3", "page": "2"}))
    assert v["table"] == "mac" and v["shown"] == 3 and v["matched"] == v["total"] and v["page"] == 2
    ep = X.view(rt, X.clean_params({"q": "AA-AA-00-00-00-10", "vrf": "RED"}))
    assert ep["matched"] == 1 and ep["rows"][0]["vlan"] == 20 and ep["rows"][0]["verdict"] in ("access_direct", "access_shared")


def test_trace_and_ask_validation_and_answers():
    fresh()
    rt = FakeRT(over())
    assert X.trace_view(rt, {"ip": "10.0.10.20; reload"})["available"] is False
    assert X.trace_view(rt, {"mac": "not-a-mac"})["available"] is False
    assert X.trace_view(rt, {"vlan": "0"})["available"] is False
    assert X.trace_view(rt, {})["available"] is False
    t = X.trace_view(rt, {"ip": "10.0.10.20"})
    assert t["available"] and t["ambiguous"] and t["count"] == 2 and t["limits"]
    a = X.ask_view(rt, "Which addresses are unresolved?")
    assert a["available"] and "10.0.10.99" in " ".join(a["evidence"])


def test_card_route_is_guarded_and_rows_are_signed_in_only(tmp_path, monkeypatch):
    from test_chat import setup, login
    fresh()
    c, rt, gw = setup(tmp_path)
    for p in ("/edge/api/endpoints", "/edge/api/endpoints/trace?ip=10.0.10.20", "/edge/api/endpoints/ask?q=x", "/edge/api/endpoints/moves", "/edge/api/endpoints/vlans", "/edge/api/endpoints/route?ip=10.0.0.1", "/edge/api/endpoints/access"):
        assert c.get(p).status_code in (401, 303)
    assert login(c, "admin").status_code == 303
    monkeypatch.setattr(X, "shared", lambda _rt: X._snapshot(FakeRT(over())))
    r = c.get("/edge/api/endpoints?q=10.0.10.2&size=2")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.json()["shown"] <= 2
    assert c.get("/edge/api/endpoints/trace?ip=10.0.10.20").json()["count"] == 2
    assert "cannot tell what moved" in c.get("/edge/api/endpoints/ask?q=What moved since the last sample%3F").json()["text"]      # one sample only: no verdict
    assert c.get("/edge/api/endpoints?vlan=abc").json()["available"] is False
    shared_card = c.get("/edge/api/ext/endpoints").text.lower()
    for secret in ("aaaa.0000.0010", "10.0.10.20"):
        assert secret not in shared_card


def test_card_is_registered_with_js():
    import card_ext
    card_ext.reset()
    reg = card_ext.registry()
    assert "endpoints" in reg and "J('/edge/api/endpoints" in reg["endpoints"].JS and not card_ext.problems()

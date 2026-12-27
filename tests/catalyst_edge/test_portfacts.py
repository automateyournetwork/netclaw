"""Spec 9000 faceplate 'port facts' card. `show interfaces status` is the REAL C9300 capture; the trunk / MAC / authentication / ifIndex layouts are the
documented IOS XE ones (UNVERIFIED on hardware, the lab switch has no trunk partner, learned hosts or 802.1X)."""
import pytest

from cardfake import FakeRT, fixture
import cardkit
import card_ext
import ext_portfacts as E
import policy
import viz_app


@pytest.fixture(autouse=True)
def fresh():
    cardkit.RETRY_PAUSE_S = 0
    cardkit.reset_cache()
    yield


TRUNK = """Port        Mode             Encapsulation  Status        Native vlan
Gi1/0/48    on               802.1q         trunking      1
Te1/1/1     on               802.1q         trunking      99

Port        Vlans allowed on trunk
Gi1/0/48    1-4094
Te1/1/1     10,20,99
"""
MAC = """          Mac Address Table
-------------------------------------------

Vlan    Mac Address       Type        Ports
----    -----------       --------    -----
  10    aaaa.bbbb.0001    DYNAMIC     Gi1/0/5
  10    aaaa.bbbb.0002    DYNAMIC     Gi1/0/5
  20    aaaa.bbbb.0003    DYNAMIC     Te1/1/1
 All    ffff.ffff.ffff    STATIC      CPU
Total Mac Addresses for this criterion: 3
"""
AUTH = """Interface                MAC Address     Method   Domain   Status Fg Session ID
--------------------------------------------------------------------------------------------
Gi1/0/5                  aaaa.bbbb.0001  dot1x    DATA     Auth        0A1B2C3D
Gi1/0/6                  aaaa.bbbb.0009  mab      DATA     Unauth      0A1B2C3E

Session count = 2
"""
IFX = "GigabitEthernet1/0/1: Ifindex = 9\nGigabitEthernet1/0/5: Ifindex = 13\nTenGigabitEthernet1/1/1: Ifindex = 53\n"


def test_status_real_capture_has_no_name_column():
    rows = E.parse_status(cardkit.clean(fixture("show_interfaces_status")))
    assert rows[0] == {"port": "Gi1/0/1", "status": "connected", "vlan": "1", "duplex": "a-full", "speed": "a-1000", "type": "10/100/1000BaseTX"}
    ap = [r for r in rows if r["port"] == "Ap1/0/1"][0]
    assert ap["vlan"] == "trunk" and ap["status"] == "connected" and "netclaw" not in str(ap)


def test_parsers_counts_only():
    assert E.parse_trunks(TRUNK) == {"Gi1/0/48": {"status": "trunking", "native": 1}, "Te1/1/1": {"status": "trunking", "native": 99}}
    assert E.parse_mac_counts(MAC) == {"Gi1/0/5": 2, "Te1/1/1": 1}
    a = E.parse_auth(AUTH)
    assert a["Gi1/0/5"] == {"sessions": 1, "method": "dot1x", "domain": "DATA", "status": "auth"} and a["Gi1/0/6"]["status"] == "unauth"
    assert "aaaa" not in str(E.parse_mac_counts(MAC)) + str(a)
    assert E.parse_ifindex(IFX)["TenGigabitEthernet1/1/1"] == 53
    for fn in (E.parse_trunks, E.parse_mac_counts, E.parse_auth, E.parse_ifindex, E.parse_status):
        assert fn(None) is None


def test_collect_merges_and_unreadable_is_unknown_not_zero():
    over = {"show interfaces trunk": TRUNK, "show mac address-table dynamic": MAC, "show authentication sessions": AUTH, "show snmp mib ifmib ifindex": IFX}
    rt = FakeRT(over)
    d = E.collect(rt)
    by = {p["port"]: p for p in d["ports"]}
    assert d["available"] and by["Gi1/0/1"]["ifindex"] == 9 and by["Gi1/0/1"]["mode"] == "access" and by["Gi1/0/1"]["macs"] == 0
    assert by["Ap1/0/1"]["mode"] == "trunk" and by["Gi1/0/5"]["auth"]["method"] == "dot1x" and by["Gi1/0/5"]["macs"] == 2
    cardkit.reset_cache()
    rt2 = FakeRT({"show mac address-table dynamic": RuntimeError("down"), "show authentication sessions": RuntimeError("down")})
    d2 = E.collect(rt2)
    p = [x for x in d2["ports"] if x["port"] == "Gi1/0/1"][0]
    assert p["macs"] is None and p["auth"] is None and {"MAC table", "802.1X sessions"} <= set(d2["unread"])


def test_status_unreadable_is_unavailable():
    assert E.collect(FakeRT({"show interfaces status": RuntimeError("x")}))["available"] is False


def test_registered_policy_clean_and_served():
    assert "portfacts" in card_ext.registry() and "portfacts" not in card_ext.problems()
    for c in E.CMDS:
        policy.check_show(c)
    assert "portfacts" in viz_app.EXT_IDS and viz_app.EXT_TTL["portfacts"] > 0

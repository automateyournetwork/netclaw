"""Path answers use EOS evidence and EOS words, and never claim that traffic was delivered."""

import copy

import pytest
from nxos.answer import answer
from nxos.paths import path_answer

HOST = dict(vlan="10", vni="10010", l3vni="50010", vrf="TENANT", flags="L", producer="Local", sequence="0", arp=True)
LOCAL = dict(HOST, ip="203.0.113.11", mac="0000.5e00.5311", hop="Local", location="local", port="Eth3")
REMOTE = dict(HOST, ip="203.0.113.12", mac="0000.5e00.5312", hop="192.0.2.7", location="remote", port="Vxlan1")
ROUTES = [
    dict(vrf="TENANT", prefix="203.0.113.0/24", hop=None, interface="Vlan10", protocol="connected", metric=0),
    dict(vrf="TENANT", prefix="203.0.113.12/32", hop="192.0.2.7", interface=None, protocol="ibgp", metric=0),
]


@pytest.fixture
def sample():
    tables = dict(host="leaf-a", l2=[LOCAL, REMOTE], vroutes=ROUTES, gateways=[], nve=[dict(ip="192.0.2.7", state="Up", paths=[])])
    return copy.deepcopy(dict(state="current", age=3, tables=tables, errors={}, federation={}, changes=[], findings=[], cards=[]))


def test_two_hosts_across_the_tunnel(sample):
    text = answer(sample, "trace the path from 203.0.113.11 to 203.0.113.12")
    assert "local via Eth3" in text and "remote via 192.0.2.7" in text
    assert "203.0.113.0/24 directly connected Vlan10" in text and "None" not in text
    assert "No probe was sent" in text
    assert "L2RIB" not in text and "NVE" not in text


def test_a_local_host_without_a_port_says_so(sample):
    sample["tables"]["l2"][0]["port"] = None
    assert "local via a port this sample does not show" in path_answer(sample, "where is 203.0.113.11")


def test_an_unknown_host_is_not_located(sample):
    text = path_answer(sample, "where is 203.0.113.99 vrf TENANT")
    assert "directly connected Vlan10" in text and "0000." not in text


def test_the_switchs_own_mac_is_not_a_host():
    from eos.parse import macs

    rows = [dict(vlanId=10, macAddress="00:1c:73:00:00:aa", interface="Cpu"), dict(vlanId=10, macAddress="00:00:5e:00:53:11", interface="Ethernet3")]
    assert [r["port"] for r in macs({"unicastTable": {"tableEntries": rows}})] == ["Eth3"]

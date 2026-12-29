import json
import pytest

from nxos.collector import sample, EXTRA_READS
from nxos.operations import decode, operations, container_usage


def test_collect_extras_never_record_private_identity_fields():
    def run(cmd):
        return {
            "show module": "Mod Ports Module-Type Model Status\n1 48 Nexus Module  N9-X  ok\n\nMod MAC-Address Serial\n1 secret-serial",
            "show aaa authentication": " default: group PRIVATE-GROUP local\n console: local\n",
            "show license usage": "License Authorization:\n Status: Not Applicable\n(LAN_PKG):\n Count: 1\n Status: IN USE\n Owner: private-owner",
        }.get(cmd, "% Invalid command"), None

    s = sample(run)
    assert not any(w in json.dumps(s) for w in ("secret-serial", "PRIVATE-GROUP", "private-owner"))
    assert len(s["supplemental"]["reads"]) == 3
    assert len(s["supplemental"]["errors"]) == len(EXTRA_READS) - 3
    tables, errors = operations(s)
    assert tables["modules"][0]["ports"] == 48 and tables["modules"][0]["model"] == "N9-X"
    assert tables["aaa"]["default"] == "group local"
    assert tables["license"]["packages"] == [{"package": "LAN_PKG", "state": "IN USE"}]
    assert errors["clock"] == "rejected"


def test_time_source_does_not_imply_sync():
    row = decode(
        "clock",
        "09:10:45.540 UTC Thu Jan 1 2026\nWarning: No NTP peer/server configured. Time may be out of sync.\nTime source is NTP",
    )
    assert row["source"] == "NTP" and row["synchronized"] is False
    assert decode("clock", "09:10:45 UTC Thu Jan 1 2026\nTime source is NTP")["synchronized"] is None
    with pytest.raises(ValueError):
        decode("clock", "no response")


def test_physical_and_control_plane_absence():
    r = decode("environment", "No power info\nFan:\nTemperature:\n")
    assert r["temperatures"] == [] and r["fans"] == [] and r["power"] == []
    r = decode("optics", "Ethernet1/2\n    transceiver is not applicable\n")
    assert r == [{"interface": "Eth1/2", "status": "not applicable"}]
    r = decode("copp", "Policy-map attached to the control-plane: None\n")
    assert r["policy"] is None
    assert (
        decode(
            "qos",
            "policy-map type network-qos eth-policy\n class type network-qos c-example\n match qos-group 3\n mtu 9216\n",
        )[0]["mtu"]
        == 9216
    )
    assert (
        decode("storm", "Port TotalSuppDiscards\nEth1/2 100.00 100.00 100.00 14 [--]\n")[0]["drops"] == 14
    )


def test_spanning_tree_role_and_root_origin():
    rows = decode(
        "tree",
        "VLAN0401\n Spanning tree enabled protocol rstp\n Root ID Priority 32768\n Address 0000.0000.0001\n This bridge is the root\nEth1/2 Desg FWD 4 128.2 Edge P2p\n",
    )
    assert rows[0]["local"] and rows[0]["vlan"] == "401" and rows[0]["port"] == "Eth1/2"
    assert rows[0]["role"] == "Desg" and rows[0]["state"] == "FWD"


def test_legacy_collectors_still_serve_fabric_and_limits_are_unknown(tmp_path):
    t, e = operations({})
    assert not t and set(e) == set(EXTRA_READS)
    r = container_usage(tmp_path)
    assert r["limit_mib"] is None and r["used_mib"] is None
    (tmp_path / "memory.current").write_text(str(48 * 1048576))
    (tmp_path / "memory.max").write_text("max")
    assert container_usage(tmp_path)["limit_mib"] is None
    (tmp_path / "memory.max").write_text(str(96 * 1048576))
    assert container_usage(tmp_path)["used_mib"] == 48
    assert container_usage(tmp_path)["limit_mib"] == 96

"""Arista examples use documentation addresses. The fixture is a sanitized capture from vEOS-lab 4.33.1.1F."""

import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

# One process serves one platform, chosen at import. Run this suite on its own, as tests/contract-suites.json does.
os.environ["NETCLAW_EDGE_PLATFORM"] = "eos"
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"))

INTERFACES = """interface Ethernet1
   no switchport
   ip address 198.51.100.0/31
   ip ospf area 0.0.0.0
interface Ethernet2
interface Loopback0
   ip address 192.0.2.6/32
interface Management1
   vrf MGMT
interface Vlan10
   vrf TENANT
interface Vxlan1
   vxlan vlan 10 vni 10010
   vxlan vrf TENANT vni 50010
"""


@pytest.fixture
def bundle():
    data = json.loads((Path(__file__).parent / "fixtures" / "leaf-a.json").read_text())
    return {**data, "started": time.time() - 2, "finished": time.time() - 1}


@pytest.fixture
def env(tmp_path):
    return dict(
        NETCLAW_EDGE_PLATFORM="eos",
        NETCLAW_EDGE_MODE="lab",
        NETCLAW_EDGE_AUTH="local",
        EOS_HOST="192.0.2.1",
        NETCLAW_EOS_DEVICE="leaf-a",
        NETCLAW_EOS_CHANGE_DEVICE="leaf-a",
        NETCLAW_EOS_SERVICE_USERS="collector",
        NETCLAW_EOS_DIR=str(tmp_path / "samples"),
        NETCLAW_EDGE_DATA=str(tmp_path / "data"),
        SYSLOG_PORT="0",
        SNMPTRAP_PORT="0",
    )


class SwitchStub:
    """Just enough EOS text configuration for the VLAN, VNI, VRF and interface changes."""

    def __init__(self):
        self.interfaces = INTERFACES
        self.vlans = {"1": "default", "10": "servers", "30": "spare"}
        self.vrfs = ["MGMT", "TENANT"]

    def show(self, command):
        if command == "show vlan":
            rows = "".join(f"{k:<5} {n:<32} active    {'Et2' if k == '10' else ''}\n" for k, n in self.vlans.items())
            return "VLAN  Name                             Status    Ports\n----- ---- ---- ----\n" + rows
        if command == "show running-config section ^interface":
            return self.interfaces
        if command == "show running-config section vrf":
            stanzas = "".join(f"vrf instance {v}\n" for v in self.vrfs)
            return stanzas + "interface Vlan10\n   vrf TENANT\n" + "".join(f"no ip routing vrf {v}\n" for v in self.vrfs)
        if command == "show running-config section router bgp":
            return "router bgp 64500\n   vlan 10\n      rd auto\n"
        raise AssertionError("unexpected read: " + command)


@pytest.fixture
def switch():
    return SwitchStub()


@pytest.fixture
def rejects():
    def check(code, call, *args):
        with pytest.raises(Exception) as caught:
            call(*args)
        assert getattr(caught.value, "code", None) == code, caught.value
        return re.sub(r"\s+", " ", str(caught.value))

    return check

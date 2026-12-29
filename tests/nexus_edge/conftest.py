"""Nexus examples use documentation addresses and local fixture switches."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"))
from runtime import Runtime
from nxos.changes import Changes
from nxos.management import NoData


@pytest.fixture
def env(tmp_path):
    return dict(
        NETCLAW_EDGE_PLATFORM="nxos",
        NETCLAW_EDGE_MODE="lab",
        NETCLAW_EDGE_AUTH="local",
        NXOS_HOST="192.0.2.1",
        NETCLAW_NXOS_DEVICE="LEAF-A",
        NETCLAW_NXOS_CHANGE_DEVICE="LEAF-A",
        NETCLAW_NXOS_AAA="nxapi",
        NETCLAW_NXOS_DIR=str(tmp_path / "data"),
        NETCLAW_EDGE_DATA=str(tmp_path),
        NETCLAW_NXOS_SERVICE_USERS="watch,traps",
        SYSLOG_PORT="0",
        SNMP_TRAP_PORT="0",
    )


@pytest.fixture
def operator():
    return {
        "id": "opaque",
        "user": "operator",
        "source": "192.0.2.100",
        "role": "approver",
        "privilege": 15,
    }


class SwitchStub:
    def __init__(self):
        self.calls = []
        self.candidates = []
        self.current = None
        self.extra = ""
        self.up = True
        self.fault = ""
        self.t = 12345
        self.sample = {"state": "current", "tables": {"host": "LEAF-A", "ospf": [{"state": "FULL"}]}}

    def factory(self, env, user, password):
        if password != "one-time-password":
            raise NoData
        self.candidates.append(user)
        return self

    def show(self, cmd):
        assert cmd == "show running-config interface"
        out = "!Command: show running-config interface\ninterface mgmt0\n  vrf member management\n"
        if self.current is not None:
            out += "interface loopback88\n  description " + self.current + "\n" + self.extra
        return out

    def guards(self, keys):
        return {k: ["peer"] if self.up else [] for k in keys}

    def configure(self, cmd):
        self.calls.append(cmd)
        if self.fault == "no-op":
            return False
        if cmd == ["no interface loopback88"]:
            self.current = None
        else:
            assert cmd[0] == "interface loopback88"
            self.current = cmd[1].removeprefix("description ")
        if self.fault == "drop":
            raise TimeoutError("never expose a failed transport")
        if self.fault == "regression":
            self.up = self.current is None
        return self.fault != "bad-ack"


@pytest.fixture
def leaf():
    return SwitchStub()


@pytest.fixture
def runtime(env, leaf):
    rt = Runtime(env)
    rt.nexus.view = lambda: leaf.sample
    return rt


@pytest.fixture
def changes(runtime, leaf):
    return Changes(runtime, leaf.factory, lambda: leaf.t)

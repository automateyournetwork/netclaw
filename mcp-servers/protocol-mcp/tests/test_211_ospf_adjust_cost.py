"""Spec 211 (NCA-2026-11-16 F-063): ospf_adjust_cost must not change the
connector's single interface when the caller names a different one."""
import asyncio
import json

import pytest

import server
from connectors.ospf_connector import OSPFConnector


class _Iface:
    interface = "gre-netclaw"
    router_id = "4.4.4.4"
    cost = 10


def _tool():
    tool = server.ospf_adjust_cost
    return getattr(tool, "fn", tool)


@pytest.fixture
def connector(monkeypatch):
    conn = OSPFConnector.__new__(OSPFConnector)
    conn.interface = _Iface()
    monkeypatch.setattr(server, "_ospf_connector", conn)
    monkeypatch.setattr(server, "_initialized", True)
    monkeypatch.setattr(server, "_gcf_dumps", lambda data, **kw: json.dumps(data))
    return conn


def test_other_interface_refused_and_cost_unchanged(connector):
    out = json.loads(asyncio.run(_tool()("eth9", 77)))
    assert out["success"] is False and "eth9" in out["error"]
    assert connector.interface.cost == 10


@pytest.mark.parametrize("cost", [0, 65536, -1, True])
def test_out_of_range_cost_refused(connector, cost):
    out = json.loads(asyncio.run(_tool()("gre-netclaw", cost)))
    assert out["success"] is False
    assert connector.interface.cost == 10


def test_matching_interface_changes_cost(connector):
    out = json.loads(asyncio.run(_tool()("gre-netclaw", 42)))
    assert out == {"success": True, "old_cost": 10, "new_cost": 42, "interface": "gre-netclaw"}
    assert connector.interface.cost == 42

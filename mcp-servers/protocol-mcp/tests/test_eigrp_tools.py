"""EIGRP MCP tools are read-only views over the speaker (no network needed)."""
import json

import pytest

from connectors.eigrp_connector import EIGRPConnector
from eigrp import service
from eigrp.mcp_tools import register_eigrp_tools
from eigrp.speaker import EigrpConfig, EIGRPSpeaker, Originated

fastmcp = pytest.importorskip("fastmcp")


class _NullTransport:
    def send(self, dst, data):
        pass


def _speaker():
    cfg = EigrpConfig(asn=100, router_id="10.0.0.2", address="10.0.0.2",
                      originate=[Originated("192.0.2.2", 32)])
    return EIGRPSpeaker(cfg, _NullTransport())


def _tools():
    from fastmcp_tasks import TasksExtension
    mcp = fastmcp.FastMCP("t")
    mcp.add_extension(TasksExtension(name="t", concurrency=1))
    register_eigrp_tools(mcp, json.dumps)
    return mcp


async def _call(mcp, name):
    async with fastmcp.Client(mcp) as c:
        res = await c.call_tool(name, {})
        return json.loads(res.content[0].text)


async def test_tools_registered_and_read_only():
    mcp = _tools()
    async with fastmcp.Client(mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert {"eigrp_get_neighbors", "eigrp_get_topology", "eigrp_get_routes"} <= names
    assert not [n for n in names if n.startswith("eigrp_") and
                any(w in n for w in ("inject", "withdraw", "set", "adjust", "advertise"))]


async def test_unconfigured_reports_not_configured(monkeypatch):
    monkeypatch.delenv("NETCLAW_EIGRP", raising=False)
    monkeypatch.setattr(service, "_connector", None)
    monkeypatch.setattr(service, "_error", None)
    out = await _call(_tools(), "eigrp_get_neighbors")
    assert "not configured" in out["error"]


async def test_views_from_connector(monkeypatch):
    sp = _speaker()
    monkeypatch.setattr(service, "_connector", EIGRPConnector(sp))
    mcp = _tools()
    n = await _call(mcp, "eigrp_get_neighbors")
    assert n["count"] == 0 and n["summary"]["asn"] == 100
    assert n["summary"]["originated"] == ["192.0.2.2/32"]
    t = await _call(mcp, "eigrp_get_topology")
    assert t["topology"][0]["prefix"] == "192.0.2.2/32" and t["topology"][0]["origin"] == "local"
    r = await _call(mcp, "eigrp_get_routes")
    assert r["routes"] == [] and r["installed_in_fib"] is False


def test_connector_has_no_mutating_api():
    public = [m for m in dir(EIGRPConnector) if not m.startswith("_")]
    assert sorted(public) == ["get_neighbors", "get_routes", "get_topology", "summary"]

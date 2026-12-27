"""MCP tool surface for the OSPFv2 neighbour speaker: read-only, JSON, no sockets."""
import asyncio
import json

import pytest

pytest.importorskip("fastmcp")
import server                                   # noqa: E402
from ospfv2.constants import *                  # noqa: E402,F401
from tests.ospfv2_harness import Lab            # noqa: E402


def _fn(name):
    t = getattr(server, name)
    return getattr(t, "fn", t)


@pytest.fixture
def lab_speaker(monkeypatch):
    lab = Lab()
    a = lab.add("1.1.1.1", "10.0.0.1", loopbacks=["1.1.1.1"])
    lab.add("2.2.2.2", "10.0.0.2", loopbacks=["2.2.2.2"])
    lab.start(); lab.run(30)
    monkeypatch.setattr(server, "_ospfv2", a)
    monkeypatch.setattr(server, "_initialized", True)
    monkeypatch.setattr(server, "_gcf_dumps", lambda data, **kw: json.dumps(data))
    return a


def test_tools_report_state(lab_speaker):
    n = json.loads(asyncio.run(_fn("ospfv2_get_neighbors")()))
    assert n["count"] == 1 and n["neighbors"][0]["state"] == "Full"
    db = json.loads(asyncio.run(_fn("ospfv2_get_lsdb")(ls_type=1, advertising_router="2.2.2.2")))
    assert db["count"] == 1 and db["lsdb"][0]["advertising_router"] == "2.2.2.2"
    r = json.loads(asyncio.run(_fn("ospfv2_get_routes")()))
    assert r["installed_in_fib"] is False and any(x["prefix"] == "2.2.2.2/32" for x in r["routes"])
    i = json.loads(asyncio.run(_fn("ospfv2_get_interfaces")()))
    assert i["interfaces"][0]["adjacent_count"] == 1


def test_not_configured_reports_error(monkeypatch):
    monkeypatch.setattr(server, "_ospfv2", None)
    monkeypatch.setattr(server, "_initialized", True)
    assert "not configured" in json.loads(asyncio.run(_fn("ospfv2_get_routes")()))["error"]


def test_no_write_tools_exposed():
    names = [n for n in dir(server) if n.startswith("ospfv2_")]
    assert sorted(names) == ["ospfv2_get_interfaces", "ospfv2_get_lsdb",
                             "ospfv2_get_neighbors", "ospfv2_get_routes"]

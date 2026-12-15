"""Spec 220: Auvik live-API corrections.

Offline tests built from synthetic fixtures that follow the LIVE API's shapes
(tests/auvik-mcp/fixtures/spec220/README.md). A fixture built from the OpenAPI
file reproduces the file's mistakes, which is why spec 036's tests could not
catch these.

- FR-001 / D-4: every windowed statistics call sends filter[thruTime],
  default now, on the same clock as fromTime, never inverted.
- FR-002 / D-8: shaped results carry requested_stat next to Auvik's stat_type.
- D-1: the live statistic reply (statType, reportPeriod, stats[].data rows,
  device under relationships) maps onto Statistic instead of empty fields.
- D-5: an alert's entity is read from relationships, where the live API puts it.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from clients.auvik_client import AuvikClient
from models.responses import Alert, Statistic
from tools import performance
from tools.performance import (
    _resolve_window,
    auvik_get_component_statistics,
    auvik_get_device_statistics,
    auvik_get_interface_statistics,
    auvik_get_service_statistics,
    auvik_get_snmp_poller_history,
)
from utils.constants import DEFAULT_BASE_URL

FIXTURES = Path(__file__).parent / "fixtures" / "spec220"
NOW = datetime(2026, 8, 29, 12, 0, 0, tzinfo=timezone.utc)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _client(payload: dict, captured: list):
    def handler(req: httpx.Request) -> httpx.Response:
        captured.append(dict(req.url.params))
        return httpx.Response(200, json=payload)

    return AuvikClient(base_url=DEFAULT_BASE_URL, username="u", password="k",
                       transport=httpx.MockTransport(handler))


# ---------------------------------------------------------------------------
# FR-001 / D-4: thruTime is always sent
# ---------------------------------------------------------------------------

WINDOWED_CALLS = [
    (auvik_get_device_statistics, {"stat_id": "cpuUtilization", "interval": "hour"}),
    (auvik_get_device_statistics, {"stat_id": "uptime", "availability": True, "interval": "hour"}),
    (auvik_get_interface_statistics, {"stat_id": "utilization", "interval": "hour"}),
    (auvik_get_service_statistics, {"stat_id": "pingTime", "interval": "hour"}),
    (auvik_get_component_statistics, {"component_type": "cpu", "stat_id": "utilization", "interval": "hour"}),
    (auvik_get_snmp_poller_history, {"tenants": "123456", "interval": "hour"}),
]


@pytest.mark.parametrize("tool, kwargs", WINDOWED_CALLS)
async def test_thru_time_sent_when_omitted(tool, kwargs):
    captured: list = []
    client = _client({"data": [], "links": {}}, captured)
    out = json.loads(await tool(client, from_time="-1h", **kwargs))
    await client.close()
    assert "error" not in out
    params = captured[-1]
    assert "filter[thruTime]" in params
    assert params["filter[fromTime]"] < params["filter[thruTime]"]


@pytest.mark.parametrize("tool, kwargs", WINDOWED_CALLS)
async def test_explicit_thru_time_sent_as_given(tool, kwargs):
    captured: list = []
    client = _client({"data": [], "links": {}}, captured)
    await tool(client, from_time="2026-08-28T00:00:00Z", thru_time="2026-08-28T06:00:00Z", **kwargs)
    await client.close()
    assert captured[-1]["filter[thruTime]"] == "2026-08-28T06:00:00Z"


def test_window_uses_one_clock():
    window, err = _resolve_window("-1h", None, now=NOW)
    assert err is None
    assert window == {"filter[fromTime]": "2026-08-29T11:00:00Z", "filter[thruTime]": "2026-08-29T12:00:00Z"}


def test_relative_thru_time_uses_same_clock():
    window, _ = _resolve_window("-2h", "-1h", now=NOW)
    assert window["filter[thruTime]"] == "2026-08-29T11:00:00Z"


async def test_inverted_window_is_refused_without_a_call():
    captured: list = []
    client = _client({"data": []}, captured)
    out = json.loads(await auvik_get_device_statistics(
        client, stat_id="cpuUtilization", interval="hour",
        from_time="2026-08-29T12:00:00Z", thru_time="2026-08-29T11:00:00Z"))
    await client.close()
    assert out["error"]["code"] == "ValidationError"
    assert captured == []


# ---------------------------------------------------------------------------
# D-1 / D-8: live statistic shape and the renamed stat
# ---------------------------------------------------------------------------


def test_statistic_maps_live_shape():
    item = load("stat_device.json")["data"][0]
    s = Statistic.from_resource(item)
    assert s.stat_type == "deviceCpuUtilization"
    assert s.device_id == "DEV-1"
    assert s.interval == "hour"
    assert s.report_period == {"fromTime": "2026-08-28T12:00:00.000Z", "thruTime": "2026-08-29T12:00:00.000Z"}
    assert isinstance(s.series, list) and len(s.series[0]["data"]) == 24


def test_statistic_still_reads_openapi_shape():
    s = Statistic.from_resource({"id": "1", "attributes": {"statId": "cpu", "deviceId": "9",
                                                           "series": [{"time": "t", "value": 1}]}})
    assert (s.stat_id, s.device_id, s.series) == ("cpu", "9", [{"time": "t", "value": 1}])


@pytest.mark.parametrize("fixture, tool, kwargs, requested, returned", [
    ("stat_device.json", auvik_get_device_statistics, {"stat_id": "cpuUtilization"},
     "cpuUtilization", "deviceCpuUtilization"),
    ("stat_interface.json", auvik_get_interface_statistics, {"stat_id": "utilization"},
     "utilization", "interfaceUtilization"),
    ("stat_availability.json", auvik_get_device_statistics, {"stat_id": "uptime", "availability": True},
     "uptime", "deviceAvailabilityUptime"),
])
async def test_requested_and_returned_stat_both_reported(fixture, tool, kwargs, requested, returned):
    client = _client(load(fixture), [])
    out = json.loads(await tool(client, from_time="-1d", interval="hour", **kwargs))
    await client.close()
    assert "error" not in out
    assert out["requested_stat"] == requested
    row = out["items"][0]
    assert row["requested_stat"] == requested
    assert row["stat_type"] == returned
    assert row["series"], "live series must not be dropped"


async def test_raw_mode_reports_requested_stat_at_top_level():
    client = _client(load("stat_device.json"), [])
    out = json.loads(await auvik_get_device_statistics(
        client, stat_id="cpuUtilization", from_time="-1d", interval="hour", raw=True))
    await client.close()
    assert out["requested_stat"] == "cpuUtilization"
    assert out["items"][0]["attributes"]["statType"] == "deviceCpuUtilization"


# ---------------------------------------------------------------------------
# D-5: alert entity lives under relationships
# ---------------------------------------------------------------------------


def test_alert_entity_read_from_relationships():
    first, second = load("alerts_page1.json")["data"]
    assert (Alert.from_resource(first).entity_type, Alert.from_resource(first).entity_id) == ("device", "DEV-1")
    assert Alert.from_resource(second).entity_type == "interface"


def test_alert_without_entity_degrades_to_none():
    no_entity = load("alerts_page2.json")["data"][1]
    a = Alert.from_resource(no_entity)
    assert a.entity_id is None and a.entity_type is None and a.name


def test_performance_module_documents_d4():
    assert "D-4" in (performance._resolve_window.__doc__ or "")

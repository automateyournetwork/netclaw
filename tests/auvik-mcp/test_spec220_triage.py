"""Spec 220: auvik_alert_summary and auvik_config_changes (FR-004, FR-005).

Synthetic, live-shaped fixtures (fixtures/spec220/README.md). Ported from the
MIT-licensed GTalksTech/auvik-mcp tests (test_alert_summary.py,
test_config_changes.py) and adapted to this server's async client.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx

from clients.auvik_client import AuvikClient
from tools.triage import auvik_alert_summary, auvik_config_changes
from utils.constants import DEFAULT_BASE_URL

FIXTURES = Path(__file__).parent / "fixtures" / "spec220"
NOW = datetime(2026, 8, 29, 12, 0, 0, tzinfo=timezone.utc)
DEVICES = {"data": [
    {"id": "DEV-1", "type": "device", "attributes": {"deviceName": "core-sw-01"}},
    {"id": "DEV-2", "type": "device", "attributes": {"deviceName": "edge-fw-01"}},
], "links": {}}


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _alert(aid, name, severity, status, entity_id, detected, entity_type="device"):
    a = copy.deepcopy(load("alerts_page1.json")["data"][0])
    a["id"] = aid
    a["attributes"].update(name=name, severity=severity, status=status, detectedOn=detected,
                           description=f"{name} on {entity_id}")
    if entity_type is None:
        a["relationships"].pop("entity", None)
    else:
        a["relationships"]["entity"] = {"data": {"type": entity_type, "id": entity_id}}
    return a


def _client(routes: dict, captured: list):
    def handler(req: httpx.Request) -> httpx.Response:
        captured.append((req.url.path, dict(req.url.params)))
        body = routes.get(req.url.path)
        if body is None:
            return httpx.Response(404, json={"errors": [{"detail": "not found"}]})
        if isinstance(body, int):
            return httpx.Response(body, json={"errors": [{"detail": "boom"}]})
        return httpx.Response(200, json=body)

    return AuvikClient(base_url=DEFAULT_BASE_URL, username="u", password="k",
                       transport=httpx.MockTransport(handler))


async def _summary(items, **kwargs):
    captured: list = []
    client = _client({"/v1/alert/history/info": {"data": items, "links": {}},
                      "/v1/inventory/device/info": DEVICES}, captured)
    out = json.loads(await auvik_alert_summary(client, now=NOW, **kwargs))
    await client.close()
    return out, captured


# ---------------------------------------------------------------------------
# auvik_alert_summary
# ---------------------------------------------------------------------------


async def test_groups_raise_and_clear_together_and_flags_flapping():
    items = [
        _alert("A1", "Device Offline", "critical", "created", "DEV-1", "2026-08-29T01:00:00.000Z"),
        _alert("A2", "Resolved: Device Offline", "critical", "resolved", "DEV-1", "2026-08-29T02:00:00.000Z"),
        _alert("A3", "Device Offline", "critical", "created", "DEV-1", "2026-08-29T03:00:00.000Z"),
        _alert("A4", "High CPU", "warning", "created", "DEV-2", "2026-08-29T04:00:00.000Z"),
        _alert("A5", "High CPU", "emergency", "resolved", "DEV-2", "2026-08-28T04:00:00.000Z"),
    ]
    out, _ = await _summary(items)
    assert out["alert_count"] == 5 and out["active_alert_count"] == 3 and out["group_count"] == 2
    assert out["counts_by_severity"] == {"critical": 3, "warning": 1, "emergency": 1}
    g1, g2 = out["groups"]
    assert g1["alert_name"] == "Device Offline" and g1["device_name"] == "core-sw-01"
    assert (g1["count"], g1["active_count"], g1["resolved_count"], g1["flapping"]) == (3, 2, 1, True)
    assert (g1["first_seen"], g1["last_seen"], g1["latest_alert_id"]) == \
        ("2026-08-29T01:00:00.000Z", "2026-08-29T03:00:00.000Z", "A3")
    assert g2["severity"] == "emergency" and (g2["count"], g2["flapping"]) == (2, False)


async def test_five_repeats_are_one_flapping_group():
    items = [_alert(f"R{i}", "Interface Down", "warning", "created", "DEV-1", f"2026-08-29T0{i}:00:00.000Z")
             for i in range(5)]
    out, _ = await _summary(items)
    assert out["group_count"] == 1
    assert out["groups"][0]["count"] == 5 and out["groups"][0]["flapping"] is True


async def test_alert_without_entity_is_grouped_not_dropped():
    out, _ = await _summary(load("alerts_page2.json")["data"])
    collector = [g for g in out["groups"] if g["alert_name"] == "Auvik Collector Reconnected"]
    assert len(collector) == 1
    assert collector[0]["entity_type"] == "none" and collector[0]["entity_id"] == ""
    assert out["alert_count"] == 2


async def test_active_fault_outranks_noisy_resolved_repeats():
    noise = [_alert(f"N{i}", "Auvik Collector Reconnected", "info", "resolved", None,
                    f"2026-08-29T0{i}:00:00.000Z", entity_type=None) for i in range(6)]
    fault = [_alert("F1", "Device Offline", "critical", "created", "DEV-2", "2026-08-29T00:30:00.000Z")]
    out, _ = await _summary(noise + fault)
    top = out["groups"][0]
    assert top["alert_name"] == "Device Offline" and top["active_count"] == 1 and not top["flapping"]


async def test_template_names_pass_through_unaltered():
    raw = "{{deviceName}} interface {{interfaceName}} is down"
    out, _ = await _summary([_alert("T1", raw, "warning", "created", "DEV-1", "2026-08-29T01:00:00.000Z")])
    assert out["groups"][0]["alert_name"] == raw


async def test_request_params_window_and_dismissed():
    _, captured = await _summary([], hours=6, severity="critical")
    path, params = captured[0]
    assert path == "/v1/alert/history/info"
    assert params["filter[detectedTimeAfter]"] == "2026-08-29T06:00:00Z"
    assert params["filter[severity]"] == "critical"
    assert params["filter[dismissed]"] == "false"


async def test_include_dismissed_and_no_window():
    _, captured = await _summary([], hours=0, include_dismissed=True)
    params = captured[0][1]
    assert "filter[dismissed]" not in params and "filter[detectedTimeAfter]" not in params


async def test_no_device_lookup_when_no_device_entities():
    _, captured = await _summary(load("alerts_page2.json")["data"][1:])
    assert [p for p, _ in captured] == ["/v1/alert/history/info"]


async def test_upstream_failure_is_an_error_not_an_empty_summary():
    client = _client({"/v1/alert/history/info": 500}, [])
    out = json.loads(await auvik_alert_summary(client, now=NOW))
    await client.close()
    assert out["error"]["code"] == "UpstreamError"
    assert "groups" not in out


async def test_invalid_severity_makes_no_call():
    captured: list = []
    client = _client({}, captured)
    out = json.loads(await auvik_alert_summary(client, severity="loud"))
    await client.close()
    assert out["error"]["code"] == "ValidationError" and captured == []


async def test_limit_truncates_groups():
    items = [_alert(f"L{i}", f"Alert {i}", "info", "created", "DEV-1", "2026-08-29T01:00:00.000Z")
             for i in range(4)]
    out, _ = await _summary(items, limit=2)
    assert out["returned_count"] == 2 and out["group_count"] == 4 and out["truncated"] is True


# ---------------------------------------------------------------------------
# auvik_config_changes
# ---------------------------------------------------------------------------


async def _changes(body, **kwargs):
    captured: list = []
    client = _client({"/v1/inventory/configuration": body}, captured)
    out = json.loads(await auvik_config_changes(client, now=NOW, **kwargs))
    await client.close()
    return out, captured


async def test_config_changes_per_device_counts_and_times():
    out, captured = await _changes(load("configurations.json"))
    assert captured[0][1]["filter[backupTimeAfter]"] == "2026-08-22T12:00:00Z"
    assert out["backup_count"] == 4
    by_id = {d["device_id"]: d for d in out["devices_changed"]}
    assert sum(d["backup_count"] for d in by_id.values()) == 4
    for d in by_id.values():
        assert d["first_backup"] <= d["last_backup"]
        assert d["backups"] == sorted(d["backups"], reverse=True)
        assert set(d) == {"device_id", "device_name", "site", "backup_count", "running_backup_count",
                          "first_backup", "last_backup", "backups", "backups_truncated"}  # no config text


async def test_config_changes_none_in_window_is_ok_and_empty():
    out, _ = await _changes({"data": [], "links": {}})
    assert "error" not in out
    assert out["devices_changed"] == [] and out["device_count"] == 0


async def test_config_changes_full_history_needs_device():
    captured: list = []
    client = _client({}, captured)
    out = json.loads(await auvik_config_changes(client, hours=0))
    await client.close()
    assert out["error"]["code"] == "ValidationError" and captured == []


async def test_config_changes_device_id_filter():
    _, captured = await _changes({"data": [], "links": {}}, device="123456", hours=0)
    params = captured[0][1]
    assert params["filter[deviceId]"] == "123456" and "filter[backupTimeAfter]" not in params


async def test_config_changes_upstream_failure_is_explicit():
    out, _ = await _changes(500)
    assert out["error"]["code"] == "UpstreamError"

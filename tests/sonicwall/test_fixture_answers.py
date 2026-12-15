"""Answers built from sanitized fixture payloads (spec 219 US1, US3, FR-004, FR-006, SC-005).

The upstream's NSM fetch helpers are replaced with fixtures, so no tenant,
credential or network is used. Serials and names are invented.
"""
from __future__ import annotations

import asyncio
import json

import pytest
from fastmcp import Client

from test_upstream_contract import server  # noqa: F401  (offline, sockets refused)

SECRET_PSK = "Fixture-PSK-9f3c1e7a"
SECRET_COMMUNITY = "fixture-snmp-77d2"


def call(module, tool, args):
    async def run():
        async with Client(module.mcp) as client:
            return await client.call_tool(tool, args, raise_on_error=False)
    return json.loads(asyncio.run(run()).content[0].text)


def device(serial, name, online):
    return {"serialNumber": serial, "friendlyName": name, "liveStatus": online,
            "attributes": {"model": "TZ470"}, "highAvailability": {"role": "standalone"},
            "liveStatusLastDownReason": None if online else "Heartbeat lost",
            "liveStatusLastChangedTime": "2026-12-14T09:00:00Z"}


@pytest.mark.parametrize("devices,verdict", [
    ([device("FX0000000001", "Fixture-Springfield", True)], "all_online"),
    ([device("FX0000000001", "Fixture-Springfield", True),
      device("FX0000000002", "Fixture-Springfield-HA", False)], "degraded"),
    ([device("FX0000000002", "Fixture-Springfield-HA", False)], "down"),
    ([], "unknown_site"),
])
def test_site_status_verdicts(server, monkeypatch, devices, verdict):  # noqa: F811
    monkeypatch.setattr(server, "_resolve", lambda site: devices)
    result = call(server, "sonicwall_site", {"view": "status", "site_or_serial": "Springfield"})
    assert result["data_status"] == "ok"
    assert result["verdict"] == verdict


def test_config_diff_names_keys_and_never_values(server, monkeypatch):  # noqa: F811
    versions = [{"hash": "a" * 40, "time": "2026-12-14T10:00:00Z"},
                {"hash": "b" * 40, "time": "2026-12-13T10:00:00Z"}]
    left = '{\n"vpn": {\n"shared_secret": "Old-PSK-0000",\n"name": "fixture"\n},\n"snmp_community": "public"\n}'
    right = (f'{{\n"vpn": {{\n"shared_secret": "{SECRET_PSK}",\n"name": "fixture"\n}},\n'
             f'"snmp_community": "{SECRET_COMMUNITY}"\n}}')

    def payload(kind, params):
        if kind == "config_versions":
            return versions
        if kind == "config_diff":
            return {"diff": "", "diff1": left, "diff2": right}
        raise AssertionError(kind)
    monkeypatch.setattr(server, "_manager_payload", payload)
    result = call(server, "sonicwall_changes", {"report": "config_diff", "serial_a": "FX0000000001"})
    text = json.dumps(result)
    assert result["data_status"] == "ok"
    assert {"shared_secret", "snmp_community"} <= set(json.dumps(result["changed_keys"]).replace('"', " ").split())
    assert "shared_secret" in result["sensitive_keys_changed"]
    for value in (SECRET_PSK, SECRET_COMMUNITY, "Old-PSK-0000", "public"):
        assert value not in text, value

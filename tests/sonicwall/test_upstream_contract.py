"""The pinned upstream, launched as NetClaw registers it (spec 219 FR-002..FR-006, FR-010).

Offline: no credentials, a failing keyring backend, sweep off, and (in-process)
sockets refused, so every read must come back as data_status=unavailable.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import sys

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from conftest import offline_env

CEILING_TOKENS = 5000


def _stdio(upstream, registration):
    return StdioTransport(command=sys.executable, args=["-u", "server.py"],
                          env=offline_env(registration["env"]), cwd=str(upstream))


async def _tools(upstream, registration):
    async with Client(_stdio(upstream, registration)) as client:
        return await client.list_tools()


def test_stdio_lists_exactly_the_expected_compact_tools(upstream, registration, access):
    names = sorted(t.name for t in asyncio.run(_tools(upstream, registration)))
    assert names == sorted(access["expected_tools"])


def test_manifest_fits_the_5000_token_ceiling(upstream, registration):
    tools = asyncio.run(_tools(upstream, registration))
    payload = json.dumps([t.model_dump(mode="json", exclude_none=True) for t in tools])
    # Same conservative estimate as tests/fortinet/test_manifest_size.py.
    assert len(payload) / 3.4 <= CEILING_TOKENS, len(payload) / 3.4


def test_no_write_shaped_tool_or_parameter(upstream, registration):
    for tool in asyncio.run(_tools(upstream, registration)):
        assert not any(w in tool.name for w in ("set", "create", "delete", "update", "push", "deploy", "commit"))


@pytest.fixture()
def server(upstream, registration, monkeypatch):
    for key, value in offline_env(registration["env"]).items():
        monkeypatch.setenv(key, value)
    for key in ("MSW_API_KEY_READONLY", "MSW_TENANT_ID", "NSM_TENANT_SERIAL", "MSW_TENANT_NAME"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.syspath_prepend(str(upstream))
    for name in ("server", "compact", "nsm_auth"):
        sys.modules.pop(name, None)
    import socket

    def refuse(*_a, **_k):
        raise OSError("offline contract suite")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    module = importlib.import_module("server")
    yield module
    for name in ("server", "compact", "nsm_auth"):
        sys.modules.pop(name, None)


def test_client_refuses_non_get_before_any_io(server):
    nsm_auth = sys.modules["nsm_auth"]
    session = nsm_auth.NsmSession()
    assert session.read_only is True
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        with pytest.raises(nsm_auth.ReadOnlyViolation):
            session.request(method, "/api/manager/anything")


def test_server_never_builds_a_writable_session(upstream):
    for path in upstream.glob("*.py"):
        if path.name != "nsm_auth.py":
            assert "read_only=False" not in path.read_text(), path.name


@pytest.mark.parametrize("tool,args", [
    ("sonicwall_site", {"view": "status", "site_or_serial": "fixture-site"}),
    ("sonicwall_site", {"view": "health_check", "site_or_serial": "fixture-site"}),
    ("sonicwall_fleet", {"report": "summary"}),
    ("sonicwall_fleet", {"report": "vulnerabilities"}),
    ("sonicwall_changes", {"report": "what_changed", "site_or_serial": "fixture-site", "hours": 24}),
])
def test_unavailable_is_never_reported_as_data(server, tool, args):
    async def call():
        async with Client(server.mcp) as client:
            return await client.call_tool(tool, args, raise_on_error=False)
    result = json.loads(asyncio.run(call()).content[0].text)
    assert result["data_status"] == "unavailable"
    # FR-004: an unavailable answer carries no data keys that could read as healthy or zero.
    assert set(result) <= {"data_status", "detail", "areas_unavailable", "not_covered", "hint"}, result


def test_help_works_offline(server):
    async def call():
        async with Client(server.mcp) as client:
            return await client.call_tool("sonicwall_help", {"report": ""})
    groups = json.loads(asyncio.run(call()).content[0].text)["groups"]
    assert len([r for reports in groups.values() for r in reports]) == 46

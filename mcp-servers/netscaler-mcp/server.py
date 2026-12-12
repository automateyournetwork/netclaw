#!/usr/bin/env python3
"""netscaler-mcp: NetClaw's read-only-by-default proxy for the official NetScaler MCP server.

Stdio MCP server (spec 218, issue #399). It forwards to the operator's own
`netscaler/netscaler-mcp-server` container (Tech Preview, pinned by digest,
loopback-only, HTTPS) and enforces what the upstream cannot: an operation
allow-list, bounded output, HA awareness and gated writes. Only this proxy is
registered with OpenClaw; the upstream's `execute_tool` is never exposed.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastmcp import FastMCP  # noqa: E402

from ns_config import Config, ConfigError  # noqa: E402
from ns_service import Service  # noqa: E402

mcp = FastMCP("netscaler-mcp")
_service: Service | None = None


def service() -> Service:
    global _service
    if _service is None:
        _service = Service(Config.from_env())
    return _service


def _configured():
    try:
        return service(), None
    except ConfigError as exc:
        return None, {"outcome": "configuration_error", "message": str(exc),
                      "fix": "See docs/NETSCALER.md; run scripts/netscaler-mcp.sh diagnose"}


@mcp.tool()
async def netscaler_status() -> dict:
    """Show the NetScaler integration posture (TLS, write mode, bounds), confirm the upstream MCP server runs in discovery mode, and report the appliance version and this node's HA role (primary/secondary/standalone)."""
    svc, error = _configured()
    return error or await svc.status()


@mcp.tool()
async def netscaler_discover(query: str, top_k: int = 10, category: str = "") -> dict:
    """Search the NetScaler NITRO catalogue (700+ resources) in natural language. Each match is labelled read (call with netscaler_get), write (gated, netscaler_change) or denied. category: '', config, stat or binding."""
    svc, error = _configured()
    return error or await svc.discover(query, top_k, category)


@mcp.tool()
async def netscaler_get(tool_name: str, name: str = "", attrs: str = "", filter_expr: str = "", args: str = "",
                        limit: int = 0, offset: int = 0) -> dict:
    """Run one READ-ONLY NITRO operation (a catalogue name ending in _get or _stat_get, e.g. lbvserver_get, service_stat_get, hanode_get). name selects one object; attrs limits fields (comma list); filter_expr filters (e.g. curstate:DOWN). Results are paginated (limit/offset) and truncation is reported. Writes, secrets, raw files and running configs are refused."""
    svc, error = _configured()
    return error or await svc.get(tool_name, name, attrs, filter_expr, args, limit or None, offset)


@mcp.tool()
async def netscaler_ha_status() -> dict:
    """Report HA pair health: which node is primary and which is secondary, configured HA status, config-sync setting and sync failure reason, flips and HA error counters."""
    svc, error = _configured()
    return error or await svc.ha_status()


@mcp.tool()
async def netscaler_vserver_diagnose(name: str, kind: str = "lb") -> dict:
    """Explain why a vserver is DOWN or degraded: its state, bound services and service-group members with their states, monitors, SSL certificate binding, and the likely cause. kind: lb, cs, gslb or vpn."""
    svc, error = _configured()
    return error or await svc.vserver_diagnose(name, kind)


@mcp.tool()
async def netscaler_ssl_expiry(within_days: int = 30) -> dict:
    """List SSL certificate-key pairs ordered by days to expiration, flagging expired and soon-expiring certificates (default window 30 days)."""
    svc, error = _configured()
    return error or await svc.ssl_expiry(within_days)


@mcp.tool()
async def netscaler_system_health() -> dict:
    """Summarise system health counters: CPU, packet CPU, management CPU, memory, disk usage, plus HTTP and TCP load counters."""
    svc, error = _configured()
    return error or await svc.system_health()


@mcp.tool()
async def netscaler_gateway_overview() -> dict:
    """Overview of NetScaler Gateway (VPN) vservers and AAA session counters. Read-only; no per-user listing."""
    svc, error = _configured()
    return error or await svc.gateway_overview()


@mcp.tool()
async def netscaler_change(tool_name: str, arguments: dict, approved_by: str = "", change_request: str = "") -> dict:
    """GATED configuration change (add/update/delete or save). Refused unless NETSCALER_ALLOW_WRITES=true, a named human approval, an approved ServiceNow change record (CHG...), and a verified HA primary. Captures a baseline, runs the change, reads back to verify and writes a GAIT record. Reboot, clear config, failover, system users/policies and management-network changes are always refused."""
    svc, error = _configured()
    return error or await svc.change(tool_name, arguments, approved_by, change_request)


if __name__ == "__main__":
    mcp.run()

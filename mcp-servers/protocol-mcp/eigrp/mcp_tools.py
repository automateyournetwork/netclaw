"""Read-only MCP tools for the EIGRP speaker.

Registered onto the protocol-mcp FastMCP instance by ``server.py``.  There is
deliberately no tool that injects, withdraws or alters routes.
"""

from __future__ import annotations

import json

from . import service

_OFF = {"error": "EIGRP not configured. Set NETCLAW_EIGRP "
                 "(e.g. '{\"asn\": 100, \"interface\": \"eth0\", \"originate\": [\"192.0.2.2/32\"]}')."}


async def _conn():
    conn = await service.get_connector()
    if conn is None:
        err = service.status_error()
        return None, json.dumps({**_OFF, "init_error": err} if err else _OFF)
    return conn, None


def register_eigrp_tools(mcp, dumps) -> None:
    """``dumps`` is the server's serializer (GCF with JSON fallback)."""

    @mcp.tool(task=True)
    async def eigrp_get_neighbors() -> str:
        """List EIGRP neighbors (RFC 7868): address, state (pending/up), hold time,
        uptime, K-values, SRTT/RTO and retransmit-queue depth."""
        conn, err = await _conn()
        if err:
            return err
        rows = await conn.get_neighbors()
        return dumps({"summary": conn.summary(), "neighbors": rows, "count": len(rows)})

    @mcp.tool(task=True)
    async def eigrp_get_topology() -> str:
        """EIGRP topology table: every prefix with PASSIVE/ACTIVE state, feasible
        distance, successor, and each neighbor's reported/computed distance with the
        Feasibility Condition (RD < FD) result."""
        conn, err = await _conn()
        if err:
            return err
        rows = await conn.get_topology()
        return dumps({"topology": rows, "count": len(rows)})

    @mcp.tool(task=True)
    async def eigrp_get_routes() -> str:
        """Routes EIGRP would install: PASSIVE destinations with a successor. Display
        only - never installed in the host FIB."""
        conn, err = await _conn()
        if err:
            return err
        rows = await conn.get_routes()
        return dumps({"routes": rows, "count": len(rows), "installed_in_fib": False})

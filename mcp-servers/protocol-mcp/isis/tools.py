"""Read-only MCP tools for the IS-IS speaker (FastMCP conventions of server.py).

``register(mcp, get_speaker, dumps)`` adds three tools to an existing FastMCP
instance; ``get_speaker`` is an awaitable returning the running
``IsisSpeaker`` or ``None`` when IS-IS is not configured.  None of the tools
changes protocol state.
"""

import json
import os
from typing import Awaitable, Callable, Optional

from .core import CircuitConfig, NET_BROADCAST
from .speaker import IsisSpeaker

NOT_CONFIGURED = {"error": "IS-IS not configured. Set NETCLAW_ISIS (JSON) with interface and system_id."}


async def start_from_env(env=None) -> Optional[IsisSpeaker]:
    """Build and start a speaker from ``NETCLAW_ISIS`` (JSON object), or None.

    Example::

        NETCLAW_ISIS='{"interface":"eth1","system_id":"0000.0000.0002",
                       "area":"49.0001","network_type":"point-to-point",
                       "loopback":"10.255.0.2/32","hostname":"netclaw"}'
    """
    env = os.environ if env is None else env
    raw = env.get("NETCLAW_ISIS", "")
    if not raw:
        return None
    from .transport import PacketTransport, iface_ipv4
    cfg = json.loads(raw)
    lb = cfg.get("loopback")
    sp = IsisSpeaker(cfg["system_id"], cfg.get("area", "49.0001"), cfg.get("hostname", ""),
                     [lb] if lb else [], loopback_metric=int(cfg.get("loopback_metric", 0)))
    ifname = cfg["interface"]
    tr = PacketTransport(ifname)
    addr = iface_ipv4(ifname)
    ips = [cfg["ipv4"]] if cfg.get("ipv4") else ([addr[0]] if addr else [])
    sp.add_interface(CircuitConfig(
        name=ifname, mac=tr.mac, ipv4=ips,
        network_type=cfg.get("network_type", NET_BROADCAST),
        hello_interval=int(cfg.get("hello_interval", 10)),
        hello_multiplier=int(cfg.get("hello_multiplier", 3)),
        metric=int(cfg.get("metric", 10))), tr)
    await sp.start()
    return sp


def register(mcp, get_speaker: Callable[[], Awaitable[Optional[IsisSpeaker]]],
             dumps: Callable[..., str] = lambda d, **k: json.dumps(d, indent=2, default=str)):
    """Register isis_get_adjacencies / isis_get_lsdb / isis_get_routes on ``mcp``."""

    @mcp.tool(task=True)
    async def isis_get_adjacencies() -> str:
        """List IS-IS adjacencies (level-2): neighbour system ID, hostname, state
        (Up/Initializing), interface, SNPA, IPv4 next-hop, DIS flag and hold timer."""
        sp = await get_speaker()
        if sp is None:
            return json.dumps(NOT_CONFIGURED)
        rows = sp.adjacencies()
        return dumps({"adjacencies": rows, "count": len(rows)})

    @mcp.tool(task=True)
    async def isis_get_lsdb(lsp_id: Optional[str] = None, detail: bool = False) -> str:
        """Query the IS-IS level-2 link-state database.

        Args:
            lsp_id: optional LSP ID filter, e.g. '0000.0000.0001.00-00'
            detail: include decoded TLVs (areas, hostname, IS/IP reachability)
        """
        sp = await get_speaker()
        if sp is None:
            return json.dumps(NOT_CONFIGURED)
        rows = sp.lsdb(lsp_id, detail)
        return dumps({"lsdb": rows, "count": len(rows)})

    @mcp.tool(task=True)
    async def isis_get_routes() -> str:
        """IP routes an SPF over the IS-IS LSDB yields (read-only; never installed)."""
        sp = await get_speaker()
        if sp is None:
            return json.dumps(NOT_CONFIGURED)
        rows = sp.routes()
        return dumps({"routes": rows, "count": len(rows)})

    return isis_get_adjacencies, isis_get_lsdb, isis_get_routes

"""Read-only MCP tools for the LLDP speaker (configured by NETCLAW_LLDP, JSON)."""
import json
import os
from typing import Awaitable, Callable, Optional

from .speaker import LldpSpeaker

NOT_CONFIGURED = {"error": "LLDP not configured. Set NETCLAW_LLDP (JSON) with at least interface."}


async def start_from_env(env=None) -> Optional[LldpSpeaker]:
    """NETCLAW_LLDP='{"interface":"eth1","port_id":"eth1","sys_name":"netclaw-edge","mgmt_ipv4":"172.31.254.2","tx_interval":30}'"""
    env = os.environ if env is None else env
    raw = env.get("NETCLAW_LLDP", "")
    if not raw:
        return None
    from .transport import PacketTransport
    cfg = json.loads(raw)
    tr = PacketTransport(cfg["interface"])
    sp = LldpSpeaker(tr, cfg.get("port_id", cfg["interface"]), cfg.get("sys_name", "netclaw-edge"),
                     cfg.get("sys_desc", "NetClaw Edge Border"), cfg.get("mgmt_ipv4"),
                     int(cfg.get("tx_interval", 30)), int(cfg.get("ttl", 120)))
    await sp.start()
    return sp


def register(mcp, get_speaker: Callable[[], Awaitable[Optional[LldpSpeaker]]],
             dumps: Callable[..., str] = lambda d, **k: json.dumps(d, indent=2, default=str)):
    @mcp.tool(task=True)
    async def lldp_get_neighbors() -> str:
        """List LLDP neighbours heard on the Border's interface: chassis, port, system name, capabilities, TTL remaining."""
        sp = await get_speaker()
        if sp is None:
            return json.dumps(NOT_CONFIGURED)
        rows = sp.neighbors()
        return dumps({"neighbors": rows, "count": len(rows)})

    @mcp.tool(task=True)
    async def lldp_get_status() -> str:
        """LLDP speaker status: our chassis/port identity, frames sent and received, neighbour count."""
        sp = await get_speaker()
        if sp is None:
            return json.dumps(NOT_CONFIGURED)
        return dumps(sp.summary())

    return lldp_get_neighbors, lldp_get_status

"""Read-only MCP tools for the HSRP and VRRP speakers.

NETCLAW_HSRP='{"interface":"eth1","address":"172.31.254.2","version":2,"groups":[{"group":1,"virtual_ip":"172.31.254.6","priority":50}]}'
NETCLAW_VRRP='{"interface":"eth1","address":"172.31.254.2","groups":[{"vrid":1,"virtual_ips":["172.31.254.4"],"priority":50}]}'"""
import json
import os
from typing import Awaitable, Callable, Optional

NOT_HSRP = {"error": "HSRP not configured. Set NETCLAW_HSRP (JSON) with interface, address and groups."}
NOT_VRRP = {"error": "VRRP not configured. Set NETCLAW_VRRP (JSON) with interface, address and groups."}


async def hsrp_from_env(env=None):
    env = os.environ if env is None else env
    raw = env.get("NETCLAW_HSRP", "")
    if not raw:
        return None
    from .hsrp import HsrpSpeaker
    from .transport import HsrpTransport
    cfg = json.loads(raw)
    tr = HsrpTransport(cfg["interface"], cfg["address"])
    from lldp.transport import iface_mac
    sp = HsrpSpeaker(tr, cfg["address"], cfg["groups"], int(cfg.get("version", 2)), iface_mac(cfg["interface"]))
    await sp.start()
    return sp


async def vrrp_from_env(env=None):
    env = os.environ if env is None else env
    raw = env.get("NETCLAW_VRRP", "")
    if not raw:
        return None
    from .transport import VrrpTransport
    from .vrrp import VrrpSpeaker
    cfg = json.loads(raw)
    sp = VrrpSpeaker(VrrpTransport(cfg["interface"], cfg["address"]), cfg["address"], cfg["groups"])
    await sp.start()
    return sp


def register(mcp, get_hsrp: Callable[[], Awaitable[Optional[object]]], get_vrrp: Callable[[], Awaitable[Optional[object]]],
             dumps: Callable[..., str] = lambda d, **k: json.dumps(d, indent=2, default=str)):
    @mcp.tool(task=True)
    async def hsrp_get_groups() -> str:
        """HSRP groups the Border participates in: state (initial/learn/listen/speak/standby/active), active and standby router, virtual IP and MAC, timers."""
        sp = await get_hsrp()
        return json.dumps(NOT_HSRP) if sp is None else dumps({"groups": sp.groups_view(), "count": len(sp.groups)})

    @mcp.tool(task=True)
    async def hsrp_get_status() -> str:
        """HSRP speaker status: interface, version, group count, group states, malformed packets seen."""
        sp = await get_hsrp()
        return json.dumps(NOT_HSRP) if sp is None else dumps(sp.summary())

    @mcp.tool(task=True)
    async def vrrp_get_groups() -> str:
        """VRRPv3 virtual routers the Border participates in: state (backup/master), master address and priority, virtual IPs and MAC, timers."""
        sp = await get_vrrp()
        return json.dumps(NOT_VRRP) if sp is None else dumps({"groups": sp.groups_view(), "count": len(sp.routers)})

    @mcp.tool(task=True)
    async def vrrp_get_status() -> str:
        """VRRP speaker status: interface, group count, group states."""
        sp = await get_vrrp()
        return json.dumps(NOT_VRRP) if sp is None else dumps(sp.summary())

    return hsrp_get_groups, hsrp_get_status, vrrp_get_groups, vrrp_get_status

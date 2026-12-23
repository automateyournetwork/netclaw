"""FastMCP tool surface for the Edge Border (loopback, bearer token). See contracts/catalyst-edge-mcp-tools.md."""
from __future__ import annotations
import os
from fastmcp import FastMCP
from runtime import Runtime
from policy import PolicyError

mcp = FastMCP("catalyst-edge")
_rt: Runtime | None = None


def rt() -> Runtime:
    global _rt
    _rt = _rt or Runtime()
    return _rt


def _svc_session(role="read-only"):
    # MCP callers are the operator's NetClaw on the loopback; HUD users carry their own device privilege.
    return {"id": "mcp", "user": os.environ.get("C9K_USERNAME", "service"), "role": role, "privilege": 1}


@mcp.tool
def edge_status() -> dict:
    """Border health, feeds and the switch's IOx/app state read right now."""
    r = rt(); out = r.health()
    try:
        out["device"] = r.device().state()
    except Exception as exc:
        out["device"] = {"error": type(exc).__name__}
    return out


@mcp.tool
def device_show(command: str) -> str:
    """Run an allow-listed, read-only show command on the switch."""
    return rt().device().show(command)


@mcp.tool
def events_search(text: str = "", min_severity: int = 7, limit: int = 50) -> list:
    """Search the 24 h device event store."""
    return rt().events.search(text=text or None, min_severity=min_severity, limit=limit)


@mcp.tool
def feeds_status() -> dict:
    """Listening feed health, gaps and shedding."""
    r = rt(); return {"feeds": r.feeds.status(), "events": r.events.stats()}


@mcp.tool
def install_manifest() -> str:
    """Every device change this deployment owns, with its removal."""
    p = os.environ.get("NETCLAW_EDGE_MANIFEST", "/var/lib/netclaw/manifest.json")
    return open(p).read() if os.path.exists(p) else "No manifest recorded yet."


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=int(os.environ.get("NETCLAW_EDGE_MCP_PORT", "8765")))

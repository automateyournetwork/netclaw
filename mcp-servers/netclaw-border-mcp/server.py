#!/usr/bin/env python3
"""NetClaw Border MCP service for an Itential gateway (spec 219).

FastMCP streamable-http at /mcp on 127.0.0.1 only. The co-located Itential
gateway registers it as its `netclaw-border` MCP server; Platform workflows and
FlowAI agents see these tools. Bearer token required (32+ chars); without one
the service refuses to start. Not an agent MCP (never in openclaw.json).
"""
import hashlib
import hmac
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core
from fastmcp import FastMCP

HOST = "127.0.0.1"
PORT = int(os.environ.get("NETCLAW_BORDER_MCP_PORT", "8766"))
RO = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
JOB = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}

mcp = FastMCP("netclaw-border", instructions=(
    "NetClaw Border. It fronts a NetClaw Risk: domain work is done by its members, "
    "always through the Border. Pass platform_ref (job id or agent session id) so the "
    "Border audit links back to the Platform. ask/delegate return a job_id; poll job_result."))


@mcp.tool(annotations=RO)
async def border_status(platform_ref: str = "") -> dict:
    """Border identity, Risk name, peers and member health."""
    return await core.border_status(platform_ref)


@mcp.tool(annotations=RO)
async def risk_members(platform_ref: str = "") -> dict:
    """Members of this Border's Risk and the capabilities the Border exposes for each."""
    return await core.risk_members(platform_ref)


@mcp.tool(annotations=RO)
async def member_capabilities(member: str, platform_ref: str = "") -> dict:
    """Capabilities of one member, each marked read or write (writes are refused until approvals exist)."""
    return await core.member_capabilities(member, platform_ref)


@mcp.tool(annotations=RO)
async def audit_lookup(request_id: str = "", platform_ref: str = "", limit: int = 20) -> dict:
    """Border audit records for Platform calls, by request id or Platform job/session reference."""
    return await core.audit_lookup(request_id or None, platform_ref or None, limit)


@mcp.tool(annotations=JOB)
async def ask(prompt: str, platform_ref: str = "") -> dict:
    """Ask the NetClaw Border agent (it may delegate to members). Returns a job_id; poll job_result."""
    return await core.ask(prompt, platform_ref)


@mcp.tool(annotations=JOB)
async def delegate(member: str, capability: str, request_text: str, platform_ref: str = "") -> dict:
    """Have the Border delegate a read-only capability to one of its members. Returns a job_id."""
    return await core.delegate(member, capability, request_text, platform_ref)


@mcp.tool(annotations=RO)
async def job_result(job_id: str, platform_ref: str = "") -> dict:
    """Status/result of an ask or delegate job (waits up to 20 s). status=running means call again."""
    return await core.job_result(job_id, platform_ref)


@mcp.tool(annotations=RO)
async def hud_page(platform_ref: str = "") -> dict:
    """The Border HUD as an HTML snapshot (identity, peers, members and capabilities, recent Platform calls). Show data.html to a person."""
    return await core.hud_page(platform_ref)


@mcp.tool(annotations=RO)
async def hud_signin(platform_ref: str) -> dict:
    """One-time link to the live NetClaw HUD for the person who started this NetClaw HUD job.
    platform_ref must be the running job's id ($var.job._id); the Border checks the job, the person and their groups with the Platform."""
    return await core.hud_signin(platform_ref)


def member_tool(spec: dict):
    """A Border tool for one member: pick a capability from its list; the Border routes and audits it."""
    from typing import Literal
    member = spec["member"]
    names = tuple(c["name"] for c in spec["capabilities"])
    Capability = Literal[names]  # noqa: N806 - becomes the tool's enum

    async def fn(capability: Capability, request_text: str, platform_ref: str = "") -> dict:
        return await core.delegate(member, capability, request_text, platform_ref)

    lines = [f"- {c['name']}" + (f": {c['summary']}" if c["summary"] else "") for c in spec["capabilities"]]
    doc = (f"NetClaw member '{member}', fronted by the Border (never reached directly; every call audited). "
           f"Choose one read-only capability and describe the request in request_text. Returns a job_id; "
           f"poll job_result.\nCapabilities:\n" + "\n".join(lines))
    return mcp.tool(name=f"member_{member}", description=doc[:4000], annotations=JOB)(fn)


async def register_member_tools(attempts: int = 30, delay_s: float = 4.0) -> list:
    """Add one tool per active member. Members can still be starting, so retry for a while."""
    import asyncio
    for _ in range(attempts):
        try:
            specs = await core.member_tool_specs()
        except Exception:
            specs = []
        if specs:
            for spec in specs:
                member_tool(spec)
            return [s["member"] for s in specs]
        await asyncio.sleep(delay_s)
    return []


class BearerGate:
    """ASGI front: only a matching bearer reaches MCP."""

    def __init__(self, app, token: str):
        self.app, self.digest = app, hashlib.sha256(token.encode()).digest()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            header = dict(scope["headers"]).get(b"authorization", b"").decode()
            token = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
            if not (token and hmac.compare_digest(hashlib.sha256(token.encode()).digest(), self.digest)):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain"), (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"unauthorized"})
                return
        await self.app(scope, receive, send)


def app():
    token = os.environ.get("NETCLAW_BORDER_MCP_TOKEN", "")
    if len(token) < 32:
        sys.exit("NETCLAW_BORDER_MCP_TOKEN (>=32 chars) is required; refusing to start unauthenticated")
    import asyncio
    added = asyncio.run(register_member_tools())
    print(f"netclaw-border-mcp: member tools for {added or 'no members (only Border tools)'}", file=sys.stderr, flush=True)
    inner = mcp.http_app(path="/mcp", stateless_http=True, host_origin_protection=True,
                         allowed_hosts=["127.0.0.1:*", "localhost:*"], allowed_origins=[])
    return BearerGate(inner, token)


def main():
    import uvicorn
    uvicorn.run(app(), host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

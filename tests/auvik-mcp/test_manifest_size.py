"""Manifest token budget for auvik-mcp. Spec 220, FR-006 / SC-004.

Measured the same way as tests/fortinet/test_manifest_size.py: the JSON of
every tool's name, description and inputSchema, divided by 3.4 characters
per token (conservative).

When spec 220 began, the spec 036 server measured 6,956 tokens for 20 tools,
already over NetClaw's 5,000 ceiling, and had no manifest test. Spec 220 adds
two tools and pays for them by tightening descriptions, so the server must
not grow past that baseline. Most of what remains is the input schema
(``Optional[str]`` parameters render as anyOf string/null); reaching 5,000
needs schema changes that alter parameter types, which is left to the
maintainer (spec 220 research R5).

Runs with no Auvik tenant.
"""

from __future__ import annotations

import asyncio
import json

SPEC_036_BASELINE = 6956
NETCLAW_CEILING = 5000


def _manifest() -> tuple[str, int]:
    import auvik_mcp_server as server

    tools = asyncio.run(server.mcp.list_tools())
    payload = [
        {"name": t.name, "description": t.description or "", "inputSchema": t.parameters}
        for t in tools
    ]
    return json.dumps(payload), len(tools)


def test_manifest_does_not_grow_past_spec_036_baseline():
    text, count = _manifest()
    tokens = int(len(text) / 3.4)
    assert count == 22
    assert tokens <= SPEC_036_BASELINE, (
        f"auvik-mcp manifest is ~{tokens} tokens for {count} tools; the spec 036 "
        f"baseline was {SPEC_036_BASELINE}. Tighten descriptions before adding more."
    )


def test_every_tool_has_a_description():
    import auvik_mcp_server as server

    for tool in asyncio.run(server.mcp.list_tools()):
        assert (tool.description or "").strip(), tool.name

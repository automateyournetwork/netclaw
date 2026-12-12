"""MCP client for the official NetScaler MCP server (spec 218).

Fixed destination (NETSCALER_MCP_URL), certificate-verified TLS, no redirects,
no proxy environment, bounded response size. The upstream must run in its
default `discovery` tool mode (exactly `discover_tool` and `execute_tool`).
"""
from __future__ import annotations

import json
import ssl
from contextlib import asynccontextmanager

from ns_config import Config

MAX_UPSTREAM_BYTES = 4 * 1024 * 1024
REQUIRED_TOOLS = frozenset({"discover_tool", "execute_tool"})


class UpstreamError(RuntimeError):
    """The upstream could not be reached, refused, or answered out of contract."""


def ssl_context(config: Config):
    if not config.tls:
        return False
    if config.ca_bundle:
        return ssl.create_default_context(cafile=config.ca_bundle)
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover - certifi is a declared dependency
        return ssl.create_default_context()


async def _bound(response):
    if 300 <= response.status_code < 400:
        raise UpstreamError("upstream redirect refused")
    length = response.headers.get("content-length")
    if length and (not length.isdecimal() or int(length) > MAX_UPSTREAM_BYTES):
        raise UpstreamError("upstream response larger than 4 MiB refused")


class Session:
    def __init__(self, client):
        self.client = client

    async def tool_names(self) -> set[str]:
        names, cursor = set(), None
        for _ in range(4):
            page = await self.client.list_tools(cursor=cursor)
            names.update(tool.name for tool in page.tools)
            cursor = page.next_cursor
            if cursor is None:
                return names
        raise UpstreamError("upstream tool list did not end after 4 pages (is TOOL_MODE=all set?)")

    async def call(self, tool: str, arguments: dict) -> str:
        result = await self.client.call_tool(tool, arguments)
        if len(result.model_dump_json()) > MAX_UPSTREAM_BYTES:
            raise UpstreamError("upstream result larger than 4 MiB refused")
        if getattr(result, "is_error", False):
            text = " ".join(getattr(b, "text", "") for b in result.content)[:500]
            raise UpstreamError(f"upstream tool error: {text or 'no detail'}")
        blocks = [b for b in result.content if getattr(b, "type", None) == "text"]
        if len(blocks) != 1:
            structured = getattr(result, "structured_content", None)
            if isinstance(structured, dict) and isinstance(structured.get("result"), str):
                return structured["result"]
            raise UpstreamError("upstream returned no single text result")
        return blocks[0].text


class Upstream:
    """Opens one MCP session per NetClaw tool call (the upstream is stateless HTTP)."""

    def __init__(self, config: Config):
        self.config = config

    @asynccontextmanager
    async def session(self):
        import httpx2
        from mcp.client.client import Client
        from mcp.client.streamable_http import streamable_http_client
        headers = {"Accept-Encoding": "identity"}
        if self.config.token:
            headers["Authorization"] = "Bearer " + self.config.token
        failure = None
        try:
            async with httpx2.AsyncClient(verify=ssl_context(self.config), trust_env=False,
                                          follow_redirects=False, timeout=self.config.timeout,
                                          headers=headers, event_hooks={"response": [_bound]}) as http:
                async with Client(streamable_http_client(self.config.url, http_client=http,
                                                         max_sse_event_size=MAX_UPSTREAM_BYTES),
                                  mode="legacy", read_timeout_seconds=self.config.timeout,
                                  input_required_max_rounds=0) as client:
                    try:
                        yield Session(client)
                    except Exception as exc:  # surfaced after the transport closes
                        failure = exc
        except UpstreamError:
            raise
        except Exception as exc:
            if failure is None:
                raise UpstreamError(_describe(exc)) from None
        if failure is not None:
            raise failure


def _describe(exc: BaseException) -> str:
    """Name the failure class without echoing URLs with tokens or response bodies."""
    chain, seen = [], exc
    for _ in range(12):  # unwrap (anyio) exception groups and causes
        if seen is None:
            break
        chain.append(seen)
        if getattr(seen, "exceptions", None):
            seen = seen.exceptions[0]
        else:
            seen = seen.__cause__ or seen.__context__
    detail = " ".join(f"{type(e).__name__}: {e}" for e in chain)
    if "CERTIFICATE_VERIFY_FAILED" in detail or "certificate verify failed" in detail:
        return "TLS certificate verification failed for the upstream MCP server (check NETSCALER_MCP_CA_BUNDLE)"
    if "401" in detail or "Unauthorized" in detail:
        return "upstream refused the request: 401 (check NETSCALER_MCP_TOKEN / OAuth issuer)"
    if "WRONG_VERSION_NUMBER" in detail or "wrong version number" in detail:
        return "upstream is not speaking TLS on this port (is the upstream running with MCP_SERVER_PROTOCOL=https?)"
    return f"upstream MCP server unreachable or out of contract ({type(chain[-1]).__name__})"


def parse_json(text: str):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None

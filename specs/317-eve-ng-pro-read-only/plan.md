# Implementation Plan: EVE-NG Pro support and a read-only mode

**Branch**: `317-eve-ng-pro-read-only` | **Date**: 2026-12-31 | **Spec**: [spec.md](spec.md)

## Summary

Correct the shared EVE-NG client so every tool gets the fixes, then add read-only mode on top. See [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.10+
**Primary Dependencies**: unchanged (`fastmcp==4.1.2`, `mcp==2.3.0`, `httpx`)
**Testing**: standalone `unittest` scripts next to the existing EVE-NG tests, with no EVE-NG host, plus a live read-only run
**Constraints**: Community behavior stays the same, and all 39 tools stay available by default

## Changes

| File | Change |
|---|---|
| `eve_client.py` | Reported ports, cache headers, lab paths, path checks, request check for read-only mode |
| `tools_config.py` | Config sets, summaries without text |
| `tools_node.py` | Real ports in the node list, no password fields |
| `mcp_init.py`, `tools_*.py` | Tool annotations |
| `eve_ng_mcp_server.py` | The 13 tools offered in read-only mode |
| `README.md`, `.env.example` | `EVE_READ_ONLY`, port behavior |

## Compatibility

- One new optional setting, off by default.
- Console tools now return an error in cases where they used to guess on Professional.
- `eve_list_nodes` returns a port number, or null, in `console_port`; the type moves to `console_type`.
- Reverting the commits restores the old behavior. Nothing is stored.

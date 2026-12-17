# Spec 235: ISE MCP fixes for FastMCP 4.x and ISE 3.4 (issue #473)

**Release:** 2.1.12 · **Reporter:** slgfire · **Issue:** https://github.com/automateyournetwork/netclaw/issues/473

## Problem
Against Cisco ISE 3.4 with the pinned ISE_MCP commit `1374165`, 17 of 65 read tools fail.

## Requirements
- FR-1: Tools whose endpoint returns a top-level JSON array return a dict (`{"response": [...]}`) so FastMCP 4.x accepts them.
- FR-2: Node-scoped endpoints (`system_certificates`, `node_interfaces`, `profiles`) never send the literal `{self.no_https_url}`. They take `query_params.hostname`, or, when absent, run once per node listed by `/api/v1/deployment/node` and return `{"nodes": {host: result}}`. A hostname is limited to `[A-Za-z0-9._-]` so it cannot alter the path.
- FR-3: `ISE_VERIFY_SSL` keeps its original case when it is a CA bundle path; only the `true`/`false` comparison is case-insensitive.
- FR-4: `rate_limit_info` no longer reads aiolimiter's private `_tokens`; it reports `has_capacity`.
- FR-5: `telemetry_transport_gateway_settings` (removed in ISE 3.4) and `trustsec_sgacl_nbar_apps` (404 on 3.4) are no longer registered.
- FR-6: Fixes are delivered through `config/fastmcp-external-patches.json` (hash-pinned to the reviewed commit; drift refuses to patch). No upstream push.

## Out of scope (noted for follow-up)
- A get-by-id tool for ERS objects.
- Per-version endpoint gating (NBAR apps may still exist on ISE 3.3 and earlier).

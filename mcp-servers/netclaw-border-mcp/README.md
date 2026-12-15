# netclaw-border-mcp (spec 222, experimental)

The NetClaw Border as an MCP service for the Itential gateway it runs beside.
An Itential Platform sees **only the Border**: workflows and FlowAI agents call these
tools through the gateway, and the Border reaches its Risk members through its own
routing and delegation. Members are never exposed.

Not an agent MCP: it is never registered in `openclaw.json`. The gateway registers it in
its own `mcp_servers` as `netclaw-border` (streamable-http, `http://127.0.0.1:8766/mcp`).

| Tool | Kind | What it does |
|------|------|--------------|
| `border_status` | read | Risk name, role, peers, member health |
| `risk_members` | read | Members and the capabilities the Border exposes for each |
| `member_capabilities` | read | One member's capabilities, each marked read or write |
| `audit_lookup` | read | Border audit records by request id or Platform job/session ref |
| `ask` | job | A turn with the Border agent (it may delegate) → `job_id` |
| `delegate` | job | Border delegates one read capability to one member → `job_id` |
| `job_result` | read | Poll a job (waits up to 20 s) |

- **Auth:** `Authorization: Bearer $NETCLAW_BORDER_MCP_TOKEN` (32+ chars). It refuses to start without one. Loopback bind, host/origin protection.
- **Writes:** capabilities that look like changes are refused until the Work Center approvals bridge (the 2.1 approvals spec).
- **Audit:** every call (allowed or refused) appends one JSON line to
  `$OPENCLAW_STATE_DIR/netclaw-federation/itential-calls.jsonl` with `request_id`, the caller
  (`itential-gateway:<cluster>`), `platform_ref`, tool, member, decision, outcome and duration.
  If the audit cannot be written, the call is refused.
- **Tests:** `tests/itential-gateway/test_border_mcp.py`.

See `docs/NETCLAW-ON-ITENTIAL-GATEWAY.md`.

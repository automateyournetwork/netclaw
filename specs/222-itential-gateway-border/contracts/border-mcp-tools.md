# Contract: `netclaw-border` MCP service (what the Platform sees)

- **Transport**: MCP streamable-http at `http://127.0.0.1:8766/mcp` inside the container. The only caller is the co-located Itential gateway, through its `mcp_servers` entry.
- **Auth**: `Authorization: Bearer <NETCLAW_BORDER_MCP_TOKEN>` (32+ characters, generated at provisioning, stored 0600 on the volume and as the gateway's header value). A missing or wrong token gets 401, and no tool list is returned.
- **Envelope**: every tool returns `{ok, tool, request_id, data | error:{code, message}, observed_at}`.
- **Audit**: every call appends one Platform call record (see data-model).
- **Common optional argument**: `platform_ref: string` (≤128 chars): the Itential job id or agent session id, copied into the audit record.

| Tool | Annotations | Arguments | Returns |
|---|---|---|---|
| `border_status` | read-only | — | Border id, Risk name, version, uptime, gateway cluster id, peers count, members `[{id, state, scope}]` |
| `risk_members` | read-only | — | Members with state and the capability names the Border exposes for each |
| `member_capabilities` | read-only | `member: string` | Capability list for one member: name, description, access (read/write) |
| `audit_lookup` | read-only | `request_id?: string`, `platform_ref?: string`, `limit?: int ≤ 50` | Matching Platform call records |
| `ask` | not read-only, open-world | `prompt: string (≤ 8000)` | `{job_id, status: running}`. Runs one Border agent turn under the Platform caller's grants |
| `delegate` | not read-only | `member: string`, `capability: string`, `request_text: string` (≤ 8000 chars) | `{job_id, status: running}`. The Border checks the member scope, refuses change-shaped capabilities, and routes through its own daemon (`/n2n/route`) over iN2N |
| `job_result` | read-only | `job_id: string` | `{status: running \| done \| error, result?}`. Waits up to 20 s |

## Error codes

| Code | Meaning |
|---|---|
| `unauthorized` | Bad or missing bearer (HTTP 401, before MCP) |
| `denied` | The Border grant check refused the call (read-only default, unknown member or capability) |
| `member_unavailable` | Member not running or not enrolled |
| `platform_unavailable` | Reserved for later 2.1 tools that call back to the Platform |
| `invalid_argument` | Schema violation |
| `internal` | Unexpected error (details redacted) |

## Guarantees

- No tool exposes a member endpoint, key or address.
- Write-capable member capabilities return `denied` until the 2.1 approvals spec adds approvals.

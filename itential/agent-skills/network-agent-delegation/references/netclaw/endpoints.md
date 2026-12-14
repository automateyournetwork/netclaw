# NetClaw: tools and inputs

Each tool is a Gateway 5 MCP service. The same names exist on every NetClaw cluster; the cluster
(for example `NetClaw`) selects the Border. Every tool accepts `platform_ref` (string): pass the
current session or job id.

| Tool | Inputs | Returns |
|---|---|---|
| `netclaw-border_border_status` | `platform_ref` | `data`: Border identity, Risk name, peer count, member health |
| `netclaw-border_risk_members` | `platform_ref` | `data.members[]`: `name`, `state`, `capabilities[]` |
| `netclaw-border_member_capabilities` | `member`, `platform_ref` | each capability with `access` read or write |
| `netclaw-border_delegate` | `member`, `capability`, `request_text`, `platform_ref` | `data.job_id`, `data.status` = `running` |
| `netclaw-border_ask` | `prompt`, `platform_ref` | `data.job_id` |
| `netclaw-border_job_result` | `job_id`, `platform_ref` | `data.status` (`running`, `done` or `error`), `data.result` (text), `data.code` on error |
| `netclaw-border_audit_lookup` | `request_id` or `platform_ref`, `limit` (default 20) | audit records |

Every response has `ok` (boolean), `tool`, `request_id` and `observed_at`. On failure `ok` is
false and `error` holds a code and message.

Error strings worth matching:
- `denied`: an unknown member, or a write-shaped capability (refused until approvals exist).
- `member_unavailable`: the member is not live, or could not take the job.
- Job `code` `timeout` or `internal`: the job failed after it started.
- `No connection found to Gateway with cluster id`: the gateway is reconnecting.

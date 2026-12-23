# Contract: `catalyst-edge-mcp` tools

FastMCP server, streamable-http, bearer-token auth, loopback bind inside the container. Writes are flagged and gated (constitution MCP standards). Every call writes an audit record. Required privilege: the caller's device privilege (see hud-device-auth.md).

| Tool | Class | Min privilege | Purpose |
|---|---|---|---|
| `edge_status` | read | 1 | Border health, resource use, feed status, IOx/app state as read from the switch now |
| `device_get` | read | 1 | RESTCONF/NETCONF get of an operational or config path |
| `device_show` | read | 1 | Allow-listed `show` commands (read-only CLI) |
| `events_search` | read | 1 | Query the 24 h event store by time, severity, text, component |
| `feeds_status` | read | 1 | Feed health, last received, gaps, shedding |
| `change_propose` | write-prepare | 15 | Build a diff for create/update/delete; no device change; returns `proposal_id` |
| `change_approve` | write-gate | 15 | Human approval of a specific proposal (protected targets need elevated approval) |
| `change_apply` | write | 15 | Lock, snapshot, confirmed-commit, verify (pyATS before/after), commit or roll back |
| `change_rollback` | write | 15 | Restore the snapshot of a given proposal |
| `guestshell_run` | read/write | 1 / 15 | On-box command via Guest Shell; configuration commands follow the full change sequence |
| `risk_capture` | read | 1 | Ask the pyATS Member for a state capture or compare |
| `install_manifest` | read | 1 | Show every device change this deployment owns |

**Refusals** (explicit and audited): privilege 0; read-only user calling a write tool; protected target without elevated approval; a held lock; an unexpected device state ("IOx disabled", "app missing") during apply; commands on the forbidden list (`reload`, `write erase`, `format`).

**Error shape**: `{ok:false, code, message, retryable, device_state}`; no credential, token or key ever appears in a message or log.

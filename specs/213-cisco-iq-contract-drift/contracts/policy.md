# Contract: Cisco IQ agent policy (spec 213)

File: `config/cisco-iq-policy.json`. Schema: `specs/191-cisco-iq-mcp/contracts/policy.schema.json`.

| Member | Value |
|---|---|
| `allow` | `discover`, `describe`, `query`; each `verified: true`, `source: "https://iq.cisco.com/apidocs/mcp-server#tools (quoted verbatim in issue #391)"`, `verified_at: "2026-12-08"` |
| `deny` | `mutate` (reason: the only documented write tool) |
| `deny_patterns[0]` | `(^|[_\-.])(create|update|delete|remove|write|set|put|post|patch|modify|edit|execute|exec|mutate|deactivate|push|deploy|reboot|reload|approve|submit|assign|close|open_case|import|upload)([_\-.]|$)` |
| `deny_patterns[1]` | `^(run|apply)([_\-.]|$)` (leading verb only) |

`policy-check --documented` classifies the documented set and MUST print `allowed: discover, describe, query`, `denied: mutate`, `unlisted: -`.

Order: `deny` names, then patterns, then `allow`. Deny always wins. Unlisted names are blocked by default. Without DefenseClaw this is enforced by agent instructions, not a hard per-tool gate.

# Contract: netapi-mcp registration (spec 217)

## Shipped template (`config/openclaw.json`)

```json
"netapi-mcp": {
  "url": "https://mcp.netapi.com/mcp/public",
  "transport": "streamable-http"
}
```

- No `headers`, `env`, `command` or `args`. Nothing is sent but the MCP request itself.
- `transport` is mandatory: OpenClaw selects legacy SSE for a bare `url`, and NetAPI serves Streamable HTTP only.
- Not listed in `config/mcp-env-defaults.json` (no variable in the entry).

## Account mode (runtime only, written by `scripts/netapi-enable.sh account`)

```json
"netapi-mcp": {
  "url": "https://mcp.netapi.com/mcp",
  "transport": "streamable-http",
  "headers": { "Authorization": "Bearer ${NETAPI_TOKEN}" },
  "env": { "NETAPI_TOKEN": "${NETAPI_TOKEN}" }
}
```

- The header is a template. The value lives only in the private runtime `.env` (`0600`), written from stdin.
- `scripts/netapi-enable.sh public` restores the shipped template entry. `--purge-token` also removes `NETAPI_TOKEN` from `.env`.
- Re-running the installer may restore the shipped keyless entry; re-run `account` afterwards. Falling back to keyless is the safe direction.

## Admin CLI (`scripts/netapi-enable.sh` -> `scripts/netapi.py`)

| Command | Effect | Network |
|---|---|---|
| `status [--json]` | mode (`public`/`account`/`custom`/`absent`), endpoint, token set (boolean), env mode | none |
| `account --token-stdin [--dry-run]` | store token, switch to account entry, private backup of `.env` | none |
| `account` (token already stored) | switch to account entry | none |
| `public [--purge-token] [--dry-run]` | restore the keyless entry | none |
| `diagnose [--live] [--json]` | offline: registration shape, transport, token presence/permissions; `--live`: `initialize` + `tools/list` only | only with `--live` |
| `policy-check --tools-file F \| --live` | classify tool names against `config/netapi-policy.json` | only with `--live` |

Findings: `NOT_ENABLED`, `WRONG_TRANSPORT`, `TOKEN_UNSET`, `ENV_PERMISSIONS`, `TRANSPORT_FAILURE`, `AUTH_FAILURE`, `ZERO_TOOLS`, `OK`.

Secrets: any `--token`/`--key`/`--bearer`-style argument is refused; output passes through redaction.

## Environment

| Variable | Class | Required | Notes |
|---|---|---|---|
| `NETAPI_TOKEN` | secret | optional | Free NetAPI account API token. Only used in account mode |

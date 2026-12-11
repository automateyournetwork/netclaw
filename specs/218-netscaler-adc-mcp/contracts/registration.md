# Contract: registration and environment

`config/openclaw.json`:

```json
"netscaler-mcp": {
  "command": "python3",
  "args": ["-u", "scripts/component-launch.py", "netscaler", "--server", "netscaler-mcp"],
  "transport": "stdio",
  "env": { "NETSCALER_MCP_URL": "${NETSCALER_MCP_URL}", "...": "one ${NAME} reference per variable below" }
}
```

The upstream container is NOT registered. `config/installer-access.json` component `netscaler`:
servers `[netscaler-mcp]`, script `mcp-servers/netscaler-mcp/server.py`, the nine expected tools.

| Variable | Default (`config/mcp-env-defaults.json`) | Class |
|---|---|---|
| `NETSCALER_MCP_URL` | `https://127.0.0.1:10443/mcp` | private |
| `NETSCALER_MCP_CA_BUNDLE` | empty (uses `~/.openclaw/netscaler/tls/ca.pem` if present, else certifi) | private |
| `NETSCALER_MCP_TOKEN` | empty | secret |
| `NETSCALER_LAB_INSECURE` | `false` | public |
| `NETSCALER_ALLOW_WRITES` | `false` | public |
| `NETSCALER_ALLOW_SECONDARY` | `false` | public |
| `NETSCALER_MAX_RECORDS` | `50` (1-500) | public |
| `NETSCALER_MAX_CHARS` | `60000` (2,000-400,000) | public |
| `NETSCALER_TIMEOUT` | `30` (1-120 s) | public |
| `SERVICENOW_INSTANCE_URL`, `SERVICENOW_USERNAME`, `SERVICENOW_PASSWORD` | shared | for gated writes only |

Launcher-only (not passed to the proxy): `NETSCALER_NSIP`, `NETSCALER_NITRO_USER`,
`NETSCALER_NITRO_PASSWORD` (secret), `NETSCALER_NITRO_PROTOCOL`, `NETSCALER_NITRO_PORT`,
`NETSCALER_NITRO_CA_BUNDLE`, `NETSCALER_MCP_IMAGE`, `NETSCALER_MCP_PORT`, `NETSCALER_MCP_TLS_DIR`,
`NETSCALER_MCP_MEMORY`, `NETSCALER_MCP_OAUTH_ISSUER`, `NETSCALER_MCP_JWKS_URI`.

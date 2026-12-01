# Contract: NetClaw registration for NerdGram

## `config/openclaw.json`

```json
"nerdgram-mcp": {
  "url": "${NERDGRAM_MCP_URL}",
  "transport": "streamable-http",
  "headers": {
    "Authorization": "Bearer ${NERDGRAM_TOKEN}"
  },
  "env": {
    "NERDGRAM_TOKEN": "${NERDGRAM_TOKEN}"
  }
}
```

- Transport: Streamable HTTP (NerdGram serves no legacy SSE). The entry MUST set `"transport": "streamable-http"`: OpenClaw uses `sse` when the field is omitted, and NerdGram then answers 400 (found in the 2026-12-01 live run; fixed in 1.27.1).
- No `command`, no `args`, no vendored directory.
- Invariant: the header and env hold `${NERDGRAM_TOKEN}` literally; a resolved token never appears in a tracked file.

## `config/mcp-env-defaults.json`

```json
"nerdgram-mcp": {
  "NERDGRAM_MCP_URL": "http://127.0.0.1:8787/mcp"
}
```

## Environment variables (`.env.example`, names only)

| Variable | Secret | Required | Meaning |
| --- | --- | --- | --- |
| `NERDGRAM_TOKEN` | yes | yes | NerdGram automation token. `read` (8 tools) or `read-write` (21 tools). Created on the NerdGram host. |
| `NERDGRAM_MCP_URL` | no | no | NerdGram `/mcp` URL. Default `http://127.0.0.1:8787/mcp`. |

## Catalog (`config/components/catalog.json`)

- component `nerdgram`, category `Analysis & Diagrams`, `mcpServers: ["nerdgram-mcp"]`, `skills: ["nerdgram-diagrams"]`, `envVars: ["NERDGRAM_MCP_URL", "NERDGRAM_TOKEN"]`, `platforms: ["macos", "wsl2"]`, settings `NERDGRAM_MCP_URL` (url) and `NERDGRAM_TOKEN` (secret).
- `surfaceAliases.nerdgram`: env `NERDGRAM_MCP_URL`, `NERDGRAM_TOKEN`.
- profile `full` only.

## DefenseClaw (client-side allowlist, operator-applied)

```bash
# read token
for t in list search get export lint render history diff; do defenseclaw tool allow nerdgram-mcp nerdgram_$t; done
# read-write token, additionally
for t in create put mkdir rename move duplicate generate upsert refresh replace_preview baseline; do defenseclaw tool allow nerdgram-mcp nerdgram_$t; done
defenseclaw tool block nerdgram-mcp nerdgram_trash
defenseclaw tool block nerdgram-mcp nerdgram_replace_apply
```

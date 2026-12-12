# Contract: `elastic-mcp` registration

Written by `scripts/elastic-enable.sh enable|update` into the runtime `openclaw.json`; not pre-seeded in
`config/openclaw.json` (the Kibana URL is per deployment).

```json
"elastic-mcp": {
  "url": "https://kibana.example.com[/basePath][/s/<space>]/api/agent_builder/mcp[?namespace=platform.core,observability]",
  "transport": "streamable-http",
  "headers": { "Authorization": "ApiKey ${ELASTIC_API_KEY}" },
  "env": { "ELASTIC_API_KEY": "${ELASTIC_API_KEY}" }
}
```

- `transport` is mandatory: without it OpenClaw uses legacy SSE (spec 201, commit 60ac3d81) and diagnose
  reports `REGISTRATION_STALE`.
- The `namespace` query parameter is Kibana's server-side tool filter (verified on 9.6.0). Default
  `platform.core,observability`; `--namespaces all` removes it.
- Plain `http://` is accepted for loopback, otherwise only with `--allow-http`.

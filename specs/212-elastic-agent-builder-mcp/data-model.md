# Data Model: spec 212

| Entity | Where | Fields | Notes |
|---|---|---|---|
| Registration | runtime `openclaw.json` `mcpServers.elastic-mcp` | `url`, `transport` (`streamable-http`), `headers.Authorization` (`ApiKey ${ELASTIC_API_KEY}`), `env.ELASTIC_API_KEY` (`${ELASTIC_API_KEY}`) | Written by `enable`/`update`; never holds the key value |
| Settings | runtime `.env` (0600) | `ELASTIC_KIBANA_URL`, `ELASTIC_SPACE` (absent = default Space), `ELASTIC_MCP_NAMESPACES` (`all` = no filter), `ELASTIC_API_KEY` | Written through `scripts/write-env.py` |
| Backup | runtime home, `.env.elastic-<stamp>.bak` (0600) + `.state.json` (sha256 only) | | Before every key change |
| Policy | `config/elastic-policy.json` | `mode`, `read_only`, `allow[] {name, elastic_id, purpose, needs_llm_connector, verified}`, `deny_patterns[]`, `known_tools[]`, `verified_against` | Shipped, reviewed by maintainers |
| Finding | diagnose output | `status` (NOT_ENABLED, URL_UNSET, KEY_UNSET, ENV_PERMISSIONS, REGISTRATION_STALE, TRANSPORT_FAILURE, AUTH_FAILURE, LICENSE_REQUIRED, FORBIDDEN, ENDPOINT_NOT_FOUND, ZERO_TOOLS, POLICY_GAP, TOOL_DRIFT, OK), `detail`, `hints`, `warnings`, `tool_count` | Exit 0 only for OK |

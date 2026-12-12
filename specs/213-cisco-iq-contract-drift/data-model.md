# Data Model (spec 213)

Extends `specs/191-cisco-iq-mcp/data-model.md`.

- **Registration** (`openclaw.json` `mcpServers["cisco-iq-mcp"]`):
  - regional host: `{url: <region endpoint>, transport: "streamable-http", headers: {Authorization: "Bearer ${CISCO_IQ_API_KEY}"}, env: {CISCO_IQ_API_KEY: "${CISCO_IQ_API_KEY}"}}`
  - global host: same, with `url: "https://iq.cisco.com/mcp"` and `headers["X-IQ-Region"]` in `US|EMEA|APJC` (from the region).
  - Invariants: exactly one header whose name is `authorization` in any case; never a resolved key.
- **Region signal**: `emea -> EMEA`, `us -> US`, `apjc -> APJC` (constant `REGION_SIGNAL` in `scripts/cisco_iq.py`).
- **Documented tools**: `DOCUMENTED_TOOLS = {discover, describe, query, mutate}` with the guide's descriptions; read set = first three.
- **Policy** (`config/cisco-iq-policy.json`, schema `specs/191-cisco-iq-mcp/contracts/policy.schema.json`):
  `{schema_version: 1, mode: "deny-by-default", read_only: true, allow: [{name, verified, source, verified_at, note}], deny: [{name, reason, source}], deny_patterns: [regex], notes}`.
  Classification order: `deny` names, then `deny_patterns`, then `allow`; everything else is `unlisted` (blocked).
- **Diagnostic report**: `{status, detail, hints[], region, endpoint, host, key_prefix_ok?, http_status?, www_authenticate?, invalid_token?}`.
  Status set: `NOT_ENABLED, KEY_UNSET, ENV_PERMISSIONS, DUPLICATE_AUTH_HEADER, REGION_SIGNAL_MISSING, TRANSPORT_FAILURE, AUTH_HEADER_MISSING, AUTH_FAILURE, ZERO_TOOLS, OK`.

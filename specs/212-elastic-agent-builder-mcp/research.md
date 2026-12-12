# Research: spec 212 Elastic Agent Builder MCP

Sources read 2026-12-11 (public Elastic docs) and measurements from the local lab on 2026-12-12.

## R1 Endpoint and Spaces (documented)

- `{KIBANA_URL}/api/agent_builder/mcp`; custom Space `{KIBANA_URL}/s/{SPACE_ID}/api/agent_builder/mcp`.
  <https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/mcp-server>
- API reference: `POST /api/agent_builder/mcp`, `POST /s/{space_id}/api/agent_builder/mcp`; default Space
  when none is given; optional query parameter `namespace`, "Comma-separated list of namespaces to filter
  tools". <https://www.elastic.co/docs/api/doc/kibana/operation/operation-post-agent-builder-mcp>
- Known issue in 9.2.0: "Copy MCP Server URL" omits the Space ID; fixed in 9.2.1 and Serverless.

Decision: build the URL from a base Kibana URL plus optional Space; refuse a URL that already contains
`/api/` or `/s/<id>` so it cannot be doubled.

## R2 Authentication and privileges (documented)

- Header `Authorization: ApiKey ${API_KEY}` (curl example and mcp-remote example).
  <https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/mcp-server-api-keys>
- Example key: cluster `monitor_inference`; index `read`, `view_index_metadata`; application
  `kibana-.kibana` privileges `feature_agentBuilder.read`, `feature_actions.read`, resources `space:default`.
  Without `feature_agentBuilder.read` the endpoint returns 403.
- OAuth 2.1 is documented for Serverless only. Service accounts with a Bearer token: 9.6+ only.

Decision: API key only; OAuth deferred (spec Clarifications).

## R3 Built-in tools (documented IDs)

<https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/tools/builtin-tools-reference>

Platform core (read): `platform.core.search`, `execute_esql`, `generate_esql`, `get_document_by_id`,
`get_index_mapping`, `index_explorer`, `list_indices` (GA 9.3, preview 9.2), `product_documentation`,
`integration_knowledge` (GA 9.3), `list_inference_endpoints` (9.6). Write: `create_visualization`,
`create_discover_session`, `execute_connector_sub_action` (not exposed over MCP in 9.6+), workflow
`resume_workflow_execution`, `generate_workflow`, `execute_workflow`. Observability (all read):
`get_alerts`, `get_services`, `get_hosts`, `get_index_info`, `get_trace_metrics`, `get_log_change_points`,
`get_metric_change_points`, `run_log_rate_analysis`, `get_anomaly_detection_jobs`, `get_apm_correlations`
(GA 9.3); `get_service_topology`, `get_log_groups`, `get_traces`, `get_logs`, `get_runtime_metrics`,
`get_trace_change_points` (GA 9.4). Security, streams, workflows, cases, watchlists, entity, leads and
SIEM-migration families include many write tools (create/update/delete/install/start/stop). HTTP API
tools (`execute_api`, 9.6) can call any API. "In 9.2 to 9.5, the MCP server doesn't exclude any built-in
tools"; 9.6 excludes some write tools from MCP.

## R4 Versions and licensing (documented)

- MCP server: "Generally available since 9.3, Preview in 9.2"; GA on Serverless Elasticsearch,
  Observability and Security projects. Agent Builder "is automatically enabled on all deployment types as
  of 9.4"; before 9.4, Observability and Security solution views need the chat-experience switch.
- Licensing: "requires the appropriate Elastic Stack subscription or Serverless project feature tier"; no
  tier named. Verified here: works on a 9.6.0 self-generated **trial** license.

Decision: supported = 9.3+ (GA) and Serverless; 9.2.x best-effort (preview); below 9.2 unsupported (404).

## R5 Measured on Kibana 9.6.0 (lab, 2026-12-12)

- Transport: stateless Streamable HTTP. `initialize` returns JSON (`application/json`), no
  `Mcp-Session-Id`; `notifications/initialized` returns 202. Server `elastic-mcp-server` 0.0.1. Negotiates
  protocol `2025-06-18` (urllib client) and `2025-11-25` (official MCP Python SDK 1.27.1).
- **Tool names over MCP use underscores**: 85 tools without a filter; 31 with
  `?namespace=platform.core,observability`. A second, freshly started lab listed 84/30: the unlisted
  `platform_core_integration_knowledge` was absent (it appears once Kibana's integration knowledge is
  ready). Diagnose only warns about missing *allowlisted* tools, so this does not fail. Every tool carries MCP annotations (`readOnlyHint`,
  `destructiveHint`, ...); 25 advertise `readOnlyHint: false`, all caught by the policy deny patterns.
  `platform_core_generate_workflow` advertises read-only but the docs say it creates or updates workflow
  definitions: denied by pattern (conservative).
- Tool failures: HTTP 200, `isError` absent, `results[0].type == "error"` with a message. Examples: an
  index the key cannot read -> "Unknown index"; a write tool with the read key -> "You do not have
  permission ..." / `security_exception`.
- `platform_core_search` without an LLM connector -> "No connector available". `execute_esql`,
  `list_indices`, `get_index_mapping`, `get_document_by_id`, `observability_get_logs` and
  `observability_get_log_groups` work without one.
- 401 for an invalid key; 403 (`agentBuilder:read`) for a key without the feature privilege and for a
  key scoped to `space:default` used on `/s/<other>/`.
- `GET /api/status` with the read key returns only `{"status":{"overall":{"level":"available"}}}`, no
  version, so diagnose does not try to read the version; it relies on 404 for pre-9.2.
- The full `tools/list` response is about 184 KB unfiltered; the namespace filter also saves prompt space.

## R5b Licensing (measured)

Same 9.6.0 cluster and key: trial license -> initialize, tools/list and `execute_esql` all 200. After
`POST /_license/start_basic?acknowledge=true` and Kibana's license refresh (about 90 s), every MCP request
returned 403 `"Invalid license level. Agent Builder APIs require an Enterprise license or higher."`.
Consistent with spec 096 R4 (Elastic's self-managed pricing lists Agent Builder under Enterprise).
Diagnose maps this body to `LICENSE_REQUIRED`, separate from the privilege 403 (`FORBIDDEN`).

## R6 Alternatives rejected

- Deprecated standalone Elasticsearch MCP server: rejected by the issue; not referenced anywhere.
- Vendoring a NetClaw stdio proxy in front of Kibana: adds a server to maintain; native remote MCP
  support plus the policy is enough (same as Cisco IQ and NerdGram).
- `npx mcp-remote` (Elastic's client example): unnecessary, OpenClaw speaks Streamable HTTP natively.

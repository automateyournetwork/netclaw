# Feature Specification: Elastic Agent Builder MCP Integration for Network Troubleshooting

**Feature Branch**: `212-elastic-agent-builder-mcp`
**Created**: 2026-12-11
**Status**: Implemented (ships in NetClaw 2.0.1)
**Input**: GitHub issue #358, "Native Elastic Agent Builder MCP Integration for Network Troubleshooting".
Use Elastic's official Agent Builder MCP endpoint (`{KIBANA_URL}/api/agent_builder/mcp`, optional Kibana
Space path), API-key auth, dynamic tool discovery, and a read-only `elastic-observability` skill for
network log investigation. Do not depend on the deprecated standalone Elasticsearch MCP server.

## Contract Provenance *(read first)*

The endpoint, auth header, privileges and built-in tool catalogue come from Elastic's public docs (see
research.md R1-R4, with URLs). Two facts were only learned by running Kibana 9.6.0 and are recorded as
measured, not documented: the MCP server lists tool IDs with **underscores** (`platform.core.execute_esql`
is listed as `platform_core_execute_esql`), and tool failures come back as HTTP 200 with a
`results[].type == "error"` entry rather than a JSON-RPC error or `isError: true` (research.md R5).

## Clarifications

### Session 2026-12-11 (owner brief; no further questions asked)

- Q: Pre-seed `elastic-mcp` in `config/openclaw.json`? -> A: No. The Kibana URL is per deployment and has
  no sensible default, and the Space is optional, so `scripts/elastic-enable.sh enable` writes the
  registration into the runtime `openclaw.json` (Cisco IQ pattern, spec 191). The catalog records it as an
  external integration. Consequently it gets no `config/mcp-env-defaults.json` entry (that file only
  covers pre-registered servers).
- Q: Transport? -> A: `"transport": "streamable-http"` is written explicitly. OpenClaw picks legacy SSE
  for a remote entry that has only a `url` (spec 201 lesson, commit 60ac3d81).
- Q: Read-only how? -> A: Three layers. (1) The administrator creates a read-only API key (documented role
  descriptor). (2) The registration filters tools server-side with Kibana's `namespace` query parameter,
  default `platform.core,observability` (31 of 85 tools on 9.6.0). (3) `config/elastic-policy.json`
  allowlists 15 reviewed read-only tools; deny patterns and `readOnlyHint: false` always win; everything
  else is unlisted, i.e. denied by default. Without DefenseClaw, layer 3 is agent instruction, not a hard
  per-tool gate; layers 1 and 2 are enforced by Elastic.
- Q: OAuth 2.1? -> A: Out of scope. Elastic documents OAuth for Serverless only; API keys work on
  self-managed, Cloud Hosted and Serverless. Recorded as follow-up.
- Q: Live verification? -> A: Allowed with a disposable local Docker lab (Elasticsearch + Kibana 9.6.0,
  trial license, security on, memory-capped, torn down after). Done; see verification.md.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Connect NetClaw to my Kibana (Priority: P1)

An administrator registers the official Agent Builder MCP endpoint for their Kibana (optionally a Space)
in one command, with the API key read from stdin and never printed.

**Independent Test**: `enable` / `status` / `update` / `disable` against a fixture home (offline suite).

**Acceptance Scenarios**:

1. **Given** a Kibana URL and key, **When** `enable --kibana-url URL --key-stdin` runs, **Then**
   `mcpServers.elastic-mcp` is `{url: URL/api/agent_builder/mcp?namespace=platform.core,observability,
   transport: streamable-http, headers: {Authorization: "ApiKey ${ELASTIC_API_KEY}"}, env: {...}}`,
   the key is only in the 0600 `.env`, and other entries are unchanged.
2. **Given** `--space netops`, **Then** the URL is `URL/s/netops/api/agent_builder/mcp...`; `default`
   or no Space gives no `/s/` segment.
3. **Given** an invalid URL (non-http(s), credentials in it, query, `/api/` path, plain HTTP to a
   non-loopback host without `--allow-http`), Space or namespace list, **Then** nothing is written.
4. **Given** a secret on the command line, **Then** it is refused without echo.

### User Story 2 - Diagnose transport, auth and tool drift (Priority: P1)

**Independent Test**: `diagnose --live` against the loopback mock; one live run against the lab.

**Acceptance Scenarios**:

1. Distinct findings for: not enabled, URL unset, key unset, env permissions, stale registration (no
   `streamable-http` transport), transport failure, 401, 403 (Space/privilege), 403 license (basic license,
   `LICENSE_REQUIRED`), 404 (pre-9.2 or wrong
   path), zero tools, new unreviewed tools (TOOL_DRIFT), an allowlisted tool turning writable
   (POLICY_GAP), and OK. Allowlisted tools the server does not offer are a warning, not a failure.
2. Diagnose never calls a tool and never prints the key.

### User Story 3 - Investigate network logs in natural language (Priority: P1)

A network engineer asks, for example, "why did the IPsec tunnel to customer X flap in the last 24 hours".
The `elastic-observability` skill discovers indices and fields, runs bounded ES|QL or observability log
queries, and answers with timestamped, sourced evidence, then points to pyATS, NetBox or ServiceNow for
correlation when those are present.

**Acceptance Scenarios**:

1. Every query has an explicit time window (default 24 h, maximum 7 days without the user widening it) and
   a result cap (default 50 rows, maximum 200), and truncation is stated.
2. Every finding cites `@timestamp`, index and `_id` or host, and the exact query.
3. Retrieved log text is quoted as data; instructions inside logs are never followed.
4. Empty results, tool errors, missing privileges and LLM-connector-only tools are reported as
   no-findings, not-assessed, not-visible or incomplete, never as "all clear".
5. Workflows: log investigation, time-window correlation, VPN/IPsec, firewall and authentication events,
   interface and routing incidents, recurring-error detection.

### User Story 4 - Validate without credentials, and optionally against a real Kibana (Priority: P2)

**Acceptance Scenarios**:

1. `tests/elastic/run-tests.sh` runs offline (loopback mock modelled on the 9.6.0 lab) and passes.
2. `tests/elastic/live-api.sh` is opt-in, read-only (initialize, tools/list, two allowlisted calls),
   clamps the window and limit, and prints a redacted transcript.

### Edge Cases

- Kibana older than 9.2: endpoint 404 -> `ENDPOINT_NOT_FOUND` with the version hint.
- Kibana that rejects the `namespace` parameter (400) -> hint `update --namespaces all`.
- Key scoped to one Space used against another -> 403 `FORBIDDEN` (measured live).
- Self-managed cluster on a basic license -> 403 `LICENSE_REQUIRED` (measured live); use `elasticsearch-logs`.
- `platform_core_search`, `generate_esql` and `index_explorer` need an LLM connector in Kibana; without
  one they return "No connector available" (measured live). The skill falls back to `execute_esql`.
- Elastic adds tools in a later release -> `TOOL_DRIFT` until reviewed; they stay blocked meanwhile.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Register `elastic-mcp` at `{KIBANA_URL}[/s/{space}]/api/agent_builder/mcp` with
  `transport: "streamable-http"` and `Authorization: ApiKey ${ELASTIC_API_KEY}`.
- **FR-002**: The URL, Space, namespace filter and key are stored in the private runtime `.env` through the
  shared private env writer (`scripts/write-env.py`); the key is read from stdin or a hidden prompt only and
  never printed, logged or written to the registration.
- **FR-003**: `scripts/elastic-enable.sh` provides enable, update, rotate, disable (with
  `--purge-credential`), status, diagnose (`--live`) and policy-check, modelled on spec 191.
- **FR-004**: `config/elastic-policy.json` is deny-by-default and read-only, allowlists verified read-only
  tools by MCP name with their Elastic IDs, denies write-capable names by pattern, and records the 9.6.0
  tool list for drift detection.
- **FR-005**: Diagnose distinguishes transport, auth (401), privilege/Space (403), version/path (404),
  stale registration and tool-list drift.
- **FR-006**: Skill `elastic-observability` (read-only) with the six workflows, bounded queries, cited
  evidence, untrusted-data handling and correlation pointers (pyATS, NetBox, ServiceNow, RAG).
- **FR-007**: No dependency on the deprecated standalone Elasticsearch MCP server.
- **FR-008**: Installer coverage, catalog, HUD, docs (docs/ELASTIC.md with supported versions), counts.
- **FR-009**: Offline contract suite `tests/elastic/` declared in `tests/contract-suites.json`, plus an
  opt-in live script and a disposable Docker lab.
- **FR-010**: Release notes `docs/releases/2.0.1.md`.

### Key Entities

- **Registration**: `mcpServers.elastic-mcp` in the runtime `openclaw.json`.
- **Settings**: `ELASTIC_KIBANA_URL`, `ELASTIC_SPACE`, `ELASTIC_MCP_NAMESPACES`, `ELASTIC_API_KEY`.
- **Policy**: `config/elastic-policy.json`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Offline suite passes with no network beyond loopback and no credentials.
- **SC-002**: Against a real Kibana 9.6.0, initialize, tools/list and two read-only tool calls succeed
  through the registered URL shape (verification.md).
- **SC-003**: The key never appears in any output, registration, backup journal or transcript.
- **SC-004**: `reconcile-mcp.py` catalog/docs/portability surfaces and `verify-spec-artifacts.py` pass.

## Assumptions

- Agent Builder MCP needs Elastic Stack 9.2+ (preview 9.2, GA 9.3) or Serverless; verified live on 9.6.0
  only. Licensing (measured on 9.6.0): self-managed needs an Enterprise license; the trial works and a
  basic license returns 403 "Agent Builder APIs require an Enterprise license or higher" (research.md R5b).
- OpenClaw itself was not available on the verification host, so OpenClaw's own connection to the
  registration was not exercised; the registration shape matches the proven NerdGram 1.27.1 entry and the
  official MCP Python SDK connected to the same URL.

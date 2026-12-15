# Feature Specification: SolarWinds Orion MCP, read-only (NetClaw-authored)

**Feature Branch**: `227-solarwinds-readonly-mcp` (opened as spec 227; renumbered to 229 after `main` used 227 for Entra SSO. The branch name is kept so the open pull request stays attached)
**Created**: 2026-12-15
**Status**: Implemented in [PR #463](https://github.com/automateyournetwork/netclaw/pull/463) for [2.1.7](../../docs/releases/2.1.7.md). Live read-only run against SolarWinds Platform 2026.2.3 recorded (SC-004).
**Input**: NetClaw has no SolarWinds integration, though many networks it would help with are monitored by SolarWinds Orion (NPM). The Jev audit lists SolarWinds as a gap (`docs/jev-audit/findings.md`). This spec adds a NetClaw-authored, read-only SolarWinds MCP server. The SWIS client, SWQL guard and tools are contributed from the contributor's own SolarWinds server, which has been run read-only against Orion Platform 2026.2, and are adapted here to NetClaw's stdio layout, settings and tool naming.

## Problem *(read first)*

Facts from `main` at `9b73bbc9` (NetClaw 2.1.2), unchanged at `24ac066c` (2.1.5 plus spec 228):

| Item | Today |
|---|---|
| Registration | `config/openclaw.json` has no SolarWinds, Orion or SWIS entry |
| Catalog | no `solarwinds` component, skill or external integration |
| Jev audit | `docs/jev-audit/findings.md` lists `solarwinds-mcp` (mcp) and `solarwinds-npm-ops` (skill) as uncovered candidates; this spec uses those names |

A NetClaw user whose NOC runs on SolarWinds cannot ask NetClaw what is down, which alerts are active or which interfaces are saturated.

## Clarifications

### Implemented scope

- Q: Which API? -> A: SolarWinds Information Service (SWIS) JSON API, `https://<host>:17774/SolarWinds/InformationService/v3/Json/Query`, the documented OrionSDK REST endpoint. SWQL reads every Orion module's entities through one endpoint.
- Q: Narrow tools or a guarded query tool? -> A: A guarded SWQL query tool plus entity discovery (4 tools). Orion schemas differ by version and installed modules, so fixed tools would cover little; the skill carries tested SWQL recipes for the common questions.
- Q: How is read-only enforced? -> A: Three layers. (1) The client has one network method, a POST of a SWQL statement to the Query endpoint (SWIS takes queries by POST; Query cannot change data); the URL is fixed and redirects are never followed, so there is no path to Invoke, Create, Update or Delete. (2) A guard checks every statement before it leaves (FR-003). (3) A dedicated Orion account without node, alert or report management rights.
- Q: Writes (acknowledge, unmanage, poll now)? -> A: None in this spec.
- Q: Multiple Orion servers? -> A: One per installation, as other NetClaw components.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - What is down right now? (Priority: P1)

An engineer asks which devices are down or degraded and which alerts are active. NetClaw runs the skill's SWQL recipes for `Orion.Nodes` and `Orion.AlertActive` and answers with node, status, alert name, severity and trigger time.

**Independent Test**: `solarwinds_query` against a fake SWIS returns rows; the recipes in the skill pass the guard.

### User Story 2 - Interface and latency triage (Priority: P1)

Busy, erroring or down interfaces, traffic history of one interface, response time and packet loss of one node, and the event log around an incident.

**Independent Test**: the skill's interface, traffic, response-time and event recipes pass the guard; `solarwinds_query` adds `TOP n`, caps rows and size, and passes values as parameters.

### User Story 3 - Unfamiliar entities (Priority: P2)

For anything without a recipe, NetClaw finds the entity with `solarwinds_list_entities` and its columns with `solarwinds_describe_entity`, then queries it.

**Independent Test**: both tools against the fake `Metadata.Entity` and `Metadata.Property`; an unknown entity gives a clear error.

### User Story 4 - Writes and secrets are impossible (Priority: P1)

Verbs, multiple statements, comments, `SELECT *` and every credential, account, settings and NCM configuration entity or column are refused before any I/O; secret-named fields and secret-looking values are redacted from answers.

**Independent Test**: the guard suite and `ClientTests.test_guard_runs_inside_the_client` record no request for any refused statement.

### Edge Cases

- Wrong credentials (401/403): a clear error naming `SOLARWINDS_USERNAME` / `SOLARWINDS_PASSWORD`, never the values.
- Bad column (400): Report the query error and suggest how to check column names. Keep raw response bodies out of tool errors and probe reports.
- Self-signed SWIS certificate: refused unless `SOLARWINDS_CA_BUNDLE` holds it (then it is pinned by fingerprint, research R4) or `SOLARWINDS_VERIFY_TLS=false` is set explicitly (reported by `solarwinds_health` and the probe).
- Huge answers: `TOP n` capped at `SOLARWINDS_QUERY_MAX_ROWS`, JSON cut at `SOLARWINDS_QUERY_MAX_CHARS`, truncation reported.
- Captions, alert messages and event text: returned as data, labelled untrusted in the server instructions and skill.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST register `solarwinds-mcp` (stdio) for a new `solarwinds` component (category Observability, in the `observability` and `full` profiles).
- **FR-002**: The client MUST have a single network method (POST to the fixed SWIS Query URL), use HTTP Basic, verify TLS by default and not follow redirects.
- **FR-003**: The guard MUST allow only one `SELECT` statement with named columns and MUST refuse `;`, comments, characters SWQL does not need, verbs (`INSERT`, `UPDATE`, `DELETE`, `INVOKE`, `CREATE`, `DROP`, `ALTER`, `EXEC`, `MERGE`, `INTO`, `BULKUPDATE`, `BULKDELETE`...), `SELECT *`, and any name part that marks credentials, accounts, settings, discovery or connection profiles, alert action properties or NCM configuration text. Caller queries MUST carry `TOP n` (added when missing) with n at most `SOLARWINDS_QUERY_MAX_ROWS`; `TOP n PERCENT` is refused. Parameter values MUST be plain text, numbers or booleans.
- **FR-004**: Answers MUST be redacted by field name and by value before they reach the model.
- **FR-005**: Tools, prefixed `solarwinds_`: `solarwinds_health`, `solarwinds_query`, `solarwinds_list_entities`, `solarwinds_describe_entity`, each with `readOnlyHint=true`, `destructiveHint=false`, within the 5,000-token manifest ceiling.
- **FR-006**: Settings: `SOLARWINDS_HOST`, `SOLARWINDS_PORT` (17774), `SOLARWINDS_USERNAME`, `SOLARWINDS_PASSWORD` (secret), `SOLARWINDS_CA_BUNDLE`, `SOLARWINDS_VERIFY_TLS` (default `true`), `SOLARWINDS_TIMEOUT`, `SOLARWINDS_QUERY_MAX_ROWS`, `SOLARWINDS_QUERY_MAX_CHARS`.
- **FR-007**: A `probe.py` MUST report Orion version, which SWIS areas the account can read and which tools will work, without node names, addresses or secrets.
- **FR-008**: A `solarwinds-npm-ops` skill MUST give SWQL rules and recipes for down nodes, active alerts, interface utilisation, errors, oper/admin state, traffic history, response time, events and inventory; every recipe MUST pass the guard.
- **FR-009**: An offline contract suite MUST cover the guard, the client (only the Query endpoint is called; errors explained without secrets), the tools, the probe, settings and the MCP server.
- **FR-010**: All surfaces in `docs/ADDING-AN-MCP.md` MUST be updated and `scripts/reconcile-mcp.py` MUST exit 0.

## Success Criteria *(mandatory)*

- **SC-001**: Offline suite passes with no network access.
- **SC-002**: No refused statement reaches the fake SWIS in any test; every statement the server itself sends passes its own guard.
- **SC-003**: `reconcile-mcp.py`, `verify-spec-artifacts.py`, `verify-catalog-coverage.py`, `verify-inventory-counts.py` and the skill-limit gates pass.
- **SC-004**: A live read-only run against a real Orion (probe and the skill's recipes) is recorded in verification.md (versions, timings and counts only), or the gap is reported as `NEEDS_LIVE_CREDENTIALS`.

## Assumptions

- Orion Platform 2020.2 or later with SWIS on port 17774; NPM installed for the interface recipes.
- The operator can create a dedicated Orion account without management rights.

## Out of Scope

- Writes (acknowledge alerts, unmanage, poll now, custom property updates).
- KPI and SLA reporting over months (possible follow-up).
- NCM configuration text (`Cirrus.ConfigArchive`), refused by design.

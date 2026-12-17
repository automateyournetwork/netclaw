# Feature Specification: Tines stories MCP — read, write and run (NetClaw-authored)

**Feature Branch**: `231-tines-stories-mcp`
**Created**: 2026-12-16
**Status**: Implemented, offline-verified; not yet run against a live Tines tenant (SC-005 `NEEDS_LIVE_CREDENTIALS`)
**Input**: NetClaw has no Tines integration. Network teams use Tines stories (no-code automation workflows) to open tickets, enrich alerts, notify on-call and run remediation. The user asked for an integration with the Tines Stories MCP server, modelled on the SolarWinds integration ([PR #463](https://github.com/automateyournetwork/netclaw/pull/463)), that can **read, write and execute stories**.

## Problem *(read first)*

Facts from `main` at `0b71faed` (NetClaw 2.1.6), unchanged at `348a0207` (2.1.8, after spec 229 SolarWinds and spec 230 Slack):

| Item | Today |
|---|---|
| Registration | `config/openclaw.json` has no Tines entry |
| Catalog | no `tines` component, skill or external integration |
| Skills | nothing in `workspace/skills/` reads, builds or runs a Tines story |

A NetClaw user who automates with Tines cannot ask NetClaw why a story failed, have it build or change a story, or have it run one (for example to open a ticket after a diagnosis).

## Clarifications

### Session 2026-12-16

- Q: Tines hosts an official "Tines Stories MCP server" (`https://<tenant>.tines.com/mcp`, OAuth only, tools not published). Integrate that, author a server, or both? → A: **Both** (user choice). A NetClaw-authored stdio `tines-mcp` (API key, gated) is the installed component; the hosted server is listed as an optional remote/OAuth external integration, as Zoom's hosted MCP is (spec 118).
- Q: Read-only like SolarWinds and Panorama? → A: No: read, write and run, as asked. Writes and runs are each **off by default** behind their own switch, limited to allowed teams, and **previewed until `confirm=true`** (the NetScaler `NETSCALER_ALLOW_WRITES` precedent, spec 218, plus a per-call preview).
- Q: How are stories written? → A: Through story import (`POST /api/v1/stories/import`, modes `new` and `versionReplace`) with the full export JSON, which keeps `<<formula>>` expressions. Creating actions one by one is not offered (formulas in options are easily lost; the user's own `tines-story` command records this).
- Q: How is a story run? → A: The Tines API has no endpoint that runs a story or an action. A story runs when its webhook action receives a request: `tines_run_story` POSTs to `/webhook/<path>/<secret>` of the story's enabled webhook. Re-emitting an event (`POST /api/v1/events/{id}/reemit`) is the second run tool.
- Q: Deletes? → A: None (stories, actions, events, drafts). Disabling a story is the reversible alternative; it uses `PUT /stories/{id}`, not `POST /stories/{id}/disable`, which bypasses change-control approval.
- Q: Secrets inside stories? → A: Literal secret option values (webhook secrets, typed-in keys) are redacted in exports; `<<CREDENTIAL.x>>` references are kept. A replace restores redacted values from the live story by action guid and option path, and refuses any placeholder it cannot match.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Why did this story fail? (Priority: P1)

An engineer asks what a story does and why its last run failed. NetClaw lists stories, explains the flow (webhook → actions → links), lists runs and shows the events of the failing run by action name.

**Independent Test**: read tools against a fake Tines; only GET routes are called; no secret leaves the server.

### User Story 2 - Build or change a story (Priority: P1)

The engineer describes an automation ("when NetClaw finds an interface down, look the device up in NetBox and open a ServiceNow incident"). NetClaw writes the export JSON, shows a preview, and after approval creates the story. To change a story, NetClaw exports it, edits it, shows a diff by action and, after approval, replaces it; with change control on, the edit lands in a draft.

**Independent Test**: preview sends nothing; confirm sends exactly one import with the right mode, team and name; redacted secrets are restored; placeholders without an original, other teams, locked stories and duplicate names are refused before any write.

### User Story 3 - Run a story (Priority: P1)

After a diagnosis, the engineer asks NetClaw to run the "open incident" story with the findings. NetClaw previews the webhook call, and after approval posts the payload and reports the answer and the run.

**Independent Test**: the POST goes to the story's own webhook URL without the API key; disabled stories, stories outside the allowed teams or `TINES_RUN_STORY_IDS`, stories without a webhook, and ambiguous webhooks are refused before any POST.

### User Story 4 - Nothing changes unless the operator allowed it (Priority: P1)

With the default settings, every write and run tool is refused before any request, with or without `confirm`. The writes switch does not enable runs, and the runs switch does not enable writes.

**Independent Test**: `SwitchedOffTests` record no request; the client refuses write and run routes even when called directly.

### Edge Cases

- Wrong key (401) / no access (404, which Tines also returns for missing permission): clear errors naming `TINES_API_TOKEN`, never the value.
- Rate limit (429): the error gives `Retry-After`.
- Redirects: never followed (the key would go to another host).
- Story with several webhooks: the caller must pick one by name or guid.
- Huge answers: cut at `TINES_MAX_CHARS`, reported.
- Story text and event payloads: returned as data, labelled untrusted in the server instructions and skill.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST register `tines-mcp` (stdio) for a new `tines` component (category ITSM & DevOps, in the `security` and `full` profiles), and list the hosted Tines Stories MCP as an external remote/OAuth integration.
- **FR-002**: The client MUST call only the routes it lists (method and path fixed; callers supply checked IDs), MUST have no DELETE route and no credential, resource, record, user, audit or `/disable` route, MUST send the key as `Authorization: Bearer`, and MUST NOT follow redirects.
- **FR-003**: Read tools (8): health, teams (and folders), stories, story (settings and flow), export, runs, run (summary and events), event.
- **FR-004**: Write tools (3): create (empty or import `new`), update settings (allow-listed fields and types), replace (import `versionReplace`). They MUST require `TINES_ALLOW_WRITES=true`, an allowed team, and `confirm=true`; without `confirm` they MUST return a preview and send no write.
- **FR-005**: Run tools (2): run through the story's webhook, re-emit an event. They MUST require `TINES_ALLOW_RUN=true`, an allowed team, the story in `TINES_RUN_STORY_IDS` when set, an enabled story, and `confirm=true`; without `confirm` they MUST return a preview.
- **FR-006**: Exports MUST redact literal secret option values and keep `<<CREDENTIAL>>`/`<<RESOURCE>>` references; replace MUST restore redacted values by action guid and option path and refuse unmatched placeholders; create MUST refuse placeholders. Answers MUST be redacted by field name and value.
- **FR-007**: Replace MUST refuse locked stories and names shared by several stories in the team; with change control on, it MUST import into a draft and say a change request is needed.
- **FR-008**: Settings: `TINES_TENANT`, `TINES_API_TOKEN` (secret; `TINES_TOKEN` fallback), `TINES_TEAM_ID`, `TINES_ALLOW_WRITES` (false), `TINES_ALLOW_RUN` (false), `TINES_ALLOWED_TEAM_IDS`, `TINES_RUN_STORY_IDS`, `TINES_TIMEOUT`, `TINES_MAX_CHARS`.
- **FR-009**: Tools are prefixed `tines_`; read tools carry `readOnlyHint=true`; write and run tools `readOnlyHint=false` and a `confirm` argument defaulting to false; the manifest stays within the 5,000-token ceiling.
- **FR-010**: `probe.py` MUST make read requests only and report which areas answer and the switch state, without story names, payloads or secrets.
- **FR-011**: A `tines-story-ops` skill MUST require preview, user approval, then `confirm=true` for every write and run, and MUST route network-changing stories through the normal change process.
- **FR-012**: An offline contract suite MUST cover the client, switches and scope, preview/confirm, secret round trip, probe, settings and the MCP server; every surface in `docs/ADDING-AN-MCP.md` MUST be updated and `scripts/reconcile-mcp.py` MUST pass.

## Success Criteria *(mandatory)*

- **SC-001**: The offline suite passes with no network access.
- **SC-002**: With default settings no test records a write or run request; with switches on, no refused call records one.
- **SC-003**: No test answer contains the API key or a webhook secret.
- **SC-004**: `reconcile-mcp.py`, `verify-spec-artifacts.py`, `verify-catalog-coverage.py`, `verify-inventory-counts.py`, `build-catalog.py --check` and `check-catalog-metadata.py` pass.
- **SC-005**: A live run against a Tines tenant (probe; read tools; a test story created, updated, replaced and run in a sandbox team) is recorded in verification.md, or the gap is reported as `NEEDS_LIVE_CREDENTIALS`.

## Assumptions

- Tines cloud or self-hosted with REST API v1 and story import/export.
- The operator can create a team API key for a team NetClaw may automate in.

## Out of Scope

- Deleting anything; credentials, resources, records, cases, users, audit logs.
- Action-by-action editing, change-request approval or promotion (done in Tines by a human).
- Gating the hosted Tines Stories MCP (OAuth; its limits are the Tines account's role).
- Per-story MCP servers built with the Tines MCP server template.

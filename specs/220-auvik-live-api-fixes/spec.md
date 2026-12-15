# Feature Specification: Auvik MCP live-API corrections and triage tools

**Feature Branch**: `220-auvik-live-api-fixes`
**Created**: 2026-12-14
**Status**: Implemented (offline); live-tenant verification pending (SC-006)
**Input**: Contributor proposal (Garrett Masters, G Talks Tech). NetClaw's bundled `auvik-mcp` (spec 036) was built from Auvik's OpenAPI 3.0.1 file. The contributor maintains a separate MIT-licensed Auvik MCP server, `GTalksTech/auvik-mcp`, built against the live API, which records ten places where the live API differs from that file (`docs/API-DEVIATIONS.md`, D-1 to D-10). At least one of them makes NetClaw's statistics tools fail by default. This spec brings those corrections, plus the triage tools NetClaw lacks, into NetClaw's Auvik integration.

## Relationship to spec 036

Spec 036 owns the bundled server's scope. This is a new spec, not a follow-up, because it adds tools and changes default request behaviour. It keeps every spec 036 tool name and parameter unless a change is listed under Requirements, and it keeps the server read-only by default.

## Contract Provenance *(read first)*

| Item | Source |
|---|---|
| Live-API deviations D-1 to D-10 | `GTalksTech/auvik-mcp` `docs/API-DEVIATIONS.md` at commit `aebe7ea`, each with what the OpenAPI file claims, what the live API returned, and recorded fixtures under `tests/fixtures` |
| NetClaw behaviour | `mcp-servers/auvik-mcp/` at upstream `c2d9de0` (NetClaw 2.0.7) |
| Contributor server | 15 tools (14 reads, 1 guarded write), 373 offline tests, tool list about 4,740 tokens |

Findings that affect NetClaw today (from reading the code at `c2d9de0`, to be confirmed by tests in this spec):

| Deviation | Live API | NetClaw today |
|---|---|---|
| D-4 `filter[thruTime]` | Required on `/v1/stat/device`, `/v1/stat/deviceAvailability`, `/v1/stat/interface`: omitting it returns HTTP 400 (GraphQL `DateTime!`) | `thru_time` defaults to none and is only sent when given, so a default statistics call is rejected |
| D-9 lifecycle enums | Values arrive Title-Case (`Expired`, `Available`, `Covered`) | `LIFECYCLE_STATUSES` and docs use lowercase/camelCase from the OpenAPI file; case-sensitive comparisons match nothing |
| D-8 renamed statistic | Reply `statType` is family prefix + stat (`utilization` -> `interfaceUtilization`) | Not handled; a caller comparing names sees a mismatch |
| D-1 stat reply shape | Rows carry `statType`, `reportPeriod`, `stats[].data` and name the device under `relationships` | **Not handled** (found during implementation): `Statistic` reads the OpenAPI names `statId` / `series` / `deviceId`, so every shaped statistics row came back with no series and no device |
| D-5 / D-6 alerts | About one alert in ten has no `entity`; the entity is under `relationships`; many `name`s are raw templates | `Alert` reads `attributes.entityId`, which the live reply does not carry, so `entity_id` was always empty (found during implementation) |
| D-10 warranty date | `warrantyExpirationDate` is not ISO 8601 | Passed through unparsed |

## Clarifications

### Session 2026-12-14 (contributor proposals, pending maintainer review)

- Q: Fix NetClaw's bundled server, or replace it with the contributor's? -> Fix and extend the bundled server. It covers endpoints the contributor's does not (tenants, entity notes, usage, service/component/OID statistics, SNMP pollers), and its 4 skills already depend on its tool names. The maintainer merged this spec (PR #449) without choosing another option, so the proposed default stands.
- Q: Which triage tools are added? -> Proposed: `auvik_alert_summary` (one row per alert name, entity and site with counts, first/last seen and a flapping flag) and `auvik_config_changes` (which devices had a new configuration backup in a window, no config text). The remote-access audit is already reachable through `auvik_list_entity_audits` and is documented in the skill rather than added as a tool.
- Q: Alert dismissal (the contributor's only write)? -> Not included. NetClaw stays read-only for Auvik in this spec.
- Q: Manifest budget? -> The two new tools MUST keep the server's tool list within NetClaw's 5,000-token ceiling, measured as in `tests/fortinet/test_manifest_size.py`; descriptions of existing tools may be tightened to make room.

### Session 2026-12-15 (implementation findings)

- Q: The spec 036 server already measures about 6,956 tokens for its 20 tools (no manifest test existed). Can FR-006 be met? -> Not without changing parameter types: about 13,500 of the 23,651 characters are input schema, mostly `Optional[str] = None` rendered as `anyOf` string/null. Changing those would alter the spec 036 contract (FR-008). FR-006 is amended to "no growth past the spec 036 baseline", enforced by a test; the new tools are paid for by tightening descriptions (result: 22 tools, about 6,343 tokens). Reaching 5,000 is recorded for the maintainer (research R5).
- Q: Lifecycle filters: send folded values upstream, or filter locally? -> Locally. Whether Auvik's `filter[...Status]` accepts any casing is unverified, and a wrong guess returns a confident empty list. The tool fetches the list once and matches case-folded, ignoring spaces, so `expired`, `Expired` and `securityOnly` / `SecurityOnly` all match.
- Q: Which skills change? -> The three whose tools changed (alerts, lifecycle, performance). `auvik-inventory` uses none of the changed tools.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Statistics calls work with defaults (Priority: P1)

An engineer asks NetClaw "how hard has core-sw-01's CPU been working today?" without giving an end time. NetClaw returns the series instead of an HTTP 400.

**Why this priority**: Today the default call fails, so every performance question that omits an end time breaks.

**Independent Test**: With recorded fixtures and a request recorder, `auvik_get_device_statistics`, `auvik_get_interface_statistics` and device availability calls always send `filter[thruTime]`, computed on the same clock as `fromTime`, and the window is never inverted.

**Acceptance Scenarios**:

1. **Given** no `thru_time`, **When** a device statistics call runs, **Then** the request carries `filter[thruTime]` set to now.
2. **Given** an explicit `thru_time`, **Then** it is sent as given.
3. **Given** a reply whose `statType` is `interfaceUtilization` for a `utilization` request, **Then** the result reports both the requested and the returned name and does not treat the difference as an error.

### User Story 2 - End-of-support answers are not falsely empty (Priority: P1)

An engineer asks "what are we running that is past end-of-support?". NetClaw lists devices whose lifecycle status is Expired in any casing.

**Why this priority**: A case-sensitive match against the documented spelling returns nothing, which reads as "nothing is end-of-support".

**Independent Test**: Against a fixture with Title-Case `Expired` and `SecurityOnly` values, the lifecycle tool returns those devices with a case-folded `has_problem` flag, and accepts filter values in any casing.

**Acceptance Scenarios**:

1. **Given** a device with `softwareMaintenanceStatus: "Expired"`, **When** filtering on `expired`, **Then** the device is returned.
2. **Given** a vendor Auvik has no lifecycle data for, **Then** the answer says unknown, not healthy.

### User Story 3 - Alert triage without the noise (Priority: P2)

A NOC engineer asks "what fired overnight?". NetClaw groups alerts by name, entity and site, flags flapping groups, and sorts active ones first, so repeated collector reconnects do not bury a real fault.

**Why this priority**: A raw alert list is often dominated by repeats; triage is the most common Auvik question after inventory.

**Independent Test**: Against recorded alert fixtures including alerts with no entity (D-5) and template names (D-6), `auvik_alert_summary` returns grouped rows with counts and a `latest_alert_id`, and alerts with no entity are grouped, not dropped.

**Acceptance Scenarios**:

1. **Given** the same alert firing 5 times on one device, **Then** one group with count 5 and `flapping: true`.
2. **Given** an alert with no entity, **Then** it appears in a group labelled as having no entity.
3. **Given** an Auvik failure, **Then** the answer is an explicit unavailable result, never an empty summary.

### User Story 4 - What changed this week (Priority: P3)

An engineer asks "did any device configuration change this week?". NetClaw lists devices with a new configuration backup in the window, with counts and timestamps and no configuration text.

**Independent Test**: Against fixtures, `auvik_config_changes` returns per-device backup counts and first/last backup times for the window, and zero devices with an ok status when nothing changed.

### Edge Cases

- A statistics window that would exceed the response size cap is clamped and the clamp is reported.
- Multi-client (parent) tenant returns every site's alerts; the summary groups by site.
- `warrantyExpirationDate` in a non-ISO format is normalised or passed through with its original string, never silently dropped (D-10).
- A tenant with no lifecycle data at all returns ok with an explicit "no data for these vendors" note.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Statistics tools MUST always send `filter[thruTime]`, defaulting to now on the same clock as `fromTime`.
- **FR-002**: Statistics results MUST report the requested statistic and the statistic name Auvik returned, and MUST carry the live reply's series, report period and entity (D-1).
- **FR-003**: Lifecycle filters and problem detection MUST compare status values case-insensitively; documentation and constants MUST show the casing Auvik actually returns.
- **FR-004**: NetClaw MUST add `auvik_alert_summary` and `auvik_config_changes` as read-only tools.
- **FR-005**: Alerts with no entity and alerts with template names MUST be represented, not dropped or mislabelled.
- **FR-006**: The server's tool list MUST NOT grow past the spec 036 baseline (6,956 tokens, measured as in `tests/fortinet/test_manifest_size.py`), enforced by a manifest-size test. The 5,000-token ceiling is the target for a follow-up that changes parameter schemas (research R5).
- **FR-007**: Every deviation fixed MUST have an offline test built from a recorded, sanitized fixture, and every fixture MUST carry no tenant names, device names, IPs, serials or credentials.
- **FR-008**: Existing spec 036 tool names and parameters MUST keep working; any changed default is listed in the release notes.
- **FR-009**: The Auvik skills whose tools change (alerts, lifecycle, performance) MUST be updated for the new tools and the casing guidance; the server README MUST record the live-API notes.
- **FR-010**: The integration MUST remain read-only; no write endpoint is added.

### Key Entities

- **Alert group**: alert name, entity (or none), site, counts, first/last seen, highest severity, flapping flag, latest alert id.
- **Config change record**: device, backup counts in window, first and last backup time.
- **Statistic series**: requested stat, returned stat, interval, clamped window, rows.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of statistics calls made without an end time succeed against recorded live replies (0 HTTP 400s in tests).
- **SC-002**: A lifecycle query for expired devices returns every Title-Case `Expired` device in the fixture set (no false empty answers).
- **SC-003**: An overnight alert set with repeated collector events is summarised into groups where the top group is an active, non-flapping fault when one exists.
- **SC-004**: The Auvik tool list measures at or under the spec 036 baseline of 6,956 tokens with two more tools.
- **SC-005**: All new and existing Auvik offline tests pass in CI with no credentials.
- **SC-006**: Live verification against a real Auvik tenant is recorded in verification.md, listing any tool not exercised.

## Assumptions

- The contributor's recorded fixtures can be reused after sanitising; they are MIT-licensed and attribution is kept.
- Auvik's statistics API keeps requiring `thruTime`; if it stops, sending it remains harmless.
- Live verification uses the contributor's own tenant; verification.md records results only, with no identifying data.
- Remote-access auditing is covered by the existing entity-audits tool and skill guidance.

# Research: Auvik MCP live-API corrections and triage tools (spec 220)

Sources: `mcp-servers/auvik-mcp/` at NetClaw `bf9cacf` (2.0.7); the contributor's MIT server
`GTalksTech/auvik-mcp` at `aebe7ea`, whose `docs/API-DEVIATIONS.md` records each deviation with what
Auvik's OpenAPI 3.0.1 file says and what the live API returned.

## R1. `filter[thruTime]` is required (D-4)

**Finding**: Every request to `/v1/stat/device/{statId}`, `/v1/stat/deviceAvailability/{statId}` and
`/v1/stat/interface/{statId}` without `filter[thruTime]` returns HTTP 400 with a GraphQL error
(`Field "thruTime" of required type "DateTime!" was not provided`). The OpenAPI file calls it optional,
"defaults to current time". The service, component and SNMP poller history operations declare the same
parameter and are likely to behave the same; they were not probed live.

**Decision**: Always send it on every windowed statistics tool (device, availability, interface, service,
component, SNMP poller history), defaulting to now on the same `datetime` that resolved a relative
`from_time`. Refuse a window whose start is not before its end before any HTTP call.

**Alternatives rejected**: sending it only on the three confirmed endpoints (leaves the other three on an
unverified assumption, and sending it is harmless if Auvik ever relaxes the rule).

## R2. The statistic reply shape (D-1, D-8)

**Finding**: The live reply has `attributes.statType`, `attributes.reportPeriod`, `attributes.interval`
and `attributes.stats` (a list of `{name, index, legend, unit, data}` blocks whose `data` is a list of rows,
first column `unix_mins`). The device or interface is named under `relationships`. `statType` is the
requested stat with its family prefix: `cpuUtilization` returns `deviceCpuUtilization`, `utilization`
returns `interfaceUtilization`, `uptime` returns `deviceAvailabilityUptime`.

Spec 036's `Statistic.from_resource` reads `statId`, `series` and `deviceId` from `attributes` (the
OpenAPI names). Against a live reply every shaped row therefore came back with no series and no device: the
tool answered successfully with no data. Its tests used OpenAPI-shaped fixtures, so they could not see it.

**Decision**: Map both shapes onto the same fields. `series` takes `attributes.series` when present, else
`attributes.stats`; ids fall back to `relationships.<entity>.data.id`; new fields `stat_type` and
`report_period`. `stat_id` keeps its meaning and falls back to `statType`. Shaped rows and the top level of
the result carry `requested_stat`, so a caller sees both names and does not treat the rename as an error.
Raw mode stays raw and gains only the top-level `requested_stat`.

## R3. Lifecycle casing (D-9)

**Finding**: Every lifecycle status arrives Title-Case (`Expired`, `Available`, `Unpublished`) where the
OpenAPI enum is camelCase (`expired`, `securityOnly`). `SecurityOnly` has not been returned by a live probe;
its spelling is inferred from the same rule. Whether the `filter[...]` parameters accept other casings is
unverified.

**Decision**: Do not send the four status filters upstream. Fetch the list once and match locally,
folding case and ignoring non-alphanumerics, so `expired`, `Expired` and `EXPIRED` match, as do
`securityOnly`, `SecurityOnly` and `Security Only`. Values are returned exactly as Auvik sent them. A
`has_problem` flag (any field expired or security-only) is added to each row.

**Trade-off**: a filtered query now pages the full lifecycle list for the tenant. Lifecycle lists are one
row per device and already bounded by `AUVIK_MAX_PAGES`; correctness wins over a smaller request.

## R4. Alert entity location and no-entity alerts (D-5, D-6)

**Finding**: The live alert names its entity under `relationships.entity.data` (`type`, `id`); about one
alert in ten (collector events) has no entity relationship at all. Spec 036's `Alert` model reads
`attributes.entityId` / `entityType`, which the live reply does not carry, so `entity_id` was always empty.
Many alert names are raw templates; they are passed through unaltered.

**Decision**: `Alert` falls back to `relationships.entity`. The summary groups no-entity alerts under
`entity_type: "none"` rather than dropping them, strips Auvik's `Resolved: ` prefix so a raise and its clear
share a group, flags a group seen 3 or more times as flapping, and sorts by active count, then severity, then
count. Device names come from one best-effort read of `/v1/inventory/device/info`, made only when a device
entity is present; if it fails, names stay blank and `detail` says so.

## R5. Manifest budget

**Finding**: Measured as `tests/fortinet/test_manifest_size.py` does (JSON of name, description and
`inputSchema`, divided by 3.4), the spec 036 server is about 6,956 tokens for 20 tools: 23,651 characters,
of which about 13,500 are input schema. Most of that is `Optional[str] = None` parameters, which render as
`anyOf: [string, null]` with a `null` default.

**Decision**: Keep every spec 036 parameter as it is (FR-008). Tighten all 20 descriptions (endpoint paths
and repeated boilerplate removed, required parameters and enums kept) to pay for the two new tools. Result:
22 tools, 21,568 characters, about 6,343 tokens, enforced by `tests/auvik-mcp/test_manifest_size.py` at the
spec 036 baseline.

**Follow-up for the maintainer**: reaching 5,000 needs schema changes, for example `str = ""` defaults in
place of `Optional[str] = None`, or dropping `fetch_all` / `page_first` where unused. Either changes the
published input schema, so it belongs in its own spec.

## R6. Configuration-change signal

**Finding (contributor's live measurements)**: Auvik stores a configuration backup version when it detects
the configuration differs. Gaps between one device's versions were uneven (an hour, then days), not a
schedule, and more devices had a new version in a window than there were config-change alerts. The API gives
`backupTime` and `isRunning` per version and no text or diff.

**Decision**: `auvik_config_changes` reads `/v1/inventory/configuration` with `filter[backupTimeAfter]`
(default 7 days) and groups by device: counts, running-backup count, first and last backup, and the newest 20
backup times. `hours=0` (all history) requires a device, so it cannot page a whole tenant's history by
accident. No configuration text is returned.

## R7. Fixtures

**Decision**: Reuse the contributor's synthetic fixtures (invented tenant, device and ids, live shapes) under
`tests/auvik-mcp/fixtures/spec220/`, with attribution and the MIT notice in its README. One fictional IP in a
description was removed (FR-007). Tests are written against the live shape and also pin the OpenAPI shape
where both must keep working.

## Not done in this spec

- Response-size clamping of long statistics windows (edge case). The server already reports
  `truncated` and `next_cursor` when `AUVIK_MAX_PAGES` is hit; a window clamp needs a measured size limit
  from a live tenant first.
- D-10 (`warrantyExpirationDate` format): passed through unaltered, as before. No parsing is added, so no
  value is dropped.
- Live verification (SC-006): pending the contributor's tenant run, recorded in `verification.md`.

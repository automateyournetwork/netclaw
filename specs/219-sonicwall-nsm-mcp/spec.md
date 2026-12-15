# Feature Specification: SonicWall NSM MCP integration, read-only

**Feature Branch**: `219-sonicwall-nsm-mcp`
**Created**: 2026-12-14
**Status**: Implemented (see plan.md, tasks.md, verification.md)
**Input**: Contributor proposal (Garrett Masters, G Talks Tech). Add SonicWall firewall coverage to NetClaw by integrating the MIT-licensed `GTalksTech/sonicwall-mcp` server, a read-only MCP server for SonicWall Network Security Manager (NSM) SaaS. NetClaw has no SonicWall integration today (no server under `mcp-servers/`, no skill under `workspace/skills/`, no catalog entry).

## Contract Provenance *(read first)*

Every upstream fact below is taken from the `GTalksTech/sonicwall-mcp` repository (`server.py`, `nsm_auth.py`, `README.md`, `requirements.txt`, `constraints.txt`) at the commit recorded in research.md. The contributor is the upstream author.

| Item | Value |
|---|---|
| Upstream | `https://github.com/GTalksTech/sonicwall-mcp`, MIT, Python 3.12+ |
| Platform reached | SonicWall NSM SaaS cloud API only (not on-box SonicOS APIs) |
| Transport | Streamable HTTP at `/mcp` (default, `GET /health` liveness, port 8080), or stdio with `MCP_TRANSPORT=stdio` (GTalksTech/sonicwall-mcp PR #2; logs go to stderr) |
| Inbound auth | HTTP mode: `X-API-Key` header must match `MCP_INBOUND_API_KEY`; unset means every request is rejected (fail-closed). stdio mode has no listener and needs none |
| Upstream credential | MySonicWall API key (`MSW_API_KEY_READONLY` or OS keyring), recommended from an account whose NSM role is ReadOnly |
| Read-only enforcement | HTTP client refuses non-GET methods before any I/O; the ReadOnly NSM role is the backstop |
| Tools | 46 read tools in six groups: fleet posture (15), per-site live reads (17), fleet sweep search (3), change management (4), telemetry (5), fleet security services (2). One diagnostic tool only when `MCP_DEBUG_TOOLS=1` |
| Result envelope | Every response carries `data_status: ok | unavailable`; `unavailable` has no data keys; partial answers name `areas_unavailable` and `not_covered`; provenance is `live`, `cached` or `collected` |
| Secret handling | Allow-list projection of credential-dense payloads; config diffs return changed key names only, never values; VPN PSKs and registration codes are never returned |
| Dependencies | `fastmcp==3.4.7`, `requests`, `keyring`, `uvicorn`; full transitive set pinned in `constraints.txt` |
| Manifest size (measured 2026-12-14) | Full profile: 46 tools, about 13,900 tokens by the conservative estimate in `tests/fortinet/test_manifest_size.py` (2.8x the 5,000 ceiling). Compact profile: 6 tools, about 2,000 tokens |

## Clarifications

### Session 2026-12-14 (contributor proposals, pending maintainer review)

- Q: Vendor the server into `mcp-servers/`, or install it from upstream? -> Install from upstream with `clone_or_pull`, pinned to a reviewed commit in `config/fastmcp-external-patches.json` (NetClaw's existing pin mechanism; no patches needed). Upstream fixes reach NetClaw by moving the pin; NetClaw carries only the skill, catalog entry, registration, docs and tests.
- Q: How does a 46-tool server fit the 5,000-token manifest ceiling? -> The upstream gains an opt-in compact profile (`MCP_TOOL_PROFILE=compact`, GTalksTech/sonicwall-mcp PR #1): the same 46 reads behind five grouped tools plus `sonicwall_help`, about 2,000 tokens by the same estimate. NetClaw registers the server with that profile; no NetClaw-side proxy. The default upstream profile stays `full`.
- Q: Transport? -> stdio, like every other component NetClaw launches through `scripts/component-launch.py`. The upstream gained an opt-in `MCP_TRANSPORT=stdio` mode (PR #2) that sends its log lines to stderr; HTTP stays its default. This replaces the earlier proposal of a local HTTP service with a generated inbound key: no listener, no key to manage.
- Q: Component and skill names? -> Component `sonicwall`, server key `sonicwall-mcp` (reduces to the catalog id by stripping `-mcp`, so no alias is needed), skill `sonicwall-nsm-ops`, catalog category Security, in the `security` and `full` profiles.
- Q: Background host sweep? -> Off by default in NetClaw (`SWEEP_ENABLED=0`), so installing the component causes no periodic NSM traffic. Operators who want `sonicwall_hosts` set it to 1.
- Q: FastMCP version? -> The isolated runtime uses NetClaw's `fastmcp==4.1.2` / `mcp==2.3.0`; the upstream's 46 tools and compact profile pass on that stack and on Python 3.10 (verification.md).
- Q: Writes? -> None. The upstream has no write tools and this spec adds none.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Is this site up, and what is wrong with it? (Priority: P1)

A NOC engineer asks NetClaw "is the Springfield site up?" or "run a health check on site X". NetClaw answers with a one-word verdict per site and, for a health check, one composed verdict built from the interface, WAN, VPN, security-service and event-log reads, stating which parts were live and which came from NSM's cache.

**Why this priority**: Site status is the most frequent firewall question and the one where a stale cached answer misleads most.

**Independent Test**: Against recorded, sanitized NSM fixtures, `site_status` and `site_health_check` return a verdict and a provenance label, and when one read fails they return an `areas_unavailable` entry instead of a healthy result.

**Acceptance Scenarios**:

1. **Given** a site whose firewall is online, **When** the engineer asks if it is up, **Then** NetClaw returns "up" with provenance `live` or `cached` and the cache age.
2. **Given** a firewall that has not checked in, **When** the engineer asks for its health, **Then** NetClaw says the data is stale or unavailable and does not report it as healthy.
3. **Given** a WAN read that fails during a health check, **Then** the result names WAN in `areas_unavailable` and the overall verdict is not "healthy".

### User Story 2 - Fleet posture for a security review (Priority: P1)

A security engineer asks "which firewalls still have IPS switched off?", "who is on vulnerable firmware?" or "which licences expire in 30 days?". NetClaw returns fleet-wide answers with counts that come from the platform, not estimates.

**Why this priority**: Fleet posture is why operators manage SonicWall through NSM, and it pairs with NetClaw's existing audit and advisory skills.

**Independent Test**: Against fixtures, the security-services matrix, firmware report and licence posture return per-device rows and authoritative counts, with a `truncated` flag when capped.

**Acceptance Scenarios**:

1. **Given** a tenant where two firewalls have IPS off, **Then** both are listed by name and site, and the count is 2.
2. **Given** a tenant with no vulnerable firmware, **Then** the answer says zero with `data_status: ok`, not an empty list with no status.
3. **Given** a result larger than the response cap, **Then** it is truncated with `truncated: true` and the true total.

### User Story 3 - What changed, and is anything exposed? (Priority: P2)

An engineer investigating an incident asks "what changed on this firewall in the last 24 hours?" or "is anything still permitting RDP inbound?". NetClaw returns a change timeline with changed key names (never values) and rule or management-plane findings.

**Why this priority**: High value during incidents, but used less often than status and posture.

**Independent Test**: Against fixtures, `what_changed` and `config_diff` return key names only; a seeded secret value in a fixture never appears in output.

**Acceptance Scenarios**:

1. **Given** two config versions that differ in a pre-shared key, **Then** the diff names the changed key and contains no part of either value.
2. **Given** an access rule allowing TCP 3389 from WAN, **Then** the rule appears in the exposure answer with its zone pair and hit count.

### User Story 4 - Find a host anywhere in the fleet (Priority: P3)

An engineer asks "which site has the device with MAC 00:1A:2B...?". NetClaw answers from the background sweep and states how old the sweep data is.

**Why this priority**: Useful but depends on the background sweep being enabled.

**Independent Test**: Against fixtures, `find_host` returns the site and the sweep timestamp, and says "not found in the last sweep" rather than "does not exist" when nothing matches.

**Acceptance Scenarios**:

1. **Given** a MAC seen in the last sweep, **Then** NetClaw names the site and sweep time.
2. **Given** the sweep is disabled, **Then** NetClaw says so instead of reporting no match.

### Edge Cases

- MySonicWall key missing or invalid: the server reports `unavailable` with a setup hint; NetClaw does not guess.
- The key's NSM role is not ReadOnly: startup verification warns; tools still refuse non-GET.
- `MCP_INBOUND_API_KEY` unset: every request is rejected; readiness reports the server as not ready rather than silently missing.
- Several tenants visible to one account: selected with `MSW_TENANT_NAME`; ambiguity is reported, never guessed.
- NSM region other than the default: `NSM_URL` selects it.
- SSL-VPN session lists contain personal data: the skill flags them and does not persist them to memory.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST offer a `sonicwall` installer component that installs the upstream server at a pinned commit in its own isolated environment, without changing the system interpreter or other components' dependencies.
- **FR-002**: The registered server MUST expose only read operations. No tool registered by this spec may change NSM or firewall state.
- **FR-003**: The registered tool manifest MUST fit NetClaw's 5,000-token ceiling, verified by a manifest-size test, unless a maintainer exception is recorded in this spec.
- **FR-004**: Every answer MUST keep the upstream `data_status` distinction; the skill MUST NOT describe `unavailable` data as healthy, clean or zero.
- **FR-005**: The skill MUST state answer provenance (live, cached, collected) and cache or sweep age when the upstream supplies it.
- **FR-006**: Secrets (API keys, PSKs, config values in diffs) MUST NOT appear in tool output, logs, GAIT records or memory.
- **FR-007**: Credentials MUST come from environment or OS keyring; `.env.example` MUST list every variable with no real values.
- **FR-008**: The integration MUST update every applicable surface in the constitution's artifact checklist in this PR (README, `SOUL.md`, `TOOLS.md`, skill documentation, `.env.example`, MCP registration, installer catalog and install function, HUD where applicable, tests); non-applicable items are explained in plan.md.
- **FR-009**: Offline contract tests MUST run in CI with no tenant and no credentials.
- **FR-010**: The installed component MUST pass NetClaw's startup verification, and with no key configured every read MUST return `data_status: unavailable` with a setup hint.

### Key Entities

- **Tenant**: an NSM tenant visible to the MySonicWall account; selected automatically or by name.
- **Firewall (device)**: one managed SonicWall, with serial, model, firmware, group, site and online state.
- **Site**: the operator-facing name for a firewall's location, used by per-site tools.
- **Config version**: an NSM-stored configuration snapshot, compared by key name only.
- **Sweep record**: the background inventory of hosts per firewall, with a timestamp.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator with a ReadOnly MySonicWall key goes from install to a first correct "is site X up?" answer in under 15 minutes using only the skill doc and quickstart.
- **SC-002**: The registered manifest measures at or under 5,000 tokens (or the recorded exception value).
- **SC-003**: 100% of offline contract tests pass in CI with no credentials.
- **SC-004**: In fixture tests, zero responses with an unavailable upstream are reported as healthy, clean or zero.
- **SC-005**: In fixture tests with seeded secret values, zero secret values appear in any output.
- **SC-006**: Live verification against a real NSM tenant is recorded in verification.md, with every untested tool group listed explicitly.

## Assumptions

- The upstream server stays MIT-licensed and the contributor maintains it; NetClaw pins a reviewed commit and moves the pin by follow-up PR.
- Operators use NSM SaaS. On-premises NSM and direct SonicOS API access are out of scope.
- Live verification uses the contributor's own lab or tenant; verification.md records results only, with no tenant names, serials, addresses or other identifying data.
- The skill follows NetClaw's existing security-vendor skill layout and safety language (for example the Fortinet and Check Point skills).

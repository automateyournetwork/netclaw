# Feature Specification: Cisco IQ Contract Drift Fixes

**Feature Branch**: `213-cisco-iq-contract-drift`
**Created**: 2026-12-11
**Status**: Implemented (mock-tested, not live-validated)
**Release**: 2.0.2
**Input**: GitHub issue #391 - "Cisco IQ contract drift: service-account rule is inverted, tool names are now published, policy cannot block `mutate`". Fixes the spec 191 integration (`specs/191-cisco-iq-mcp/`) so that it matches the official Cisco IQ MCP guide as read on 2026-12-08.

## Source of truth *(read first)*

The official guide (`https://iq.cisco.com/apidocs/mcp-server`) still returns HTTP 403 to automated clients (re-checked 2026-12-11). Issue #391 reproduces the relevant sections verbatim, read by the issue author in a browser on 2026-12-08. That quoted text is the source for this spec. Where this spec states a documented fact, it cites the issue's quote. The OpenAPI specs at `https://iq.cisco.com/model/openapi/en/iq-<name>.openapi-en.yaml` were fetched unauthenticated on 2026-12-11 (HTTP 200) and used to cross-check the region header (`X-IQ-Region`, `servers` entries of every spec). See `research.md`.

There is no Cisco IQ API key available to this work. Everything that needs a key is mock-tested, not live-validated.

## Clarifications

### Session 2026-12-11 (autonomous defaults; owner brief)

- Q: Does the global host replace the region choice? -> A: No. The region stays mandatory, because the `X-IQ-Region` header needs a value. `--host global` changes only the URL (`https://iq.cisco.com/mcp`) and adds `X-IQ-Region: US|EMEA|APJC` from the chosen region. Default stays the regional host.
- Q: Remove `run` and `apply` from the deny pattern or scope them? -> A: Scope them. They are denied only as the leading verb of a tool name (`run_job`, `apply_config`), not as a segment inside a read name (`get_run_history`). Unlisted names stay blocked by deny-by-default anyway.
- Q: Is the `iqb_` prefix check an error? -> A: A warning only. The key is stored anyway; no part of the key is printed.
- Q: Does diagnose send a duplicate header to test the 401 cause? -> A: No. Diagnose checks the registration offline for more than one `Authorization` header (case-insensitive) and reports `DUPLICATE_AUTH_HEADER`; it never sends a malformed request.
- Q: The registration has no `transport` member. Add it? -> A: Yes. The guide states the transport is Streamable HTTP, and spec 201 (release 1.27.1) found that OpenClaw selects legacy SSE when a remote entry has only a `url`. `enable` and `update` now write `"transport": "streamable-http"`; `update` repairs existing registrations.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Administrator gets correct key-ownership guidance (Priority: P1)

An administrator setting up an unattended NetClaw agent reads the Cisco IQ guide, the skill and the enable output, and is told to use a service-account-owned key with exactly the role the agent needs. That key receives `discover`, `describe` and `query` and never `mutate`.

**Why this priority**: The previous text steered administrators away from the documented and safest key type.

**Independent Test**: Search every shipped file for the old rule; read `docs/CISCO-IQ.md`, the skill, `enable` output and the `ZERO_TOOLS` hints.

**Acceptance Scenarios**:

1. **Given** the repository, **When** any shipped file is searched, **Then** none claims that service-account keys receive no tools or that a user principal is required.
2. **Given** the docs, **When** an administrator reads the key section, **Then** it shows the documented role/tool matrix and states that the key acts as its owner, under one role Cisco IQ selects, checked on every call.

---

### User Story 2 - Policy allows the documented read tools and denies `mutate` (Priority: P1)

The agent policy allowlists the three documented read tools and explicitly denies `mutate`, by name and by pattern.

**Why this priority**: `mutate` is the only documented write tool, and the old pattern could not deny it.

**Independent Test**: `scripts/cisco-iq-enable.sh policy-check --documented`.

**Acceptance Scenarios**:

1. **Given** the documented tool set `{discover, describe, query, mutate}`, **When** policy-check runs, **Then** exactly `discover`, `describe`, `query` are allowed and `mutate` is denied.
2. **Given** a name such as `mutate_asset` or `bulk-mutate`, **When** classified, **Then** it is denied by pattern.
3. **Given** a read name containing `run` or `apply` as an inner segment (`get_run_history`, `query_apply_summary`), **When** classified, **Then** it is not denied by pattern (it is unlisted unless allowlisted); `run_job` and `apply_config` stay denied.

---

### User Story 3 - Diagnose maps the documented HTTP statuses (Priority: P1)

`diagnose --live` reports a distinct status for each documented HTTP outcome and surfaces the `WWW-Authenticate` value.

**Independent Test**: Mock endpoint returning 400 (region signal), 401 (with and without `error="invalid_token"`) and 403.

**Acceptance Scenarios**:

1. **Given** HTTP 400 with `{"error":"Missing required region signal"}`, **Then** status `REGION_SIGNAL_MISSING` with the documented fix.
2. **Given** HTTP 401, **Then** status `AUTH_FAILURE` listing the four documented 401 causes and actions (key invalid/expired/revoked/deactivated; owner or account not active or owner has no role; wrong region; more than one `Authorization` header), the `WWW-Authenticate` value, and whether it carries `error="invalid_token"`.
3. **Given** HTTP 403, **Then** status `AUTH_HEADER_MISSING` (documented: the request had no `Authorization` header).
4. **Given** a registration with two `Authorization` headers, **Then** offline status `DUPLICATE_AUTH_HEADER`.
5. **Given** the global host without a valid `X-IQ-Region` header in the registration, **Then** offline status `REGION_SIGNAL_MISSING`.

---

### User Story 4 - Optional key-prefix warning and global host (Priority: P3)

`enable` and `rotate` warn when the key does not start with `iqb_`. `enable --host global` registers `https://iq.cisco.com/mcp` with `X-IQ-Region`.

**Acceptance Scenarios**:

1. **Given** a key without the `iqb_` prefix, **When** enable or rotate runs, **Then** a warning is printed, the key is stored, and the key is not printed.
2. **Given** `enable --region emea --host global`, **Then** the registration has `url: https://iq.cisco.com/mcp` and `headers["X-IQ-Region"] == "EMEA"`.

### Edge Cases

- A runtime registration written by 2.0.0 (no `transport`, regional host): `update` rewrites it with `transport` and keeps the host and region.
- `update --host regional` on a global registration: switches back to the regional URL and drops `X-IQ-Region`.
- 401 without `error="invalid_token"`: observed on 2026-12-11 for a request with no `Authorization` header (see research R3). Diagnose says the server did not report `invalid_token` and suggests checking that the header reaches Cisco IQ.
- 400 with a body other than the region message: reported as `TRANSPORT_FAILURE` with the status, not guessed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: No shipped file may state that service-account-owned keys receive no tools or that the key must be owned by a user principal. Docs, skill, enable output, diagnose hints, catalog/HUD help, TOOLS.md, SOUL.md, installer text and spec 191 MUST state the documented rule: for an unattended agent use a service-account-owned key with exactly one supported role; it receives `discover`, `describe`, `query`, never `mutate`.
- **FR-002**: Docs MUST reproduce the documented role/tool matrix and the per-call owner check.
- **FR-003**: `config/cisco-iq-policy.json` MUST allowlist exactly `discover`, `describe`, `query`, each with `verified: true`, a `source` and a `verified_at` date (2026-12-08).
- **FR-004**: The policy MUST deny `mutate` by name (new `deny` list, which wins over the allowlist) and by pattern; the verb pattern MUST include `mutate` and `deactivate`.
- **FR-005**: `run` and `apply` MUST be denied only as a leading verb.
- **FR-006**: `policy-check --documented` MUST classify the documented tool set without network access.
- **FR-007**: `diagnose` MUST add the statuses `REGION_SIGNAL_MISSING`, `AUTH_HEADER_MISSING` and `DUPLICATE_AUTH_HEADER`, map 400/401/403 per the documented table, and include `http_status`, `www_authenticate` and `invalid_token` in the report when a response was received.
- **FR-008**: `ZERO_TOOLS` hints MUST NOT cite the key type; zero tools is not a documented outcome for any supported role.
- **FR-009**: `enable` and `rotate` SHOULD warn (never fail) when the key lacks the `iqb_` prefix.
- **FR-010**: `enable`/`update` MUST accept `--host regional|global`; global adds `X-IQ-Region`. Region stays mandatory.
- **FR-011**: The registration MUST carry `"transport": "streamable-http"`.
- **FR-012**: Spec 191's provenance MUST record the 2026-12-08 re-verification and the corrected rows.
- **FR-013**: Offline tests MUST cover FR-001 (repository scan), FR-003 to FR-011. The suite stays offline.
- **FR-014**: `docs/releases/2.0.2.md` MUST describe the change, upgrade steps and limits.

### Key Entities

- **Policy**: adds `deny: [{name, reason, source}]` and per-allow-entry `source`, `verified_at`.
- **Diagnostic report**: adds statuses and the optional members `http_status`, `www_authenticate`, `invalid_token`, `key_prefix_ok`, `host`.
- **Registration**: adds `transport`; global host adds `headers["X-IQ-Region"]`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero matches for the old service-account/user-principal rule across shipped files (test-enforced).
- **SC-002**: `policy-check --documented` returns allowed = `[discover, describe, query]`, denied = `[mutate]`, unlisted = `[]`.
- **SC-003**: Each documented HTTP status (400, 401, 403) and the duplicate-header case yields a distinct diagnose status in offline tests.
- **SC-004**: The offline `cisco-iq` contract suite passes with no network and no key, and no test output contains the canary key.

## Assumptions

- The verbatim quotes in issue #391 are accurate copies of the guide as of 2026-12-08.
- The documented 403-for-missing-header behaviour was not reproduced on 2026-12-11 (the regional hosts answered 401); diagnose still maps 403 per the guide.
- No live key: every behaviour that needs a key is mock-tested, not live-validated.
- Out of scope: the query workflows (spec 214) and the tool-error model (spec 215).

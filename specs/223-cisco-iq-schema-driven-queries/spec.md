# Feature Specification: Cisco IQ Schema-Driven Queries

**Feature Branch**: `223-cisco-iq-schema-driven-queries`
**Created**: 2026-12-15
**Status**: Implemented (mock-tested, not live-validated)
**Release**: 2.1.1
**Input**: GitHub issue #442 (parent feature; children #443, #444, #445 become specs 224–226). Answer any question that authorized Cisco IQ reads can answer. Plan from the requested facts, the current schema and the key's permissions, not from fixed workflows. Recover through an equivalent authorized path. Qualify partial answers.

## Source of truth

- The seven Cisco IQ OpenAPI specs (`assessment`, `asset`, `automation`, `iam`, `product`, `service-delivery`, `system`), fetched 2026-12-15 without authentication. File hashes are in `tests/cisco-iq/fixtures/api-read-routes.json`.
- The guide pages quoted in issues #391–#393 and #442 (`/apidocs/mcp-server`, `/browsing`, `/relationships`, `/authorization`). The HTML returns 403 to automation, so the quoted text is the source.
- Schema facts this spec depends on (quoted in research.md): `asset.CoverageSource.coverageLineStatus` governs whether a line is in force; `asset.Coverage.status` alone asserts coverage only when `ACTIVE`; coverage dates are inclusive; `effectiveEntitlementTier` is the highest contributing tier by ordinal; a **null** effective tier hides every finding of the asset; `assessment.Assessment.supportTiers` gates findings; there is no `list:product.product` action.

## Clarifications

### Session 2026-12-15 (autonomous defaults; owner brief "address the open issues in order")

- **Q: The agent is an LLM following SKILL.md. What can be implemented and tested offline?**
  - A: Three things. (1) The planning procedure is written as rules in a new reference, `references/query-planning.md`. (2) A **reference planner** in the test suite runs those rules against a synthetic contract, so the rules are proven consistent and executable: preferred path, equivalent fallback, bounded attempts, denial is terminal, qualified partial answer, no hostname-only joins. (3) Deterministic interpretation that LLMs get wrong, coverage and entitlement, becomes an offline administrator command, `explain-coverage`, with tests.
- **Q: How is F1 "a working route or a recorded gap for each authorized business read" shown without a key?**
  - A: A route matrix is generated from all seven specs: every documented GET/HEAD read with its declared `x-actions` and its candidate MCP route (`root`, `expand`, `record` or `gap`). Every row is labelled *documented, not live-verified*. A full-coverage claim is blocked until a live run fills the column. The matrix is a reference file, and a test checks it against the fixture.
- **Q: REST browsing (F3: Link pagination, the 2,048-byte query string, 304 reuse, Retry-After)?**
  - A: NetClaw reaches Cisco IQ only through the MCP server. REST-only behaviour is recorded as an integration gap, with no silent REST fallback. MCP-side retrieval rules (cursors, `RATE_LIMITED` without Retry-After, oversized results) are covered. Structured-read paging corrections are #443 (spec 224).
- **Q: Runtime authorization controls (deny precedence, account binding) referenced by F-steps?**
  - A: These are #444 (spec 225). This spec states only that discovery never grants permission and that `FORBIDDEN` ends every alternative path.
- **Q: Do W1–W3 stay?**
  - A: Yes, as regression examples. The skill no longer requires an asset-first start.

## User Scenarios & Testing

### User Story 1 - Any answerable question, planned from the schema (Priority: P1)

An engineer asks a question that needs a non-asset root, for example "which security advisories name this product family, and which of our devices failed them?". The agent works out the facts it needs, uses `discover`/`describe` to find roots and connecting paths, chooses one, and answers with sources.

**Acceptance Scenarios**:

1. **Given** a question whose population is defined by advisories, **Then** the plan may start at `entity:product.securityAdvisory`; no asset-first step is required.
2. **Given** a typed reference on a record (for example a finding's `procedure`), **Then** the agent follows it by id in batches, never by re-searching on names.

### User Story 2 - Recover through an equivalent authorized path (Priority: P1)

**Acceptance Scenarios** (the issue's offline reproduction):

1. **Given** a synthetic contract with two equivalent read paths, **When** the preferred expansion is removed but a reference-based alternative is advertised, **Then** the fallback returns the same IDs, facts and source references as the original.
2. **Given** both paths removed, **Then** the answer is a qualified partial answer: requested and covered counts, the unresolved records and why.
3. **Given** `FORBIDDEN` on a path, **Then** no alternative path is tried for that fact.
4. Attempts are bounded (at most 3 paths per fact) and a path is never retried in a cycle.

### User Story 3 - The right population, joined safely (Priority: P2)

**Acceptance Scenarios**:

1. **Given** an inventory device and a Cisco IQ asset that share only a hostname, **Then** they are not joined: the device is unresolved (ambiguous), not "not found".
2. **Given** a match on vendor and serial (Cisco IQ's serial identity scheme), **Then** they are joined.
3. **Given** two candidate assets for one device, **Then** the device is ambiguous and neither presence nor absence is claimed.

### User Story 4 - Coverage and entitlement read correctly (Priority: P2)

An administrator saves an asset with expanded coverages and runs `scripts/cisco-iq-enable.sh explain-coverage --file asset.json`.

**Acceptance Scenarios**:

1. An `ACTIVE` coverage row whose source line is `EXPIRED` (agreement still active) is **not in force**.
2. A row ending today is in force today (inclusive end, UTC). Missing bounds are open.
3. A `WARRANTY` row never contributes an entitlement tier.
4. The expected effective tier is the **highest** contributing ordinal, never a sum. The returned `effectiveEntitlementTier` is reported as returned; a difference is flagged with the brand rule that cannot be checked offline.
5. A null `effectiveEntitlementTier` is reported as "findings hidden until the tier is derived", never as "No Support" and never as "no findings".
6. An unfamiliar status value is kept raw as `unclassified`; the row is retained and no coverage is inferred.

### Edge Cases

- Metadata reuse after drift: a `VALIDATION_FAILED` on a field taken from cached `describe` output invalidates that entity's cached metadata.
- An inverse aggregate (`x-inverse-queryable`, `query: AGGREGATE`) gives counts, not a reverse list or per-record evidence.
- Object storage reads (`system` buckets and objects) are gaps; MCP is never assumed to read files.

## Requirements

- **FR-001**: SKILL.md MUST replace the asset-first workflow framing with a planning rule: facts → discover → describe → choose a path → read → recover or qualify. W1–W3 remain as examples.
- **FR-002**: `references/query-planning.md` MUST define: path choice (cardinality, polymorphic targets, filterability, cost), equivalent fallbacks (expand → id-batched reference read → inverse filter), the 3-path bound and no-cycle rule, denial as terminal, the answer ledger (requested, covered, unresolved, source references, retrieval time, freshness unknown), metadata reuse keyed by endpoint, registration and contract, population and identity rules (vendor + serial or typed IDs; hostname alone never joins), operator choice (`select`, `expand`, `groupby`/`apply`/`having`, `compute`, nested cursors), and REST-only reads as integration gaps.
- **FR-003**: `references/coverage-entitlement.md` MUST state the schema rules for coverage and entitlement, quoting the source fields.
- **FR-004**: `references/api-coverage.md` MUST list every documented read with its candidate MCP route, generated from `tests/cisco-iq/fixtures/api-read-routes.json`, with gaps called out and every route labelled not live-verified.
- **FR-005**: `scripts/cisco_iq.py explain-coverage --file` MUST apply FR-003 offline and never contact Cisco IQ.
- **FR-006**: Tests MUST cover the reference planner (User Stories 2 and 3), `explain-coverage` (User Story 4), the route matrix matching its fixture, and the skill text (no mandatory asset-first start).
- **FR-007**: `docs/CISCO-IQ.md` and `docs/releases/2.1.1.md` MUST describe the change and its evidence boundary.

## Success Criteria

- **SC-001**: `tests/cisco-iq/run-tests.sh` passes offline, including the new suites.
- **SC-002**: The route matrix covers 100% of the documented GET/HEAD reads in the seven specs; every gap is named.
- **SC-003**: SKILL.md stays under 12 KB.
- **SC-004**: No live claim: every new document says *mock-tested, not live-validated*.

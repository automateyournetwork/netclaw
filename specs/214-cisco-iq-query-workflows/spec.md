# Feature Specification: Cisco IQ Query Workflows

**Feature Branch**: `214-cisco-iq-query-workflows` (stacked on `213-cisco-iq-contract-drift`)
**Created**: 2026-12-11
**Status**: Implemented (offline schema-checked, mock-tested, not live-validated)
**Release**: 2.0.3
**Input**: GitHub issue #392. The cisco-iq skill lacks query workflows: assessment findings (vulnerabilities), advisories, and filter/paging guidance. Upgrade `workspace/skills/cisco-iq/SKILL.md` (spec 191, corrected by spec 213) from generic lookups to structured `discover`/`describe`/`query` workflows.

## Source of truth *(read first)*

- **Prose facts.** Issue #392 quotes the guide pages `/apidocs/mcp-server`, `/apidocs/browsing`, `/apidocs/reference` and `/apidocs/relationships` verbatim, read 2026-12-08. Those pages return 403 to automation.
- **Schema facts.** Taken directly from the five OpenAPI specs (`https://iq.cisco.com/model/openapi/en/iq-<name>.openapi-en.yaml`), fetched unauthenticated on 2026-12-11. The fields, enums, list actions and `x-relationship-targets` the skill uses are extracted into `tests/cisco-iq/fixtures/openapi-fields.json`, with the SHA-256 of each spec.
- **Conflicts.** Where the guide's prose example and the schema disagree, the schema wins. Example: the browsing example filters findings on `status` and `name`, but the schema has `result` and `title`.
- **No live key.** Live `describe`/`query` verification is not possible. The workflows are offline schema-checked and mock-tested, not live-validated.

## Clarifications

### Session 2026-12-11 (autonomous defaults; owner brief)

- Q: Where does the detail live? -> A: In `workspace/skills/cisco-iq/references/` (`query-language.md`, `query-workflows.md`), the percepxion-oob pattern. SKILL.md keeps the rules (describe first, paging, null severity, three-state coverage) and short workflow summaries. The frontmatter description stays within the skill-limits budget.
- Q: How does the skill filter findings by asset? -> A: Resolve devices to asset ids first, then `asset.id == '<id>'` chained with `||`. The traversal is marked **confirm via describe**: the schema proves the relationship, not the filter form. List membership is used only on scalar fields (`serial in [...]`), where the guide documents it.
- Q: Field-level verification method? -> A: A test parses every JSON request example in the skill and its references. It checks `from`, `select`, `orderby`, filter paths, expand aliases and nested selects against a field table. Rows marked `verified` must exist in the OpenAPI-derived fixture; all other rows must say "confirm via describe".
- Q: Live verification in `specs/191-cisco-iq-mcp/verification.md`? -> A: Recorded there as not possible (no key), with the opt-in steps an administrator with a key can run.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Vulnerability findings on approved devices (Priority: P1)

A support engineer asks "Which of our known, approved network devices have vulnerabilities?" The agent resolves the devices to Cisco IQ assets and pages through the failing findings for those assets. It reports each device in one of three coverage states and, optionally, resolves advisory IDs and CVEs.

**Independent Test**: Read `references/query-workflows.md` W2; the offline test checks every field against the published schema.

**Acceptance Scenarios**:

1. **Given** a list of serials, **When** the agent follows W1, **Then** it queries `entity:asset.physicalAsset` (and `entity:asset.virtualAsset` where relevant) with verified identifier fields, and treats unresolved devices as state B.
2. **Given** asset ids, **When** the agent follows W2, **Then** it queries `entity:assessment.finding` with `result == 'FAIL'`, explicit `max` of 100 or less, a stable `orderby`, and follows `after` until null.
3. **Given** a finding, **When** CVEs are wanted, **Then** the agent follows `procedure` → `system.procedureDef.detail[0].securityAdvisory` → `product.securityAdvisory.vulnerabilities[].cve`, never claiming the CVE is on the finding.

### User Story 2 - Describe-first and paging rules (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a new entity in a session, **When** the agent prepares a query, **Then** it calls `describe` first and uses only returned fields.
2. **Given** a response with a non-null `after`, **Then** the agent requests the next page unchanged except for `after`; stopping early is reported as incomplete.
3. **Given** a severity filter, **Then** the agent adds `|| severity == null` or reports that null-severity findings are excluded.

### User Story 3 - Advisories, field notices and end-of-life (Priority: P2)

**Acceptance Scenarios**:

1. **Given** an asset, **When** the agent follows W3, **Then** it expands the software end-of-life bulletin, the product's hardware end-of-life bulletin and the coverages, and reports milestones and coverage status as returned.
2. **Given** `softwareLifecycleResolution` other than `MATCHED`, **Then** the agent reports "not determined", never "not end-of-life".

### User Story 4 - Never all-clear on empty (Priority: P1)

**Acceptance Scenarios**:

1. **Given** an empty `items[]`, **Then** the agent reports a coverage state (A only after full paging, otherwise B or C), never "no vulnerabilities".

### Edge Cases

- Virtual assets have no `model`: W1 uses `deviceIdentifier` for them.
- `count` together with `after` is rejected: first page only.
- Nested to-many expand returning exactly its `max`: possibly truncated, reported as C.
- Catalog lookup (advisory names the product) vs evaluated finding (device assessed): reported differently.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: SKILL.md MUST contain the describe-first rule.
- **FR-002**: SKILL.md MUST require explicit `max` of 100 or less, a stable `orderby`, following `after` until null, `count` on the first page only, and reporting an early stop as incomplete.
- **FR-003**: SKILL.md MUST carry the null-severity caveat.
- **FR-004**: SKILL.md MUST define the three-state coverage rule and forbid reporting an empty result as all-clear.
- **FR-005**: The skill MUST include the vulnerability-findings workflow (resolve assets → findings → optional CVE chain) and the advisory/field-notice/end-of-life workflow.
- **FR-006**: Every field in a skill example MUST be verified against the published OpenAPI schemas or marked "confirm via describe"; a test enforces this.
- **FR-007**: Offline tests MUST assert that the policy allows the workflow's tools (`discover`, `describe`, `query`) and denies `mutate`, and MUST assert the skill text (paging, empty-result rule).
- **FR-008**: Detail MUST live in `workspace/skills/cisco-iq/references/` so SKILL.md stays small and `scripts/check-skill-limits.py` keeps passing.
- **FR-009**: Spec 191 verification MUST record that live `describe`/`query` verification was not possible and list the opt-in steps.
- **FR-010**: `docs/releases/2.0.3.md`.

### Key Entities

- **Field table** (`references/query-workflows.md`): entity, field(s), status (`verified` | `confirm via describe` | `documented ...; confirm via describe`).
- **Schema fixture** (`tests/cisco-iq/fixtures/openapi-fields.json`): per-entity field names, relationships (`x-relationship-targets`), enums, list-action entity names, query/expand members, file hashes.

## Success Criteria *(mandatory)*

- **SC-001**: 100% of fields in JSON examples resolve to a field-table row; 100% of `verified` rows exist in the fixture.
- **SC-002**: The `cisco-iq` suite passes offline; `check-skill-limits` passes.
- **SC-003**: SKILL.md stays under 12 KB.

## Assumptions

- The quoted guide text in issue #392 is accurate; the OpenAPI specs of 2026-12-11 reflect the server.
- The MCP `query` tool accepts the `system.QueryRequest` shape (documented: "Its body mirrors the structured query endpoint").
- Out of scope: tool-error handling (spec 215), any write.

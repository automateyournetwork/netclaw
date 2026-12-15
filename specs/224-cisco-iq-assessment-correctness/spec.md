# Feature Specification: Cisco IQ Query and Assessment Correctness

**Feature Branch**: `224-cisco-iq-assessment-correctness` (stacked on `223-cisco-iq-schema-driven-queries`)
**Created**: 2026-12-15
**Status**: Implemented (mock-tested, not live-validated)
**Release**: 2.1.2
**Input**: GitHub issue #443 (child of #442). Report visibility, completeness and evaluation evidence separately. Use the documented CEL subset. Distinguish ordinary, grouped and nested paging.

## Source of truth

- The OpenAPI specs fetched 2026-12-15. The `filter` parameter text is the authority for supported and unsupported filter forms, and `system.QueryRequest` and `system.ExpandRelationship` for `count`, `after`, `max`, `select`, `orderby` and nested `next`/`after`. `assessment.FindingResult` and `product.VulnerabilityProductStatus` are the authority for results and advisory-local ids. Quotes are in research.md.
- The browsing guide (`/apidocs/browsing`) returns 403 to automation, as does `/api/help`. Its null-handling text reaches NetClaw only through quotations in issues #392 and #443, and they disagree.

## Clarifications

### Session 2026-12-15 (autonomous defaults)

- **Q: Null semantics of `!=` on an ordinary nullable scalar: issue #392's quote says it never matches null; issue #443 says Cisco allows it. Which is right?**
  - A: NetClaw cannot fetch the guide to decide. The instructions are made correct under either reading: always state null handling explicitly (`|| x == null` to include, `&& x != null` to exclude) and report null-valued rows separately. The old unconditional rule is removed, and both references now agree.
- **Q: Do the existing three states (A/B/C) stay?**
  - A: Yes, with A redefined: visible, complete, **and** evaluation evidence for the asked check. The three dimensions are reported separately before the state.
- **Q: Implementable artifacts?**
  - A: (1) `lint-query`: an offline administrator check of a saved query body against the documented rules. (2) `next_page_request()`: the documented page-two body. (3) A reference evaluator in the test suite for the evidence rules. The runtime remains the agent with the skill.

## User Scenarios & Testing

### User Story 1 - No false "assessed" (Priority: P1)

**Acceptance Scenarios** (issue reproduction 1):

1. **Given** a resolved asset and an empty FAIL-only result, **Then** the device is not assessed (no evaluation evidence).
2. **Given** only `ERROR` results for the check, **Then** the device is incomplete.
3. **Given** a `PASS` for an unrelated check, **Then** it proves nothing about the asked check.
4. **Given** three requested devices and a fully paged 200 with two represented, **Then** the answer is "2 of 3", with the third unresolved.
5. **Given** a null effective tier, **Then** the device is incomplete (findings hidden).

### User Story 2 - Correct paging (Priority: P1)

1. Page two of an ordinary read omits `count` and keeps `filter`, `select`, `orderby` and `max` (issue reproduction 2).
2. A grouped read may keep a bucket `count` with `after`; it rejects `select` and `max: 0`.
3. Nested lists continue per parent and relationship from `next`. A null cursor, not a short page, ends paging.

### User Story 3 - Documented filters only (Priority: P2)

1. `startsWith`, `endsWith` and `matches` are not recommended anywhere; `istartsWith` and `iendsWith` stay for explicitly case-insensitive matching (issue reproduction 3).
2. Tag values accept only `==` and list membership.
3. `x in [null]` is refused.
4. A requested positive severity filter is not widened to unknowns.

### User Story 4 - Identifier namespaces (Priority: P2)

`productStatuses[].productId` is advisory-local and is never matched across advisories, to catalog products or to devices.

### Edge Cases

- `all()` on an empty collection is true and is not evidence.
- Duplicate, stale or contradictory records count once and are unresolved when ambiguous.

## Requirements

- **FR-001**: SKILL.md: the paging rule (count removed with `after`, grouped, nested `next`, tie-breaker), the severity and null rule, the supported string methods, and the coverage rule with three dimensions.
- **FR-002**: `references/query-language.md`: the filter grammar from the OpenAPI text, the explicit-null rule, the paging section, and `range`/`series` noted as metric-only.
- **FR-003**: `references/query-workflows.md`: W2 reads all results; severity is not widened; advisory-local ids are kept separate.
- **FR-004**: `references/assessment-evidence.md` (new).
- **FR-005**: `lint-query` and `next_page_request()` in `scripts/cisco_iq.py`.
- **FR-006**: Table-driven tests: mixed PASS/ERROR, unrelated PASS, 2 of 3, denominator, page-two bodies, grouped count, two parents with independent child cursors, filter forms, and doc agreement.
- **FR-007**: `docs/CISCO-IQ.md`, release notes.

## Success Criteria

- **SC-001**: `tests/cisco-iq/run-tests.sh` passes offline.
- **SC-002**: No reference recommends `.startsWith(` or `.endsWith(`.
- **SC-003**: SKILL.md stays under 12 KB.

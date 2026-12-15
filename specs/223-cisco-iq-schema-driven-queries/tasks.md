# Tasks: Cisco IQ Schema-Driven Queries (spec 223)

**Input**: `specs/223-cisco-iq-schema-driven-queries/`
**Tests**: required (FR-006)

## Phase 1: Setup
- [x] T001 Fetch the seven OpenAPI specs; record the schema facts in research.md

## Phase 2: Foundational
- [x] T002 `tests/cisco-iq/extract_read_routes.py` and `fixtures/api-read-routes.json` (171 reads)
- [x] T003 `tests/cisco-iq/render_read_routes.py` → `references/api-coverage.md`

## Phase 3: User Stories 1–3 - planning (P1/P2)
- [x] T004 [US1] `references/query-planning.md`
- [x] T005 [US1] SKILL.md planning rule; W1–W3 as examples; `query-workflows.md` wording
- [x] T006 [US2] [US3] `tests/cisco-iq/reference_planner.py` (synthetic contract, fallback, bound, denial, ledger, identity)
- [x] T007 [US2] [US3] `tests/cisco-iq/test_query_planning.py` (issue reproduction, hostname-only join refused, ambiguity, skill text, matrix matches fixture)

## Phase 4: User Story 4 - coverage and entitlement (P2)
- [x] T008 [US4] `references/coverage-entitlement.md`; W3 selects `source.coverageLineStatus`
- [x] T009 [US4] `coverage_assessment()` and `explain-coverage` in `scripts/cisco_iq.py`; wrapper pass-through
- [x] T010 [US4] `tests/cisco-iq/test_coverage_rules.py`

## Phase 5: Polish
- [x] T011 `run-tests.sh`; `docs/CISCO-IQ.md`; catalog checksum if required
- [x] T012 `docs/releases/2.1.1.md`, CHANGELOG, VERSION; gates; `verification.md`

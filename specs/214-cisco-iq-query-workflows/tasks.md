# Tasks: Cisco IQ Query Workflows (spec 214)

**Input**: `specs/214-cisco-iq-query-workflows/`
**Tests**: required (FR-006, FR-007)

## Phase 1: Setup
- [x] T001 Read issue #392 in full; reuse the 2026-12-11 OpenAPI downloads (hashes in spec 213 research R1)
- [x] T002 Write `tests/cisco-iq/extract_openapi_fields.py`; generate `tests/cisco-iq/fixtures/openapi-fields.json` (fields, relationships, enums, list actions, query/expand members)

## Phase 2: Foundational
- [x] T003 `workspace/skills/cisco-iq/references/query-language.md` (members, paging, grammar, null semantics, 422, empty results)

## Phase 3: User Story 1 - vulnerability findings (P1)
- [x] T004 [US1] W1 asset resolution and W2 findings + CVE chain in `references/query-workflows.md`, with field table
- [x] T005 [US1] Field-check test (`test_every_example_field_is_in_the_table`, `test_verified_rows_exist_in_published_schema`, CVE-chain test)

## Phase 4: User Story 2 - describe-first and paging (P1)
- [x] T006 [US2] SKILL.md rules sections; text assertions

## Phase 5: User Story 3 - advisories/field notices/EoL (P2)
- [x] T007 [US3] W3 in `references/query-workflows.md`; enum assertions

## Phase 6: User Story 4 - never all-clear (P1)
- [x] T008 [US4] Coverage rule in SKILL.md; assertion

## Phase 7: Polish
- [x] T009 Policy-vs-workflow tool test; `mutate` mentioned only as forbidden
- [x] T010 Catalog skill description + sha256; `build-catalog.py`; skill-limits check
- [x] T011 `docs/CISCO-IQ.md`, README, SOUL; spec 191 verification note
- [x] T012 `docs/releases/2.0.3.md`; gates; `verification.md`

# Tasks: Cisco IQ Tool Errors (spec 215)

**Input**: `specs/215-cisco-iq-tool-errors/`
**Tests**: required (FR-005)

## Phase 1: Setup
- [x] T001 Read issue #393 in full; cross-check codes against `std.ErrorCode` (OpenAPI 2026-12-11)

## Phase 2: Foundational
- [x] T002 Fixtures `tests/cisco-iq/fixtures/tool-error-query-problems.json` (guide's 4-problem example + suggestedRequest) and `tool-error-codes.json` (one per code, gateway problem, warning-only), marked `unverified-wire-shape`
- [x] T003 `mock_server.py`: `tools/call`, `tool_results`, `rpc_errors`, `fixture()`, `as_text_block()`, `DOCUMENTED`

## Phase 3: User Story 1 - agent handling (P1)
- [x] T004 [US1] `parse_tool_error`, `error_action` (FORBIDDEN terminal, warnings, stop rule, suggestedRequest, fix, alternatives, code table) in `scripts/cisco_iq.py`
- [x] T005 [US1] SKILL.md `## Errors (rules)`; `references/tool-errors.md`
- [x] T006 [US1] Tests: parse both nestings, actions per code, stop rule, FORBIDDEN, skill text

## Phase 4: User Story 2 - diagnose (P1)
- [x] T007 [US2] `live_finding`: drift check, read-only describe probe, `TOOL_LIST_DRIFT`/`TOOL_ERROR`, `--no-tool-probe`
- [x] T008 [US2] Tests: four classes distinct; mutate note; NOT_FOUND probe is OK; JSON-RPC error
- [x] T009 [US2] Existing tests use the documented tool set (`test_operate`, `test_contract_drift`)

## Phase 5: User Story 3 - explain-error (P3)
- [x] T010 [US3] `explain-error` subcommand + test

## Phase 6: Polish
- [x] T011 `docs/CISCO-IQ.md` statuses + commands; SOUL; catalog sha; build-catalog
- [x] T012 `test_query_workflows` excludes `tool-errors.md`'s deliberately invalid example
- [x] T013 `docs/releases/2.0.4.md`; gates; `verification.md`

# Tasks: Auvik MCP live-API corrections and triage tools (spec 220)

**Input**: spec.md, research.md, plan.md
**Tests**: required by FR-007; written with each story.

## Phase 1: Setup

- [X] T001 Measure the spec 036 manifest (20 tools, about 6,956 tokens) and record the FR-006 amendment (R5)
- [X] T002 Add synthetic live-shape fixtures with attribution, `tests/auvik-mcp/fixtures/spec220/` (R7)

## Phase 2: US1 Statistics calls work with defaults (P1)

- [X] T003 [US1] Tests first: every windowed statistics tool sends `filter[thruTime]` when omitted, sends an explicit one as given, uses one clock, refuses an inverted window with no call (`test_spec220_live_api.py`)
- [X] T004 [US1] `_resolve_window` in `tools/performance.py`, used by device, availability, interface, service, component and SNMP poller history (R1)
- [X] T005 [US1] Tests first: live statistic shape maps onto `Statistic`; OpenAPI shape still maps; `requested_stat` and `stat_type` reported for device, interface and availability; raw mode keeps the raw rows
- [X] T006 [US1] `Statistic` live mapping and `_stat_result` (R2)

## Phase 3: US2 End-of-support answers are not falsely empty (P1)

- [X] T007 [US2] Tests first: each status filter is applied locally and not sent upstream; casing does not matter; `securityOnly` matches `SecurityOnly`; `has_problem` flags Title-Case `Expired`; values pass through (`test_lifecycle.py`)
- [X] T008 [US2] `fold_status`, `DeviceLifecycle.has_problem`, local filtering in `tools/lifecycle.py` (R3)

## Phase 4: US3 Alert triage without the noise (P2)

- [X] T009 [US3] Tests first: raise and clear grouped, flapping at 3, five repeats are one group, no-entity alerts grouped as `none`, active fault outranks noisy resolved repeats, template names unaltered, request window and dismissed filter, no device lookup without device entities, upstream failure is an error, invalid severity makes no call, limit truncates (`test_spec220_triage.py`)
- [X] T010 [US3] `auvik_alert_summary` in `tools/triage.py` (R4)
- [X] T011 [P] [US3] `Alert` reads its entity from `relationships`; test with and without entity (R4)

## Phase 5: US4 What changed this week (P3)

- [X] T012 [US4] Tests first: per-device counts and times, empty window is ok, full history needs a device, device filter, upstream failure is explicit
- [X] T013 [US4] `auvik_config_changes` in `tools/triage.py` (R6)

## Phase 6: Registration and surfaces

- [X] T014 Register both tools; `TOOL_FUNCS` and `REGISTERED_TOOL_NAMES` to 22; registration tests updated
- [X] T015 Tighten all tool descriptions; `tests/auvik-mcp/test_manifest_size.py` holds the spec 036 baseline (22 tools, about 6,343 tokens)
- [X] T016 `config/mcp-task-tools.json` and `specs/141-fastmcp-stateless-upgrade/upgraded-catalogs.json` gain the two tools; `scripts/check-mcp-tasks.py` passes
- [X] T017 Skills (alerts, lifecycle, performance), catalog hashes, `catalog.sh`, `docs/reference/interfaces.json`, READMEs (FR-009)
- [X] T018 Release notes listing the changed defaults (FR-008); patch release

## Phase 7: Verification

- [X] T019 Offline gates in `verification.md`
- [ ] T020 Live verification against the contributor's Auvik tenant (SC-006): `quickstart.md` steps, results only, no identifying data

## Deferred (recorded, not in scope)

- Statistics window clamping (edge case): needs a measured response-size limit from a live tenant (research, "Not done")
- Manifest to 5,000 tokens: needs parameter-schema changes, its own spec (R5)

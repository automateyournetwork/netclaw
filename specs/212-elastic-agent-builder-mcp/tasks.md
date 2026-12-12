# Tasks: Elastic Agent Builder MCP Integration

**Input**: spec.md, plan.md, research.md | **Branch**: `212-elastic-agent-builder-mcp`

## Phase 1: Setup

- [x] T001 Read issue #358 and the Elastic docs; record endpoint, auth, privileges, tools, versions (research.md R1-R4)
- [x] T002 Disposable lab `tests/elastic/lab/` (compose, lab.sh, seed.py); measure the live server (research.md R5)

## Phase 2: Foundational

- [x] T003 `scripts/elastic_mcp.py` + `scripts/elastic-enable.sh`: URL/Space/namespace validation, registration, private env writes via `scripts/write-env.py`, redaction
- [x] T004 `config/elastic-policy.json` from the measured 9.6.0 tool list (allow 15, deny patterns, known_tools)

## Phase 3: US1 Connect (P1)

- [x] T005 enable / update / rotate / disable / status
- [x] T006 Offline tests `tests/elastic/test_enable.py`

## Phase 4: US2 Diagnose (P1)

- [x] T007 diagnose findings (transport, 401, 403, 404, stale registration, zero tools, drift, policy gap) and policy-check
- [x] T008 Loopback mock `tests/elastic/mock_server.py`, fixtures, `tests/elastic/test_operate.py`

## Phase 5: US3 Skill (P1)

- [x] T009 `workspace/skills/elastic-observability/SKILL.md` (six workflows, bounds, evidence, untrusted data, correlation)
- [x] T010 docs/ELASTIC.md (setup, key role, versions, troubleshooting)

## Phase 6: US4 Validation (P2)

- [x] T011 `tests/elastic/live_check.py` + `live-api.sh` (opt-in, read-only, clamped)
- [x] T012 `tests/elastic/run-tests.sh`, `tests/elastic/test_policy_docs.py`, `tests/contract-suites.json`
- [x] T013 Live run against the lab, redacted transcript in verification.md, lab torn down

## Phase 7: Integration surfaces and polish

- [x] T014 catalog.json component/skill/external, build-catalog.py (catalog.sh, env-map.js), effects.json, catalog-baseline, install-steps.sh, plan-steps.sh, verify-inventory-counts.py
- [x] T015 HUD node in ui/netclaw-visual/server.js
- [x] T016 README, SOUL, SOUL-SKILLS, TOOLS, .env.example (names only), counts
- [x] T017 docs/releases/2.0.1.md
- [x] T018 Gates: contract suite, reconcile-mcp.py, verify-spec-artifacts.py, setup catalog tests, skill limits

## Dependencies

T001-T002 before T004; T003 before T005-T008; T009-T010 after T004; T013 after T011; T014-T018 last.

## Strategy

Measure first against a real Kibana, then encode the measurements in the policy and the mock so the
offline suite reflects real behaviour.

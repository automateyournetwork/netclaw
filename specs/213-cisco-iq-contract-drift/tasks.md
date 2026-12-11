# Tasks: Cisco IQ Contract Drift Fixes (spec 213)

**Input**: `specs/213-cisco-iq-contract-drift/` (spec, research, plan, contracts)
**Tests**: required (FR-013)

## Phase 1: Setup

- [x] T001 Read issue #391 in full; fetch the five OpenAPI specs to scratch space and record SHA-256 (research R1)
- [x] T002 Unauthenticated probe of the three regional hosts and the global host, no credential (research R3)

## Phase 2: Foundational

- [x] T003 Add `DOCUMENTED_TOOLS`, `REGION_SIGNAL`, `GLOBAL_ENDPOINT`, new statuses and the `deny` member handling in `scripts/cisco_iq.py`
- [x] T004 Extend `specs/191-cisco-iq-mcp/contracts/policy.schema.json` with `deny`, `source`, `verified_at`

## Phase 3: User Story 1 - key ownership guidance (P1)

- [x] T005 [US1] Rewrite key-ownership text in `docs/CISCO-IQ.md` (role/tool matrix), `workspace/skills/cisco-iq/SKILL.md`, `TOOLS.md`, `SOUL.md`, `README.md`
- [x] T006 [US1] Fix `enable` reminder and `ZERO_TOOLS` hints in `scripts/cisco_iq.py`; installer echo in `scripts/lib/install-steps.sh`
- [x] T007 [US1] Fix catalog help/whenToChoose/provenance in `config/components/catalog.json`; regenerate `scripts/lib/catalog.sh` and `ui/netclaw-visual/env-map.js` with `scripts/build-catalog.py`; update the skill sha256
- [x] T008 [US1] Fix `tests/contract-suites.json` live description
- [x] T009 [US1] Amend spec 191 (`spec.md` provenance + FR-009/FR-010/FR-014, `research.md`, `quickstart.md`, `verification.md`, `contracts/registration.md`, `contracts/cli.md`)
- [x] T010 [US1] Test: repository scan for the old rule (`tests/cisco-iq/test_contract_drift.py`)

## Phase 4: User Story 2 - policy (P1)

- [x] T011 [US2] Populate allowlist, add `deny: mutate`, extend and scope patterns in `config/cisco-iq-policy.json`
- [x] T012 [US2] `classify()` honours `deny`; `policy-check --documented`
- [x] T013 [US2] Tests: documented set, `mutate` variants, run/apply false positives, schema

## Phase 5: User Story 3 - diagnose HTTP mapping (P1)

- [x] T014 [US3] Capture HTTP status, `WWW-Authenticate` and body in the live path; map 400/401/403
- [x] T015 [US3] Offline `DUPLICATE_AUTH_HEADER` and `REGION_SIGNAL_MISSING` checks
- [x] T016 [US3] Mock server: configurable status, headers and body; tests for each status

## Phase 6: User Story 4 - prefix warning, global host, transport (P3)

- [x] T017 [US4] `iqb_` warning on enable/rotate; `key_prefix_ok` in diagnose
- [x] T018 [US4] `--host regional|global` on enable/update; `X-IQ-Region`
- [x] T019 [US4] `transport: streamable-http` in every registration; `update` repairs 2.0.0 entries
- [x] T020 [US4] Tests for T017-T019

## Phase 7: Polish

- [x] T021 `docs/releases/2.0.2.md`
- [x] T022 Run gates (suite, contract runner, reconcile, spec artifacts, catalog checks, setup tests); write `verification.md`

## Dependencies

Phase 2 before 3-6. US1-US4 are independent after Phase 2. Phase 7 last.

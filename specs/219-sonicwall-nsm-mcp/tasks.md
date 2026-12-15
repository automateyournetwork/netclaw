# Tasks: SonicWall NSM MCP integration (spec 219)

**Input**: spec.md, research.md, plan.md
**Tests**: required by FR-009; written with each story.

## Phase 1: Upstream readiness

- [X] T001 Compact tool profile upstream (`MCP_TOOL_PROFILE=compact`, GTalksTech/sonicwall-mcp PR #1) (R3)
- [X] T002 Opt-in stdio transport upstream, logs to stderr (PR #2) (R2)
- [X] T003 Confirm the upstream on fastmcp 4.1.2 / mcp 2.3.0 / Python 3.10; `check-fastmcp-external.py --components sonicwall` (R4)

## Phase 2: Foundational (installer and registration)

- [X] T004 `component_install_sonicwall` (clone at pin, isolated runtime), `SONICWALL_MCP_DIR`, plan routing, install verify
- [X] T005 Pin in `config/fastmcp-external-patches.json`; `config/python-components/sonicwall.txt`
- [X] T006 `config/openclaw.json` entry, `config/installer-access.json` contract, `config/mcp-env-defaults.json`
- [X] T007 Catalog component, skill and profiles; regenerate `catalog.sh` and `env-map.js`; `effects.json` hashes

## Phase 3: US1 Is this site up / health check (P1)

- [X] T008 [US1] Skill workflows for status, live status and health check with provenance and `areas_unavailable`
- [X] T009 [P] [US1] Fixture tests for site verdicts (all_online, degraded, down, unknown_site) and unavailable health checks

## Phase 4: US2 Fleet posture (P1)

- [X] T010 [US2] Skill workflow for fleet review (summary, security_gaps, vulnerabilities, licenses, firmware)
- [X] T011 [P] [US2] Offline test: fleet reads with no credential return `unavailable`, never zero

## Phase 5: US3 Changes and exposure (P2)

- [X] T012 [US3] Skill workflow for what_changed, config_diff, access_rules, management_exposure
- [X] T013 [P] [US3] Seeded-secret fixture: config_diff names keys, never values (SC-005)

## Phase 6: US4 Host search (P3)

- [X] T014 [US4] Skill workflow with sweep age and the "sweep disabled" answer; sweep off by default (R6)

## Phase 7: Cross-cutting

- [X] T015 Read-only proofs: non-GET refused before I/O; no writable session outside `nsm_auth.py`
- [X] T016 Manifest ceiling test (<= 5,000 tokens) against the pinned commit over stdio
- [X] T017 Registration consistency tests (launcher keys, literals, defaults, pin, catalog, `.env.example`)
- [X] T018 README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example`, counts
- [X] T019 Declare `tests/sonicwall` in `tests/contract-suites.json`; update inventory-count tests and setup baseline
- [X] T020 Release 2.0.8: VERSION, CHANGELOG, `docs/releases/2.0.8.md` (relabelled and released as 2.1.0, `docs/releases/2.1.0.md`)
- [X] T021 verification.md with every gate and an honest list of what is not live-validated
- [ ] T022 Live check against a real NSM tenant with a ReadOnly key (contributor, after merge of this PR's draft review; recorded without tenant details)

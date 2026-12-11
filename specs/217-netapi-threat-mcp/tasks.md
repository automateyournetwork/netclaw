# Tasks: NetAPI threat check (spec 217)

## Phase 1 - Spec

- [x] T001 spec.md, research.md, plan.md, data-model.md, contracts/, quickstart.md, checklists/requirements.md

## Phase 2 - Registration and admin (US3)

- [x] T002 `config/openclaw.json`: `netapi-mcp` keyless entry with `transport: streamable-http` (FR-001)
- [x] T003 `config/netapi-policy.json`: deny-by-default read-only allowlist, deny `get_download_url` (FR-003)
- [x] T004 `scripts/netapi.py` + `scripts/netapi-enable.sh`: status, account, public, diagnose, policy-check (FR-002)

## Phase 3 - Skill (US1, US2)

- [x] T005 `workspace/skills/netapi-threat-check/scripts/netapi_plan.py`: `plan`, `brands`, `classify` (FR-004 to FR-009)
- [x] T006 `workspace/skills/netapi-threat-check/SKILL.md`: workflows, budgets, wording, attribution, untrusted data

## Phase 4 - Installer and documentation (FR-010, FR-011)

- [x] T007 `config/components/catalog.json` component `netapi` + skill entry + surface alias + `full` profile; `python3 scripts/build-catalog.py`
- [x] T008 `scripts/lib/install-steps.sh` `component_install_netapi`, `scripts/lib/plan-steps.sh` route, `config/components/effects.json` pin
- [x] T009 `tests/fixtures/setup/catalog-baseline.json`
- [x] T010 HUD `ui/netclaw-visual/server.js` node `netapi`
- [x] T011 `docs/THREAT-INTELLIGENCE.md` NetAPI section; README, SOUL, SOUL-SKILLS, TOOLS, `.env.example`

## Phase 5 - Tests and verification (FR-012)

- [x] T012 `tests/netapi/run-tests.sh` + fixtures; declare in `tests/contract-suites.json`
- [x] T013 `tests/netapi/live-api.sh` (opt-in, benign public inputs only)
- [x] T014 Live run, redacted transcript in `evidence/`, `verification.md`
- [x] T015 Gates: reconcile-mcp, verify-spec-artifacts, contract suite, touched unit tests
- [x] T016 `docs/releases/2.0.6.md`

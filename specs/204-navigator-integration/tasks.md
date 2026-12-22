# Tasks: NAVIGATOR change-control integration

**Input**: specs/204-navigator-integration/ (spec, plan, research, data-model, contracts, quickstart)

## Phase 1: Setup

- [X] T001 Create `tests/navigator/` with `common.py` (fixture home, stand-in stdio server) and `run-tests.sh`

## Phase 2: US1 Register (P1)

- [X] T002 [US1] `scripts/navigator_enable.py` + `scripts/navigator-enable.sh`: enable (dry run, idempotent,
  backup 0600, refuses missing install / bad or symlinked config / relative paths), status, disable
- [X] T003 [P] [US1] `tests/navigator/test_enable.py`: exact registration, idempotence, refusals, disable,
  no secret fields

## Phase 3: US2 Out-of-band approval (P1)

- [X] T004 [US2] diagnose: `--live` tools/list check (core tools, no tool can approve); Hermes pair checks
- [X] T005 [P] [US2] Tests for every diagnose finding, YAML reader
- [X] T006 [P] [US2] `workspace/skills/navigator/SKILL.md`

## Phase 4: US3 Operate (P2)

- [X] T007 [US3] `docs/NAVIGATOR.md` (install, setup, register, approval bot, check, first change, off,
  troubleshooting)
- [X] T008 [P] [US3] `tests/navigator/test_docs.py`: doc commands match the parser, contract equals code,
  one version pin, catalog entry, installer function installs nothing

## Phase 5: Coherence surfaces

- [X] T009 Catalog component + skill + `full` profile + external integration; `scripts/build-catalog.py`
  (catalog.sh, env-map.js); `component_install_navigator`; plan-steps route; effects entry and source sha;
  baseline fixture; `EXTERNAL_INTEGRATIONS`; contract suite `navigator`
- [X] T010 [P] README (row, counts, skill section), SOUL.md, TOOLS.md, `.env.example`, CLAUDE.md

## Phase 6: Polish

- [X] T011 Run the gates; compare failures with main
- [X] T012 Lab end-to-end on lab devices only; write verification.md with real results and the not-verified list

## Phase 7: Follow-up, navigator-mcp 0.4.1

- [X] T013 Guide, installer text and quickstart: pin 0.4.1; correct the PRODUCTION statement; chat users; isolated
  `HERMES_HOME` limit
- [X] T014 [P] Skill: PRODUCTION statement, one ticket for several devices; refresh the catalog hashes
- [X] T015 [P] Resolve the two open clarifications with the safe default (no change to other claws or skills)
- [X] T016 Test that the guide and the skill no longer say production is refused; live check with 0.4.1; verification.md

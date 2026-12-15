# Tasks: SolarWinds Orion MCP, read-only (spec 229)

**Input**: spec.md, research.md, plan.md
**Tests**: required by FR-009; written with each story.

## Phase 1: Foundation

- [X] T001 `swis.py`: single POST to the fixed Query URL, HTTP Basic, TLS verified, no redirects, errors explained without secrets
- [X] T002 `guard.py`: FR-003 checks, `TOP n` insertion, parameter checks, FR-004 redaction
- [X] T003 [P] Guard tests: verbs, comments, multiple statements, `SELECT *`, credential/settings/NCM config names refused (US4)

## Phase 2: US1/US2 Queries (P1)

- [X] T004 `query_swql` with row and size caps; `solarwinds_health`
- [X] T005 [P] Tests: `TOP n` added and capped, parameters passed as data, size cut reported, refusals send nothing

## Phase 3: US3 Discovery (P2)

- [X] T006 `list_entities`, `describe_entity`; tests incl. unknown entity

## Phase 4: Integration surfaces

- [X] T007 `server.py` registry; manifest ceiling test; `probe.py` and tests
- [X] T008 Install function, plan route, runtime file, `install.sh` verify
- [X] T009 `openclaw.json`, catalog (component, skill, profiles), effects, installer-access, env defaults; regenerate `catalog.sh` and `env-map.js`
- [X] T010 `solarwinds-npm-ops/SKILL.md`; every recipe passes the guard
- [X] T011 README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example`, HUD card, counts
- [X] T012 Declare `tests/solarwinds` in `tests/contract-suites.json`; update baselines and unit counts
- [X] T013 Run `verify-spec-artifacts.py`, `reconcile-mcp.py`, `verify-catalog-coverage.py`, contract suites
- [X] T014 verification.md with every gate and an honest list of what is not live-validated
- [X] T015 Live read-only run against a real Orion (contributor): probe and skill recipes, recorded without site details
- [X] T016 Update VERSION and CHANGELOG for [2.1.7](../../docs/releases/2.1.7.md) ([PR #463](https://github.com/automateyournetwork/netclaw/pull/463))

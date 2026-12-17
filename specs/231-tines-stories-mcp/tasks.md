# Tasks: Tines stories MCP — read, write and run (spec 231)

**Input**: spec.md, research.md, plan.md
**Tests**: required by FR-012; written with each story.

## Phase 1: Foundation

- [X] T001 `settings.py`: tenant URL (https only), key with `TINES_TOKEN` fallback, switches default false, team scope, run allow-list
- [X] T002 `client.py`: `ROUTES` by kind, checked IDs, Bearer key, no redirects, errors without secrets, write/run refused by the client too
- [X] T003 `stories.py`: export redaction keeping `<<CREDENTIAL>>`, secret restore by guid and path, diff, summary, webhooks
- [X] T004 [P] Tests: no DELETE or credential routes, ID checks before I/O, error texts, redaction and restore (US4)

## Phase 2: US1 Read (P1)

- [X] T005 Read tools: health, teams/folders, stories, story, export, runs, run, event; size cut
- [X] T006 [P] Tests: only GETs; no secret in answers

## Phase 3: US2 Write (P1)

- [X] T007 create (empty / import new), update (allow-listed fields), replace (versionReplace with restore, diff, locked/duplicate checks, drafts under change control)
- [X] T008 [P] Tests: preview sends nothing; confirm sends one request with the right body; refusals send nothing

## Phase 4: US3 Run (P1)

- [X] T009 run through the story's webhook (secret URL, no API key; team/tenant webhook with key), re-emit event; disabled, team, allow-list, webhook checks
- [X] T010 [P] Tests: URL and headers of the POST; scope refusals; several/no webhooks; switches independent

## Phase 5: Integration surfaces

- [X] T011 `server.py` (annotations, `confirm` default false), manifest ceiling test; `probe.py` and tests
- [X] T012 Install function, plan route, runtime file, `install.sh` verify, effects
- [X] T013 `openclaw.json`, catalog (component, skill, profiles, alias, hosted external integration), installer-access, env defaults; regenerate `catalog.sh` and `env-map.js`; `verify-inventory-counts.py`
- [X] T014 `tines-story-ops/SKILL.md`
- [X] T015 README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example`, HUD card and test, counts
- [X] T016 Declare `tests/tines` in `tests/contract-suites.json`; update baselines and unit counts
- [X] T017 Run the gates; record them in verification.md with what is not live-validated
- [ ] T018 Live run against a Tines tenant (sandbox team): probe, read tools, create/update/replace/run a test story (`NEEDS_LIVE_CREDENTIALS`)
- [ ] T019 VERSION, CHANGELOG and release notes at merge (next minor after 2.1.8)

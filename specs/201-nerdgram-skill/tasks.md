# Tasks: NerdGram Mermaid Diagram Library (remote MCP + skill)

**Input**: specs/201-nerdgram-skill/ (spec, research, plan, data-model, contracts, quickstart)
**Tests**: requested by spec (FR-011, SC-001); written with the registration.

## Phase 1: Setup

- [X] T001 Read NerdGram `server/src/mcp/server.ts` and `docs/mcp.md` at `main`; record the 21 tools, scopes and annotations in `contracts/mcp-tools.md`
- [X] T002 [P] Record the registration, env and DefenseClaw contract in `contracts/registration.md`

## Phase 2: Foundational (blocks all stories)

- [X] T003 Add `nerdgram-mcp` remote entry to `config/openclaw.json` (url, Bearer header, env)
- [X] T004 [P] Add `NERDGRAM_MCP_URL` default to `config/mcp-env-defaults.json`; update the count in `tests/unit/test_mcp_env_defaults.py`
- [X] T005 [P] Add `NERDGRAM_TOKEN` and `NERDGRAM_MCP_URL` to `.env.example` (names and descriptions only)

## Phase 3: US2 Connect safely (P1)

- [X] T006 [US2] Add component `nerdgram`, skill `nerdgram-diagrams`, `surfaceAliases.nerdgram` and `full` profile membership to `config/components/catalog.json`
- [X] T007 [US2] Add `component_install_nerdgram()` to `scripts/lib/install-steps.sh`, the route to `scripts/lib/plan-steps.sh`, and the pins to `config/components/effects.json`
- [X] T008 [US2] Regenerate `scripts/lib/catalog.sh` and `ui/netclaw-visual/env-map.js` (`node scripts/build-catalog.mjs`, `python3 scripts/build-catalog.py`); update `tests/fixtures/setup/catalog-baseline.json`

## Phase 4: US1 + US3 + US4 Skill (P1-P3)

- [X] T009 [US1] Write `workspace/skills/nerdgram-diagrams/SKILL.md`: setup, scopes, DefenseClaw lines, tools table (21), diagram-from-data workflow, refresh
- [X] T010 [US3] In the same skill: hand edit with `expectedHash`, bulk replace with preview + approval, trash approval, links, layers, removal
- [X] T011 [US4] In the same skill: render (SVG/PNG location, rate limit), history, diff, baseline; GAIT logging; boundary table; errors

## Phase 5: Coherence surfaces (Principle XI)

- [X] T012 [P] HUD node and keyword route in `ui/netclaw-visual/server.js`
- [X] T013 [P] README: MCP table row, server note, skills section, counts (244 skills, 131 registered, 184 MCP)
- [X] T014 [P] SOUL.md capability section and counts; SOUL-SKILLS.md entry; TOOLS.md section

## Phase 6: Tests

- [X] T015 Write `tests/nerdgram/run-tests.sh` (offline: registration shape, no literal token, default URL, catalog/installer/HUD joins, skill tool set equals contract); add the opt-in `tests/nerdgram/live-api.sh` (read-only initialize + tools/list); declare suite `nerdgram` in `tests/contract-suites.json`

## Phase 7: Polish

- [X] T016 Run `verify-spec-artifacts`, `reconcile-mcp` declaration surfaces, catalog builders in check mode, `check-catalog-metadata`, `verify-catalog-coverage`, `verify-inventory-counts`, `check-skill-limits`, setup/unit tests, the `nerdgram` suite; compare with the `main` baseline
- [X] T017 `python3 scripts/prepare-release.py --bump minor --spec 201 --apply`; replace every `RELEASE_TODO`
- [X] T018 Write `verification.md` with real results and the not-verified list, and `gait-session-log.md`
- [X] T019 Commit, push to the fork branch `201-nerdgram-skill`, open the PR with the template filled in

## Dependencies

T001-T002 -> T003-T005 -> T006-T008 -> T009-T011 -> T012-T015 -> T016-T019. T002, T004, T005, T012-T014 can run in parallel with neighbours (different files).

## Strategy

MVP = registration + skill (T003-T011). Then coherence surfaces, tests, release.

# Tasks: Holddown in front of junos-mcp

**Input**: specs/234-holddown-integration/ (spec, plan, research, data-model, contracts, quickstart)

## Phase 1: US1 and US2, register

- [X] T001 [US1] `scripts/holddown_enable.py` + `scripts/holddown-enable.sh`: enable on one machine, status, disable
- [X] T002 [US2] `enable --bastion --identity`
- [X] T003 [P] `tests/holddown/`: exact entries, both config layouts, idempotence, refusals, round trip, no values printed

## Phase 2: US3, checks

- [X] T004 [US3] `diagnose`, `--live`
- [X] T005 [P] [US3] a test for every finding

## Phase 3: US4, the agent

- [X] T006 [US4] `workspace/skills/holddown/SKILL.md`
- [X] T007 `docs/HOLDDOWN.md`
- [X] T008 [P] document tests: commands match the parser, contract equals code, one version pin, installer prints only

## Phase 4: Coherence surfaces

- [X] T009 Catalog component, skill, `full` profile, external integration, generated files, installer function, plan-steps
  route, effects, baseline fixture, `EXTERNAL_INTEGRATIONS`, contract suite
- [X] T010 [P] README, SOUL.md, TOOLS.md, CLAUDE.md

## Phase 5: Verification

- [X] T011 NetClaw's gates, compared with main
- [X] T012 `diagnose --live` against a real Holddown and junos-mcp-server; verification.md with the not-verified list

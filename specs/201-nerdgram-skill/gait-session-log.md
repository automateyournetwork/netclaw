# GAIT Session Log — Feature 201 (NerdGram remote MCP + skill)

Per Constitution Principle IV (Immutable Audit Trail). The `gait_mcp` server is
not registered in the shell this was built in, so this document is the
append-only audit trail kept in git (same practice as specs 119 and 120).

## Session metadata

| Field | Value |
|-------|-------|
| Session ID | `201-nerdgram-skill` |
| Branch | `201-nerdgram-skill` (base: `main` at `7b83fb87`) |
| Date | 2026-11-29 |
| Method | GitHub Spec Kit flow under `.specify/memory/constitution.md` v1.2.1: specify -> clarify -> plan -> tasks -> implement |

## Summary

Registered the operator's own NerdGram1337 `/mcp` endpoint as the remote MCP
`nerdgram-mcp` (url + `Bearer ${NERDGRAM_TOKEN}`, Topolograph precedent), not
vendored and not in `EXTERNAL_INTEGRATIONS`. One owning skill,
`nerdgram-diagrams`. Minor release 1.27.0.

## Files created

- `specs/201-nerdgram-skill/` — spec, research, plan, data-model, quickstart, contracts/{mcp-tools,registration}.md, checklists/requirements.md, tasks, verification, this log
- `workspace/skills/nerdgram-diagrams/SKILL.md`
- `tests/nerdgram/run-tests.sh`, `tests/nerdgram/live-api.sh`
- `docs/releases/1.27.0.md`

## Files changed

- `config/openclaw.json` — `nerdgram-mcp` entry
- `config/mcp-env-defaults.json` — `NERDGRAM_MCP_URL` default; `tests/unit/test_mcp_env_defaults.py` count 67 -> 68
- `config/components/catalog.json` — component, skill, `surfaceAliases`, `full` profile
- `scripts/lib/catalog.sh`, `ui/netclaw-visual/env-map.js` — regenerated
- `scripts/lib/install-steps.sh`, `scripts/lib/plan-steps.sh`, `config/components/effects.json`, `tests/fixtures/setup/catalog-baseline.json`
- `ui/netclaw-visual/server.js` — HUD node and keyword routes
- `tests/contract-suites.json` — `nerdgram` suite
- `README.md`, `SOUL.md`, `SOUL-SKILLS.md`, `TOOLS.md`, `.env.example`
- `VERSION`, `CHANGELOG.md`

## Decisions

1. Remote registration, not vendored (research R1).
2. Read token recommended; trash and bulk replace DefenseClaw-blocked by default and approval-gated in the skill.
3. No curated profile membership: the component needs an operator-run NerdGram.
4. ITSM gate not applied: diagram files are not network configuration. Read-before-write, verify-after and GAIT still apply.

## Verification

See [verification.md](verification.md).

# Implementation Plan: NerdGram Mermaid Diagram Library (remote MCP + skill)

**Branch**: `201-nerdgram-skill` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/201-nerdgram-skill/spec.md`

## Summary

Register the operator's own NerdGram `/mcp` endpoint as a remote MCP server (`nerdgram-mcp`: url + `Authorization: Bearer ${NERDGRAM_TOKEN}`, the same shape as `topolograph-mcp`), and ship one skill, `nerdgram-diagrams`, that teaches NetClaw the 21 NerdGram tools, the token scopes (read 8 / read-write 21) and safe workflows: diagram from CDP/LLDP/route/ARP-MAC/CSV/JSON data, refresh, hand edits with `expectedHash`, links, layers, render, history and diff. No server code is vendored and no dependency is added. The Principle XI surfaces, an offline contract suite and a minor release bump complete it.

## Technical Context

**Language/Version**: Markdown (skill, docs), JSON (config, catalog), Bash (installer function, offline test harness), JavaScript object literal (HUD node)
**Primary Dependencies**: none new. NerdGram itself is operator-run (Docker image `ghcr.io/networknerd1337/nerdgram1337` or Node.js 20+)
**Storage**: none in NetClaw. `NERDGRAM_TOKEN` and optional `NERDGRAM_MCP_URL` in the runtime `~/.openclaw/.env`
**Testing**: `tests/nerdgram/run-tests.sh` (offline, stdlib Python + Bash), declared in `tests/contract-suites.json`; existing catalog, setup and unit tests
**Target Platform**: macOS and WSL2/Linux (installer policy)
**Project Type**: integration registration + skill + docs (no server code)
**Performance Goals**: n/a (NerdGram render limit is 30 calls a minute per token, documented)
**Constraints**: no token in any tracked file or output; no network in the default test run; skill prompt budget (`config/skill-limits.json`)
**Scale/Scope**: one server, one skill, 21 tools

## Constitution Check

*GATE: checked before research and again after design.*

| Principle | Status |
|---|---|
| I Safety-First Operations | PASS: NerdGram never touches devices. Device data comes from existing read-only skills. Read token by default |
| II Read-Before-Write | PASS: `nerdgram_get` + `expectedHash` before `nerdgram_put`; `nerdgram_replace_preview` before apply; `nerdgram_baseline` before bulk change |
| III ITSM-Gated Changes | N/A: diagram files are documentation, not production network configuration. Stated in the skill and SOUL.md. Human approval still required for trash and bulk replace |
| IV Immutable Audit Trail | PASS: skill requires a GAIT record (`gait-session-tracking`) of each diagram write; NerdGram also keeps a revision for every save |
| V MCP-Native Integration | PASS: native remote MCP entry, no adapter |
| VI Multi-Vendor Neutrality | PASS: `lldp` (any vendor), `csv`, `json`, `network` JSON; `cdp`/`route`/`arpmac` are Cisco formats and labelled as such |
| VII Skill Modularity | PASS: one skill, one purpose; boundaries to drawio/uml/markmap/topology-diagram stated |
| VIII Verify After Every Change | PASS: lint + get + history after a write |
| IX Security by Default | PASS: Bearer on every request (NerdGram enforces); token by env reference; loopback default URL; plain-HTTP warning for LAN |
| X Observability as First-Class | PASS: HUD node (`server.js`) and settings card (`env-map.js`) |
| XI Full-Stack Artifact Coherence | PASS planned: see Source Code list; `mcp-servers/<name>/README.md` N/A (not vendored) |
| XII Documentation-as-Code | PASS: SKILL.md has purpose, tools, workflow, env vars, examples |
| XIII Credential Safety | PASS: `.env.example` names only; header template only; offline test asserts no literal token |
| XIV Human-in-the-Loop External Comms | N/A: no Slack/Teams/WebEx/email output |
| XV Backwards Compatibility | PASS: additive; nothing changes when the component is not selected |
| XVI Spec-Driven Development | PASS: spec, research, plan, data-model, contracts, quickstart, tasks, checklist, verification |
| XVII Milestone Documentation | Not done in this PR (blog post is a maintainer decision); recorded in verification.md |

Post-design re-check: no violations. Honest limit: NetClaw's native remote client has no per-tool gate; write control is token scope + DefenseClaw + skill instructions.

## Project Structure

### Documentation (this feature)

```text
specs/201-nerdgram-skill/
├── spec.md
├── research.md
├── plan.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── mcp-tools.md
│   └── registration.md
├── checklists/requirements.md
├── tasks.md
├── verification.md
└── gait-session-log.md
```

### Source Code (repository root)

```text
workspace/skills/nerdgram-diagrams/SKILL.md      # the skill
config/openclaw.json                             # nerdgram-mcp remote entry
config/mcp-env-defaults.json                     # NERDGRAM_MCP_URL default
config/components/catalog.json                   # component, skill, surfaceAliases, full profile
scripts/lib/catalog.sh                           # generated (build-catalog.py)
ui/netclaw-visual/env-map.js                     # generated (build-catalog.py)
scripts/lib/install-steps.sh                     # component_install_nerdgram()
scripts/lib/plan-steps.sh                        # route nerdgram -> component_install_nerdgram
config/components/effects.json                   # function + source SHA-256 pins
ui/netclaw-visual/server.js                      # HUD node + keyword route
tests/nerdgram/run-tests.sh                      # offline contract suite
tests/nerdgram/live-api.sh                       # opt-in read-only live check (initialize, tools/list)
tests/contract-suites.json                       # suite declaration
tests/fixtures/setup/catalog-baseline.json       # setup fixture
tests/unit/test_mcp_env_defaults.py              # defaults count 67 -> 68
README.md, SOUL.md, SOUL-SKILLS.md, TOOLS.md, .env.example
VERSION, CHANGELOG.md, docs/releases/1.27.0.md   # scripts/prepare-release.py --bump minor --spec 201
```

**Structure Decision**: registration-only integration (like `topolograph-mcp`, `globalping-mcp`). The catalog JSON is edited by hand; `catalog.sh` and `env-map.js` are regenerated, never hand-edited.

## Complexity Tracking

None.

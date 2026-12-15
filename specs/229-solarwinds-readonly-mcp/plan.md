# Implementation Plan: SolarWinds Orion MCP, read-only

**Branch**: `227-solarwinds-readonly-mcp` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

## Summary

Add a `solarwinds` component: a vendored, NetClaw-authored stdio server (`mcp-servers/solarwinds-mcp/`), a `solarwinds-npm-ops` skill and an offline contract suite (`tests/solarwinds/`). No writes.

## Technical Context

**Language/Version**: Python 3.10+ in an isolated component runtime
**Primary Dependencies**: `fastmcp==4.1.2`, `mcp==2.3.0`, `requests==2.34.2`
**Storage**: none
**Testing**: pytest, offline, fake HTTP session answering SWQL with synthetic rows
**Target Platform**: macOS and WSL2/Linux
**Constraints**: read-only; no secret in argv, logs or output; 5,000-token manifest ceiling

## Constitution Check

| Principle | Status |
|---|---|
| I/II Safety, read-before-write | PASS: no write paths; guard refuses before I/O; least-privilege account |
| III Change control | N/A: nothing changes state |
| V MCP-native | PASS: stdio MCP server |
| IX/XIII Security, credentials | PASS: password classified secret in the catalog; never in output or errors |
| XI Artifact coherence | PASS: surfaces below |
| XVI Spec-driven | PASS |

## Layout

```
mcp-servers/solarwinds-mcp/
  server.py                   FastMCP stdio entry: 4 annotated read-only tools over solarwinds_mcp/tools.py
  probe.py                    operator-run access check (never imported by server.py)
  solarwinds_mcp/swis.py      the only network code (POST to the SWIS Query URL)
  solarwinds_mcp/guard.py     SWQL guard and field-name redaction
  solarwinds_mcp/tools.py     tool functions
  solarwinds_mcp/settings.py  SOLARWINDS_* settings
  solarwinds_mcp/_compat.py   upstream error type, value scrubbing, the single target
  README.md, requirements.txt
tests/solarwinds/             guard, client, tools, probe, settings, MCP server
```

## Surfaces (ADDING-AN-MCP checklist)

| Surface | Change |
|---|---|
| `config/openclaw.json` | `solarwinds-mcp` entry (stdio through `scripts/component-launch.py`, env) |
| `config/components/catalog.json` (+ generated `catalog.sh`, `env-map.js`) | `solarwinds` component, settings per FR-006, skill, `observability` and `full` profiles |
| `config/components/effects.json` | installer function hash |
| `config/installer-access.json`, `config/mcp-env-defaults.json`, `config/python-components/solarwinds.txt` | launcher contract, defaults, runtime constraints |
| `scripts/lib/install-steps.sh`, `plan-steps.sh`, `install.sh` | install function, plan route, verify `server.py` |
| `.gitignore` | `!mcp-servers/solarwinds-mcp/` |
| `ui/netclaw-visual/server.js` | HUD card and activation words |
| README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example` | server row, skill, counts, env names |
| `workspace/skills/solarwinds-npm-ops/SKILL.md` | new skill |
| `tests/solarwinds/`, `tests/contract-suites.json`, setup baseline, unit counts | suite and counts |
| Release | Maintainer-selected 2.1.7 on the 2.1 line, CHANGELOG and [release notes](../../docs/releases/2.1.7.md) |

## Tasks

See [tasks.md](tasks.md).

# Implementation Plan: NAVIGATOR change-control integration

**Branch**: `204-navigator-integration` | **Spec**: [spec.md](spec.md)

## Summary

Register an externally installed NAVIGATOR MCP server with NetClaw, ship a skill that routes reads and
changes through it, and give administrators a stdlib script to enable, check and disable it. No NetClaw
server changes.

## Technical context

- Python 3.10+ (stdlib only) for `scripts/navigator_enable.py`; Bash wrapper.
- Storage: runtime `openclaw.json` (registration), private backups (0600) beside it. No database.
- Tests: `unittest`, a stand-in stdio server for `tools/list`; no network.
- External: navigator-mcp (pinned in the installer text and the guide).

## Constitution check

- XI (every surface in one PR): catalog, generated catalog.sh and env-map.js, effects, plan-steps,
  installer function, baseline fixture, inventory counts, README, SOUL.md, TOOLS.md, `.env.example`,
  CLAUDE.md, skill, guide, tests, contract suite. Server README: not applicable (no server in NetClaw).
- XVI (specify -> plan -> tasks): this spec set.
- Secrets: none written or read; the registration carries a path only.

## Key decisions

See research.md R3 (admin-written registration), R4 (Hermes via NAVIGATOR's connect), R5 (one pin).

## Project structure

```
scripts/navigator-enable.sh, scripts/navigator_enable.py
workspace/skills/navigator/SKILL.md
docs/NAVIGATOR.md
tests/navigator/{common.py,test_enable.py,test_docs.py,run-tests.sh}
specs/204-navigator-integration/
```

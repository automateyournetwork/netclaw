# Implementation Plan: Tines stories MCP — read, write and run

**Branch**: `231-tines-stories-mcp` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

## Summary

A vendored, NetClaw-authored stdio server (`mcp-servers/tines-mcp/`, 13 tools: 8 read, 3 write, 2 run), a `tines-story-ops` skill, an offline contract suite (`tests/tines/`), and a catalog entry for Tines' hosted Tines Stories MCP as an optional remote/OAuth integration.

## Technical Context

**Language/Version**: Python 3.10+ in an isolated component runtime
**Primary Dependencies**: `fastmcp==4.1.2`, `mcp==2.3.0`, `requests==2.34.2` (same pins as specs 228/229)
**Storage**: none
**Testing**: pytest, offline, fake `requests` session
**Target Platform**: macOS and WSL2/Linux
**Constraints**: writes and runs off by default; preview until `confirm=true`; no deletes; no secret in output; 5,000-token manifest ceiling

## Constitution Check

| Principle | Status |
|---|---|
| I/II Safety, read-before-write | PASS: reads always; writes and runs behind switches, team scope and a preview; replace shows a diff against the live story first |
| III Change control | PASS: the skill requires user approval of each preview; stories that change the network go through the normal change process; Tines change control is respected (drafts) and `/disable` (which bypasses it) is not used |
| IV GAIT audit | PASS: the skill records previews, approvals and results in GAIT |
| V MCP-native | PASS: stdio MCP server |
| IX/XIII Security, credentials | PASS: key in a header only, secret classification in the catalog, redaction by name and value, secret round trip without exposure, no redirects |
| XI Artifact coherence | PASS: surfaces below |
| XV Backwards compatibility | PASS: new component |
| XVI Spec-driven | PASS |

## Layout

```text
mcp-servers/tines-mcp/
  server.py              FastMCP registry (13 tools), instructions
  probe.py               wrapper for tines_mcp.probe
  requirements.txt
  README.md
  tines_mcp/
    _compat.py           errors, env helpers, redaction (from spec 229)
    settings.py          environment, switches, team scope
    client.py            ROUTES (read/write/run), checked IDs, no redirects, errors without secrets
    stories.py           export redaction, secret restore, diff, summary, webhooks
    tools.py             tool logic, gates, previews
    probe.py             read-only access report
tests/tines/             test_tines_mcp.py, test_tines_stories.py
workspace/skills/tines-story-ops/SKILL.md
```

## Integration surfaces

`config/openclaw.json`, `config/mcp-env-defaults.json`, `config/installer-access.json`, `config/components/catalog.json` (component, skill, profiles, surface alias, external integration), `config/components/effects.json`, `config/python-components/tines.txt`, `scripts/lib/install-steps.sh`, `scripts/lib/plan-steps.sh`, `scripts/install.sh`, generated `scripts/lib/catalog.sh` and `ui/netclaw-visual/env-map.js`, `scripts/verify-inventory-counts.py` (hosted server), `tests/contract-suites.json`, `tests/fixtures/setup/catalog-baseline.json`, unit-test counts, HUD card and keyword activation (`ui/netclaw-visual/server.js`) with a settings test, `.gitignore`, `.env.example`, README, SOUL.md, SOUL-SKILLS.md, TOOLS.md.

## Release

Minor bump (new component) at merge with `scripts/prepare-release.py`, the next minor after 2.1.8; not included here, so the maintainer can pick the version.

# Implementation Plan: Palo Alto Panorama MCP, read-only

**Branch**: `226-panorama-readonly-mcp` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

## Summary

Replace the unbacked `panorama` component with a vendored, NetClaw-authored stdio server (`mcp-servers/panorama-mcp/`), a rewritten `paloalto-panorama` skill and an offline contract suite (`tests/panorama/`). No writes.

## Technical Context

**Language/Version**: Python 3.10+ in an isolated component runtime
**Primary Dependencies**: `fastmcp==4.1.2`, `mcp==2.3.0`, `requests==2.34.2`, `defusedxml==0.7.1`
**Storage**: in-process caches only
**Testing**: pytest, offline, fake HTTP session with recorded sanitized XML
**Target Platform**: macOS and WSL2/Linux
**Constraints**: read-only; no secret in argv, logs, output or memory; 5,000-token manifest ceiling

## Constitution Check

| Principle | Status |
|---|---|
| I/II Safety, read-before-write | PASS: no write paths; guard refuses before I/O; least-privilege role |
| III Change control | N/A: nothing changes device state |
| IV GAIT audit | PASS: read-only; skill keeps log contents (users, addresses) out of memory |
| V MCP-native | PASS: stdio MCP server |
| IX/XIII Security, credentials | PASS: key only, private env writer, secret classification in catalog |
| XI Artifact coherence | PASS: surfaces below |
| XV Backwards compatibility | PASS with migration: `PANOS_*` read as fallbacks for one release |
| XVI Spec-driven | PASS |

## Layout

```
mcp-servers/panorama-mcp/
  server.py                 FastMCP stdio entry: 12 annotated read-only tools over panorama_mcp/tools.py
  keygen.py, probe.py       operator-run helpers (never imported by server.py)
  panorama_mcp/panos.py     the only network code (GET /api/)
  panorama_mcp/guard.py     allow list and field-name redaction
  panorama_mcp/tools.py     tool functions
  panorama_mcp/settings.py  PANORAMA_* settings, PANOS_* fallbacks
  panorama_mcp/_compat.py   upstream error type, value scrubbing, the single target
  README.md, requirements.txt
tests/panorama/             guard, client, tools, audit comments, probe, keygen, settings, MCP server
```

## Surfaces (ADDING-AN-MCP checklist)

| Surface | Change |
|---|---|
| `config/openclaw.json` | `panorama-mcp` entry (stdio through `scripts/component-launch.py`, env) |
| `config/components/catalog.json` (+ generated `catalog.sh`, `env-map.js`) | `servers: ["panorama-mcp"]`, settings per FR-007 |
| `config/components/effects.json` | installer function hash |
| `config/installer-preflight.json`, `config/installer-access.json` | drop the PyPI source and its Python <3.13 bound; add the launcher contract |
| `config/mcp-env-defaults.json`, `config/python-components/panorama.txt` | defaults, runtime constraints |
| `scripts/lib/install-steps.sh`, `common.sh`, `install.sh` | install the vendored server's requirements; drop `PANOS_MCP_CMD` detection; verify `server.py` |
| `scripts/setup.sh`, `scripts/lib/setup_generated.py`, `scripts/in2n-profiles.py` | prompt for `PANORAMA_HOST` / `PANORAMA_API_KEY`; drop `PANOS_MCP_CMD`; map the `paloalto` profile to `panorama-mcp` |
| `ui/netclaw-visual/server.js` | HUD card prefixes and tool estimate |
| README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example` | server row, counts, env names, migration note |
| `workspace/skills/paloalto-panorama/SKILL.md` | rewrite |
| `tests/panorama/`, `tests/contract-suites.json`, setup baseline | suite and counts |
| Release | Maintainer-selected 2.1.6 on the 2.1 line, CHANGELOG and [release notes](../../docs/releases/2.1.6.md) |

## Tasks

See [tasks.md](tasks.md).

# Implementation Plan: Elastic Agent Builder MCP Integration

**Branch**: `212-elastic-agent-builder-mcp` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Release**: NetClaw 2.0.1 | **Issue**: #358

## Summary

Register Elastic's official Agent Builder MCP endpoint as a remote Streamable HTTP server through an admin
script (no pre-seeded entry), add a deny-by-default read-only tool policy verified against Kibana 9.6.0,
a read-only `elastic-observability` skill for six network log workflows, docs, installer/catalog/HUD
coverage, an offline contract suite with a Kibana-like mock, an opt-in live check and a disposable lab.

## Technical Context

**Language/Version**: Python 3.10+ (stdlib only), Bash wrapper
**Primary Dependencies**: none new. Reuses `scripts/write-env.py` (private atomic dotenv writes)
**Storage**: runtime `~/.openclaw/.env` (URL, Space, namespaces, key) and runtime `openclaw.json`
(registration); private 0600 backups beside them
**Testing**: `unittest`, loopback HTTP mock; opt-in live script; Docker lab (Elasticsearch/Kibana 9.6.0)
**Target Platform**: macOS, WSL2 Ubuntu (installer targets)
**Project Type**: integration (remote MCP + skill + admin tooling)
**Constraints**: no secrets on argv or in output; plain HTTP only to loopback unless `--allow-http`

## Constitution Check

| Principle | Status |
|---|---|
| Read before write / safety | Read-only skill; policy deny-by-default; read-only key documented |
| Secrets | Key via stdin or hidden prompt, private `.env` only, redaction on every print |
| Documentation surfaces (XI) | README, SOUL, SOUL-SKILLS, TOOLS, `.env.example`, docs/ELASTIC.md |
| SDD (XVI) | spec, research, plan, tasks, data model, contracts, quickstart, checklist, verification |
| Honesty | Live verification recorded with versions; OpenClaw runtime connection not exercised and said so |

## Project Structure

### Documentation

```text
specs/212-elastic-agent-builder-mcp/
  spec.md research.md plan.md tasks.md data-model.md quickstart.md verification.md
  contracts/registration.md contracts/cli.md contracts/policy.md
  checklists/requirements.md
```

### Source Code

```text
scripts/elastic_mcp.py            admin logic (enable/update/rotate/disable/status/diagnose/policy-check)
scripts/elastic-enable.sh         wrapper
config/elastic-policy.json        read-only tool policy (MCP names, Elastic IDs, known_tools)
workspace/skills/elastic-observability/SKILL.md
docs/ELASTIC.md                   setup, versions, key role, troubleshooting
docs/releases/2.0.1.md
tests/elastic/                    offline suite, mock, fixtures, live-api.sh, lab/
scripts/lib/install-steps.sh, plan-steps.sh, config/components/{catalog,effects}.json,
scripts/verify-inventory-counts.py, ui/netclaw-visual/server.js (+ generated env-map.js, catalog.sh)
```

## Complexity Tracking

None. The admin script follows spec 191 closely; the only additions are the Space, the namespace filter
and the drift check against a recorded tool list.

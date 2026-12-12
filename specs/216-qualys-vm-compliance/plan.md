# Implementation Plan: Qualys VM and Policy Compliance (spec 216)

**Branch**: `216-qualys-vm-compliance` | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

Install the official `qualys-cli-mcp` 1.0.0 into a dedicated venv and register it as `qualys-mcp` through a
NetClaw launcher that forces the write guard, pins the CLI, strips env credentials and prunes the tool surface to
an 8-tool allowlist (6 upstream reads, one fixed scan-time read, one local scope tool). Add the
`qualys-network-assessment` skill, a deterministic assessment library with an admin CLI, docs/QUALYS.md and an
offline contract suite.

## Technical Context

- **Language**: Python 3.11+ in the component venv (package requirement); the admin CLI and tests also run on the
  system python3 (stdlib only, 3.10 handled).
- **Dependencies**: `qualys-cli-mcp==1.0.0`, `qualys-cli==1.0.0` and their resolved set (fastmcp 3.4.13, mcp 1.30.0,
  keyring 25.7.0, ...) pinned in `config/python-components/qualys.txt`. Isolated: fastmcp 3 conflicts with NetClaw's
  FastMCP 4 runtimes.
- **Storage**: none new. Qualys's own `~/.config/qualys-cli/config.toml` (0600) and the OS keyring; the package's
  audit log `~/.config/qualys-cli/mcp-audit.jsonl` (0600).
- **Transport**: stdio.
- **Testing**: `tests/qualys` (unittest): stdlib tests for the library and admin CLI; launcher tests against the real
  pinned package with a stub `qualys-cli` binary.

## Constitution Check

| Principle | How it is met |
|---|---|
| XV isolated dependencies | Dedicated venv at `mcp-servers/qualys-mcp/.venv`, constraints file |
| XVI spec first | This directory |
| XI docs and counts | README, SOUL, SOUL-SKILLS, TOOLS, .env.example, HUD, catalog |
| Read-only by default | Allowlist + package write guard + module allowlist; no write tools exist |
| Honesty | "mock-tested, not live-validated" in skill, docs, verification, release notes |

## Project Structure

```text
config/qualys-policy.json                    allowlist, denied tools, guard, limits, defaults
config/python-components/qualys.txt          resolved pins for the component venv
mcp-servers/qualys-mcp/
  netclaw_qualys_server.py                   launcher (registered command)
  qualys_assess.py                           deterministic assessment logic (stdlib)
  requirements.txt  README.md
scripts/qualys_netclaw.py, scripts/qualys-admin.sh   tools | policy-check | diagnose | report
workspace/skills/qualys-network-assessment/SKILL.md
docs/QUALYS.md                               admin guide (no AI)
tests/qualys/                                fixtures, stub CLI, 3 test modules, run-tests.sh
registration surfaces                        openclaw.json, catalog.json (+generated), effects.json,
                                             install-steps.sh, plan-steps.sh, installer-preflight.json,
                                             mcp-env-defaults.json, server.js, counts
```

## Design decisions

See research.md R4 (adapter), R5 (allowlist), R6 (policy scope), R7 (keyring), R8 (pagination), R9 (failures).
Data shapes are in [data-model.md](data-model.md); tool and registration contracts in [contracts/](contracts/).

## Risks

| Risk | Mitigation |
|---|---|
| Upstream adds tools | Default-deny pruning; start refused unless surface equals allowlist |
| Upstream renames a tool or changes output | Version pin; launcher refuses other versions; review on upgrade |
| QID 45038 not reported for some device class | Missing host → "not assessed / not visible", never clean |
| Linux keyring locked after reboot | diagnose explains; documented recovery; no env fallback (decided 2026-12-12) |
| Large PC policies | Bounded rows, truncation reported as incomplete |

# Implementation Plan: Proxmox VE integration (rustproxmoxmcp)

**Branch**: `286-proxmox-mcp` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

## Summary

Add the external `mechubsec/rustproxmoxmcp` server (pinned 1.1.2; writes need ≥ 1.1.0) as an optional catalog component `proxmox`. A new shared Bash helper (`scripts/lib/external-binary.sh`, pins in `config/external-binaries.json`) installs the pinned, hash-checked, cosign-verified tarball for Linux x86_64. `scripts/proxmox-enable.sh` renders config from `.env`, mints the agent token, and runs the server on loopback: a `systemd --user` unit for read-only and lab, a system unit under a dedicated `proxmoxmcp` user for two-person (OS-level separation, one-time sudo migration). NetClaw registers it with the existing `url` + `headers` shape. Read-only is the default; `lab` and `two-person` write modes, direct-commit and the agent token's scopes all derive from two `.env` variables. A stdlib approval helper (guest, firewall and HA change sets) lets a human approve with a token NetClaw never holds. One skill, `proxmox-ops`, routes questions and wraps writes in observe, baseline, plan, preview, apply, verify, GAIT, with the existing ServiceNow workflow for production. Details and measurements: [research.md](research.md).

## Technical Context

**Language/Version**: Bash (installer, helper, service script), Python 3.10+ stdlib (approve helper, tests); server is an external Rust binary, not built here
**Primary Dependencies**: `rust-proxmoxmcp` 1.1.2 (MIT, pinned), `cosign` >= 3 (PATH or pinned 3.1.7), `curl`, `tar`, `sha256sum`, `systemd --user` (system unit and sudo for two-person)
**Storage**: files under `<runtime-home>/proxmox/` (0600/0700); `.env` for settings; no database
**Testing**: `tests/proxmox/run-tests.sh` (unittest, fake cosign, local tarballs, stand-in MCP HTTP server), declared in `tests/contract-suites.json` with an opt-in live block; existing suites and `verify-catalog-coverage.py` unchanged
**Target Platform**: Linux x86_64 incl. WSL2 x86_64; OpenClaw and Hermes runtimes
**Project Type**: installer component plus skill (no vendored server)
**Performance Goals**: SC-001, under 10 minutes to a live answer (cosign fallback is a 147 MB one-time download)
**Constraints**: loopback only, no Docker, no sudo except the one-time two-person `migrate-system`, no skip-verify TLS, no `--protectedtag`, writes refused below 1.1.0
**Scale/Scope**: one cluster from `.env`, more via an operator-supplied `clusters.json`; ~50 server tools

## Constitution Check

*Gate: before Phase 0 and re-checked after Phase 1. Result: no unjustified violations.*

| Principle | Status |
|---|---|
| I Safety-first | Pass. Every write starts with observation; unreachable cluster, 401 or stale plan halts and reports. Protected guests are server-refused; NetClaw never retries or works around. |
| II Read-before-write | Pass. Baseline recorded in GAIT before the plan (data-model.md, GAIT record). |
| III ITSM-gated | Pass. Two-person mode (the installation's production posture) needs an approved CR before planning, via `servicenow-change-workflow`. Lab mode uses the lab exception and is GAIT-logged. |
| IV Audit trail | Pass. Each write step is a GAIT turn; the server also writes its own JSON audit log. |
| V MCP-native | Pass. Official-SDK Rust server, transport declared (streamable HTTP, loopback). |
| VI Neutrality, VII modularity | Pass. Vendor logic in the vendor server; one skill, delegating CR handling to the existing skill. |
| VIII Verify after change | **Justified reading.** FR-010 forbids automatic rollback without a planned change set; Principle VIII says "attempt rollback". Reconciled: on failed verification NetClaw plans a rollback change set through the same governed lifecycle (research D11), so rollback is attempted and gated, and a failure halts, alerts and marks the CR failed. No direct undo tool is used. |
| IX Security by default | Pass. Least-privilege Proxmox roles documented (audit-only for read-only); agent token scoped to named tools and an optional guest selector (default all guests); `root@pam` refused. |
| X Observability | Pass. Health via `get_cluster_status`, `diagnose --live`, HUD node. |
| XI Artifact coherence | Pass by the map below. |
| XIII Credentials | **Justified deviation (low).** "MCP servers read credentials from the environment, not config files": this server reads the Proxmox secret from a 0600 file it names (`token_secret_file`, upstream's stronger option). `.env` stays the source of truth and the file is derived by `configure`; no secret is in `clusters.json`, `openclaw.json`, or any committed file. The agent bearer is in `.env` (and expanded into Hermes `config.yaml`, as Jenkins is today). |
| XIV Human approval | Pass. Unchanged; the approve helper is operator-only. |
| XV Compatibility | Pass. Off by default, no profile membership, isolated under the runtime home, one new optional `.env` section. |
| XVI SDD | Pass. This spec set precedes code. |
| XVII Blog | Draft at milestone; WordPress server availability not assumed. |
| Tech stack | Rust is not in the listed languages; justified: pinned external third-party artifact (as `gtrace` is Go), nothing built or maintained in-tree. |

**Posture to state in docs**: two-person approval is enforced by the server (`actor_type`, tool scope, planner differs from approver) **and** by the OS: the system unit runs as `proxmoxmcp`, so the agent's account cannot read or edit `tokens.json`, the state file or the binary, cannot signal the service, and no longer has the Proxmox API secret in `.env` (research D4). Lab mode and read-only keep the user unit and make no such claim.

## Principle XI artifact map

| Surface | File and change |
|---|---|
| README | `README.md`: capability line, architecture mention, server and skill counts (from the repo, not estimates), docs link |
| SOUL.md | `SOUL.md` and `SOUL-SKILLS.md`: capability section with routing boundaries (Proxmox questions go to `proxmox-mcp`; mode named before changes; lab mode lifts no protection); counts |
| TOOLS.md | `TOOLS.md`: server, port, modes, token tiers, helper scripts |
| Skill | `workspace/skills/proxmox-ops/SKILL.md` (new): tools by tier, modes, env vars, workflow with GAIT and `servicenow-change-workflow`, refusals, "never run `token` subcommands, approval is operator-only" |
| `.env.example` | `.env.example`: Proxmox section, names and descriptions only |
| MCP registration | `config/openclaw.json` (`proxmox-mcp`), `config/mcp-env-defaults.json` (port) |
| Hermes | no separate file: `openclaw-to-hermes-mcp.py` translates; add a test that the entry renders `enabled: false` without a token and a full block with one |
| Catalog | `config/components/catalog.json` (canonical) then regenerate `scripts/lib/catalog.sh` with `scripts/build-catalog.py`; no profile membership |
| Install function | `scripts/lib/install-steps.sh`: `component_install_proxmox`; `scripts/lib/plan-steps.sh` case; `scripts/install.sh` verify case; `config/components/effects.json` (function hash, adapter `isolated-shell`, as junos); `config/installer-access.json` entry; `tests/fixtures/setup/catalog-baseline.json`; `tests/unit/test_installer_followups.py`, `tests/unit/test_mcp_env_defaults.py` |
| Shared helper | `scripts/lib/external-binary.sh`, `config/external-binaries.json` |
| Coverage | `scripts/verify-catalog-coverage.py`: run, expect no change (suffix rule); `scripts/reconcile-mcp.py` surfaces |
| HUD | `ui/netclaw-visual/server.js` (node list and annotation map), regenerate `env-map.js`, `test/mcp-configuration.mjs` case |
| Tests | `tests/proxmox/` and an entry in `tests/contract-suites.json` |
| Docs | `docs/PROXMOX.md` (modes, roles, migrate-system and migrate-user, upgrade and removal with change-set state backup, posture, WSL2 systemd); no `mcp-servers/` README because nothing is vendored (explained in the PR) |
| Release | `VERSION`, changelog, release notes via `scripts/prepare-release.py` (minor bump) |

GAIT: session branch and per-step turns follow `gait-session-tracking`; `servicenow-change-workflow` is referenced, not copied.

## Project Structure

```text
specs/286-proxmox-mcp/    spec.md plan.md research.md data-model.md quickstart.md tasks.md contracts/{registration,external-binary-helper,approve-helper}.md
scripts/lib/external-binary.sh
scripts/proxmox-enable.sh
scripts/proxmox-approve.sh  scripts/proxmox_approve.py
config/external-binaries.json
workspace/skills/proxmox-ops/SKILL.md
docs/PROXMOX.md
tests/proxmox/{common.py,test_helper.py,test_modes.py,test_registration.py,test_version_gate.py,test_approve.py,test_docs.py,run-tests.sh}
```

**Structure decision**: no `mcp-servers/` directory; the server is external. Everything NetClaw owns is a script, a data file, a skill and docs, as for Holddown (spec 234).

## Risks

- User-unit sandbox directives (`ProtectSystem`, `ProtectHome`, `IPAddress*`) are unverified in a user manager; explicit verification task on VM 637.
- Two-person needs sudo once and a Linux host with systemd; WSL2 needs `systemd=true`.
- Platform label: the catalog `platforms` enum has no `linux`, so the entry mirrors `junos`: `["wsl2"]` (the Linux label) with a `platformReason` that names Linux x86_64. Native Linux hosts keep working through the classic `install.sh`, as junos does today. No new platform value is added.

## Dependencies on upstream

The v1.1.0 release (mechubsec/rustproxmoxmcp#269) and its tarball sha256 were a blocking task for the pin and every live test (spec assumption); it shipped, and live testing then moved the pin to 1.1.1 (#271) and 1.1.2 (#275). Offline helper tests can proceed against synthetic tarballs and a fake cosign.

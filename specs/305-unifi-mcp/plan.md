# Implementation Plan: UniFi Network integration (rustunifimcp)

**Branch**: `305-unifi-mcp` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

## Summary

Add the external `mechubsec/rustunifimcp` server (pinned v0.9.1; writes need >= 0.9.1) as an optional catalog component `unifi`. It is the second user of spec 286's shared helper (`scripts/lib/external-binary.sh`, pins in `config/external-binaries.json`): one new pin entry and one install function, no helper change. `scripts/unifi-enable.sh` renders config from `.env`, mints the agent token and runs the server on loopback: a `systemd --user` unit for read-only and lab, a system unit under a dedicated `unifimcp` user for two-person (OS-level separation, one-time sudo migration that starts the token store and change-set state clean). NetClaw registers it with the existing `url` + `headers` shape. Read-only is the default; lab and two-person modes, direct-commit and the agent token's tool list derive from two `.env` variables. A stdlib approval helper approves with a token NetClaw never holds, bound to the plan digest the human read. One skill, `unifi-ops`, wraps writes in observe, baseline, create, stage, diff, validate, preview, apply, verify, GAIT, with the existing ServiceNow workflow for production. Details and the server facts relied on: [research.md](research.md).

**Reused from 286 unchanged**: `scripts/lib/external-binary.sh` and its three-check install, cosign handling, `config/external-binaries.json` schema, the registration shape, the Hermes translation, the catalog and installer touch list, the suite layout and the fake-cosign / synthetic-tarball / stand-in-MCP-server test harness (`tests/proxmox/common.py`).
**New for UniFi**: one pin entry, `component_install_unifi`, `scripts/unifi_enable.py` (same verbs and exit codes as `proxmox_enable.py`, different token model, unit rendering and checks), `scripts/unifi_approve.py`, skill `unifi-ops`, `docs/UNIFI.md`, `tests/unifi/`, plus documentation edits that close the triage deferral.

## Technical Context

**Language/Version**: Bash (installer, wrapper scripts), Python 3.10+ stdlib (enable and approve helpers, tests); the server is an external Rust binary, not built here
**Primary Dependencies**: `rustunifimcp` 0.9.1 (MIT, pinned), `cosign` >= 3 (PATH or the helper's pinned fetch), `curl`, `tar`, `sha256sum`, `systemd --user` (system unit and sudo for two-person)
**Storage**: files under `<runtime-home>/unifi/` (0600/0700); `.env` for settings; no database
**Testing**: `tests/unifi/run-tests.sh` (unittest, no network), declared in `tests/contract-suites.json` with an opt-in live block; existing suites and `verify-catalog-coverage.py` unchanged
**Target Platform**: Linux x86_64 incl. WSL2 x86_64; OpenClaw and Hermes runtimes
**Project Type**: installer component plus skill (no vendored server)
**Performance Goals**: SC-001, under 10 minutes to a live answer
**Constraints**: loopback only, no Docker, no sudo except the one-time `migrate-system`, no skip-verify TLS, no `--allow-self-approval`, writes refused below server 0.9.1 and controller 10.5.67
**Scale/Scope**: one controller from `.env`, more via an operator-supplied `controllers.json`; 23 server tools (13, 20 or 21 exposed to the agent token)

## Constitution Check

*Gate before research and again after design. Result: no unjustified violations.*

| Principle | Status |
|---|---|
| I Safety-first | Pass. Every write starts with observation; an unreachable controller, a 401, a stale plan or an expired set halts and reports. |
| II Read-before-write | Pass. Baseline, including the set's `expected_preimage_fingerprint`, is recorded in GAIT before the stage. |
| III ITSM-gated | Pass. Two-person (the production posture) needs an approved CR before staging, via `servicenow-change-workflow`. Lab uses the lab exception and is GAIT-logged. |
| IV Audit trail | Pass. Each write step is a GAIT turn; the server also writes an HMAC-keyed JSON audit log. |
| V MCP-native | Pass. Rust MCP server, transport declared (streamable HTTP, loopback). |
| VI, VII | Pass. Vendor logic in the vendor server; one skill; CR handling delegated. |
| VIII Verify after change | **Justified reading, as 286.** UniFi has no commit and no guaranteed rollback; `partial` is a normal outcome. NetClaw verifies by fresh read and plans a rollback change set through the same governed lifecycle; no direct undo tool is used (research D10). |
| IX Security by default | Pass. Agent token scoped to named tools and the configured controllers; the approve and add-controller tools are never granted; the server projects resources through an allowlist. |
| X Observability | Pass. `unifimcp_status`, `diagnose --live`, HUD node. |
| XI Artifact coherence | Pass by the map below. |
| XIII Credentials | **Justified deviation (low), as 286.** The server reads the controller key from a 0600 file it names (`api_key_file`); `.env` stays the source of truth and the file is derived by `configure`. |
| XIV Human approval | Pass. The approve helper is operator-only. |
| XV Compatibility | Pass. Off by default, no profile membership, isolated under the runtime home, one new optional `.env` section. |
| XVI SDD | Pass. This spec set precedes code. |
| XVII Blog | Draft at milestone; the WordPress server is not assumed. |
| Tech stack | Rust is not a listed language; justified as for 286 (pinned external third-party artifact, nothing built in-tree). |

**Posture to state in docs**: two-person approval is enforced by the server (`actor_type`, owner never approves, combined stage and approve scopes refused, digest-bound approval) and by the OS: the system unit runs as `unifimcp`, so the agent's account cannot read or edit `tokens.json` or `changesets.json`, cannot replace the binary or signal the service, and no longer holds the controller key. Read-only and lab keep the user unit and make no such claim. The server's lab-mode startup warning is expected in lab.

## Principle XI artifact map

| Surface | File and change |
|---|---|
| README | `README.md`: capability line, architecture mention, server and skill counts from the repo, docs link |
| SOUL | `SOUL.md`, `SOUL-SKILLS.md`: routing (UniFi questions go to `unifi-mcp`), mode named before changes, "apply is not atomic" |
| TOOLS | `TOOLS.md`: server, port, modes, token tiers, helper scripts |
| Skill | `workspace/skills/unifi-ops/SKILL.md` (new) |
| `.env.example` | UniFi section, names and descriptions only |
| MCP registration | `config/openclaw.json` (`unifi-mcp`), `config/mcp-env-defaults.json` (`UNIFI_MCP_PORT`) |
| Hermes | no separate file; a test that the entry renders `enabled: false` without a token and a full block with one |
| Catalog | `config/components/catalog.json` (category `Fabric & Orchestration`, `order` 130) then regenerate `scripts/lib/catalog.sh` with `scripts/build-catalog.py` |
| Install function | `scripts/lib/install-steps.sh` `component_install_unifi`; `plan-steps.sh` case; `install.sh` verify case; `effects.json` (adapter `isolated-shell`); `installer-access.json`; `tests/fixtures/setup/catalog-baseline.json`; `tests/unit/test_installer_followups.py`, `tests/unit/test_mcp_env_defaults.py` |
| Shared helper | `config/external-binaries.json` (new entry only); `docs/ADDING-AN-MCP.md` note that UniFi is the second user |
| Coverage | `verify-catalog-coverage.py` (expect no change, suffix rule); `reconcile-mcp.py` surfaces |
| HUD | `ui/netclaw-visual/server.js` node and annotation, regenerated `env-map.js`, `test/mcp-configuration.mjs` case |
| Tests | `tests/unifi/` and a `tests/contract-suites.json` entry |
| Docs | `docs/UNIFI.md`; no `mcp-servers/` README because nothing is vendored (explained in the PR) |
| Deferral | `specs/097-open-territory-triage/TRIAGE.md` UniFi row and "unblocks when" text; `docs/COVERAGE-ROADMAP.md` deferred counts and "cheapest deferrals" (FR-016) |
| Release | `VERSION`, changelog, release notes via `scripts/prepare-release.py` (minor bump) |

GAIT follows `gait-session-tracking`; `servicenow-change-workflow` is referenced, not copied.

## Project Structure

```text
specs/305-unifi-mcp/      spec.md plan.md research.md data-model.md quickstart.md tasks.md contracts/{registration,approve-helper,external-binary-pin}.md checklists/requirements.md
scripts/unifi-enable.sh   scripts/unifi_enable.py
scripts/unifi-approve.sh  scripts/unifi_approve.py
config/external-binaries.json   (new `unifi` entry)
workspace/skills/unifi-ops/SKILL.md
docs/UNIFI.md
tests/unifi/{common.py,test_helper.py,test_modes.py,test_registration.py,test_version_gate.py,test_approve.py,test_two_person.py,test_docs.py,run-tests.sh}
```

**Structure decision**: no `mcp-servers/` directory; everything NetClaw owns is a script, a data file, a skill and docs, as for Proxmox (286) and Holddown (234).

## Risks

- **Server is beta.** v0.9.1 is released and pinned; a later server change to lab mode or the change-set lifecycle would need the pin and the version gate revisited.
- **Two-person needs sudo once and systemd**; WSL2 needs `systemd=true` (as 286).
- **`IPAddressAllow` in the shipped unit** covers loopback, link-local and RFC 1918 only, and is not enforced in a user manager or an unprivileged LXC. A controller on another range is blocked under the system unit; documented and surfaced by `diagnose --live`.
- **No atomic apply**; `partial_rollback_failed` leaves the controller in a mixed state. Mitigated by small change sets, the diff and preview, and verification, and stated in the preview and the docs.
- **Approval window** (NetClaw default 900 s, upstream's is 300 s) can still lapse during a human review; the knob `UNIFI_APPROVAL_TIMEOUT_SECS` is exposed and always passed (decided).
- **Copied enable-script code** between `proxmox_enable.py` and `unifi_enable.py` may drift; factor the shared code out when the third external server arrives (decided).
- **Platform label**: the catalog enum has no `linux`, so the entry mirrors `proxmox` and `junos` (`["wsl2"]` plus a `platformReason`); no new platform value is added.

## Dependencies on upstream

v0.9.1 (lab-mode waiver at stage time, #219 and #227) is released and its tarball sha256 is pinned, so nothing is blocked on the server.

**Follow-up, not a dependency**: a separate small change to spec 286's helper (`scripts/lib/external-binary.sh`) and `tests/proxmox/test_helper.py` to also pass `--certificate-github-workflow-repository` and `--certificate-github-workflow-ref refs/tags/v<version>`. 305 neither needs nor waits for it and changes no helper code; if it lands first, 305's tests run against it unchanged.

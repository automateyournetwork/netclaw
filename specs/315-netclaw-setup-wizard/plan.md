# Implementation Plan: One `netclaw setup` wizard, usable from OpenClaw

**Branch**: `315-netclaw-setup-wizard` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/315-netclaw-setup-wizard/spec.md`

## Summary

Make the existing Claw Plan engine the single NetClaw setup path. The work:

- Add a `netclaw setup` front door with a terminal review.
- Teach the engine about existing OpenClaw installations, especially the macOS app, so it never touches them or their ports.
- Finish integrations inside the plan through catalog-declared lifecycle steps.
- Let engine-made installations be amended with diff-only review.
- Expose a read-only FastMCP setup server plus the install skill that any chosen OpenClaw can register.

The pinned CLI's coexistence with OpenClaw.app was proven on the owner's Mac ([research.md R2](research.md)).

## Technical Context

**Language/Version**: Python 3.10+ standard library for the engine, launcher helpers and tools. Bash for `scripts/netclaw`, `install.sh`, `setup.sh` and the shell enablers. The setup MCP server runs Python 3.12 in its own venv.
**Primary Dependencies**: The existing engine (`scripts/setup-engine.py`, `scripts/lib/setup_*.py`), `config/components/*.json` and `config/claw-plan.schema.json`. New: `fastmcp==4.1.2` and `mcp==2.3.0` (repository standard pins), installed with hashes into the assistant venv only. No new engine dependency.
**Storage**: Files only. Engine state root `~/.local/state/netclaw/setup/` (runs, artifacts, locks, plus new `drafts/` and `assistant/`). Assistant venv in `~/.local/share/netclaw/setup-assistant/`. 0700 directories, 0600 files.
**Testing**:
- `unittest` modules `tests/test_setup_*.py`, run by `tests/setup-installer/run-tests.sh` and contract suite `setup-installer`.
- New contract suite `netclaw-setup-mcp`.
- Existing tool suites (`tests/cisco-iq`, `navigator`, `holddown`, `proxmox`, `unifi`, `tests/unit/test_standalone_enable_credentials.py`).
- `tests/installer/run-tests.sh`.
- VS Code `npm run check` / `npm test`.
- Manual quickstart Q1–Q5.

**Target Platform**: macOS (Apple silicon and Intel) and WSL2 Ubuntu, as the engine supports today. OpenClaw.app detection is macOS only.
**Project Type**: CLI and installer tooling inside an existing monorepo.
**Performance Goals**: `netclaw setup existing` and draft validation under 2 s on a normal host. Lifecycle steps are bounded by per-step timeouts (default 120 s enable, 60 s diagnose).
**Constraints**:
- Secrets never in argv, plans, drafts, logs or MCP results.
- No sudo.
- Never write, execute or delete anything owned by an existing installation, except reviewed assistant registration through that installation's own CLI.
- Setup protocol stays 1.0 for the published VS Code extension.
- Bash 3.2-compatible shell on macOS.

**Scale/Scope**: 131 catalog components (15 get lifecycle steps), 5 user stories, about 12 new or changed engine modules, 14 touched operator tools, 1 new MCP server.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I Safety-first, II Read-before-write | Pass | Observation and validation precede every effect. Existing installations are observed read-only and fail closed. |
| III ITSM-gated changes | N/A | Host installation, not device or production network change. The terminal `APPLY <hash>` review is the approval, as in spec 153. |
| IV Immutable audit | Pass | Every effect, including lifecycle and amend, is journaled in the engine's content-addressed run record. Amend creates a new run linked to the old one and never rewrites history. The GAIT session log is recorded at implementation. |
| V MCP-native | Pass | The OpenClaw assistant is an MCP server. Integrations keep their MCP registrations. |
| VIII Verify after change | Pass | Lifecycle diagnose runs in verification tiers 2 and 3. Amend re-verifies. |
| IX Security by default, XIII Credential safety | Pass | Secrets go through stdin or engine-owned files only (FR-012). The literal-credential refusal is kept. The redaction scan runs over every acceptance log (SC-004). App detection never opens secret-bearing files (FR-028). |
| XI Artifact coherence | Pass with plan | No new network capability. The new server is setup tooling, so no HUD node, SOUL skill entry or `config/openclaw.json` registration applies; it is registered on demand into a chosen OpenClaw. README, docs, `.env.example` (new catalog settings for NetScaler and Twitter), TOOLS.md (setup assistant note), the catalog and `scripts/verify-catalog-coverage.py` are updated. The server gets the required README. |
| XII Docs-as-code | Pass | New `docs/SETUP-WIZARD.md`, plus updates to README.md, `docs/ASSISTANT-INSTALL.md`, `docs/GETTING-STARTED-VSCODE.md` and the skill variant. |
| XIV External communications | Pass | No messages sent. Comms tests remain the engine's reviewed tier 5. |
| XV Backwards compatibility | Pass | Legacy `install.sh`/`setup.sh` and the standalone tools keep their interactive behavior. Protocol stays 1.0. Plan and marker changes are additive, and readers accept old forms. Intra-plan port overlap is not newly rejected. |
| XVI SDD | Pass | This plan; tasks follow. |
| XVII Milestone post | Deferred | Draft at implementation completion for owner review. |
| MCP Server Standards | Pass | FastMCP 4.1.2, README with tool inventory, read-only tools except the draft-store write (flagged). |
| Forbidden ops | Pass | No `rm -rf`. Removal uses the existing single-file, revision-checked cleanup. |

**Recorded exception.** The constitution calls `scripts/install.sh` a "thin, unchanging dispatcher". This plan adds dispatch to `netclaw setup` and an existing-installation refusal there. No component logic moves into it, so it stays a dispatcher; see Complexity Tracking.

**Post-design re-check (after Phase 1).** Still passing. One design point changed during Phase 1: protocol stays 1.0 (research R6), because the published extension pins it.

## Project Structure

### Documentation (this feature)

```text
specs/315-netclaw-setup-wizard/
├── spec.md
├── plan.md                  # this file
├── research.md              # R1–R10, including the Mac app proof
├── data-model.md
├── quickstart.md            # Q1–Q5 acceptance runs
├── contracts/
│   ├── netclaw-setup-cli.md
│   ├── catalog-lifecycle.md
│   └── setup-mcp-tools.md
├── checklists/requirements.md
└── tasks.md                 # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
scripts/
├── netclaw                          # + `setup` dispatched before runtime resolution
├── install.sh                       # + no-arg routing, FR-024 refusal, --help lists plan flags
├── setup.sh                         # + notice, FR-024 refusal
├── setup-engine.py                  # + amend, drafts, cleanup wrapper ops
├── setup-service.py                 # marker schema 2 reader
├── netclaw-setup.py                 # NEW: terminal front door (draft → validate → explain → review/apply; add/remove; assistant)
├── ipfabric_check.py                # NEW: diagnose (urllib, --env-file, --json)
├── cisco_iq.py, netapi.py, elastic_mcp.py, navigator_enable.py, holddown_enable.py,
│   qualys_netclaw.py, proxmox_enable.py, unifi_enable.py, netscaler_mcp.py,
│   forward-mcp-check.py             # + shared home/layout helper, --json where missing
├── checkpoint-enable.sh, ipfabric-enable.sh, forward-enable.sh,
│   twitter_install.sh, chrome-devtools-enable.sh   # + --non-interactive modes
└── lib/
    ├── python-select.sh             # NEW: Python >= 3.10 discovery
    ├── plan-cli.sh                  # uses python-select.sh
    ├── netclaw_tool_home.py         # NEW: shared runtime home + mcp.servers/mcpServers helper
    ├── setup_existing.py            # NEW: ExistingInstallation observation
    ├── setup_drafts.py              # NEW: private draft store
    ├── setup_lifecycle.py           # NEW: lifecycle step resolution + runner (stdin, adopts)
    ├── setup_amend.py               # NEW: revision, baseline, diff, drift
    ├── setup_assistant.py           # NEW: OpenClaw registration via target CLI
    ├── setup_cli.py                 # port allocator, existing-installation notice
    ├── setup_plan.py                # reserved homes/ports, revision rules, lifecycle effects
    ├── setup_engine.py              # amend(), marker schema 2
    ├── setup_effects.py             # dispatch lifecycle phase
    ├── setup_process.py             # stdin-capable run
    ├── setup_secrets.py             # OPENCLAW_PROFILE in child_environment
    ├── setup_harness.py             # logging.file, discovery.mdns.mode=off
    ├── setup_verify.py              # lifecycle diagnose in tiers 2/3
    ├── setup_cleanup.py, setup_risk.py, setup_deploy.py, claw-setup-services.mjs   # marker schema 2 readers
    └── setup_report.py              # per-integration enable/diagnose rows
mcp-servers/netclaw-setup-mcp/       # NEW: FastMCP server, README, requirements
config/
├── claw-plan.schema.json            # + optional revision
├── components/catalog.json, schema.json, effects.json   # + lifecycle, missing settings
└── setup-assistant-requirements.txt # NEW: hashed pins
installer/assistant-skills/netclaw-install/SKILL.openclaw.md   # NEW variant
docs/SETUP-WIZARD.md                 # NEW
tests/
├── test_setup_existing.py, test_setup_lifecycle.py, test_setup_amend.py,
│   test_setup_drafts.py, test_setup_assistant.py, test_setup_entrypoints.py   # NEW
├── fixtures/setup/openclaw-app/     # NEW: fake bundle + homes
└── netclaw-setup-mcp/               # NEW suite (+ contract-suites.json entry)
```

**Structure Decision**: Extend the existing engine in `scripts/lib/` and add one MCP server under `mcp-servers/`, following repository conventions. No new top-level directories. The VS Code extension reads `config/claw-plan.schema.json` and `catalog.json` from the source tree; both changes are additive optional fields, and FR-041 is checked by running the extension suite against the new source.

## Delivery order (maps to user stories)

1. **Foundation (blocks everything).**
   - `python-select.sh`
   - `setup_existing.py` with fixtures
   - validator reserved homes and ports
   - `child_environment` `OPENCLAW_PROFILE`
   - `base_config` log and mDNS settings, checked with pinned `config validate`
2. **US1 + US2 (P1, shipped together).**
   - `netclaw setup` front door with drafts and terminal review
   - the 110-step port allocator
   - `install.sh`/`setup.sh` routing and refusals
   - `--help`
   - Q1 and Q2
3. **US3 (P2).**
   - lifecycle schema, runner and phase
   - shared tool-home helper
   - tool flags in three waves:
     - JSON-ready tools: cisco-iq, netapi, elastic-agent-builder
     - credential-only: forward, ipfabric, checkpoint, twitter, chrome-devtools
     - native: navigator, holddown, qualys, netscaler, proxmox, unifi
   - catalog setting gaps
   - report rows
   - Q3
4. **US4 (P2).** Marker schema 2 readers first, then `setup_amend.py`, `add`/`remove`, drift, Q4.
5. **US5 (P3).** MCP server, registration and removal, OpenClaw skill variant, Q5.
6. **Docs and coherence**, then the verification record.

## Risks

| Risk | Mitigation |
|---|---|
| OpenClaw.app layout or config keys change in later app versions | Fail-closed detection (reserve default home and band). Detection fields isolated in one module with fixtures per observed version |
| `discovery.mdns.mode` / `logging.file` not accepted by pinned 2026.7.1-2 | Verify with pinned `config validate` in a test. If unsupported, omit the key and document the Bonjour and log limits |
| Marker schema 2 breaks a reader we missed | Grep-driven reader inventory test that fails on any `.netclaw-setup-owner.json` reader not accepting both schemas |
| Tool changes regress standalone operator use | Every touched tool keeps its suite green. Interactive paths are unchanged and covered by `test_standalone_enable_credentials.py` |
| Proxmox/UniFi real-user session widens the environment | Limited to two catalog ids on WSL2, reviewed as a native effect, tested |
| Owner's Mac Q2 run changes the owner's app | Hash baseline before and diff after. The engine refuses to write there by design. Abort on any diff |

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| `install.sh` gains routing and a refusal (constitution calls it "unchanging") | FR-005 routing and the FR-024 app-home refusal must run before any legacy component step | A separate wrapper would leave the documented `./scripts/install.sh` able to overwrite the app's home |
| Assistant venv with FastMCP for a setup tool | Constitution MCP standard forbids hand-written protocol servers | Reusing the VS Code Node bundle would duplicate plan validation in TypeScript and drift from the Python engine |

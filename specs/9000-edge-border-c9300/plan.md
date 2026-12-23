# Implementation Plan: NetClaw Edge Border on a Catalyst 9300

**Branch**: `9000-edge-border-c9300` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/9000-edge-border-c9300/spec.md`

## Summary

Package a lean NetClaw Border as a single linux/amd64 Docker image, install it with the switch's own Application Hosting (`docker save` tarball on the SSD, `app-hosting install/activate/start`), and attach it to the management network (Gi0/0, `Mgmt-vrf`) with its own address. Inside the container, `supervisord` runs the Border daemon, the existing listeners (`syslog-mcp`, `snmptrap-mcp`, `gnmi-mcp`), a new `catalyst-edge-mcp` (device CRUD, change engine, Guest Shell path), the HUD, and a Risk whose first Member is pyATS that runs on demand. HUD sign-in is delegated to the switch (the switch decides, so local, TACACS+ and RADIUS all work); permissions come from the device privilege level. Changes are proposed, approved, snapshotted, applied under an exclusive configuration lock, verified by pyATS before/after captures and rolled back automatically on failure.

The design takes the lab's two hard limits as first-class: the switch probably has **no internet access** (so certificates are issued on the operator's workstation and pushed in; model reasoning degrades gracefully), and the switch is **shared** (so every action starts by reading device state and nothing assumes IOx or the app is as last left).

## Technical Context

**Language/Version**: Python 3.12 (Border, listeners, `catalyst-edge-mcp`, pyATS Member), Node.js 24 (HUD, matches `config/installer-runtime.json`), Bash (install/build glue), Cisco IOS-XE CLI (config templates)
**Primary Dependencies**: Existing: `protocol-mcp` Border/federation stack, `n2n-mcp`, `syslog-mcp`, `snmptrap-mcp`, `gnmi-mcp`, `pyATS_MCP`, `ui/netclaw-visual` HUD, `lego` (ACME DNS-01), GAIT. New: `ncclient` (NETCONF, candidate datastore and confirmed-commit), `paramiko` (device SSH for sign-in check and Guest Shell), `httpx` (RESTCONF). Base image `python:3.12-slim` (glibc, so pyATS/grpcio wheels install; musl was a problem in spec 222). `supervisor` and `tini` as in spec 222.
**Storage**: Image and persistent data on the SSD (`usbflash1:`, 101 GB free). Container volume `/var/lib/netclaw` bound to the SSD for events, GAIT, keys, certificates and audit. Events are held in the listeners' bounded stores with 24 h retention. No new database.
**Testing**: pytest on the 3.12 contract venv for unit and contract tests (auth shim, privilege mapping, change engine with a fake device, install manifest generator, rate limiting and shedding); a fixture device for CI; a live qualification run against 10.10.20.181 (read-only first, then the CRUD cycle) recorded in `verification.md`.
**Target Platform**: IOS-XE 26.02.01 on C9300-48T, Application Hosting (Docker engine v19.03 under IOx 2.17), x86_64.
**Project Type**: Deployment image + one new MCP server + operator install tooling.
**Performance Goals**: Log message searchable ≤ 10 s (95%); sign-in ≤ 1 min end to end; create-verify-delete cycle ≤ 5 min; Border serving ≤ 10 min after the switch is reachable post-reload.
**Constraints**: App CPU quota 25% (7400 units; Border profile starts at 50% of the quota, tuned from measurement); memory ceiling 1536 MB for the app (switch had ~3.7 GB free); idle resident memory target < 700 MB; image target ≤ 2.5 GB; no secrets in the image, repo, argv or logs; NetClaw never runs `reload`, `write erase` or `format` (constitution).
**Scale/Scope**: One Border, one Risk (Border + pyATS Member), one switch (no stack orchestration).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I Safety-first | PASS, with constraint | Every device interaction starts with observation. `reload`, `write erase`, `format` are never issued by NetClaw. The "survives a reload" check (SC-002) is therefore verified by an **operator-initiated** reload, or by an IOx service restart as a proxy, never by NetClaw. |
| II Read-before-write | PASS | Preflight reads state, snapshot before each change, observe → baseline → modify → verify. |
| III ITSM-gated | PASS (lab mode) | The target is a DevNet sandbox, the constitution's lab exemption; changes are still GAIT-logged. The mode is a setting; a production target requires a ServiceNow CR (hook point provided). |
| IV Immutable audit | PASS | Every sign-in, read of sensitive data, proposal, approval, apply, verify and rollback writes a GAIT/audit record with device identity and approver. |
| V MCP-native | PASS | New capability is `catalyst-edge-mcp` (FastMCP). Listeners are existing MCPs. |
| VI Vendor neutrality | PASS | Cisco-specific logic is confined to `catalyst-edge-mcp` and the install templates. |
| VII Skill modularity | PASS | One skill, `catalyst-edge-border`, with a single charter. |
| VIII Verify after change | PASS | pyATS before/after captures compared with intent; automatic restore on failure or loss of management access (confirmed-commit timer plus `configure replace`). |
| IX Security by default | PASS | Device-delegated authentication, least privilege by device privilege level, rate-limited sign-in, TLS with a real certificate, container has no host privileges. |
| X Observability | PASS | Health endpoint, resource metrics, feed status and gaps surfaced in the HUD. |
| XI Artifact coherence | PASS with documented exemption | Same exemption pattern as spec 222: an operator-installed edge deployment, not an agent MCP. README, catalog and installer entry, HUD panel, SOUL, SKILL.md, `.env.example`, TOOLS.md and docs are in the task list; `verify-catalog-coverage.py` gets an explicit allow entry. |
| XII Docs-as-code | PASS | `docs/NETCLAW-ON-CATALYST.md`, MCP README, SKILL.md. |
| XIII Credential safety | PASS | `C9K_*` and `ANTHROPIC_API_KEY` come from `.env` (0600, git-ignored) and are injected at activation, never baked into the image; hygiene scan test (SC-009). |
| XIV Human-in-the-loop | PASS | Changes need explicit approval; no autonomous external posts. |
| XV Backwards compatibility | PASS | Additive only; the one shared-tooling change is a backwards-compatible speckit script fix (3+ digit spec numbers). |
| XVI SDD | PASS | Specify → clarify → plan → tasks → analyze → implement on branch `9000-edge-border-c9300`. |
| XVII Milestone post | Deferred | Draft held for owner review; nothing published. |

**Gate result**: PASS. No unjustified violations. The `reload` prohibition is a real constraint on SC-002's test method, recorded above and in `research.md` R10.

## Project Structure

### Documentation (this feature)

```text
specs/9000-edge-border-c9300/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0: decisions, device facts, open live checks
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── catalyst-edge-mcp-tools.md   # MCP tools and gating
│   ├── hud-device-auth.md           # sign-in and session contract
│   ├── ios-xe-install-manifest.md   # every device change, and its removal
│   └── runtime-config.md            # env vars, volumes, ports the image accepts
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks (not created here)
```

### Source Code (repository root)

```text
deploy/catalyst-edge/
├── Dockerfile                   # python:3.12-slim, amd64, supervisor + tini
├── build.sh                     # stage tracked files, docker build, docker save → tarball
├── supervisord.conf             # border, syslog, snmptrap, gnmi, edge-mcp, hud; pyats autostart=false
├── entrypoint.sh                # read injected env, bring up certs/keys, start supervisor
└── ios-xe/                      # config templates rendered into the install manifest
mcp-servers/catalyst-edge-mcp/   # NEW: device CRUD, change engine, Guest Shell path, privilege map
├── server.py  device.py  change_engine.py  guestshell.py  auth.py  README.md  requirements.txt
scripts/catalyst-edge-install.sh # operator CLI: preflight → build → copy → install/activate/start → feeders
scripts/catalyst_edge.py         # preflight, manifest, snapshot, removal (stdlib + paramiko)
ui/netclaw-visual/               # HUD: device-auth provider and edge panel
workspace/skills/catalyst-edge-border/SKILL.md
docs/NETCLAW-ON-CATALYST.md
tests/catalyst_edge/             # unit + contract tests, fixture device
```

**Structure Decision**: Follow the spec 222 pattern (deployment image + one purpose-built MCP + operator tooling) and reuse the existing listeners unmodified. The new code is only what is genuinely new: the device-facing change engine, device-delegated authentication, and the installer.

## Phase 0/1 outputs

`research.md` (decisions R1–R12 and the live checks still owed), `data-model.md`, `contracts/*`, `quickstart.md`. Post-design constitution re-check: unchanged, PASS.

## Complexity Tracking

| Item | Why needed | Simpler alternative rejected because |
|---|---|---|
| Certificate issued on the workstation, pushed into the container | Switch likely has no internet, and lego DNS-01 needs outbound | On-box ACME would silently fail to renew |
| Cross-session exclusive config lock (FR-025) | A second NetClaw session already changed this switch under us | Optimistic concurrency would produce silent lost updates |
| pyATS Member on demand (not always on) | 25% CPU and ~1.5 GB memory ceiling | Always-on pyATS would consume the whole budget |

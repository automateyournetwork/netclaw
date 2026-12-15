# Implementation Plan: NetClaw Border on Itential Gateway 5

**Branch**: `222-itential-gateway-border` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/222-itential-gateway-border/spec.md`

## Summary

Build a NetClaw gateway image `FROM` the official Itential Gateway 5 image (5.5.5, Alpine 3.24, amd64). The image keeps `iagctl server` exactly as Itential ships it. It adds a fresh NetClaw Border and Risk members, provisioned at first start into a persistent volume, all supervised in one container. NetClaw's guided installer cannot run here, because it needs a terminal for its `APPLY <hash>` review and only accepts macOS and WSL2 hosts. So a small first-start provisioner calls the same NetClaw modules the installer uses (offline same-host enrollment, role environment, OpenClaw config) and nothing else.

The Platform reaches the Border through one new loopback MCP service, `netclaw-border-mcp` (FastMCP streamable-http, bearer token), modelled on `netclaw-dot-mcp`. It is registered as the gateway's only NetClaw `mcp_servers` entry. Members never listen and never get registered. The NetBox/OpenTofu/Ansible gateway service set and the cluster-registration and encrypted-secret procedures, already proven by hand, become repository tooling.

## Technical Context

**Language/Version**: Python 3.12 (the image's `/usr/local/bin/python3.12`, isolated venvs; matches the 3.12 contract runtime), Node.js 24.24 (Alpine `nodejs`; satisfies `config/installer-runtime.json` `>=24.16 <25` for OpenClaw and `>=24.19 <25` for the HUD), Bash/POSIX sh for the entrypoint, Dockerfile.
**Primary Dependencies**: Upstream `automation-gateway5:5.5.5-amd64` (pinned by digest at build). Existing NetClaw n2n/protocol requirements (fastmcp 4.1.2, mcp 2.3.0, cryptography, pyOpenSSL 26.4.0, websockets). `openclaw@2026.7.1-2` (the qualified pin). Alpine `supervisor` and `tini`. HUD `npm ci` inside the image. **No new third-party Python or Node packages**; `netclaw-border-mcp` reuses fastmcp/uvicorn already in the n2n runtime.
**Storage**: Persistent volumes only. `/etc/gateway` holds the gateway DB and secrets (unchanged upstream path). `/var/lib/netclaw` holds the Border and member homes (`federation.db`, keys, GAIT, audit, `.env` files). Nothing NetClaw-specific is written into the image layers at runtime.
**Testing**: pytest on the 3.12 contract venv (unit tests for the provisioner, register tool, secret tool, Border MCP auth and routing, the hygiene scan). A live qualification run against the owner's sandbox Platform is recorded in `verification.md`.
**Target Platform**: Linux container (Alpine 3.24, amd64). Qualified on Docker Desktop for macOS (Apple Silicon under amd64 emulation).
**Project Type**: Deployment image + one MCP service + operator tooling.
**Performance Goals**: Clean-volume start to "gateway connected + Border healthy" in under 15 minutes (SC-001). A Border MCP tool call answers in under 30 s for status and inventory tools. `ask` and `delegate` are asynchronous jobs.
**Constraints**: Gateway behaviour unchanged. Members are loopback-only. Only NCFED (1179) and the HUD are published. No secrets in image, repo, argv or logs. Image under 3 GB. The build never prunes host images.
**Scale/Scope**: One Border and two members (pyATS and NetBox) per container. A second container from the same image acts as the peer Border for the NCFED test.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I Safety-first / II Read-before-write | PASS | Gateway services default to read-only (NetBox queries, OpenTofu data-source plans, Ansible show commands). Border MCP tools default read-only; `ask`/`delegate` go through Border grants (read-only default, FR-010). |
| III ITSM-gated changes | PASS (deferred hook) | No write service ships enabled. Write gating via Work Center arrives in the 2.1 approvals spec (FR-014 marks writes and blocks them until then). |
| IV Immutable audit | PASS | Every Border MCP call writes a Border audit record with the Platform reference (FR-011). The GAIT repo lives on the persistent volume. |
| V MCP-native | PASS | The Platform reaches NetClaw only through an MCP service (FastMCP, streamable-http). |
| IX Security by default | PASS | Bearer token of 32+ characters, loopback bind, members not listening, published ports limited to 1179 and the HUD, container runs as the upstream non-root `itential` user. |
| XI Artifact coherence | PASS with documented exemption | `netclaw-border-mcp` is an operator-run service like `netclaw-dot-mcp`, deliberately not an agent MCP. It gets a `verify-catalog-coverage.py` exemption entry, README section, `.env.example` variables, TOOLS.md and SOUL.md capability lines, and a HUD posture line ("Itential gateway: connected/disconnected"). No `config/openclaw.json` entry (same as spec 134). |
| XII Docs-as-code | PASS | `docs/NETCLAW-ON-ITENTIAL-GATEWAY.md`, the MCP README, and a skill `workspace/skills/itential-gateway-border/SKILL.md`. |
| XIII Credential safety | PASS | Secrets via env files mounted at runtime and encrypted gateway secrets. `.env.example` has names only. FR-017 hygiene test. |
| XIV Human-in-the-loop external comms | PASS | Slack replies keep 2.0 rules. Nothing posts autonomously. |
| XV Backwards compatibility | PASS | Additive only. No change to existing installer, plan engine or 2.0 deployments. |
| XVI SDD | PASS | This plan. |
| XVII Milestone post | Deferred | Experimental and unnamed partner. A draft is held for owner review; nothing is published. |

## Project Structure

### Documentation (this feature)

```text
specs/222-itential-gateway-border/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── border-mcp-tools.md        # MCP tools the Platform sees
│   ├── gateway-runtime-config.md  # env/volumes/ports the image accepts
│   └── gateway-services.md        # Python / OpenTofu / Ansible service contracts
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
deploy/itential-gateway/
├── Dockerfile                 # FROM ${GATEWAY5_IMAGE}; adds node, supervisor, tini, venvs, openclaw, HUD deps, NetClaw source
├── entrypoint.sh              # tini -> supervisord; first-start provisioning guard
├── supervisord.conf           # programs: gateway, border-mesh, border-openclaw, border-hud, border-mcp, member-*
├── netclaw_gateway_init.py    # first-start provisioner (homes, env, enrollment, tokens); idempotent
├── compose.example.yml        # example run on a workstation (no site values)
└── gateway.env.example        # runtime variable names only

mcp-servers/netclaw-border-mcp/
├── server.py                  # FastMCP streamable-http on 127.0.0.1, bearer auth, Platform-call audit
├── core.py                    # tool logic: daemon API client, member routing, audit records
├── requirements.txt           # empty beyond the n2n runtime (documented)
└── README.md

itential/gateway-services/
├── services.yaml              # decorators + repository + services; no top-level secrets
├── netbox-query/main.py       # read-only NetBox queries (stdlib)
├── netbox-tofu/main.tf        # read-only OpenTofu plan (data sources)
└── device-show/               # Ansible show commands against lab devices
    ├── show.yml, ansible.cfg, inventory.yaml, requirements.txt

scripts/
├── itential-gateway-register.py   # endpoint cert + cluster registration (FR-006/007)
└── itential-gateway-secret.py     # encrypted secret via iagctl client mode (FR-013)

workspace/skills/itential-gateway-border/SKILL.md
docs/NETCLAW-ON-ITENTIAL-GATEWAY.md

tests/itential-gateway/
├── test_init_provisioner.py
├── test_register.py
├── test_secret_tool.py
├── test_border_mcp.py
└── test_hygiene.py            # FR-017 / SC-006 scan of this feature's files
```

**Structure Decision**: The deployment lives under `deploy/itential-gateway/` (new top-level `deploy/` for container targets). The Border MCP service follows the `mcp-servers/<name>/` convention. Gateway service code lives under `itential/gateway-services/` and is baked into the image as a local git repository the gateway pulls from (`file:///opt/netclaw/gateway-services`), so nothing needs publishing to a remote.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Provisioner calls NetClaw setup modules directly instead of the guided installer | The installer requires a terminal `APPLY <hash>` review and a macOS/WSL2 host; neither exists in a gateway container | Patching the installer's host checks would weaken the reviewed-apply guarantee for every other install |
| Several processes in one container under a supervisor | The owner's architecture is "NetClaw installed on the gateway"; the gateway entrypoint must stay `iagctl server` | Separate sidecar containers would put the Border next to the gateway, not on it |
| New top-level `deploy/` directory | First container deployment target in the repo | Reusing `labs/` would mark a product deliverable as lab tooling |

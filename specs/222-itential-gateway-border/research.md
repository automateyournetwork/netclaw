# Research: NetClaw Border on Itential Gateway 5

All findings below were verified on 2026-12-13 against the pinned upstream image and the owner's sandbox Platform, or are cited from the repository.

## R1 — Base image and runtimes

- **Decision**: `FROM automation-gateway5:5.5.5-amd64`, pinned by digest at build. Add Alpine `nodejs` (24.24), `npm`, `git`, `tini` and `supervisor`. Build Python venvs from `/usr/local/bin/python3.12`.
- **Rationale**: The image is Alpine 3.24, runs as uid 100 `itential`, and its entrypoint is `iagctl server`. A probe in the image installed the n2n and protocol requirements from musl wheels (fastmcp 4.1.2, mcp 2.3.0, cryptography 50.0.2, pyOpenSSL 26.4.0, websockets, scapy), and `openclaw@2026.7.1-2` installed and ran (`OpenClaw 2026.7.1-2`) on Node 24.24.
- **Alternatives**: A Debian base with the gateway binary copied in was rejected: that wouldn't be the official gateway image. Node 26 (`nodejs-current`) was rejected: 24.x is the qualified runtime.

## R2 — Install path (no guided installer)

- **Decision**: The first-start provisioner (`netclaw_gateway_init.py`) creates the homes under `/var/lib/netclaw/{border,members/<id>}`. It writes each role's `.env` with the same keys `setup_risk.py:35-47` writes, then calls `scripts/lib/setup_enrollment.materialize` for offline same-host enrollment (`transport_binding='loopback'`). It runs only when the volume has no `provisioned.json` marker.
- **Rationale**: The plan engine needs `/dev/tty` for `APPLY <hash12>` (`setup_transport.py:48-66`). Its host check accepts only macOS and WSL2 Ubuntu (`setup_observation.py:104-118`), and its service files are launchd or systemd only (`setup_risk.py:103-119`). The enrollment and role modules themselves are host-agnostic.
- **Alternatives**: Patching the plan engine for Alpine was rejected (see plan Complexity Tracking). The legacy `install.sh --components` was rejected: it has no Border or Member role and runs an interactive onboarding.

## R3 — cryptography pin

- **Decision**: Use the protocol requirement pins as resolved in the probe (cryptography 50.0.2 with pyOpenSSL 26.4.0). The plan engine's 46.0.5 assertion belongs to its own harness and is not used here.
- **Rationale**: pyOpenSSL 26.4.0 requires the newer cryptography, so the probe resolved cleanly at 50.0.2. The spec 211 security floor (certifi) is kept by installing with the n2n constraints file.

## R4 — Processes and supervision

- **Decision**: `tini` is PID 1 and runs `supervisord` with these programs:

  | Program | Command | Run as |
  |---|---|---|
  | `gateway` | `iagctl server`, upstream env unchanged | `itential` |
  | `border-mesh` | `federation-control.py run` | `itential` |
  | `border-openclaw` | `openclaw gateway run` | `itential` |
  | `border-hud` | `hud-launch.mjs start --runtime openclaw --home …` | `itential` |
  | `border-mcp` | `netclaw-border-mcp` | `itential` |
  | `member-<id>` | `in2n-member.py` | `itential` |

  All programs use `autorestart=true`. A single `/healthz` style check (`netclaw_gateway_init.py health`) returns OK only if every program is RUNNING and the Border daemon answers.
- **Rationale**: These are the foreground commands `setup-service.py` uses per role (`:39-48`). Members dial out and need no listener (`in2n-member.py:1-25`). On-demand members wake through launchctl or systemctl only, so in a container members run always-on.
- **Alternatives**: s6-overlay was rejected because supervisor is simpler and available from apk. Separate containers were rejected (see plan).

## R5 — Loopback and published ports

- **Decision**:

  | Process | Binding |
  |---|---|
  | Border daemon API | `127.0.0.1:8179` |
  | iN2N | `127.0.0.1:<federation port>` |
  | OpenClaw gateway | loopback |
  | `netclaw-border-mcp` | `127.0.0.1:8766` |
  | HUD API | `127.0.0.1:3001` |
  | HUD UI | `0.0.0.0:3000` inside the container, published to host loopback only by default |
  | NCFED | `0.0.0.0:1179` on the Border only |

  Members set `BGP_LISTEN_HOST=127.0.0.1` and open no listener.
- **Rationale**: Matches the 2.0 Risk layout (`setup_risk.py:39`) and FR-009. The gateway reaches `netclaw-border-mcp` over loopback because both run in the same container.
- **Note**: `hud-launch` refuses wildcard `HUD_HOST` (`local-access.js:6-26`). The container publishes the UI port through a small loopback-to-container mapping, configured by `HUD_HOST` set to the container's interface address at start. This needs confirming during implementation.

## R6 — Border MCP service

- **Decision**: New `mcp-servers/netclaw-border-mcp`: FastMCP streamable-http at `/mcp` on `127.0.0.1:8766`, bearer token `NETCLAW_BORDER_MCP_TOKEN` (32+ characters, generated at provisioning).
  - **Read-only tools**: `border_status`, `risk_members`, `member_capabilities`, `audit_lookup`.
  - **Jobs**: `ask` (Border agent turn) and `delegate` (named member capability, routed through the Border's existing internal delegation), with `job_result` to collect results.
  - **Platform reference**: every tool takes an optional `platform_ref` (job id, agent session id) that is written into the audit record.
- **Rationale**: Builds on `netclaw-dot-mcp`, which already provides the auth front, job pattern and `run_agent_turn` use (`server.py:53-135`, `core.py:206-222`). Today the Border has no Border-wide MCP-over-HTTP endpoint (the daemon API is plain JSON and loopback-only).
- **Alternatives**:
  - Expose `n2n-mcp`: rejected, it is stdio only.
  - Expose the daemon API: rejected, it isn't MCP and carries the daemon key.
  - GAIT SSE: rejected, it has no auth.

## R7 — Gateway registration and MCP registration

- **Decision**: `scripts/itential-gateway-register.py`:
  1. Creates an endpoint certificate (`basicConstraints=critical,CA:FALSE`, clientAuth and serverAuth, SANs).
  2. Posts it to `/gateway_manager/v1/certificates` URL-encoded.
  3. Creates the cluster with `POST /gateway_manager/v1/gateways`.
  4. Refuses an existing `cluster_id`.

  The Border MCP is registered through the gateway's own configuration (`mcp_servers`, `transport: STREAMABLE_HTTP`, `command: http://127.0.0.1:8766/mcp`, `Authorization` header). It is applied by the provisioner with `iagctl` in client mode, not through the Platform import (see R8).
- **Rationale**: A CA certificate is rejected with "Only endpoint certificates are allowed to be attached to a gateway". The procedure was proven live (cluster connected).

## R8 — Secrets and gateway users

- **Decision**: `scripts/itential-gateway-secret.py`:
  1. Creates a gateway user through the gateway itself, with a bcrypt password hash.
  2. Logs `iagctl` in using a pseudo-terminal, in client mode with all `GATEWAY_*` variables cleared.
  3. Creates secrets with `--value @file` from a 0600 temporary file that is truncated afterwards.

  Values come from stdin or an env file, never argv.
- **Rationale**:
  - Secrets added through the Platform's `configuration/import` are stored unencrypted, and the runner then fails with "illegal base64".
  - Imported users must carry a bcrypt hash, or login is refused.
  - `iagctl` refuses to run while `GATEWAY_APPLICATION_MODE=server` is set.

  All three were verified live.
- **Inside the image**: the provisioner creates the `netclaw` gateway user, the client config and the Border MCP header secret locally at first start, so no Platform-side secret import is ever needed.

## R9 — Gateway services

- **Decision**: Three read-only services, each with an `additionalProperties: false` decorator:

  | Service | Type | Result |
  |---|---|---|
  | `netclaw-netbox-query` | Python, stdlib | Proven: NetBox 4.7.7, 80 devices |
  | `netclaw-netbox-tofu-sites` | OpenTofu `apply` with data sources only, `action` passed in `params` | Proven: 26 sites |
  | `netclaw-device-show` | Ansible `network_cli`, show commands, paramiko, `look_for_keys = False`, `ansible.posix.json` callback | Pending the owner's CML testbed |

  The gateway pulls them from `file:///opt/netclaw/gateway-services`, a git repo built into the image.
- **Rationale**: Gateway services are pulled from git. A local repo avoids publishing experimental code. When the Platform runs an OpenTofu service, `action` must be passed in `params` (verified).

## R10 — Host constraints

- **Decision**: The build script checks Docker free space first and stops with the required amount if short. It never prunes. The image targets under 3 GB, achieved by leaving out memory-mcp and rag-mcp (torch, chromadb) and keeping one npm cache layer.
- **Rationale**: The owner's Docker disk had about 2.5 GB free.

## Open items (do not block planning)

- Confirm how the HUD UI is exposed under the `local-access` wildcard rule (R5 note).
- CML testbed for `netclaw-device-show` and the pyATS member (owner supplies).
- Resolved (owner, 2026-12-13): the Border's model uses OpenRouter (`OPENROUTER_API_KEY`, which OpenClaw supports natively), supplied at runtime from the owner's existing env file. Never committed.
- Resolved (owner question, 2026-12-13): the Platform cannot proxy the HUD, because the gateway connection is outbound only. The HUD URL is served from the gateway host. Itential sign-in to the HUD arrives in the 2.1 identity spec, and the Platform can link to it from Work Center tasks and forms.

## Implementation findings (live run, 2026-12-13)

- **Gateway configuration goes through the running server.** `iagctl` in local mode writes a namespace the server does not serve: imports done before `iagctl server` started never reached the Platform. A one-shot supervisor program (`gateway-config`) waits for the server on loopback and applies everything in client mode.
- **Client mode needs the cluster ID.** Without `GATEWAY_APPLICATION_CLUSTER_ID` the client sends `cluster_1` and the server refuses (`CONFIG_MISTMATCH`).
- **Gateway admin login.** Upstream ships `admin` with a default password and forces a change at first login. The provisioner generates the new password, saves it to the Border-private `tokens.env` before sending it, then completes the change through a pseudo-terminal (`iagctl login` reads only a terminal).
- **MCP transport spelling.** `mcp_servers[].transport` must be `STREAMABLE_HTTP`; `streamable-http` parses as `DEFAULT` and is rejected. With it, the Platform lists the seven Border tools as `mcptool/netclaw-border` services.
- **OpenClaw MCP environment.** OpenClaw starts MCP servers with a reduced environment; `component-launch.py` needs `OPENCLAW_STATE_DIR` in each server's `env` to find the home's runtime records.
- **Member skills must be real directories.** OpenClaw does not load a skill directory that is a symlink leaving the workspace. Skills are copied into each member workspace on every start, with the per-agent `skills` allowlist.
- **Skill requirements.** Members need `MCP_CALL`, and per member `NETBOX_MCP_SCRIPT`, `PYATS_MCP_SCRIPT`, `PYATS_TESTBED_PATH`, as a standard install sets them. The pyATS bridge's artifacts go in the member home (the image is read-only for the runtime user).
- **pyATS on Alpine.** pyats 25.2 has no musllinux wheels; the image overrides `pyats[full]==26.11`. pyATS 26 rejects `arguments` under `connections.defaults`; the provisioner writes a member-private testbed copy with them moved onto each connection.
- **Itential member.** The upstream skills need `curl` and `jq` and read `.env` from the working folder (the workspace root). Auth is the Platform's own OAuth client credentials.

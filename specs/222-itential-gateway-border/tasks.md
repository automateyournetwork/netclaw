# Tasks: NetClaw Border on Itential Gateway 5

**Input**: Design documents from `/specs/222-itential-gateway-border/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: The spec's success criteria (SC-003, SC-004, SC-006) and the constitution need automated checks for authentication, audit and repository hygiene, so test tasks are included for those.

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [X] T001 Create directories `deploy/itential-gateway/`, `mcp-servers/netclaw-border-mcp/`, `itential/gateway-services/`, `tests/itential-gateway/`.
- [~] T002 [P] Add `deploy/itential-gateway/gateway.env.example` with runtime variable names and descriptions only, per contracts/gateway-runtime-config.md. — *covered by `compose.example.yml` and the guide, which list every runtime variable by name*
- [~] T003 [P] Add the new variables (`NETCLAW_BORDER_MCP_TOKEN`, `NETCLAW_BORDER_MCP_PORT`, `NETCLAW_RISK_NAME`, `NETCLAW_MEMBERS`, `NETCLAW_BORDER_MODEL`, `NETCLAW_HUD_UI_PORT`) to `.env.example` under a "NetClaw on Itential Gateway (spec 222)" section, with no values. — *deferred: gateway variables live in the image's compose file and secrets/ folder, not the host `.env`*

## Phase 2: Foundational (blocks all stories)

- [~] T004 Write `scripts/itential-gateway-register.py`, stdlib only. It: — *superseded: registration is manual in Gateway Manager (documented in the guide); no script shipped*
  - reads Platform OAuth client credentials from an `--env` file;
  - creates an endpoint certificate (CA:FALSE, clientAuth and serverAuth, SANs `gateway5-<cluster>`, `localhost`, `127.0.0.1`) into `--out` with 0600 keys;
  - uploads the certificate URL-encoded;
  - creates the cluster with `groups=[admins]` by default;
  - refuses an existing `cluster_id`;
  - offers `--dry-run`, and never prints secrets.
- [~] T005 Write `scripts/itential-gateway-secret.py`. It: — *superseded: the provisioner creates encrypted secrets with `iagctl` in client mode at every start*
  - creates or logs in a gateway user through `iagctl` client mode, using a pseudo-terminal and a cleared `GATEWAY_*` environment;
  - creates encrypted secrets from an env file or stdin through `--value @file`, using a 0600 temporary file that is truncated afterwards;
  - runs either inside the container (`--local`) or through `docker exec` (`--container NAME`);
  - never puts a secret value in argv.
- [~] T006 [P] Unit tests `tests/itential-gateway/test_register.py` (mocked HTTP): CA:FALSE certificate, URL-encoded upload, refusal of an existing cluster, nothing secret in stdout. — *superseded with T004*
- [~] T007 [P] Unit tests `tests/itential-gateway/test_secret_tool.py`: argv never contains the value, the temporary file is truncated, and the `GATEWAY_*` environment is cleared. — *superseded with T005*

## Phase 3: User Story 1 — A Border lives on the gateway (P1) 🎯 MVP

**Goal**: One container that is both a connected Itential gateway and a fresh, persistent NetClaw Border with members.
**Independent Test**: Start on a clean volume, see the cluster connected and health OK, restart, and get the same Border key fingerprint.

- [X] T008 [US1] Write `deploy/itential-gateway/Dockerfile`. It:
  - uses `ARG GATEWAY5_IMAGE` (required) and `FROM ${GATEWAY5_IMAGE}`;
  - as root, adds `nodejs npm git tini supervisor bash openssh-client`;
  - copies NetClaw source to `/opt/netclaw/source`;
  - builds the n2n venv at `/opt/netclaw/venv` from `/usr/local/bin/python3.12` with the n2n and protocol requirements, using the n2n constraints;
  - installs `openclaw@${OPENCLAW_VERSION}` to `/opt/netclaw/openclaw`;
  - runs `npm ci` in `ui/netclaw-visual`;
  - creates `/opt/netclaw/gateway-services` as a git repo from `itential/gateway-services`;
  - creates `/var/lib/netclaw` owned by `itential`;
  - adds OCI labels;
  - sets `USER itential` and `ENTRYPOINT ["/sbin/tini","--","/opt/netclaw/source/deploy/itential-gateway/entrypoint.sh"]`.
- [X] T009 [US1] Write `deploy/itential-gateway/netclaw_gateway_init.py` with these subcommands:

  | Subcommand | What it does |
  |---|---|
  | `provision` | Idempotent. Creates the Border and member homes under `/var/lib/netclaw`; writes the role `.env` files per data-model.md (reusing the `setup_risk.py` key set, mode testing, loopback binds); copies model keys from `/run/netclaw-secrets/border.env`; writes the OpenClaw config (loopback gateway, token); runs offline enrollment through `scripts/lib/setup_enrollment.materialize` (loopback); generates `NETCLAW_BORDER_MCP_TOKEN`; writes `provisioned.json` |
  | `register-gateway-local` | Creates the `netclaw` gateway user, the client config, the Border MCP `mcp_servers` entry, and imports `services.yaml` plus NetBox secrets from `/run/netclaw-secrets/netbox.env` through `iagctl` client mode |
  | `health` | Exit 0 only when every supervised program runs and the Border daemon answers |
  | `version` | Prints image, NetClaw, OpenClaw and gateway versions |
  | `hud-url` | Prints the HUD URL and login steps |

- [X] T010 [US1] Write `deploy/itential-gateway/supervisord.conf` with programs `gateway` (`iagctl server`), `border-mesh`, `border-openclaw`, `border-hud`, `border-mcp` and `member-%(id)s` (rendered per member). All use `autorestart=true` and log to stdout with redaction.
- [X] T011 [US1] Write `deploy/itential-gateway/entrypoint.sh`. It runs `netclaw_gateway_init.py provision`, renders the member programs, starts `supervisord`, and runs `register-gateway-local` once the gateway is up (background, retried).
- [X] T012 [P] [US1] Write `deploy/itential-gateway/build.sh` (checks for 6 GB free Docker space, never prunes, tags `netclaw-itential-gateway:<netclaw-version>`) and `deploy/itential-gateway/compose.example.yml` (volumes, `/run/netclaw-secrets`, ports `1179` and `127.0.0.1:3000`, no site values).
- [~] T013 [P] [US1] Unit tests `tests/itential-gateway/test_init_provisioner.py`: idempotent re-run, member env loopback binds, no secret value in `provisioned.json`, refusal to adopt a pre-existing non-NetClaw-gateway home. — *deferred: provisioner covered live (restarts, upgrade) but has no unit suite yet*
- [X] T014 [US1] Live: build the image, run it against the sandbox Platform with a new cluster, verify connected and healthy, restart 5 times, and compare Border key fingerprints. Record the results in `specs/222-itential-gateway-border/verification.md`.

## Phase 4: User Story 2 — The Platform sees only the Border (P1)

**Goal**: One `netclaw-border` gateway MCP service. Member access only through the Border, with every call audited.
**Independent Test**: List the gateway MCP services and tools on the Platform, run a delegated tool, find the audit record, and confirm no member is reachable from outside.

- [X] T015 [US2] Write `mcp-servers/netclaw-border-mcp/core.py`: a daemon API client (key from `netclaw-federation/daemon-api.env`), the tools in contracts/border-mcp-tools.md, the Platform call audit record (append-only JSONL plus a GAIT commit), the envelope, error codes, and `redact()` reuse.
- [X] T016 [US2] Write `mcp-servers/netclaw-border-mcp/server.py`: FastMCP streamable-http at `/mcp` on `127.0.0.1:${NETCLAW_BORDER_MCP_PORT:-8766}`. A bearer-only ASGI gate refuses to start without a token of 32+ characters. Annotations follow the contract.
- [X] T017 [P] [US2] Write `mcp-servers/netclaw-border-mcp/README.md`: tools, environment, transport, install, and why it is not an agent MCP.
- [X] T018 [P] [US2] Tests `tests/itential-gateway/test_border_mcp.py`: 401 without a token or with a wrong one; read-only tools work; `delegate` to an unknown member returns `denied`; every call (allowed, denied, failed) writes exactly one audit record with `platform_ref`.
- [X] T019 [US2] Add the `netclaw-border-mcp` exemption to `scripts/verify-catalog-coverage.py` (operator-run, gateway-consumed service; not an agent MCP), following the `netclaw-dot-mcp` entry.
- [X] T020 [US2] Live: from the Platform, list the NetClaw gateway's MCP tools; run `border_status` and a `delegate` to the NetBox member; check the Border audit; probe member ports from the host and from a second container. Record the results in verification.md.

## Phase 5: User Story 3 — Gateway services (P2)

**Goal**: NetClaw's Python, OpenTofu and Ansible services run from the Platform with encrypted secrets.
**Independent Test**: Each service completes 3 times in a row through the Platform's `services/run`.

- [X] T021 [P] [US3] Add `itential/gateway-services/services.yaml`, `netbox-query/main.py` and `netbox-tofu/main.tf` (the proven versions, repository URL `file:///opt/netclaw/gateway-services`, no top-level secrets).
- [X] T022 [P] [US3] Add `itential/gateway-services/device-show/` (`show.yml` with the `show `-only guard, `ansible.cfg` with the `ansible.posix.json` callback and `look_for_keys = False`, `inventory.yaml` templated from params, `requirements.txt` with `ansible` and `paramiko`).
- [X] T023 [US3] Live: run the NetBox query and OpenTofu services 3 times each through the Platform on the new image's gateway. Run `netclaw-device-show` once the owner's CML testbed arrives (the owner supplies lab credentials as gateway secrets). Record the results in verification.md.

## Phase 6: User Story 4 — Full surface and federation (P2)

**Goal**: HUD URL, VS Code, Mobile and Slack as in 2.0, plus NCFED with a second Border.
**Independent Test**: Open the HUD, then peer a second container's Border and make one capability call each way.

- [X] T024 [US4] Make the HUD work inside the container: resolve the `HUD_HOST` wildcard refusal by binding the UI to the container interface address detected at start, published to host loopback. Implement `netclaw_gateway_init.py hud-url`.
- [X] T025 [US4] Live: start a second container (`NetClaw-B`, its own cluster and Risk name), peer the two Borders over NCFED on 1179, and make one capability call in each direction. Record the results in verification.md.
- [X] T026 [US4] Live: connect the VS Code extension and the Mobile app to the gateway-hosted Border, if reachable from the host. Slack is deferred by the owner (a new bot later). Record the status in verification.md. — *done for VS Code and Mobile (local builds); Slack waits on workspace admin approval*

## Phase 7: Polish & cross-cutting

- [X] T027 [P] Write `docs/NETCLAW-ON-ITENTIAL-GATEWAY.md`: architecture, build, register, run, verify, HUD access, gateway quirks (unencrypted imported secrets, bcrypt users, client mode), and limits. Generic wording only.
- [~] T028 [P] Write `workspace/skills/itential-gateway-border/SKILL.md`: how the Border uses its own gateway (status, services, MCP registration). — *deferred: the Border reaches its gateway through `netclaw-border-mcp`; no workspace skill shipped*
- [~] T029 [P] Update `README.md`, `TOOLS.md`, `SOUL.md`, and the HUD posture line (`ui/netclaw-visual/`: Itential gateway connected/disconnected), per constitution XI. — *deferred: README/TOOLS/SOUL and the HUD posture line are not updated in this release*
- [X] T030 Write `tests/itential-gateway/test_hygiene.py`: scan this feature's files for customer, tenant or partner names, Platform hostnames, client ids, PEM blocks and token patterns (FR-017, SC-006).
- [X] T031 Run `python3 scripts/reconcile-mcp.py`, `python3 scripts/verify-catalog-coverage.py`, `ruff check`, and the new tests on the 3.12 venv; read every exit code directly, never through a pipe.
- [X] T032 Write `specs/222-itential-gateway-border/verification.md` with every SC and its evidence, plus an honest list of what is deferred (Slack, Mobile reachability, CML-dependent items).

## Dependencies

- Setup → Foundational → US1 → US2. US2 needs a running Border and gateway.
- US3 needs T008 (image) and T005 (secret tool). The service files (T021 and T022) can be written in parallel with US1.
- US4 needs US1.
- Polish comes last. T030 can be written early.

## Parallel examples

- During US1: T012 and T013 alongside T009.
- Across stories: T017, T018, T021, T022, T027 and T028 touch separate files.

## Implementation strategy

1. MVP = US1 + US2: the Border lives on the gateway and the Platform sees only it.
2. Then US3 (services, with the CML part when the testbed arrives).
3. Then US4 (HUD, peer Border).
4. No push or release without owner approval. (Owner approved release as 2.1.0 on 2026-12-15.)

Legend: `[X]` done, `[~]` superseded or deferred, with the reason inline.

# Research: UniFi Network integration (spec 305)

Sources read (upstream `mechubsec/rustunifimcp`, local clone at `origin/main` b3c3161, after v0.8.0; v0.9.0 and v0.9.1 were published later on 2026-12-23 and differ from it only by #227 and the version bumps): `README.md`, `CLAUDE.md`, `CHANGELOG.md`, `guides/agent-install.md`, `docs/HOW-TO-SETUP-LXC.md`, `docs/HOW-TO-SETUP-DOCKER.md`, `docs/runbooks/controller-certificate.md`, `packaging/{systemd,lxc,examples}`, `packaging/conformance.toml`, `rustunifimcp/src/{cli,main,grant}.rs`, `rustunifimcp/src/server/mod.rs`, `rustunifimcp-core/src/{inventory,client,version}.rs`, `rustunifimcp-core/src/tools/{mod,admin,ops,changeset}.rs`. NetClaw side: all of `specs/286-proxmox-mcp/`, `scripts/{proxmox_enable.py,proxmox_approve.py,lib/external-binary.sh}`, `config/external-binaries.json`, `docs/{PROXMOX,ADDING-AN-MCP}.md`, the catalog entry for `proxmox`, spec 286 follow-up commits 91b98da2 and 53f8fd60 (PR #556), `specs/097-open-territory-triage/TRIAGE.md`, `docs/COVERAGE-ROADMAP.md`, `CONTRIBUTING.md`.

## Runtime contract of the server

| Fact | Source |
|---|---|
| 23 tools, 12 write. Read (11): `unifi_list_resources`, `unifi_get_resource`, `unifi_query_stats`, `unifi_search`, `unifi_list_sites`, `unifi_list_controllers`, `unifimcp_status`, and workflows `unifi_site_health_report`, `unifi_topology_report`, `unifi_traffic_flow_report`, `unifi_client_troubleshoot`. Write (12): `unifi_add_controller`, `unifi_device_action`, `unifi_client_action`, `unifi_backup_action`, and the change-set tools `unifi_create_change_set`, `unifi_stage_change`, `unifi_diff_change_set`, `unifi_validate_change_set`, `unifi_approve_change_set`, `unifi_apply_change_set`, `unifi_get_change_set`, `unifi_cancel_change_set`. | `rustunifimcp-core/src/tools/mod.rs` (`TOOL_NAMES`, `WRITE_TOOLS`) |
| `--tools '*'` on a token means the 11 read tools only; every write tool, including `unifi_get_change_set`, must be named. | `cli.rs` (`token add --tools`), `CLAUDE.md`, `tools/mod.rs` |
| Token CLI: `token add\|revoke\|list\|rotate\|set-scope`, flags `--tokens-file --name --devices` (controller names) `--tools --actor-type human\|agent\|unknown --sites --allow-self-approval --server-pid`. No `--actions` or `--guests`. `set-scope` (singular) takes `--yes`. The secret is printed once; a running server reloads on SIGHUP. | `cli.rs` `TokenCommand`, `main.rs` `perform_sighup_reload` |
| A token holding both `unifi_stage_change` and `unifi_approve_change_set` is refused at issuance without `--allow-self-approval` and refused at call time unless the server runs `--lab-mode`. The owner approving its own set is refused in every mode; approval needs `actor_type: human`. | `server/mod.rs` `holds_combined_two_person_control_scope`, `unifi_approve_change_set`; `CLAUDE.md`; CHANGELOG [Unreleased] |
| Lab mode (`--lab-mode`, shared `LabModeArgs`) waives approval when `unifi_stage_change` stores the set: state `approved`, `approver: null`, `approval_waiver: "lab-mode"`. No approve call. Released in v0.9.0 (#219); v0.9.1 also runs the approval checks at staging (#227). | CHANGELOG [Unreleased], `CLAUDE.md`, `cli.rs` |
| `--allow-direct-commit` gates these actions, refused otherwise: `unifi_device_action` `restart`, `adopt`, `upgrade`, `port_action` (PoE power-cycle); `unifi_client_action` `block`, `unblock`, `reconnect`. Not gated: `unifi_device_action` `locate` (self-reverting) and `unifi_backup_action` `trigger` and `list`. `restore` is never an operational action; it is a change-set mutation. | `tools/ops.rs` `requires_direct_commit` and its pinning tests; `cli.rs` |
| Change-set tool arguments: `controller` plus `change_set_id`; `unifi_approve_change_set` also takes `expected_digest` (the `plan_digest` that `unifi_get_change_set` reports) and refuses if the set moved on. `unifi_get_change_set` returns `state`, `creator`, `approver`, `approval_waiver`, `expires_at_unix`, `plan_digest`, `preview`. A draft (created, nothing staged) lives in memory only. | `tools/changeset.rs`, `server/mod.rs` |
| Stage mutations: `create`, `update`, `delete`, `restore`, `reorder` over resource kinds (network, wlan, port profile, firewall policy and zone, firewall group, port-forward, static route and others); `firewall_rule` is read-only. Apply is sequential live REST writes; terminal states `applied`, `applied_unverified`, `failed`, `partial`, `partial_rollback_failed`, `refused_stale`. The preview carries `atomic_apply: false`, `dry_run_validation: false`, `guaranteed_rollback: false`. | `tools/changeset.rs`, `server/mod.rs` `render_preview`, apply handler |
| Approval window: `--approval-timeout-secs` (default 300), counted from staging, which also bounds the pre-image age. | `cli.rs` |
| State and audit: `--state-file` (packaged unit: `/var/lib/unifimcp/changesets.json`; without it change sets are in memory only), `--tokens-file`, `--audit-hmac-key-file` (the binary generates the key on first run), `--audit-format json`, `--audit-log-file`, `--audit-journald`. State file must be 0600; the coordinator refuses group- or world-readable files. | `cli.rs`, `packaging/systemd/rustunifimcp.service`, `CLAUDE.md` |
| Inventory `controllers.json`: `{"version":1,"devices":{"<name>":{"endpoint":"https://…","site":"default","api_key_file"\|"api_key_env","ca_pem_path"?,"allow_private_api"?,"allow_cloud"?}}}`; mode 0600, regular file, owned by the service user; `deny_unknown_fields` (an inline key is a parse error); endpoint must be `https://`; controllers are addressed by their key in `devices`. Reloaded on SIGHUP (inventory, clients, tokens, audit file). | `inventory.rs`, `packaging/examples/controllers.example.json`, `main.rs` |
| TLS to the controller cannot be disabled; a private CA goes in `ca_pem_path` and the certificate's names must match the address used. | `inventory.rs`, `docs/runbooks/controller-certificate.md` |
| API surfaces: `Supported` (always), `PrivateV1`/`PrivateV2` (need `allow_private_api: true`; default false), `Cloud` (unimplemented). Firewall-policy writes use PrivateV2, network writes PrivateV1; the workflows join private `stat/*` records. | `client.rs`, `lib.rs`, design spec 2026-07-24 |
| Site scoping: `--sites` restricts only the three operational tools (`unifi_device_action`, `unifi_client_action`, `unifi_backup_action`); a token with a site grant must name `site`. Change-set tools are scoped by controller only. | `grant.rs`, `server/mod.rs` `authorize_write_site` (3 call sites) |
| `unifi_add_controller` always returns an error telling the operator to hand-edit `controllers.json` and SIGHUP. | `tools/admin.rs` |
| `unifimcp_status` reports `server_version`, `lab_mode`, `tool_count`, `write_tool_count` and per-controller reachability with `controller_version`. | `tools/admin.rs` |
| Loopback HTTP needs neither TLS nor `--allow-insecure-bind` nor `--allowed-origin`; those apply to non-loopback binds. Default port 30033, path `/mcp`, unauthenticated `/healthz` and `/readyz`. | `guides/agent-install.md` section 6, `docs/HOW-TO-SETUP-LXC.md` |
| Release assets: `rustunifimcp_<ver>_amd64.tar.gz`, `.sha256`, `.cosign.bundle`; one top-level directory `rustunifimcp_<ver>_amd64/` holding `rustunifimcp`, `BUILD-INFO`, `packaging/{systemd/{rustunifimcp.service,rustunifimcp.sysusers,rustunifimcp.tmpfiles},examples/controllers.example.json,lxc/install.sh}`. Signed by the mecmcp reusable workflow, trigger `release`. | `guides/agent-install.md`, `docs/HOW-TO-SETUP-LXC.md`, `release` listing for v0.8.0 |
| The shipped unit is a template (`@UNIFIMCP_BIND_HOST@` and friends), binds `0.0.0.0:30033` with TLS, and has `IPAddressDeny=any` with RFC 1918 allows. `install.sh` needs Debian 13 and root. | `packaging/systemd/rustunifimcp.service`, `docs/HOW-TO-SETUP-LXC.md` |
| Minimum controller: UniFi Network 10.5.67 / UniFi OS Server 5.1.37. | `README.md` |

Corrections to the brief that drove this draft: the gated direct-commit set is seven actions, not four (`adopt`, `upgrade` and `port_action` are also gated); `token` has no `--actions` or `--guests`, so there is no read, low, destructive tier.

## Decisions

### D1. Pin v0.9.1; same signature identity; no helper change (reused)
- **Decision**: add `unifi` to `config/external-binaries.json`: repo `mechubsec/rustunifimcp`, version `0.9.1`, `assetTemplate` `rustunifimcp_{version}_amd64.tar.gz`, `binaryMember` `rustunifimcp_{version}_amd64/rustunifimcp`, `minWriteVersion` `0.9.1`, `sha256` `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd` (tarball verified by hand 2026-12-23: published `.sha256` OK, cosign bundle verified against the mecmcp reusable-workflow identity with repository `mechubsec/rustunifimcp` and ref `refs/tags/v0.9.1`, binary matches `BUILD-INFO`), the same issuer and mecmcp reusable-workflow identity regexp as `proxmox`.
- **Rationale**: upstream states the tarball is signed by `mechubsec/mecmcp`'s reusable workflow (spec 286 D1), so the existing helper verifies it unchanged. The repo-pinned sha256 stays the trust anchor.
- **Alternatives**: extend the helper to pass `--certificate-github-workflow-repository`, `-trigger release` and `-ref refs/tags/<tag>` as upstream's guide does (stricter, but a helper change that 286's tests cover; offered as an open question, not assumed).

### D2. Service form: user unit for read-only and lab, system unit for two-person (carried, with a changed rendering)
- **Decision**: as 286 D4. User form: `netclaw-unifi-mcp.service` under `systemd --user`, files in `<runtime-home>/unifi/` (`bin/<version>/` plus `current`, `controllers.json`, `secrets/<name>.key`, `ca.pem`, `tokens.json`, `changesets.json`, `audit.jsonl`, `audit-hmac.key`, all 0600/0700). System form (two-person only): `rustunifimcp.service` as user `unifimcp`, root-owned `/usr/local/bin/rustunifimcp`, `/etc/unifimcp/{controllers.json,api.key}`, `/var/lib/unifimcp/{tokens.json,changesets.json,audit.jsonl,audit-hmac.key}`, sysusers and tmpfiles from the verified tarball's `packaging/`.
- **Changed**: 286 installed upstream's unit plus a drop-in. The UniFi unit is a template with placeholders and TLS flags, and upstream warns that the raw template must never be installed. NetClaw therefore renders a complete unit: the tarball's hardening block copied verbatim, `ExecStart` replaced with NetClaw's loopback flags, no placeholder surviving (`systemctl cat | grep -c '@[A-Z_]*@'` must print 0). A test pins that every non-`ExecStart` line equals the tarball's.
- **Not used**: `packaging/lxc/install.sh` (needs Debian 13, root and `apt-get`; the verified binary and tarball packaging are used directly, as 286 did); Docker.
- **Rationale**: two-person is only real if the agent's OS account cannot read or edit the token store or state, replace the binary, signal the service or read the controller key (286 D4). Read-only and lab keep rootless user units.
- **Note**: the shipped `IPAddressAllow` covers loopback, link-local and RFC 1918 only. A controller outside those ranges is unreachable under the system unit, and `IPAddress*` is not enforced in a user manager or an unprivileged LXC (286 T049). The docs say so; `diagnose --live` reports the unreachable controller.

### D3. Migration to the system form starts clean (carried from 286 T056 / PR #556)
- **Decision**: `migrate-system` carries only `audit.jsonl`. It creates a fresh `tokens.json` with a new agent token written to `.env` (`UNIFI_MCP_TOKEN`), starts `changesets.json` empty, renders `/etc/unifimcp` from `.env`, blanks `UNIFI_API_KEY` in `.env`, and prints: restart the gateway (it still sends the old bearer), re-plan open changes, mint approver tokens. `migrate-user` is the reverse and refuses two-person.
- **Rationale**: in lab mode the agent's account can write the user-unit token store, so a planted `--actor-type human` token could approve the agent's own plans once two-person is on. Open change sets could likewise be forged (`changesets.json` is the approval record). The bearer changes, hence the gateway restart (53f8fd60).
- **Verification item**: confirm the server appends to a carried audit log under a freshly generated `audit-hmac.key`; if verification chains the HMAC, archive the old log under its own name and start a fresh one (see Open questions).

### D4. Modes are two variables, enforced twice (carried; token model differs)
- **Decision**: `UNIFI_WRITE_MODE=read-only|lab|two-person` (default `read-only`; `lab` is the value to set when enabling writes) and `UNIFI_ALLOW_DIRECT_COMMIT` (default false). The unit gets `--lab-mode` only for `lab` and `--allow-direct-commit` only when the flag is true; there is no protection-override flag to forbid, and no code path emits `--allow-self-approval`.
- **Agent token** (name `netclaw-agent`, `--actor-type agent`, `--devices` the configured controllers):

  | Mode | Tools |
  |---|---|
  | read-only | `*` (the 11 read tools) |
  | lab, two-person | `*` plus `unifi_create_change_set`, `unifi_stage_change`, `unifi_diff_change_set`, `unifi_validate_change_set`, `unifi_apply_change_set`, `unifi_get_change_set`, `unifi_cancel_change_set` |
  | either, direct-commit on | above plus `unifi_device_action`, `unifi_client_action`, `unifi_backup_action` |

  Never `unifi_approve_change_set` or `unifi_add_controller`. Because the agent token has no approve tool, stage plus approve never combine and `--allow-self-approval` is never needed (the combined-token rule is satisfied by construction).
- **Changed from 286**: no `--actions read,low,destructive` tier and no guest selector; the analogous optional narrowing is `UNIFI_AGENT_SITES` (token `--sites`), which restricts the three operational tools only. Change sets are scoped by controller. Scope changes use `token set-scope --yes` plus SIGHUP.
- **Direct tools behind one flag**: the server gates seven actions; `locate` and backup `trigger`/`list` are not gated. As in 286 D5, NetClaw keeps all three operational tools behind the flag so one switch has one meaning (owner confirmation requested, see Open questions). With the flag off `locate` is therefore unavailable.
- **Rationale**: a server flag and a token scope are independent controls, so one mistake leaves the other (SC-003).

### D5. Version gates
- **Decision**: writes need server >= 0.9.1 (lab-mode waiver at stage with the approval checks run there; 0.8.0 lab mode differs and 0.9.0 skips those checks) and controller >= 10.5.67. The server gate is checked at `configure`, at `start` and in `diagnose` (`rustunifimcp --version` and `serverInfo`). The controller gate uses `unifimcp_status`'s `controller_version` in `diagnose --live`. `diagnose` also fails if `unifimcp_status.lab_mode` disagrees with `UNIFI_WRITE_MODE` (a two-person install reporting `true` has silently lost its approval gate; upstream `CLAUDE.md` calls this the central trap).

### D6. Approve helper: one change-set kind, digest-bound
- **Decision**: `scripts/unifi-approve.sh <controller> <change_set_id>` wraps `scripts/unifi_approve.py` (stdlib), cloned in shape from `proxmox_approve.py`. Flow: initialize, `unifi_get_change_set` (print id, controller, creator, state, `expires_at_unix`, `plan_digest`, then the stored preview verbatim with control characters escaped), typed confirmation on `/dev/tty`, `unifi_approve_change_set` with `expected_digest` set to the digest just printed. The token comes from a hidden prompt or `--token-stdin` only.
- **Changed from 286**: one tool pair instead of three kinds; the approval is bound to the digest the human read, which 286's tools did not expose.
- **Approver token**: `--actor-type human`, tools exactly `unifi_get_change_set,unifi_approve_change_set`, no staging tool (a combined token is refused), minted by the operator with sudo (`sudo -u unifimcp /usr/local/bin/rustunifimcp token add …`). Exit codes as 286.

### D7. Registration and Hermes (carried)
- **Decision**: `config/openclaw.json` `"unifi-mcp": {"url": "http://127.0.0.1:${UNIFI_MCP_PORT}/mcp", "headers": {"Authorization": "Bearer ${UNIFI_MCP_TOKEN}"}}`; `config/mcp-env-defaults.json` `UNIFI_MCP_PORT` `30033` (the server's own default, free in NetClaw; Proxmox uses 30031). `scripts/openclaw-to-hermes-mcp.py` already expands this shape and emits `enabled: false` while the token is empty. The Hermes consequence (expanded bearer in `~/.hermes/config.yaml`) is documented as for 286.

### D8. Catalog and installer surfaces (carried)
- **Decision**: id `unifi`, category `Labs & Simulation` as for `proxmox` (the maintainer may prefer another, open question 1), platforms `["wsl2"]` with a `platformReason` naming Linux x86_64 (no new platform value), `installer.mode: scoped`, effects `runtime-home` and `download`, adapter `isolated-shell`, server `unifi-mcp`, skill `unifi-ops`, no profile membership. Same touch list as 286 D10 (`catalog.json`, regenerated `catalog.sh`, `install-steps.sh`, `plan-steps.sh`, `install.sh` verify case, `effects.json`, `installer-access.json`, `mcp-env-defaults.json`, HUD, baseline fixture, the two enumerating unit tests). `verify-catalog-coverage.py` resolves `unifi-mcp` to `unifi` by suffix.

### D9. Enable script: copy the shape, do not factor yet
- **Decision**: `scripts/unifi-enable.sh` plus `scripts/unifi_enable.py`, same verbs and exit codes as `proxmox-enable.sh` (`enable disable configure start stop restart status diagnose [--live] migrate-system migrate-user remove [--purge]`, exit codes 0, 2, 3, 4, 5, 6). Written beside `proxmox_enable.py`, reusing its structure and, where trivially identical, its helper functions by copy.
- **Rationale**: two servers do not justify a new shared module and a refactor of merged, live-tested 286 code in a spec whose purpose is a second integration; reconsider at the third (maintainer decision, see Open questions).
- **Alternatives**: factor `proxmox_enable.py` into a `external_service.py` base first (cleaner, but touches 286's tested surface and enlarges this change).

### D10. Direct-commit and write semantics stated honestly
UniFi has no candidate, no commit and no dry run. The skill and docs state that apply is sequential live writes, `partial` is a reachable outcome, rollback is best-effort and may fail (`partial_rollback_failed`), and that the server's `validate` is client-side only. Principle VIII is read as in 286 D11: on a failed or partial result NetClaw reports from a fresh read and plans a rollback change set through the same lifecycle; it never calls a direct tool to undo.

### D11. Controller credential and TLS
`UNIFI_API_KEY` (private) is rendered to `secrets/<name>.key` (0600) and referenced by `api_key_file`; `api_key_env` is not used. `UNIFI_CA_PATH` is copied into the home when set. `UNIFI_ALLOW_PRIVATE_API` defaults to false (upstream default; supported API only). The docs list which tools and writes need it so the operator opts in knowingly. `allow_cloud` is never set.

### D12. Tests
New offline suite `tests/unifi/run-tests.sh` (stdlib `unittest`, no network), declared in `tests/contract-suites.json` with an opt-in `live` block, following `tests/proxmox/`. Reused: the fake cosign, synthetic tarball builder and stand-in HTTP MCP server in `tests/proxmox/common.py` (imported, not copied, unless the maintainer prefers a shared `tests/common`). Coverage: pin refusal when sha256 is empty, platform refusal, mode to flags and token scopes (never `--allow-self-approval`, never approve or add_controller in the agent token), version gates, rendered inventory and unit (no placeholder, hardening lines equal the tarball's), migrate-system carries only the audit log and mints a fresh token, approve helper flow and token hygiene, registration and Hermes rendering, docs and Principle XI presence.

## 286 decisions: kept or changed

| 286 decision | Here |
|---|---|
| Loopback HTTP always | Kept |
| Lab default, two-person opt-in, system unit and sudo migration | Kept; unit rendered whole instead of unit plus drop-in (D2) |
| Fresh token store on migration (T056) | Kept from the start (D3) |
| One direct-commit switch | Kept; gated set is seven actions; ungated tools still behind the flag (D4) |
| Signed tarball, sha256 plus cosign via the shared helper | Kept, no helper change (D1) |
| `proxmox-enable.sh` Option A | Kept as `unifi-enable.sh` (D9) |
| Catalog mirrors `junos` | Kept (D8) |
| Version gate 1.1.0 | 0.9.1 plus a controller gate (D5) |
| Protected guests and `PROXMOX_AGENT_GUESTS` | Dropped: UniFi has no protected tag; optional `UNIFI_AGENT_SITES` narrows operational tools only |
| `--actions` tiers | Dropped: tool-name scopes only |
| Three approve kinds | One kind, digest-bound (D6) |

## Open questions

For the maintainer or the owner (nothing here blocks the draft):

1. Category and catalog `order` for `unifi` (`Labs & Simulation` fits Proxmox, not a production access-network controller).
2. Should the helper's cosign check gain the stricter repository, trigger and ref flags upstream's guide uses (affects 286's tests)?
3. Should `unifi_backup_action` and `locate` stay behind the direct-commit flag (D4) or be available in lab mode?
4. `UNIFI_ALLOW_PRIVATE_API` default: false (supported API only, upstream default, fewer features) or true (workflows and firewall-policy writes work out of the box)?
5. Default `UNIFI_APPROVAL_TIMEOUT_SECS` for two-person: keep upstream's 300 or raise it (a human review inside 5 minutes is tight; the window also bounds pre-image age).
6. Factor the shared enable-script code now or at the third external server (D9)?
7. To verify on the pinned release: audit log with a fresh HMAC key (D3); the user-unit directive set (reuse 286 T049's result as the starting point); loopback HTTP without `--allow-insecure-bind` on the real binary.

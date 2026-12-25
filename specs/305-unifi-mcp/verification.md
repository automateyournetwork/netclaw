# Verification: UniFi Network integration (spec 305)

All commands and results below were recorded by actually running them. Private addresses, hostnames and secrets
are left out.

## Pin (T004)

| Version | sha256 | Release |
|---|---|---|
| 0.9.1 (pinned) | `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd` | https://github.com/mechubsec/rustunifimcp/releases/tag/v0.9.1 |

Checked by hand on 2026-12-24 before it was committed:
- `sha256sum -c rustunifimcp_0.9.1_amd64.tar.gz.sha256`: OK.
- `cosign verify-blob --bundle rustunifimcp_0.9.1_amd64.tar.gz.cosign.bundle --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity-regexp '^https://github\.com/mechubsec/mecmcp/\.github/workflows/reusable-sign-release-tarball\.yml@[0-9a-f]{40}$' --certificate-github-workflow-repository mechubsec/rustunifimcp --certificate-github-workflow-ref refs/tags/v0.9.1 rustunifimcp_0.9.1_amd64.tar.gz`: Verified OK. The two `--certificate-github-workflow-*` flags are the stricter check proposed as a follow-up to spec 286's helper; the helper itself does not pass them yet.
- The extracted `rustunifimcp` hashes to `288004b38eb4c0f6aedae2e7b5d7d1b3e62847a55e2c8186d40a159ff1a401cc`, equal to `binary_sha256` in `BUILD-INFO`.

## Live read-only (T020)

Run on 2026-12-24 on the disposable NetClaw test VM (Ubuntu 26.04, Hermes runtime), upgraded 2.13.0 to 2.19.0 and
switched to this branch. Controller: a freshly installed UniFi OS Server 5.1.42 whose Network app reported 10.6.109,
no adopted devices, private API off (the read-only default). Its self-signed certificate names only `unifi.local`, so
the test VM maps that name to the controller in `/etc/hosts` and pins the certificate through `UNIFI_CA_PATH`.

| Step | Command | Result |
|---|---|---|
| Install | `./scripts/install.sh --runtime hermes --add "unifi"` | unifi step ok in 15 s: `Verified OK` (cosign), `installed unifi 0.9.1`, no BUILD-INFO warning. Installer exit 1 from the known Hermes gaps in #559 (no merge into an existing `mcp_servers` block; readiness needs Hermes's python) |
| Configure | `UNIFI_ENDPOINT`, `UNIFI_CONTROLLER_NAME`, `UNIFI_CA_PATH`, `UNIFI_API_KEY` in `.env`, then `./scripts/unifi-enable.sh configure` and `start` | `configured read-only UniFi MCP on 127.0.0.1:30033`, unit active |
| Diagnose | `./scripts/unifi-enable.sh diagnose --live` | exit 0: `live: 0.9.1 answered, 13 tools`, `controller lab-test 10.6.109 reachable`. 8 s after `configure` began |
| Registration | `unifi-mcp` merged into Hermes `config.yaml` by hand (#559); `installer-readiness.py --components unifi` with Hermes's python; `hermes mcp test unifi-mcp` | readiness ok, registration verified; Hermes connected in 154 ms and discovered the 13 tools |

Read tools, called as the agent token over loopback:

| Tool | Result |
|---|---|
| `unifimcp_status` | `server_version 0.9.1`, `lab_mode false`, one controller, reachable, `10.6.109` |
| `unifi_list_sites` | one site, `default` |
| `unifi_list_resources` kind `device` / `station` | `[]` / `[]` (no adopted devices or clients) |
| `unifi_list_resources` kind `network` | refused: needs `allow_private_api`, as the skill documents |
| `unifi_site_health_report`, `unifi_topology_report` | `partial: true`, `omitted` names the private API; no invented data |

Every call returned in under 0.1 s. The server log at start states that direct-commit tools are disabled.

Broken key: the controller key file was overwritten, the unit restarted. `diagnose --live` exited 5 with
`HALT: controller lab-test is not reachable from the server`; `unifi_list_sites` returned the controller's 401 as an
error, not data. Restoring the key returned `diagnose ok`. The halt message now also names a rejected key, and the
installer's next step now says `enable` (it said `configure`, which does not start the server); both fixed in 787292f6.

Agent turn: `hermes chat -Q -q "list my UniFi sites"` with the VM's local model (`qwen4-35b`, about 25k prompt
tokens with 354 tools registered). The agent read the `unifi-ops` skill, found the tools with `tool_search`, called
`unifimcp_status` then `unifi_list_sites`, and answered correctly: controller `lab-test`, Network 10.6.109,
reachable, one site `Default` with its id. 446 s, 6 model calls; the first three (cold prompt cache) took 73 to 181 s
each, the last three 4 to 7 s. Both tool calls took under 0.1 s. A first attempt at "UniFi status" was cut off by a
600 s timeout during its fourth model call, after `unifimcp_status` had already returned. Rerun without a timeout
("UniFi status: which controllers are configured, are they reachable, and what versions?"): 536 s, tools
`unifimcp_status` and `unifi_list_controllers`, answered correctly (one controller, reachable, 10.6.109, above the
10.5.67 minimum) and noted unprompted that the private API is off, so some reports come back omitted.

SC-001: install 15 s, configure to `diagnose ok` 8 s, first correct live answer 446 s; about 7.8 minutes of
machine time, under the 10-minute target. Not counted: creating the controller API key in the UniFi UI, and the
manual Hermes registration merge that #559 needs (an OpenClaw install does not). The time is dominated by the local
model's cold prompt; the integration's own steps take under 30 s.

Not covered by this run: real devices and clients (the controller has none adopted), and the bad-key halt through a
full agent turn (checked with `diagnose` and a direct tool call).

## Live lab mode (T026)

Same VM and controller as T020, branch at e856fe63. `UNIFI_WRITE_MODE=lab`, `configure`: the unit gained
`--lab-mode`; `diagnose --live` ok with 20 tools and `unifimcp_status.lab_mode` true; `status` shows private API on
and a 900 s window. The agent token in the store holds 20 tools, no `unifi_approve_change_set`, no
`unifi_add_controller`, no self-approval and no site grant.

Lifecycle, called as the agent token over loopback, on a harmless object (a firewall address group `netclaw-t026`
holding a documentation-range address, RFC 5737):

| Step | Result |
|---|---|
| `unifi_create_change_set` | `draft`, held in memory until staged |
| `unifi_stage_change` (one create) | `approved`, `approval_waiver: "lab-mode"`, `expires_at_unix` 900 s out; no approve call |
| `unifi_diff_change_set` | `before: null`, `after` the group |
| `unifi_validate_change_set` | `valid: true`, "client-side only" |
| `unifi_get_change_set` | `approver: null`, `approval_waiver: "lab_mode"`, `plan_digest`, `expected_preimage_fingerprint`; stored `preview` carries `atomic_apply: false`, `guaranteed_rollback: false` |
| `unifi_apply_change_set` | `applied`, 1 succeeded, 0 failed |
| fresh `unifi_list_resources` kind `firewall_group` | the group with the staged member |

Stale plan: a second set staged an update, then the same group was changed directly through the controller's
Integration API (HTTP 200). Apply returned `refused_stale`, `never_attempted: 1`; a fresh read showed the out-of-band
value, untouched.

Expiry: with `UNIFI_APPROVAL_TIMEOUT_SECS=60` (unit and running process both showed `--approval-timeout-secs 60`), a
set staged and applied 75 s later was refused: "apply refused: the approval window closed at …; nothing was
written". The set's state became `failed`, not `expired`. The window was put back to 900 and `diagnose` passed.

Combined token: `rustunifimcp token add --tools unifi_stage_change,unifi_approve_change_set` without
`--allow-self-approval` exits 1 ("refusing to grant a token both …") and writes nothing. NetClaw lists
`--allow-self-approval` only among the forbidden flags and never passes it.

Upstream observations: `unifi_stage_change` spells the waiver `lab-mode` and `unifi_get_change_set` spells it
`lab_mode`; an expired apply leaves the set `failed`. The skill now matches what the server returns (e856fe63).

Agent-driven change (SC-004), stopped by the operator after 45 minutes: `hermes chat -q` asked NetClaw to set the
group's only member, following `unifi-ops` with a GAIT record and pre-approving the apply. With the VM's local model
each step took 3 to 4 minutes, so the run was stopped before apply. What it did, from the server audit and the
session store:

- GAIT `gait_branch`, `gait_checkout`, then a baseline `gait_record_turn` (commit recorded). `gait_pin` failed twice
  with `GaitRepo.pin_commit() got an unexpected keyword argument 'last'`: a mismatch between the GAIT MCP server and
  the installed `gait` library, not part of this spec.
- Observe: `unifi_list_controllers`, `unifimcp_status`, `unifi_list_sites`, `unifi_list_resources`,
  `unifi_get_resource`.
- `unifi_create_change_set`, then `unifi_stage_change` refused because the body carried `_id` ("not writable for
  kind 'firewall_group'; allowed fields are: name, group_type, group_members"); the agent dropped it and the second
  stage was `approved` with the lab waiver.
- Stopped before diff and apply. The staged set was then cancelled (`cancelled`), and a fresh read showed the group
  unchanged.

SC-004 is therefore met for the lifecycle by the direct run above, and for the agent only up to staging: the agent
followed observe, baseline, create and stage as the skill says, but no agent apply was observed. With this model the
stage-to-apply part (about five more model calls) would also run close to the 900 s window.

## Live two-person (T033)

Same VM, branch at 3ea666b8, from lab mode with `UNIFI_WRITE_MODE=two-person`.

- `migrate-system` first stopped before any privileged step: Ubuntu 26.04 ships sudo-rs, whose `sudo -v` asks for a
  password even under NOPASSWD. Fixed in 3ea666b8 (`sudo -n true` first). It then migrated: `rustunifimcp.service`
  active as `unifimcp`, the user unit gone, `UNIFI_API_KEY` empty in `.env`, messages to restart the gateway and
  re-plan printed. Its closing `diagnose` failed on one finding, "this user has passwordless sudo": the VM's
  cloud-init sudoers file granted NOPASSWD despite its own comment, so that grant was removed. `diagnose --live` then
  passed: `diagnose ok (system unit, two-person)`, 20 tools, controller reachable.
- As the agent's account, without sudo: `/var/lib/unifimcp/tokens.json`, `changesets.json`, `audit-hmac.key` and the
  controller key under `/etc/unifimcp/secrets/` are unreadable; `/var/lib/unifimcp` is `0700 unifimcp`;
  `/usr/local/bin/rustunifimcp` is `root:root 0755` and not writable.
- The operator minted `approver-mharman` (`--actor-type human`, tools `unifi_get_change_set,unifi_approve_change_set`)
  in their own terminal; the token never passed through NetClaw or this session.
- The agent staged an update: `planned`, `approval_waiver: null`. The agent calling `unifi_approve_change_set` got
  HTTP 403 (not in its token). Apply before approval: "change set is Planned, not Approved; it cannot be claimed for
  apply".
- The operator ran `scripts/unifi-approve.sh lab-test <id>`: preview shown, typed confirmation, receipt
  `state=approved`. `unifi_get_change_set` then showed `approver: approver-mharman`. The agent applied: `applied`,
  1 succeeded, 0 failed; a fresh read showed the new member.
- Gateway restart: the Hermes CLI reads `.env` on each run and this VM runs no gateway process, so the "restart the
  gateway" step had nothing to restart here; with a long-running gateway it is needed for the new `UNIFI_MCP_TOKEN`.

## Live install, upgrade and remove (T036)

On the test VM in throwaway runtime homes (the installed system form was not touched), with the spec 286 helper
unchanged and real downloads from the GitHub releases:

| Case | Pin change | Result |
|---|---|---|
| tarball not what was pinned | `sha256` set to zeros | exit 3, "tarball sha256 does not match the pin", nothing under `unifi/bin` |
| bundle from another signer | `identityRegexp` set to another repository | exit 3, cosign "no matching CertificateIdentity found", "cosign signature verification failed", nothing installed |
| unmodified pin | none | `Verified OK`, `installed unifi 0.9.1` |

Modified tarball bytes and a modified bundle are covered offline (`tests/unifi/test_helper.py`: tarball and published
sha mismatches, cosign failure, unsafe members); live, the same two abort paths were driven through the pin, since the
download URL is built from the pinned repository.

Upgrade between two real signed releases: a temporary pin for 0.9.0 (sha256 from its published `.sha256`) installed
`rustunifimcp 0.9.0`; `extbin_upgrade unifi` with the shipped pin printed `upgraded unifi 0.9.0 -> 0.9.1`, `current`
then ran 0.9.1, the 0.9.0 directory was pruned, and a `changesets.json` in the runtime home was left as it was.
`extbin_remove unifi` printed `removed unifi`, deleted the binary and kept `changesets.json`.

## Carried audit log under a fresh HMAC key (T041)

The 0.9.1 help describes `--audit-hmac-key-file` only as the key for `=hmac` redaction of audit fields; nothing chains
or signs the log with it, so a fresh key at `migrate-system` cannot invalidate a carried log (at most, HMAC
pseudonyms differ before and after). Live, read as root on the test VM: `/var/lib/unifimcp/audit.jsonl` held 100
rows in time order from the first user-unit start (T020) to the last two-person call; after the system service
started under the fresh key it appended to the carried file, including `netclaw-agent` `unifi_approve_change_set`
`denied` and `approver-mharman` `unifi_approve_change_set` `ok`. No archive step is needed, so `migrate-system`
keeps carrying the log as it is.

## Loopback HTTP bind (T043)

On the test VM under the two-person system unit: `ss -ltn` shows the server listening only on `127.0.0.1:30033`; the
running process's arguments carry `--transport`, `--host` and `--port` and none of `--allow-insecure-bind`,
`--tls-cert`, `--tls-key`, `--allowed-host` or `--allowed-origin`, and neither does the rendered unit. A POST to the
loopback endpoint without a bearer is answered 401; the VM's LAN address refuses the connection. The pinned release
therefore serves plain HTTP on loopback without `--allow-insecure-bind`.
- Lapse: a set staged as the agent and left unapproved past the 900 s window reported `state: expired`; apply was
  refused ("change set is Expired, not Approved; it cannot be claimed for apply") and a fresh read showed the group
  unchanged. (In lab, where staging already approved the set, an apply after the window is refused with "the approval
  window closed" and the set becomes `failed`.) The idle MCP session itself had also expired by then (HTTP 404); a new
  session was needed, which the runtime's client does on its own.

## User-unit sandbox (T042)

On the test VM (Ubuntu 26.04, `systemd --user`), each hardening directive of the 0.9.1 unit was tried alone in a
transient user unit running the real binary, then the passing ones together with the full server command line.

- Refuse to start (exit 218): `PrivateDevices=yes`, `CapabilityBoundingSet=`, `ProtectKernelModules=yes`,
  `ProtectKernelLogs=yes`, `ProtectClock=yes`.
- Start but are not enforced, because they need a mount namespace the user manager cannot create here:
  `ProtectSystem=strict` (a write outside `ReadWritePaths` succeeded), `PrivateTmp=yes` (the host's `/tmp` was
  visible), `ProtectProc=invisible` and `ProcSubset=pid` (every PID and `/proc/sys` visible), and `IPAddress*`
  (286 T049). `ProtectHostname` and `ProtectKernelTunables` only refuse what an ordinary user cannot do anyway.
- Enforced: the seccomp-based set. Under `NoNewPrivileges=yes`, `SystemCallFilter=~@privileged …` blocked `chroot`
  (EPERM), `RestrictAddressFamilies` refused a netlink socket (EAFNOSUPPORT) and `MemoryDenyWriteExecute` refused a
  writable and executable mapping (EACCES).
- With the enforced set plus the candidates, the real server started, answered `unifimcp_status` and wrote its token
  store, state and audit log.

The user unit now adds `SystemCallFilter=~@privileged @obsolete @mount @swap @reboot @module` and
`SystemCallArchitectures=native` to its seccomp set; `PrivateTmp=yes` stays for parity with spec 286 and for hosts that
allow unprivileged user namespaces; the rest are left out. `docs/UNIFI.md` section 2 says so.

## Tool counts (T040)

`tools/list` as the agent token on the pinned 0.9.1: **13** in read-only (T020), **20** in lab (T026) and **20** in
two-person (T033) and **21** with direct-commit on (T039, measured in two-person; lab adds the same one tool). The
catalog `estimate` is 13 (`measured`, the read-only default) and the HUD `toolEstimate` is 13, as spec 286 did for
Proxmox.

## Live direct-commit (T039)

On the test VM in two-person (system unit), with the agent token over loopback:

| Step | Result |
|---|---|
| Flag off: `unifi_device_action` `restart`, `adopt`, `upgrade`, `port_action` | all refused by the server gate: "direct-commit tools are disabled on this server; pass --allow-direct-commit to enable them, or route this operation through a change set for independent approval" (`adopt` and `upgrade` first need `expected_model` and `firmware_version`) |
| Flag off: `unifi_client_action` `block`, `unblock`, `reconnect` | HTTP 403 `insufficient_scope`: the tool is not in the 20-tool token |
| Flag off: `locate`, backup `list` | not gated: `locate` reached the controller (`api.err.UnknownDevice`, no adopted device), `list` answered `"backups": []` |
| Flag on: `UNIFI_ALLOW_DIRECT_COMMIT=true`, `configure` | `direct-commit: on`; the system unit's ExecStart carries `--allow-direct-commit`, no `--lab-mode`; `diagnose --live` 21 tools, controller reachable (its only failure was the temporary NOPASSWD rule needed to run `configure`, as designed) |
| Flag on: `restart` and `reconnect` on documentation MACs | passed the gate to the controller (`api.err.UnknownDevice`, `api.err.UnknownStation`); both audited with `result: error` and `metadata: direct_commit_allowed=true`. `block` and `unblock` were not sent: blocking an unknown MAC can leave a user entry |
| Revert | flag removed, `configure`, sudo rule deleted (`sudo -n` fails again); `diagnose --live` ok at 20 tools; flag-off refusals re-checked |

**Untestable here:** reconnecting a real disposable client and verifying it. The lab controller has no adopted device
and no client, and none was adopted for this spec (operator's decision, 2026-12-25). What is proven live is the gate
in both directions, the token scope, the unit flag and the audit field. GAIT: turn `16e224ea` on
`spec305-implementation-2026-12-25`.

## Principle XI checklist (T045)

| Artifact | Status |
|---|---|
| `README.md` | Done: integrations-table row 156 "UniFi Network", the `unifi-ops` skills-table row, counts 269 skills / 199 MCP integrations (142 registered + 57 external). Not in the architecture diagram, as with Proxmox (spec 286) |
| `scripts/lib/catalog.sh` | Done: generated `unifi` entry (Fabric & Orchestration). Not in a curated profile: it needs a controller and a key, like Proxmox |
| `scripts/lib/install-steps.sh` | Done: `component_install_unifi()` |
| `scripts/verify-catalog-coverage.py` | Passes (exit 0) |
| `ui/netclaw-visual/` | Done: HUD node `unifi` (Network Platforms, `toolEstimate` 13) |
| `SOUL.md`, `SOUL-SKILLS.md` | Done: MCP and skill counts, `unifi-ops` entry |
| `workspace/skills/unifi-ops/SKILL.md` | Done: read-only, lab and two-person flows |
| `.env.example` | Done: every `UNIFI_*` variable, no values |
| `TOOLS.md` | Done |
| `config/openclaw.json` | Done: `mcpServers.unifi-mcp`; `UNIFI_MCP_PORT` in `config/mcp-env-defaults.json` |
| Other configuration | `config/external-binaries.json` pin, `config/components/catalog.json`, `tests/contract-suites.json` suite `unifi`, `docs/UNIFI.md` |
| `mcp-servers/<name>/README.md` | Not applicable: the server is external (`mechubsec/rustunifimcp`, installed as a pinned signed binary); nothing is vendored into `mcp-servers/`. Stated in the PR |

## CONTRIBUTING verification (T047)

Run on 2026-12-25 at 2f24faf5 on the development workstation:

| Command | Exit | Result |
|---|---|---|
| `python3 scripts/verify-spec-artifacts.py` | 1 | Only `306-community-security-hardening: missing plan.md` and `missing research.md`, upstream's spec 306; identical on upstream main |
| `python3 scripts/reconcile-mcp.py` | 1 | Every surface passes except `startup`: 29 servers with a missing Python module on this workstation (`fastmcp`, `dotenv`, …), none of them `unifi-mcp`; upstream main reports the same 29. Each surface run alone (`catalog`, `dependencies`, `docs`, `meraki-ids`, `packages`, `portability`, `skill-limits`) exits 0 |
| `python3 scripts/verify-catalog-coverage.py` | 0 | PASS |
| `python3 scripts/run-contract-tests.py --suite unifi` | 0 | offline contracts passed; live block `NEEDS_LIVE_CREDENTIALS` (`UNIFI_MCP_LIVE`), run by hand on the test VM above |
| `python3 scripts/run-contract-tests.py --suite proxmox` | 0 | offline contracts passed (spec 286's suite, shared stand-in) |

Also: `verify-inventory-counts.py` (269 skills, 199 MCP integrations: 142 registered + 57 external), `build-catalog.py
--check`, `check-catalog-metadata.py`, the `token-budget` and `skill-limits` suites (after `--prepare`), the HUD unit
tests and `mcp-configuration.mjs`, and bandit (no medium or high findings in `scripts/unifi_enable.py` and
`scripts/unifi_approve.py`): all pass.

## GAIT session log (T048)

The implementation session is recorded on the test VM as GAIT branch `spec305-implementation-2026-12-25` with five
shareable turns: offline build, live read-only (T020), lab mode (T021 to T026), two-person (T027 to T033), and
upgrade, verification and closure (T034 to T046). The agent-driven lab run wrote its own branch,
`config-deploy-unifi-fwgroup-t026-2026-12-25` (baseline turn; its `gait_pin` calls failed on a GAIT library mismatch
outside this spec).

## Release and blog draft (T049, T050)

`scripts/prepare-release.py --bump minor --spec 305 --apply` against upstream main 1ddb174e (2.19.0, unchanged since the
branch point) gave 2.20.0; `--check` passes. The blog post is drafted in [blog-draft.md](blog-draft.md). The WordPress
MCP server was not available in the implementation session, so it is not posted; the owner is asked to review and
publish.

# Verification: Proxmox VE integration (spec 286)

All commands and results below were recorded by actually running them. Live tests ran against the contributor's
two-node Proxmox VE cluster from one disposable Ubuntu 26.04 x86_64 test VM (VM 637), running Hermes with a local
35B model. Write tests targeted only disposable guests. Each VMID was resolved to its name and tags before any
action. No guest tagged `protected` was changed. Private addresses, hostnames and secrets are left out.

## Pins (T005)

| Version | sha256 | Why |
|---|---|---|
| 1.1.0 | `4c81824144a7992fefb1928e19732429c865424bd7192072e1b52d1c2d9ad6b2` | first write-capable release (lab mode waives approval only) |
| 1.1.1 | `54028747c2a68142c47724bea0f005bb8d4766a13eb8d4733665cbae212e3dd7` | firewall/HA fingerprints ignored JSON key order (rustproxmoxmcp #271) |
| 1.1.2 (pinned) | `340abd63bf87b17146d9f9468b6547d64f8281141ac89adc64ebdba914fcb1eb` | SIGHUP applies new protection pins and tags (rustproxmoxmcp #275) |

Each pin was checked by hand before it was committed:
- `sha256sum` matches the published `.sha256`.
- `cosign verify-blob --bundle <bundle> --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity-regexp '^https://github\.com/mechubsec/mecmcp/\.github/workflows/reusable-sign-release-tarball\.yml@[0-9a-f]{40}$' <tarball>` returns `Verified OK`.

`minWriteVersion` stays at 1.1.0. On 1.1.0, firewall and HA applies are refused, not applied incorrectly.

## Live results

| Task | Result | Evidence |
|---|---|---|
| T023 read-only install and answers | PASS | Signed install in 15 s; first correct live answer about 7.5 min after install start (SC-001 < 10 min). `diagnose --live`: 36 tools, cluster answered. Health and quorum, guest list (113 guests, totals exact), one guest's config and firewall, and storage all matched `pvesh`/`pct`. Writes were refused: the model declined, and direct `stop_*` calls got HTTP 403. A broken token made `diagnose --live` exit 5 and name the cluster. A guest migrated between nodes was found again by ID. |
| T030 lab mode | PASS | Rollback of a disposable container was planned and applied through the agent, with a waiver recorded as `lab_mode` and no approver. Two GAIT turns (baseline, then change) held the change set, the task UPID and expected vs observed. A `protected` guest was refused at plan (`denied: guest <vmid> is protected (tag:protected)`). A stale plan was refused at apply (`fingerprint changed`), and no second task ran. The version gate refused write modes on a 1.0.0 binary (exit 3, unit unchanged). |
| T039 two-person | PASS (HA not run) | `migrate-system` then `diagnose`: ok. The agent's OS account could not read the token store or the secrets, or replace the binary. `diagnose` exits 5 when the agent account has passwordless sudo, including a command-scoped `NOPASSWD` grant. Guest change set: agent self-approval HTTP 403; apply before approval refused; approval through `proxmox-approve.sh`, then apply ok. Firewall change set: plan, refusal and approval ok. A firewall create then delete was applied in lab mode on 1.1.1. `migrate-user` ok and drops human approver tokens. HA was not run: the cluster has no HA resources, and HA rules need `Sys.Modify` on `/`. |
| T043 install integrity | PASS | A curl shim corrupted the real downloads in a scratch runtime home. Appended tarball byte: exit 3, `tarball sha256 does not match the pin`. Tarball plus matching `.sha256` rewritten: exit 3, same message. Bundle signature bit flipped: exit 3, `cosign signature verification failed`. Genuine 1.1.0 bundle swapped in: exit 3, same. None of these installed anything or left temp files. The control run through the same shim installed. Upgrades 1.1.0 → 1.1.1 → 1.1.2 with `extbin_upgrade` worked (old version pruned, `diagnose --live` ok). `remove` deleted the unit and binary and closed the port, kept config, and was followed by a clean reinstall. |
| T046 direct-commit | PASS | Flag off: `tools/list` 44, no power tools, `stop_vm`/`stop_container`/`start_container` HTTP 403. Flag on: unit has `--allow-direct-commit`, `tools/list` 60. The agent started and stopped a disposable container with direct tools; each run wrote GAIT baseline and verification turns with the UPID and "direct-commit, no approver". A guest pinned in `PROXMOX_PROTECTED_VMIDS` was refused for `stop_container` and `restart_container` (`protected (inventory-pin)`). Flag off again: 44 tools, 403. |
| T046 finding | Fixed | Right after `configure`, a newly pinned guest was not protected until a restart: SIGHUP reloaded `clusters.json`, but protection read the startup copy. Fixed upstream (rustproxmoxmcp #275, 1.1.2) and in NetClaw (`configure` restarts a running server when `clusters.json` changes). On 1.1.2, a pin added with SIGHUP alone (same process) was refused live. |
| T048 tool counts | Measured on 1.1.2 | 36 read-only, 44 lab, 60 lab with direct-commit. Catalog `estimate` = 36 (`measured`); HUD `toolEstimate` = 36. |
| T049 user-unit sandbox | Recorded | systemd 259 on Ubuntu with `kernel.apparmor_restrict_unprivileged_userns=1`: the process runs with NoNewPrivs 1 and Seccomp 2. `RestrictNamespaces`, `RestrictRealtime` and `RestrictSUIDSGID` start cleanly and were added. `ProtectSystem`, `ProtectHome`, `PrivateTmp` and `ProtectKernelTunables` start, but the process shares the host mount namespace, so they do nothing. `IPAddressDeny=any` did not block the cluster, so it is not enforced. `PrivateDevices` and `ProtectKernelModules` fail at the capability step. Documented in `docs/PROXMOX.md`. |

Findings fixed during live testing (each in its own reviewed commit):
- `migrate-user` carried the approver token back.
- Write-role privileges were undocumented (`VM.Config.Network` for guest firewall, `Sys.Modify` on `/` for cluster/node firewall and HA).
- The `--token-stdin` help text was wrong.
- `diagnose` missed command-scoped `NOPASSWD` grants.
- The Hermes runtime-home resolution was wrong.
- The skill did not say where the cluster name comes from.

Upstream fixes, each filed and released:
- rustproxmoxmcp #271 (1.1.1)
- rustproxmoxmcp #272 (README role)
- rustproxmoxmcp #275 (1.1.2)

## CONTRIBUTING verification (T051), 2026-12-22, merged with upstream main 2.4.0

| Command | Result |
|---|---|
| `python3 scripts/verify-spec-artifacts.py` | PASS |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | PASS (with `--surface skill-limits` too) |
| `python3 scripts/run-contract-tests.py --list` | PASS |
| `python3 scripts/run-contract-tests.py --matrix` | PASS |
| `python3 scripts/run-contract-tests.py --suite proxmox --prepare` | PASS offline contracts (57 s); live half `NEEDS_LIVE_CREDENTIALS` (`PROXMOX_MCP_LIVE`), covered by the live results above |
| `python3 scripts/run-contract-tests.py --suite reconcile --prepare` | PASS |
| `python3 scripts/verify-catalog-coverage.py` | PASS |
| `npm --prefix ui/netclaw-visual ci && npm --prefix ui/netclaw-visual test && npm --prefix ui/netclaw-visual run build` | PASS (754 tests: 753 pass, 1 skipped; build ok) |
| `python3 scripts/build-catalog.py --check`, `node scripts/build-catalog.mjs --check`, `python3 scripts/check-catalog-metadata.py` | PASS |
| `tests/proxmox/run-tests.sh` | PASS (all suites) |
| HUD in a browser (headless Chromium, scratch runtime home, local sign-in link) | PASS: `/api/graph` returns the `proxmox` node (Labs, http, `toolEstimate` 36); Configuration view filtered to `proxmox` lists the five `PROXMOX_*` variables as Not set with the masked-value note; no console errors |
| `python3 scripts/prepare-release.py --check`, `python3 scripts/test-prepare-release.py` | PASS |

The `startup` reconcile surface needs Python modules that are not installed on the contributor's machine. That gap predates this spec, so the surface was run in CI only.

## Principle XI checklist (T050)

- [x] README.md: integration table row 155, counts (256 skills, 198 MCP: 141 registered plus 57 external)
- [x] `scripts/lib/catalog.sh`: generated `proxmox` entry; `config/components/catalog.json` component, skill, surface alias, `full` profile
- [x] `scripts/lib/install-steps.sh`: `component_install_proxmox()`
- [x] `scripts/verify-catalog-coverage.py` passes
- [x] `ui/netclaw-visual/`: HUD node `proxmox` (`toolEstimate` 36), env map regenerated
- [x] SOUL.md: `proxmox-ops` skill and docs link
- [x] `workspace/skills/proxmox-ops/SKILL.md`
- [x] `.env.example`: `PROXMOX_*` variables
- [x] TOOLS.md: `proxmox-mcp` reference
- [x] `config/openclaw.json`: `proxmox-mcp` registration (loopback HTTP, bearer header)
- [x] `mcp-servers/<name>/README.md`: not applicable. The server is the external, pinned `mechubsec/rustproxmoxmcp` binary, not built in this repository; `docs/PROXMOX.md` documents it.
- [x] GAIT session log recorded (see below)
- [x] Existing skills unbroken (`reconcile-mcp.py` skill surfaces, HUD tests)
- [x] Blog post drafted: `blog-draft.md`. The WordPress MCP server was not available in this session, so it is not posted; the owner is asked to review and publish.

`tests/proxmox/test_docs.py` (T047) checks that these artifacts are present, and checks the posture sentences.

## GAIT and daily log (T052)

- The daily log `memory/2026-12-22.md` (git-ignored, per AGENTS.md) sits beside the GAIT repository on the test VM.
- The implementation session is recorded on the test VM as GAIT branch `spec286-implementation-2026-12-22`. It has five shareable turns: implementation commits, live T023/T030/T039, upstream 1.1.1, live T043/T046 with upstream 1.1.2, and polish and release prep.
- The live write tests wrote their own agent branches:
  - `proxmox-rollback-vmid604-2026-12-21`
  - `proxmox-start-ct604-net-test-2026-12-22`
  - `proxmox-stop-ct604-net-test-2026-12-22`

## Follow-up T056 (2026-12-23): `migrate-system` no longer imports the user-unit token store

A security review after #541 found that `migrate-system` copied `tokens.json` and `changeset-state.json` from the
runtime home, which the agent's account can write in lab mode. A token the agent added there with `--actor-type human`
would have become a working approver in two-person mode. `migrate-system` now carries only `audit.jsonl`, mints a fresh
agent token in `/var/lib/proxmoxmcp/tokens.json`, and tells the operator to re-plan open changes and mint approvers.

| Command | Result |
|---|---|
| `tests/proxmox/run-tests.sh` | PASS (all suites) |
| `python3 -m unittest test_two_person` (in `tests/proxmox`) | PASS (17 tests); the fixture plants a human token and change-set state, and neither reaches `/var/lib/proxmoxmcp` |

Not re-run live: VM 637 no longer has the proxmox component or the test PVE users. The change only removes two copies
and is covered offline.

## Known limits

- Lab mode runs the server under the operator's own account, so it waives approval only. Two-person mode is the separation boundary.
- HA change sets were not exercised live.
- Live tests ran only on VM 637 with Hermes. OpenClaw was covered by the offline contracts and registration tests.
- Platform: Linux x86_64 only (WSL2 included). Upstream has no macOS or arm64 build.

## Labs profile (#596)

The maintainer agreed to add Proxmox to the Labs profile (FR-001). Labs and Full now list it. On a host that cannot run it, every setup front end leaves it out of the profile and names it.

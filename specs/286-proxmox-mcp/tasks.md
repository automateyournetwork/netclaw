# Tasks: Proxmox VE integration (rustproxmoxmcp)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)
**Tests**: included (the spec's SC-002, SC-003, SC-005 and SC-006 require evidence; `holddown` is the suite pattern).
**Format**: `- [ ] T### [P] [US#] Description with path`. `[P]` = different files, no dependency on an unfinished task.
**Commit sizing**: each `COMMIT n` line closes one reviewable commit, written to stay under about 400 hand-written changed lines. Generated files (`scripts/lib/catalog.sh`, `ui/netclaw-visual/env-map.js`, `config/components/effects.json` hashes) are regenerated in the commit that causes them and are not counted. Run the Codex review gate on each commit (load `codex-review-gate` first).
**Blocking**: T005 (pin) and every task marked LIVE need the v1.1.0 release (mechubsec/rustproxmoxmcp#269, in CI) and its tarball sha256. Offline work does not.

## Phase 1: Setup

- [X] T001 Create `tests/proxmox/common.py`: fake `cosign` script (pass/fail by env), builder for a synthetic `rust-proxmoxmcp_<ver>_amd64.tar.gz` with `.sha256` and bundle, and a stand-in streamable-HTTP MCP server (session id, `tools/list`, change-set `get_*`/`approve_*`, configurable `serverInfo.version`)
- [X] T002 [P] Create `tests/proxmox/run-tests.sh` (offline default, `NEEDS_LIVE_SERVER` note like `tests/holddown/run-tests.sh`) and declare suite `proxmox` with an opt-in `live` block in `tests/contract-suites.json`
- [X] T003 [P] Create `config/external-binaries.json` (schema 1): `proxmox` entry per data-model.md with `sha256: ""`, and the shared `tools.cosign` block (min major 3, fallback 3.1.7, sha256 `51c91de4d1a42872db0067b48518175e8cb08f6c1d53c21bdc8cb1c552f53afe`)

COMMIT 1 (setup: test harness, pin file) 

## Phase 2: Foundational (shared installer helper; blocks every story)

Spec FR-002/FR-003; contract [external-binary-helper.md](contracts/external-binary-helper.md).

- [X] T004 [P] Write `tests/proxmox/test_helper.py`: non-Linux/non-x86_64 refused before any network call (SC-002), empty pin refused, tarball sha mismatch, published `.sha256` mismatch, cosign failure, absolute/`..`/escaping-link tar members, wrong `--version`, and each failure leaves no binary, symlink or `installed.json`
- [X] T005 BLOCKING: when v1.1.0 is published by the board, fill `version` and `sha256` in `config/external-binaries.json`, record the release URL, verify the tarball with the contract's cosign identity by hand, and note the result in `verification.md`
- [X] T006 Implement `extbin_check_platform` and `extbin_cosign` (PATH cosign major >= 3, else pinned fetch with hash check) in `scripts/lib/external-binary.sh`
- [X] T007 Implement `extbin_install` and `extbin_current` in `scripts/lib/external-binary.sh` (temp dir 0700, HTTPS to the pinned release URL only, three checks in order, safe extract, `--version` check, symlink flip, `installed.json` last)
- [X] T008 Source `scripts/lib/external-binary.sh` from `scripts/lib/install-steps.sh` next to `pip-helper.sh`; run `shellcheck` on the new file

COMMIT 2 (helper core plus its tests; T005 is a separate one-line data commit later)

## Phase 3: User Story 1 - See the hypervisor (P1) MVP

**Goal**: install, configure one cluster read-only, get live answers; no write possible (FR-001, FR-004, FR-012, FR-014, FR-015 for the read surface).
**Independent test**: clean host, one cluster; cluster status, guests, one guest's config and firewall rules, storage all come from the server; a write is refused; invalid token halts and reports.

- [X] T009 [P] [US1] Write `tests/proxmox/test_modes.py` (read-only part): `.env` to `clusters.json`/secret file/unit rendering, 0600/0700 modes, `root@pam` and `PROXMOX_APPROVER_*` refused, `PROXMOX_CLUSTERS_FILE` overrides the single-cluster variables, agent token scopes `tools '*'`/`actions read`, loopback host and no allowed-host flags
- [X] T010 [P] [US1] Write `tests/proxmox/test_registration.py`: `proxmox-mcp` entry shape in `config/openclaw.json`, default port from `config/mcp-env-defaults.json`, and `scripts/openclaw-to-hermes-mcp.py` output (`enabled: false` without `PROXMOX_MCP_TOKEN`, url+headers with it)

COMMIT 3 (US1 tests)

- [X] T011 [US1] Add the `proxmox` component to `config/components/catalog.json` (category Labs & Simulation, platforms `["wsl2"]` plus reason, scoped, effects runtime-home+download, server `proxmox-mcp`, skill `proxmox-ops`, settings, links, verification, estimate placeholder) and regenerate `scripts/lib/catalog.sh` with `scripts/build-catalog.py`; no profile membership
- [X] T012 [US1] Add `component_install_proxmox()` to `scripts/lib/install-steps.sh` (platform check, `extbin_install proxmox`, print next steps; no unit, no start); add the case in `scripts/lib/plan-steps.sh` and the verify case in `scripts/install.sh`
- [X] T013 [US1] Update `config/components/effects.json` (function hash, adapter `isolated-shell`, as junos), add the `proxmox` entry to `config/installer-access.json`, update `tests/fixtures/setup/catalog-baseline.json`, `tests/unit/test_installer_followups.py`, `tests/unit/test_mcp_env_defaults.py`

COMMIT 4 (US1 catalog and installer function; generated catalog.sh excluded)

- [X] T014 [P] [US1] Add `proxmox-mcp` to `config/openclaw.json` and `{"PROXMOX_MCP_PORT": "30031"}` to `config/mcp-env-defaults.json`
- [X] T015 [P] [US1] Add the Proxmox section (names and descriptions only, per data-model.md) to `.env.example`
- [X] T016 [US1] Create `scripts/proxmox-enable.sh` user form, read-only path: `configure` (render files, mint `netclaw-agent` token to `.env` via `scripts/write-env.py`, write user unit, `daemon-reload`), `start|stop|restart`, `status`, `diagnose` (offline), `remove [--purge]`; refuse with exit 4 and the fix text when `systemctl --user` or lingering is missing (WSL2 `systemd=true`)
- [X] T017 [US1] Add `diagnose --live` to `scripts/proxmox-enable.sh`: `initialize` plus `tools/list` with the agent token over loopback, 401 and unreachable-cluster reported as halts

COMMIT 5 (US1 registration, env, service script read-only)

- [X] T018 [P] [US1] Create `workspace/skills/proxmox-ops/SKILL.md` (read part): tools by tier, `(cluster, vmid)` addressing, several-cluster rule, not-installed message naming component `proxmox`, halt on 401/unreachable, redact credential-shaped text, never echo tokens, after a server restart mid-apply report the reconciled final state before doing anything else
- [X] T019 [P] [US1] Create `docs/PROXMOX.md` (install, Proxmox-side least-privilege roles: audit-only for read-only, the `ProxmoxMcp` role for writes, never `root@pam`, private CA, WSL2 systemd, uninstall; Principle XII: tool inventory by tier, env vars, transport, install steps)
- [X] T020 [P] [US1] Add the HUD node and annotation entries to `ui/netclaw-visual/server.js`, regenerate `ui/netclaw-visual/env-map.js`, add a case to `ui/netclaw-visual/test/mcp-configuration.mjs`

COMMIT 6 (US1 skill, docs, HUD)

- [X] T021 [US1] Update `README.md`, `SOUL.md`, `SOUL-SKILLS.md`, `TOOLS.md` (capability text, routing boundaries, counts taken from the repo)
- [X] T022 [US1] Run `python3 scripts/verify-catalog-coverage.py` and `python3 scripts/reconcile-mcp.py` (catalog, dependencies, docs, packages, portability, skill-limits); fix any finding

COMMIT 7 (US1 top-level docs and coverage)

- [X] T023 [US1] LIVE: on VM 637 install the pinned release, configure the contributor's cluster read-only with an audit-only Proxmox token, run `diagnose --live`, ask cluster health, guest list, a guest's config and firewall rules, storage; move a disposable guest between nodes and re-ask by ID; break the token and confirm NetClaw halts; time it for SC-001; record in `verification.md`

## Phase 4: User Story 2 - Governed lab changes (P2)

**Goal**: `lab` mode applies the plan, preview, apply, verify sequence with GAIT; protected guests refused (FR-005, FR-006, FR-010, FR-011 lab exception, FR-013).
**Independent test**: default lab install with writes enabled; snapshot rollback on a disposable guest verifies and is in GAIT; the same on a `protected` guest is refused; a stale plan is refused.

- [X] T024 [P] [US2] Extend `tests/proxmox/test_modes.py`: lab renders `--lab-mode` and never `--protectedtag` (SC-003), `PROXMOX_AGENT_GUESTS` optional (default `*`), agent token tool list has the lifecycle tools and no `approve_*`, `set-scopes` plus SIGHUP path, mode switch back to read-only narrows scopes
- [X] T025 [P] [US2] Write `tests/proxmox/test_version_gate.py`: writes refused for a binary below 1.1.0 at `configure`, `start` and `diagnose` (stand-in `serverInfo.version`), reads still allowed, `PROXMOX_MCP_BIN` override gated too

COMMIT 8 (US2 tests)

- [X] T026 [US2] Implement in `scripts/proxmox-enable.sh`: `PROXMOX_WRITE_MODE=lab`, optional `PROXMOX_AGENT_GUESTS` (default `*`), scope application (`token set-scopes --yes`, SIGHUP), the version gate, and a `diagnose` check that fails if `--protectedtag` appears in the unit or live command line
- [X] T027 [P] [US2] Extend `workspace/skills/proxmox-ops/SKILL.md` with the write workflow: name the mode and cluster first, observe, GAIT baseline (`gait-session-tracking`), plan, show server preview, apply, verify observed vs expected state, GAIT turns per data-model.md; lab exception to the CR gate; protected-guest refusals reported verbatim with no retry or workaround; stale plan means re-observe; failed verification means plan a rollback change set (plan.md Principle VIII reading) and ask; never run `token` subcommands
- [X] T028 [P] [US2] Add a GAIT and ServiceNow integration section to the skill that delegates CR handling to `servicenow-change-workflow` by reference (no copied steps), and a docs test in `tests/proxmox/test_docs.py` that checks both references exist
- [X] T029 [P] [US2] Extend `docs/PROXMOX.md`: lab mode meaning (waives approval only, lifts no protection, lab clusters only), `PROXMOX_AGENT_GUESTS`, writes-need-1.1.0

COMMIT 9 (US2 service script, skill, docs)

- [X] T030 [US2] LIVE: on VM 637, enable lab mode with `PROXMOX_AGENT_GUESTS=tag:disposable`; resolve each VMID to name and tags first and confirm none is `protected`; snapshot-rollback a disposable guest with verify and GAIT record (SC-004); attempt a mutation on a `protected` guest (expect server refusal, no retry); change the guest between plan and apply (expect stale-plan refusal); confirm a 1.0.0 binary is refused for writes; record in `verification.md`

## Phase 5: User Story 3 - Two-person production changes (P3)

**Goal**: system unit under `proxmoxmcp`, agent plans and applies but cannot approve, human approves with the bundled helper for guest, firewall and HA change sets (FR-007, FR-008, FR-011, SC-005).
**Independent test**: two-person with a test approver token; agent self-approval refused; helper shows the stored preview then approves; apply succeeds; agent cannot read `tokens.json`.

- [X] T031 [P] [US3] Write `tests/proxmox/test_approve.py` against the stand-in server: all three kinds call the right `get_*` and `approve_*` tools with the right arguments, preview printed verbatim with escapes neutralised, typed-confirmation required, refusal and non-awaiting states exit 3/5, token absent from argv, stdout, stderr and files, non-loopback URL refused
- [X] T032 [P] [US3] Extend `tests/proxmox/test_modes.py`: two-person without the system form exits 6, `diagnose` two-person checks (scope, user, modes, `.env` has no `PROXMOX_TOKEN_SECRET`), `migrate-system` and `migrate-user` command sequences against a fake `sudo`/`systemctl`

COMMIT 10 (US3 tests)

- [X] T033 [US3] Create `scripts/proxmox_approve.py` per [approve-helper.md](contracts/approve-helper.md): session handshake, kind table, verbatim preview with escaping, typed confirmation, receipt line, exit codes, token from prompt or `--token-stdin` only
- [X] T034 [US3] Create `scripts/proxmox-approve.sh` wrapper (argument parsing for `guest`, `firewall`, `ha`)

COMMIT 11 (US3 approve helper)

- [X] T035 [US3] Implement `migrate-system` in `scripts/proxmox-enable.sh` (research D4): system user and directories from the verified tarball's `packaging/` (kept in `bin/<version>/`), root-owned binary, drop-in with flags, move `tokens.json` and state, render `/etc/proxmoxmcp` files, blank `PROXMOX_TOKEN_SECRET`, stop user unit, start system unit, run `diagnose`
- [X] T036 [US3] Implement `migrate-user`, the two-person `diagnose` checks, and the exit-6 refusal in `scripts/proxmox-enable.sh`; make `status`, `start|stop|restart` and `remove` act on either form

COMMIT 12 (US3 migration)

- [X] T037 [P] [US3] Extend `workspace/skills/proxmox-ops/SKILL.md`: two-person flow (plan only after an approved CR in production via `servicenow-change-workflow`, tell the operator the change set id and the approve command, never approve, helper is operator-only, token changes need sudo the agent lacks), CR rejected mid-run means halt
- [X] T038 [P] [US3] Extend `docs/PROXMOX.md`: system-unit posture, `migrate-system` and `migrate-user` steps, minting the approver token (quickstart section 4), what the OS separation does and does not cover, sudo requirement

COMMIT 13 (US3 skill and docs)

- [X] T039 [US3] LIVE: on VM 637 run `migrate-system` and `diagnose`; as the agent's user confirm `tokens.json`, the state file and the binary are unreadable or unwritable and `.env` has no Proxmox API secret; plan a change as the agent; have the agent attempt approval (expect refusal); approve with the helper for a guest change set, then a firewall change set, then an HA rule change set if the cluster has HA; apply and verify each; run `migrate-user` and confirm lab still works; record in `verification.md`

## Phase 6: User Story 4 - Reusable install pattern (P4)

**Goal**: install, upgrade and remove through the helper only; tampering aborts cleanly; the next server needs one entry and a few lines (FR-003, FR-016, SC-002).
**Independent test**: install, upgrade to a second pinned version, remove; a tampered tarball aborts with nothing left behind.

- [X] T040 [P] [US4] Extend `tests/proxmox/test_helper.py`: upgrade keeps the old version until the new one passes `--version`, failed upgrade leaves the previous install working, `extbin_remove` keeps config and credentials and `--purge` deletes them, second pin entry installs with no new download code
- [X] T041 [US4] Implement `extbin_upgrade` and `extbin_remove` in `scripts/lib/external-binary.sh`; wire `proxmox-enable.sh remove` and a documented upgrade path to them
- [X] T042 [P] [US4] Document upgrade (copy `changeset-state.json` first, bump pin, install, restart) and removal in `docs/PROXMOX.md`, and "adding the next external binary server" in `docs/ADDING-AN-MCP.md`
- [X] T043 [US4] LIVE: on VM 637 tamper with a downloaded tarball and then with its bundle (expect abort, nothing installed), upgrade between two real pinned versions when a second release exists, and remove; record in `verification.md`

COMMIT 14 (US4 upgrade/remove, tests, docs)

## Phase 7: User Story 5 - Direct-commit opt-in (P5)

**Goal**: one flag both sets `--allow-direct-commit` and grants the direct tools plus `start_vm`, `start_container`, `create_snapshot`, `download_iso` to the agent token (FR-009, SC-003).
**Independent test**: flag off, a stop is refused by the server; flag on, NetClaw stops a disposable guest and verifies.

- [X] T044 [P] [US5] Extend `tests/proxmox/test_modes.py`: flag off keeps direct tools out of the token and the unit; flag on adds `--allow-direct-commit` and exactly the 16 tools in data-model.md; the flag is ignored in `read-only`
- [X] T045 [US5] Implement `PROXMOX_ALLOW_DIRECT_COMMIT` in `scripts/proxmox-enable.sh`; add the flag, the refusal message naming it, and the CR rule (production still needs a CR, GAIT per call) to `workspace/skills/proxmox-ops/SKILL.md` and `docs/PROXMOX.md`

COMMIT 15 (US5 code and docs)

- [X] T046 [US5] LIVE: on VM 637 with the flag off confirm `stop_vm` is refused; set it, stop and start a disposable guest, verify state and GAIT record; confirm a `protected` guest is still refused; record in `verification.md`

## Phase 8: Polish and verification

- [X] T047 [P] Add `tests/proxmox/test_docs.py` checks for Principle XI presence (README, SOUL.md, TOOLS.md, skill, `.env.example`, `docs/PROXMOX.md`, registration, catalog, HUD) and for the posture sentences (lab lifts no protection, two-person needs the system unit)
- [X] T048 VERIFY (VM 637): measure `tools/list` of the pinned release (1.1.2: 36 read-only, 44 lab, 60 lab with direct-commit) and set the catalog `estimate` and HUD `toolEstimate` from it; replace placeholders
- [X] T049 VERIFY (VM 637): which user-unit sandbox directives work (`ProtectSystem`, `ProtectHome`, `IPAddress*`, `SystemCallFilter`); keep only those that start cleanly, record the result in `docs/PROXMOX.md` and `verification.md`
- [X] T050 Run the Principle XI checklist from `.specify/memory/constitution.md` and mark each item (including the non-applicable `mcp-servers/` README, explained in the PR)
- [X] T051 Run CONTRIBUTING verification and record actual commands and results in `specs/286-proxmox-mcp/verification.md`: `python3 scripts/verify-spec-artifacts.py`; `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability`; `python3 scripts/run-contract-tests.py --list`; `--matrix`; `--suite proxmox --prepare`; `--suite reconcile --prepare`; `python3 scripts/verify-catalog-coverage.py`; `npm --prefix ui/netclaw-visual ci && npm --prefix ui/netclaw-visual test && npm --prefix ui/netclaw-visual run build`; report `PASS`/`FAIL`/`BLOCKED_DEPENDENCY`/`NEEDS_LIVE_CREDENTIALS` honestly
- [X] T052 Record the GAIT session log for the implementation work (`gait-session-tracking`) and reference it in `verification.md`
- [X] T053 Prepare the minor release with `scripts/prepare-release.py` (VERSION, changelog, release notes per `docs/RELEASING.md`); coordinate the number against current main
- [X] T054 Draft the milestone blog post for review (Principle XVII); if the WordPress server is unavailable, note it in the session log and remind the owner
- [X] T055 Open the PR with the spec number in the title, linking `specs/286-proxmox-mcp/` and `verification.md`; state the platform label, the same-account limit for lab, the non-applicable `mcp-servers/` README, and which live tests ran only on VM 637
- [X] T056 Follow-up (security review after #541): `migrate-system` carries only `audit.jsonl` into `/var/lib/proxmoxmcp` and mints a fresh agent token there; `tests/proxmox/test_two_person.py` plants a human token and change-set state in the user store and checks neither reaches the system form; `docs/PROXMOX.md` says to restart the gateway for the new agent bearer, re-plan open changes and mint approvers after migrating

COMMIT 16 (T047 test, T048 estimates, T049 results); COMMIT 17 (verification.md, release files)

## Dependencies and order

- Phase 1 then Phase 2 block everything. T005 (pin) blocks every LIVE task and T041's real-release checks, not offline work.
- US1 is the MVP and precedes US2; US2 precedes US3 and US5 (they share the mode logic). US3 needs the system-unit form; US4's code (T041) can start after Phase 2 and is independent of US2/US3; US5 only needs US2.
- Within a story: tests, then code, then skill and docs, then LIVE.
- Parallel: T002/T003; T004 with T006 once T001 exists; T009/T010; T014/T015; T018/T019/T020; T024/T025; T027/T028/T029; T031/T032; T037/T038; T040/T042 with T041.

## Strategy

MVP is Phases 1-3 (read-only, commits 1-7). Then lab (8-9), two-person (10-13), pattern hardening (14), direct-commit (15), polish (16-17). Each COMMIT is reviewed and gated separately; if a commit exceeds about 400 lines, split it at the nearest task boundary rather than merging reviews.

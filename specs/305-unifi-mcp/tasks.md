# Tasks: UniFi Network integration (rustunifimcp)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)
**Tests**: included (SC-002, SC-003, SC-005 and SC-006 need evidence; `tests/proxmox/` is the pattern).
**Format**: `- [ ] T### [P] [US#] Description with path`. `[P]` = different files, no dependency on an unfinished task.
**Commit sizing**: each `COMMIT n` line closes one reviewable commit, written to stay under about 400 hand-written changed lines. Generated files (`scripts/lib/catalog.sh`, `ui/netclaw-visual/env-map.js`, `config/components/effects.json` hashes) are regenerated in the commit that causes them and are not counted. Run the Codex review gate on each commit (load `codex-review-gate` first).
**Server release**: v0.9.1 is published and its sha256 is known (research.md D1), so no task is blocked on the server.
**Reuse**: spec 286's helper, harness and patterns are used as they are; a task that finds it must change `scripts/lib/external-binary.sh` stops and reports a defect against the 286 contract.

## Phase 1: Setup

- [x] T001 Create `tests/unifi/common.py`: import the fake `cosign`, synthetic-tarball builder and stand-in streamable-HTTP MCP server from `tests/proxmox/common.py`; add a UniFi tarball layout (`rustunifimcp_<ver>_amd64/{rustunifimcp,BUILD-INFO,packaging/...}`) and stand-in `unifimcp_status`, `tools/list` per token, and `unifi_get_change_set` / `unifi_approve_change_set` replies that carry `plan_digest`, `state` and `expires_at_unix`
- [x] T002 [P] Create `tests/unifi/run-tests.sh` (offline default, `NEEDS_LIVE_SERVER` note) and declare suite `unifi` with an opt-in `live` block in `tests/contract-suites.json`
- [x] T003 [P] Add the `unifi` entry to `config/external-binaries.json` per data-model.md with `sha256: ""`
- [x] T004 Add the v0.9.1 pin with the sha256 from research.md D1, record the release URL, re-verify the tarball by hand with the mecmcp reusable-workflow identity, and note the result in `verification.md`

COMMIT 1 (test harness, pin entry; T004 is a later one-line data commit)

## Phase 2: Reuse the shared helper (blocks every story)

- [x] T005 [P] Write `tests/unifi/test_helper.py`: with the `unifi` pin the helper installs, refuses an empty pin, a platform other than Linux x86_64, a tarball or published-hash mismatch, a cosign failure and unsafe tar members, leaving no binary, symlink or `installed.json`; the tests run against the unchanged `scripts/lib/external-binary.sh`
- [x] T006 Add `component_install_unifi()` to `scripts/lib/install-steps.sh` (platform check, `extbin_install unifi`, advisory `BUILD-INFO` `binary_sha256` comparison, print next steps; no unit, no start)

COMMIT 2 (install function and helper-reuse tests)

## Phase 3: User Story 1 - See the controller (P1) MVP

**Goal**: install, configure one controller read-only, get live answers; no configuration write possible (FR-001, FR-003, FR-011, FR-014, FR-015 for reads).
**Independent test**: clean host, one controller; status, sites, devices, clients, a health report and topology come from the server; a write is refused; a bad key or unreachable controller halts.

- [x] T007 [P] [US1] Write `tests/unifi/test_modes.py` (read-only part): `.env` to `controllers.json`, key file and unit rendering, 0600/0700 modes, non-`https` endpoint and `UNIFI_APPROVER_*` refused, `UNIFI_CONTROLLERS_FILE` overrides the single-controller variables, agent token `tools '*'` plus `unifi_device_action` and `unifi_backup_action` (13 tools, never `unifi_client_action`), `--devices` the configured controllers, `--approval-timeout-secs 900` always present and overridden by `UNIFI_APPROVAL_TIMEOUT_SECS`, `allow_private_api` false in `controllers.json` when `UNIFI_ALLOW_PRIVATE_API` is unset and true when explicitly set, loopback host with no TLS, allowed-host or insecure-bind flags, rendered unit has no `@PLACEHOLDER@` and every non-`ExecStart` line equals the tarball's
- [x] T008 [P] [US1] Write `tests/unifi/test_registration.py`: `unifi-mcp` entry shape in `config/openclaw.json`, default port in `config/mcp-env-defaults.json`, and the Hermes translation (`enabled: false` without `UNIFI_MCP_TOKEN`), and the catalog entry's category `Fabric & Orchestration` and unique `order` 130

COMMIT 3 (US1 tests)

- [x] T009 [US1] Add the `unifi` component to `config/components/catalog.json` (category `Fabric & Orchestration`, `order` 130 per FR-018; platforms `["wsl2"]` plus reason, scoped, effects runtime-home and download, server `unifi-mcp`, skill `unifi-ops`, settings from data-model.md, no profile) and regenerate `scripts/lib/catalog.sh` with `scripts/build-catalog.py`
- [x] T010 [US1] Add the `plan-steps.sh` case and `install.sh` verify case; update `config/components/effects.json` (adapter `isolated-shell`), `config/installer-access.json`, `tests/fixtures/setup/catalog-baseline.json`, `tests/unit/test_installer_followups.py`, `tests/unit/test_mcp_env_defaults.py`

COMMIT 4 (catalog and installer surfaces)

- [x] T011 [P] [US1] Add `unifi-mcp` to `config/openclaw.json` and `{"UNIFI_MCP_PORT": "30033"}` to `config/mcp-env-defaults.json`
- [x] T012 [P] [US1] Add the UniFi section (names and descriptions only) to `.env.example`
- [x] T013 [US1] Create `scripts/unifi-enable.sh` and `scripts/unifi_enable.py`, user form, read-only path, shaped on `proxmox_enable.py`: `configure` (render, mint `netclaw-agent` to `.env` via `scripts/write-env.py`, render the unit, `daemon-reload`), `enable`, `disable`, `start|stop|restart`, `status`, offline `diagnose`, `remove [--purge]`; exit 4 with the fix text when `systemctl --user` or lingering is missing
- [x] T014 [US1] Add `diagnose --live`: `initialize`, `tools/list`, `unifimcp_status` (`controller_version` >= 10.5.67, controllers reachable), 401 and unreachable reported as halts

COMMIT 5 (registration, env, enable script read-only)

- [x] T015 [P] [US1] Create `workspace/skills/unifi-ops/SKILL.md` (read part): tools by tier, `controller` addressing and the several-controller rule, not-installed message naming component `unifi`, halt on 401, unreachable or old controller, which calls need `UNIFI_ALLOW_PRIVATE_API` (resource kinds other than device and client, all statistics, workflow sections, `locate`, backups; read-only has it off unless set, and NetClaw names it when a call is unavailable), that `locate` and backups need no direct-commit flag, redaction, never echo tokens
- [x] T016 [P] [US1] Create `docs/UNIFI.md` (install, controller-side API key, TLS and private CA, WSL2 systemd, tools by tier, variables, transport, what read-only loses without the private API and how to turn it on explicitly, uninstall)
- [x] T017 [P] [US1] Add the HUD node and annotation to `ui/netclaw-visual/server.js`, regenerate `env-map.js`, add a case to `ui/netclaw-visual/test/mcp-configuration.mjs`

COMMIT 6 (skill, docs, HUD)

- [x] T018 [US1] Update `README.md`, `SOUL.md`, `SOUL-SKILLS.md`, `TOOLS.md` (capability text, routing, counts from the repo)
- [x] T019 [US1] Run `python3 scripts/verify-catalog-coverage.py` and `python3 scripts/reconcile-mcp.py`; fix any finding

COMMIT 7 (top-level docs and coverage)

- [x] T020 [US1] LIVE: on the disposable test VM install the pinned release, configure the lab controller read-only, run `diagnose --live`, ask status, sites, devices, clients, health report and topology; break the key and confirm NetClaw halts; time it for SC-001; record in `verification.md`

## Phase 4: User Story 2 - Governed lab changes (P2)

**Goal**: lab mode runs create, stage, diff, validate, preview, apply, verify with GAIT (FR-004, FR-005, FR-009, FR-010 lab exception, FR-012).
**Independent test**: a harmless object changes and verifies in a lab; a stale plan and an expired set are refused; a `partial` outcome is reported from a fresh read.

- [x] T021 [P] [US2] Extend `tests/unifi/test_modes.py`: lab renders `--lab-mode`, never `--allow-self-approval`; the agent token has the 7 change-set tools (20 tools in all) and neither `unifi_approve_change_set` nor `unifi_add_controller`; `controllers.json` derives `allow_private_api` true in lab and an explicit `UNIFI_ALLOW_PRIVATE_API=false` wins and makes `configure` warn; `UNIFI_AGENT_SITES` becomes `--sites`; `set-scope --yes` plus SIGHUP applies a mode change; a mode switch back to read-only narrows the token
- [x] T022 [P] [US2] Write `tests/unifi/test_version_gate.py`: writes refused for a server below 0.9.1 at `configure`, `start` and `diagnose` (reads still allowed, `UNIFI_MCP_BIN` gated too); writes refused for a controller below 10.5.67; `diagnose` fails when `unifimcp_status.lab_mode` disagrees with `UNIFI_WRITE_MODE`

COMMIT 8 (US2 tests)

- [x] T023 [US2] Implement lab mode in `scripts/unifi_enable.py`: `UNIFI_WRITE_MODE=lab`, token tool lists, scope application, `UNIFI_APPROVAL_TIMEOUT_SECS` (default 900, always passed), the private-API derivation and its explicit-false warning, the server and controller version gates, the `lab_mode` consistency check
- [x] T024 [P] [US2] Extend the skill with the write workflow: name mode and controller first, observe, GAIT baseline (`gait-session-tracking`), create, stage, diff, validate, show the stored preview and its "not atomic" statement, apply, verify by fresh read, GAIT turns per data-model.md; handle `partial`, `partial_rollback_failed`, `applied_unverified`, `refused_stale` and expiry; lab exception to the CR gate; CR handling by reference to `servicenow-change-workflow`
- [x] T025 [P] [US2] Extend `docs/UNIFI.md`: lab mode meaning (waives the second approver only; there is no protected-object feature), lab controllers only, `UNIFI_AGENT_SITES` scope, writes need server 0.9.1, non-atomic apply, the 900 s window (what it means in lab: stage-to-apply deadline and pre-image age, not restarted by the waiver), which writes need the private API and that lab turns it on

COMMIT 9 (lab implementation, skill, docs)

- [x] T026 [US2] LIVE: enable lab mode against the lab controller; change a harmless object end to end with GAIT record (SC-004); change the object between stage and apply (expect `refused_stale`); let a set expire; confirm a combined stage and approve token cannot be minted without the flag and NetClaw never mints one; record in `verification.md`

## Phase 5: User Story 3 - Two-person production changes (P3)

**Goal**: system unit under `unifimcp`, agent plans and applies but cannot approve, human approves with the helper (FR-006, FR-007, FR-010, FR-013, SC-005).
**Independent test**: two-person with a test approver; self-approval refused; helper shows the preview then approves with the digest; apply succeeds; the agent cannot read `tokens.json`.

- [x] T027 [P] [US3] Write `tests/unifi/test_approve.py` against the stand-in server: correct tool pair and arguments, `expected_digest` equals the printed digest, preview printed verbatim with escapes neutralised, typed confirmation on a tty, refusal and non-planned or expired states exit 3 or 5, token absent from argv, stdout, stderr and files, non-loopback URL refused
- [x] T028 [P] [US3] Write `tests/unifi/test_two_person.py`: exit 6 without the system form; `diagnose` two-person checks; `migrate-system` against a fake `sudo` and `systemctl` carries only `audit.jsonl`, creates a fresh token store and empty `changesets.json`, mints a new agent token into `.env`, blanks `UNIFI_API_KEY`, prints the restart-the-gateway and re-plan messages, and does not copy any user-unit `tokens.json` or `changesets.json` (T056 regression); `migrate-user` reverse

COMMIT 10 (US3 tests)

- [x] T029 [US3] Create `scripts/unifi_approve.py` and `scripts/unifi-approve.sh` per [approve-helper.md](contracts/approve-helper.md)

COMMIT 11 (approve helper)

- [x] T030 [US3] Implement `migrate-system`, `migrate-user`, the two-person `diagnose` checks and exit 6 in `scripts/unifi_enable.py`; render the whole system unit from the tarball's unit (hardening verbatim, no placeholder); make `status`, `start|stop|restart` and `remove` act on either form
- [x] T031 [P] [US3] Extend the skill: two-person flow (stage only after an approved CR in production, tell the operator the set id, controller, expiry and approve command, never approve, helper is operator-only, token changes need sudo the agent lacks, forbid `token` subcommands), CR rejected mid-run means halt
- [x] T032 [P] [US3] Extend `docs/UNIFI.md`: system-unit posture, migration steps and what is not carried over, minting the approver token, the approval window (what it covers in two-person: review plus apply, from staging), `IPAddressAllow` limits, what the OS separation does and does not cover

COMMIT 12 (migration, skill, docs)

- [x] T033 [US3] LIVE: `migrate-system` and `diagnose`; as the agent's user confirm `tokens.json`, `changesets.json` and the binary are unreadable or unwritable and `.env` holds no controller key; stage as the agent; attempt approval (expect refusal); approve with the helper and apply; let one lapse past the window; confirm the gateway needed a restart after migration; record in `verification.md`

## Phase 6: User Story 4 - Reuse the install pattern (P4)

**Goal**: install, upgrade and remove through the helper only; tampering aborts cleanly (SC-002, SC-006, FR-017).

- [x] T034 [P] [US4] Extend `tests/unifi/test_helper.py`: upgrade keeps the old version until the new one passes `--version`; a failed upgrade leaves the previous install working; `extbin_remove` keeps config, credentials, state and audit and `--purge` deletes them; the `proxmox` and `unifi` entries coexist in one pin file
- [x] T035 [US4] Wire `unifi-enable.sh remove` and the documented upgrade path (copy `changesets.json` first) to the helper; add a note to `docs/ADDING-AN-MCP.md` that UniFi is the second user and needed no helper change
- [x] T036 [US4] LIVE: tamper with a downloaded tarball and then its bundle (expect abort, nothing installed); upgrade between two real pinned versions when a second release exists; remove; record in `verification.md`

COMMIT 13 (upgrade and remove tests, docs)

## Phase 7: User Story 5 - Direct-commit opt-in (P5)

**Goal**: one flag sets `--allow-direct-commit` and adds exactly `unifi_client_action`; it gates only the seven actions upstream gates, and `locate` and backups are outside it (FR-008, SC-003).

- [x] T037 [P] [US5] Extend `tests/unifi/test_modes.py`: flag off leaves `unifi_client_action` out of the token and `--allow-direct-commit` out of the unit while `unifi_device_action` and `unifi_backup_action` stay in; on adds `--allow-direct-commit` and exactly `unifi_client_action`; ignored in `read-only`; the flag never changes `locate` or backup availability
- [x] T038 [US5] Implement `UNIFI_ALLOW_DIRECT_COMMIT` in `scripts/unifi_enable.py`; add the flag, the refusal message naming it, the seven gated actions, the statement that `locate` and backups are not gated and the CR rule to the skill and `docs/UNIFI.md`

COMMIT 14 (direct-commit code and docs)

- [x] T039 [US5] LIVE: with the flag off confirm the seven actions are refused and `locate` and a backup listing work; set it, `reconnect` a disposable client, verify and record in GAIT; record in `verification.md`

## Phase 8: Polish and verification

- [x] T040 VERIFY (test VM): measure `tools/list` of the pinned release for read-only, lab and lab with direct-commit (expected 13, 20, 21); set the catalog `estimate` and HUD `toolEstimate` from it
- [x] T041 VERIFY (test VM, LIVE): confirm a carried `audit.jsonl` appends under a freshly generated `audit-hmac.key` (research D3); if verification chains the HMAC, archive the old log under its own name, start a fresh one, and change `migrate-system` and its test (T028) accordingly; record the result in `docs/UNIFI.md` and `verification.md`
- [x] T042 VERIFY (test VM, LIVE): determine which user-unit sandbox directives start cleanly under `systemd --user` on the pinned release (start from 286's T049 result), render only those in the user unit, and record the set in `docs/UNIFI.md` and `verification.md`
- [x] T043 VERIFY (test VM, LIVE): confirm the real binary binds loopback HTTP on `127.0.0.1` with no `--allow-insecure-bind`, no TLS and no allowed-origin flag (the offline tests only pin that NetClaw does not pass them); record in `verification.md`
- [x] T044 [P] Add `tests/unifi/test_docs.py`: Principle XI presence (README, SOUL.md, TOOLS.md, skill, `.env.example`, `docs/UNIFI.md`, registration, catalog, HUD) and the posture sentences (lab waives approval only, two-person needs the system unit, apply is not atomic)
- [x] T045 Run the Principle XI checklist from `.specify/memory/constitution.md` and mark each item (including the non-applicable `mcp-servers/` README, explained in the PR)
- [x] T046 Close the deferral (FR-016): update the UniFi row and "unblocks when" text in `specs/097-open-territory-triage/TRIAGE.md` and the deferred counts and "cheapest deferrals" paragraph in `docs/COVERAGE-ROADMAP.md`, citing this spec and the live result from T020; keep the triage's EdgeOS-versus-controller distinction
- [x] T047 Run CONTRIBUTING verification and record actual commands and results in `specs/305-unifi-mcp/verification.md`: `python3 scripts/verify-spec-artifacts.py`; `python3 scripts/reconcile-mcp.py`; `python3 scripts/verify-catalog-coverage.py`; `python3 scripts/run-contract-tests.py --suite unifi`; the `proxmox` suite again
- [x] T048 Record the GAIT session log for the implementation work and reference it in `verification.md`
- [x] T049 Prepare the minor release with `scripts/prepare-release.py` (VERSION, changelog, release notes per `docs/RELEASING.md`); coordinate the number against current main
- [x] T050 Draft the milestone blog post for review (Principle XVII); if the WordPress server is unavailable, note it in the session log
- [x] T051 Open the PR with the spec number in the title, linking `specs/305-unifi-mcp/` and `verification.md`; state the platform label, the lab single-account limit, the non-applicable `mcp-servers/` README, and which live tests ran only on the test VM

COMMIT 15 (T044 test, T040 estimates, T041 to T043 results); COMMIT 16 (T046 deferral docs); COMMIT 17 (verification.md, release files)

## Dependencies and order

- Phase 1 then Phase 2 block everything. T004 blocks every LIVE task, not offline work.
- US1 is the MVP and precedes US2; US2 precedes US3 and US5 (shared mode logic). US3 needs the system-unit form. US4's tests (T034) can start after Phase 2.
- Within a story: tests, then code, then skill and docs, then LIVE.
- Follow-up outside this spec (not a task, not a dependency): the helper's stricter cosign flags (`--certificate-github-workflow-repository`, `--certificate-github-workflow-ref refs/tags/v<version>`) are a separate small change to spec 286's `scripts/lib/external-binary.sh` and `tests/proxmox/test_helper.py`. T005 and T034 must keep passing against the helper as it stands when 305 is implemented, with or without that change.
- Parallel: T002/T003; T005 once T001 exists; T007/T008; T011/T012; T015/T016/T017; T021/T022; T024/T025; T027/T028; T031/T032.

## Strategy

MVP is Phases 1-3 (read-only, commits 1-7). Then lab (8-9), two-person (10-12), pattern tests (13), direct-commit (14), polish (15-17). Each COMMIT is reviewed and gated separately; if one exceeds about 400 lines, split it at the nearest task boundary.

# Tasks: R20B — Issue #310 closure and NetClaw 2.0 release preparation

**Input**: Design documents from `specs/210-r20b-closure-2-0/` (plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md)
**Tests**: Required. The spec makes the isolation suite itself a deliverable, and every change ships with tests (Constitution VIII).
**Loops**: Each phase runs bounded Ralph loops (≤5 iterations), logged in `checklists/ralph.md`.

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Create `specs/210-r20b-closure-2-0/checklists/ralph.md` (iteration log header) and `specs/210-r20b-closure-2-0/release/` with placeholder README stating "drafts; owner publishes"
  - *As built:* Done (`specs/210-r20b-closure-2-0/release/README.md`, `checklists/ralph.md`).
- [x] T002 Record baselines in `specs/210-r20b-closure-2-0/checklists/ralph.md`:
  - federation suite (`.contract-test-envs/n2n/bin/python -m pytest tests/n2n tests/test_*.py`)
  - HUD `npm test`
  - extension `npm test`
  - `flutter test`
  - the pre-existing env-only failures, by name
  - *As built:* Done. Federation: 4044 pass, 28 env-only failures identical to R20A (ralph TG0).

## Phase 2: Foundational (blocking)

- [x] T003 Create the `tests/isolation/considerations.json` skeleton with the 12 fixed consideration ids and titles from data-model.md, with empty `tests[]`
  - *As built:* Done. `tests/isolation/considerations.json`.
- [x] T004 Implement the `scripts/isolation-suite.py` runner per contracts/isolation-manifest.md:
  - manifest validation (exit 2)
  - pytest, node and vscode runner adapters, with `select`
  - treat a skip as a fail
  - `--no-keycloak` (exit 3, UNQUALIFIED)
  - `--only`
  - JSON and Markdown reports
  - *As built:* Done. `scripts/isolation-suite.py`, exit codes 0/1/2/3, JSON and Markdown report, `--mutate`, `--runtime`, `--check`.
- [x] T005 [P] Unit tests for the runner (manifest errors, skip → fail, exit codes, report shape) in `tests/test_isolation_suite_210.py`
  - *As built:* Done. `tests/test_isolation_suite_210.py`, 23 pass.

## Phase 3: User Story 1 — Isolation gate on every PR (P1) 🎯 MVP

**Goal**: every #310 consideration maps to passing tests that block merge.
**Independent test**: a seeded leak in each category turns the gate red. Removing it turns the gate green.

- [x] T006 [US1] Populate `tests/isolation/considerations.json` with the test refs from research.md R1 (Python, HUD, extension), each with its `select` filter. Link the R20A `live_receipts` from `specs/209-r20a-audit-enterprise-gaps/receipts/`. Tag each ref with `topology` (standalone or ha) and, for `sso-session-lifecycle`, with `provider`. The runner fails the manifest unless that consideration has fake-provider tests for entra, google, github, apple and oidc, and unless every consideration marked `ha_applicable` has an HA ref (FR-002)
  - *As built:* Done. 71 refs, each tagged with topology and provider; every R20A receipt it links exists.
- [x] T007 [US1] Add `scripts/lib/sso-client.test.mjs` and `scripts/lib/sso-device.test.mjs` to the manifest under `sso-session-lifecycle` and `credentials-tokens` (FR-006). Fix any test that fails outside the developer machine
  - *As built:* Done. Both SSO client test files are in the manifest and pass, so they now run in CI through the gate (FR-006).
- [x] T008 [US1] Fill coverage gaps the manifest exposes. Every consideration needs at least one cross-user assertion: user B cannot read, act on or observe user A's item. Include "role revoked while a Canvas or terminal is open: the next action is refused". New tests go in `tests/n2n/test_isolation_gaps_210.py` and `ui/netclaw-visual/src/hud-server/isolation-gaps.test.js`
  - *As built:* Done. A revoked-role test was added to `private-workspace.test.js` instead of a new file, because it reuses that file's fixture. The WebSocket note is in the manifest.
- [x] T009 [US1] Create `.github/workflows/isolation-ci.yml`:
  - triggers on every `pull_request` and on `push` to main, with no path filter
  - Keycloak 26 service in dev mode with the R20A realm import, and `NETCLAW_KEYCLOAK_URL` set
  - Python 3.12 with the n2n requirements
  - Node 24 with the HUD and scripts/lib dependencies
  - runs `scripts/isolation-suite.py` and uploads the reports
  - *As built:* Done. `.github/workflows/isolation-ci.yml`.
- [x] T010 [US1] Add a CI-usable Keycloak realm import (no secrets, fixture users only) under `labs/cloud/r20a/keycloak/realm-ci.json`. Make `tests/n2n/test_keycloak_matrix_209.py` keycloak cases pass against it locally (`kc.sh up`)
  - *As built:* Done differently: no `realm-ci.json`. CI runs `labs/cloud/r20a/keycloak/kc.sh up`, which generates TLS, secrets and the realm on the runner. All Keycloak cases pass locally.
- [x] T011 [US1] Write mutations in `tests/isolation/mutations/<id>.patch`, one canonical leak per consideration. Implement `--mutate` in `scripts/isolation-suite.py` (temporary worktree) and record caught/missed for all 12 in `specs/210-r20b-closure-2-0/checklists/ralph.md`
  - *As built:* Done. 12/12 caught (ralph TG1 iteration 3).
- [x] T012 [US1] Run the full gate 3× consecutively, locally with Keycloak up, and confirm identical results (SC-002). Push the branch and confirm `isolation-ci` is green on the PR. Record run URLs
  - *As built:* 3 consecutive local runs gave identical results (exit 0). `isolation-ci` passed on draft PR #398 on its first CI run (Actions run 48385028856). It passed again locally after Fork I and Fork H were merged.

## Phase 4: User Story 2 — Guided install and upgrade (P1)

**Goal**: a fresh guided enterprise install, and a 1.x→2.0 upgrade with rollback.
**Independent test**: quickstart steps 2–3.

- [x] T013 [P] [US2] Implement the `scripts/lib/setup-enterprise.sh` steps 1–7 from contracts/setup-enterprise.md:
  - use the `scripts/lib/tui.sh` menus
  - take each secret with `read -rs`, trim it, and write it 0600 to `<home>/netclaw-hud/sso/<id>.secret`; config stores the path only
  - show the per-provider registration steps and the callback URL
  - call `protected-owner.py bootstrap-local`, `retention-config.py write` and `defenseclaw-enable.sh`
  - As built:
    - Steps 1–7 live in `scripts/lib/setup-enterprise.sh`, on top of the new engine `scripts/enterprise-setup.py`.
    - A protected Border is control-only, so it gets its own home (`~/.netclaw/border`). The engine provisions that home, keeps secrets 0600 and refers to them by path only, and copies a private-CA issuer's certificate into the home.
    - The engine also writes `protected-hud.json` and the asset manifest, and `start-border` runs the daemon.
    - Deviation: a standalone Border uses the local identity authority, so it has no `access` key. `named-local` is the HA form (contracts/setup-enterprise.md updated).
- [x] T014 [US2] Wire a menu entry "NetClaw 2.0: multi-user and SSO" and `--enterprise --answers FILE` into `scripts/setup.sh`
  - As built: the menu "What would you like to set up?" offers platforms, NetClaw 2.0 or both. Without a terminal it takes the first choice, so 1.x scripted runs are unchanged. `--enterprise` alone runs only the enterprise section, and `--enterprise --answers FILE` runs it non-interactively. The 10 pre-existing `tests/test_setup*.py` failures are identical on e2ed86a1.
- [x] T015 [P] [US2] Tests for the guided setup in `tests/test_setup_enterprise_210.py`:
  - answers-file run produces a valid protected config and provider file
  - no secret appears in stdout or the log
  - empty or malformed secret refused
  - re-run is idempotent
  - open-lab conflict refused
  - As built: 14 tests (13 run, plus 1 node-gated check that the HUD accepts the written `sso.json`, which passed against the HUD's own `createSsoProvider`). They also cover the private-secret-file rule, refusing a runtime home as a Border home, the exact callback for all 5 kinds, Entra tenant/issuer and Apple prelinked defaults, the `setup.sh` entry point, and that single-user changes nothing.
- [x] T016 [P] [US2] Implement `scripts/netclaw-upgrade.py` per contracts/install-record.md:
  - commands `status`, `plan`, `upgrade`, `resume`, `rollback`
  - install record `netclaw-install.json` (data-model.md)
  - snapshot with a sha256 manifest
  - journal checkpoints
  - refusals
  - count-verify step
  - As built:
    - Steps: snapshot → switch_source → migrate → verify → finalize.
    - Supports side-by-side and in-place (git pull and reflog) layouts.
    - `record` was added for setup.
    - Rollback sets the current home aside instead of deleting it.
    - Test seam: `NETCLAW_UPGRADE_FAIL_AFTER` (contracts/install-record.md updated).
- [x] T017 [P] [US2] Tests for the upgrade tool in `tests/test_netclaw_upgrade_210.py`:
  - refuse below 1.12.0
  - interruption at each step, then resume, and then rollback
  - sha256 mismatch on restore refused
  - counts decrease → fail
  - permissions
  - As built: 17 tests. They cover the 1.12.0 floor, plan writing nothing, a full upgrade then rollback, interruption after each of 4 steps then resume (4), the same then rollback (4), a corrupt snapshot, lost records, permissions, the need for `--yes`, in-place checkout rollback and status.
- [x] T018 [US2] Rehearse from v1.12.0:
  - make a `git worktree` of `v1.12.0` in a scratch HOME and seed data through that tree's own code paths
  - upgrade to the branch, verify, roll back and verify
  - store the evidence in `specs/210-r20b-closure-2-0/evidence/upgrade-1.12.0.md`
  - Done 2026-12-09: PASS (`evidence/upgrade-1.12.0.md`).
    - Data was seeded through the 1.12.0 code: memory facts, RAG documents, federation audit plus GAIT, and session lines.
    - The 1.12.0 daemon starts; the upgrade takes 1 s; the 2.0 daemon starts and every record reads back through 2.0 code.
    - Rollback works; the 1.12.0 daemon starts again and every record reads back through 1.12.0 code.
    - The target tree is the branch with `VERSION` 2.0.0 in the scratch copy only; the real bump is T049.
- [x] T019 [US2] Repeat the rehearsal from 1.27.1 (`fd4f42e7`, main before R20A) and store it in `specs/210-r20b-closure-2-0/evidence/upgrade-1.27.1.md`
  - Done 2026-12-09: PASS (`evidence/upgrade-1.27.1.md`), the same method and the same counts as T018.
- [x] T020 [US2] Time a fresh guided install in a scratch HOME with local Keycloak, through to a signed-in admin with SSO (SC-004). Record it in `specs/210-r20b-closure-2-0/evidence/fresh-install.md`
  - Done 2026-12-09 (`evidence/fresh-install.md`):
    - `setup.sh --enterprise` was driven in a pseudo-terminal by `expect` against a separate local Keycloak fixture.
    - Result: the admin signs in (owner), and the Keycloak `engineer` signs in over SSO (JIT, operator). `visitor` is refused by the allow policy.
    - About 7 s of machine time over 19 prompts. No secret appears in the transcript.
    - SC-004 human time (provider console plus typing) is UNQUALIFIED: no person has timed it.

## Phase 5: User Story 3 — Identity, labels and role-aware actions in every client (P1)

**Goal**: user and role are visible, personal and shared items are labelled, and controls are hidden by capability.
**Independent test**: as a Viewer and as an Engineer in the HUD and in VS Code, a Viewer is offered no action they cannot perform.

- [x] T021 [P] [US3] HUD identity bar showing name, role and provider on every protected view, in `ui/netclaw-visual/src/dashboard/IdentityBar.jsx`, mounted from `OwnerSessionGate.jsx` and `NamedWorkspace.jsx`
  - As-built (Fork H, 98ff2aaa): `IdentityBar.jsx` + `identity-model.js` show name · account role (Identity administrator / Operator) · R17 resource roles inferred from `capabilities` · sign-in method (provider label or local account). The raw subject is no longer shown. Mounted once in `OwnerSessionGate.jsx`, which wraps `NamedWorkspace`, so it is on every protected view without a second mount.
- [x] T022 [P] [US3] HUD `Personal`/`Shared` badges on Chat, Canvas, terminal, memory and knowledge items in `ui/netclaw-visual/src/dashboard/NamedWorkspace.jsx`, `TeamKnowledge.jsx` and `personal-memory` views, driven by the server `scope` fields
  - As-built (Fork H, 98ff2aaa): `ScopeBadge` on workspace items (Chat, Canvas, terminal and notes are all workspace kinds), the workspace heading, personal memory, and team knowledge (approved and suggestions = Shared). Deviation: workspace items and memory carry no server `scope` field. They are subject-scoped by construction, so the badge is derived from the store the item comes from (`scopeBadge(source)`).
- [x] T023 [US3] Hide HUD controls by role from the `capabilities` result in Chat, Canvas and terminal (`NamedWorkspace.jsx`, `ResourceAccess.jsx`). Tests go in `ui/netclaw-visual/src/dashboard/role-visibility.test.js` (the Viewer case)
  - As-built (Fork H, 98ff2aaa): R17 controls in `ResourceAccess.jsx` were already capability-gated. `role-visibility.test.js` (6 tests) proves a Viewer sees no review/approve/execute/prepare/policy/audit control, an Engineer does see prepare, and admin screens never render for an operator. Workspace Chat/Canvas/terminal have no role gate on the Border (they are the signed-in account's own items, ownership-checked), so nothing there is hidden by role.
- [x] T024 [US3] Remove `NETCLAW_HUD_LEGACY_LOCAL` (FR-015):
  - delete the legacy branch in `ui/netclaw-visual/server.js` and `src/security/local-auth.js`
  - refuse with `legacy_local_removed`
  - update `local-auth.test.js`, `route-inventory.test.js` and `docs/LOCAL-ACCESS-KEYS.md`
  - As-built (Fork H, 7db7db38): `server.js` exits with `legacy_local_removed` when `NETCLAW_HUD_LEGACY_LOCAL` is set at all. The legacy branch, `legacy`/`warn` params and fallthrough are gone from `local-auth.js`; tests and `docs/LOCAL-ACCESS-KEYS.md` are updated.
- [x] T025 [P] [US3] VS Code `Personal`/`Shared` labels in Chat and Canvas, and role-hidden actions, in `extensions/netclaw-vscode/src/views/chat.ts`, `canvas.ts` and `named-workspace.ts`. Tests go in `extensions/netclaw-vscode/test/scope-labels.test.mjs`
  - As-built: `src/views/scope-labels.ts` (`scopeOf`, `scopeBadgeHtml`, `scopedTitle`, `scopeDescription`) labels Chat, Canvas, the Private workspace, Personal memory, Team knowledge and suggestions. Role gating is unchanged and is asserted by the tests. Results: `scope-labels.test.mjs` 6/6; affected extension suites 58/58 on Node 24; `tsc` clean.
- [x] T026 [US3] Extend `extensions/netclaw-vscode/test/editor-r20a-t2.cjs` and `scripts/editor-r20a.mjs` with `approval_decide`, `memory_save_correct_erase`, `knowledge_publish_review` and `scope_labels_role_hidden`. Run against a local W0 three-node group ($0) and record the results in `specs/210-r20b-closure-2-0/evidence/vscode-host.md`
  - As-built: `test/editor-r20b-t026.cjs` and `R20A_T2_SUITE` in `scripts/editor-r20a.mjs`. The driver now refuses a run without a report. Ran on W0 `r20a-20261209-d6c6`; torn down, verified zero.
    - Proven in the extension host: connect, trust, named sign-in, scope labels, memory capture and memory correction.
    - Proven live through the HUD edge: knowledge publish and review, and the independent approval.
    - UNQUALIFIED in the host (Ralph bound reached): memory erase, the knowledge, approval and account-role steps.
    - Fixed a spec 209 Border regression: the `inspect_many` reviewer inbox and its receipt. Regression test added.
    - Details: `evidence/vscode-host.md`.
- [x] T027 [P] [US3] Mobile CLI-04: add `deleteKeyPair` to `mobile/netclaw-mobile/ios/Runner/EdgeIdentityPlugin.swift` and the Android `MainActivity.kt`, add it to `lib/ncfed/edge_identity.dart`, and call it from `_handleRemoveDevice` in `lib/main.dart`. Flutter test with a platform-channel fake in `test/remove_device_key_test.dart`
  - As-built: `deleteKeyPair` on iOS (`SecItemDelete`) and Android (`KeyStore.deleteEntry`); `EdgeIdentity.deleteKeyPair`; `lib/ncfed/remove_device.dart`, called from `_handleRemoveDevice`. Results: flutter analyze clean; flutter test 568 pass; iOS simulator build pass. Android and the physical device are UNQUALIFIED.
- [x] T028 [US3] G12/G13 decisions with evidence in `specs/210-r20b-closure-2-0/evidence/g12-g13.md`:
  - VS Code is affected (T025, T026)
  - Mobile is affected (T027), with no change to other flows and a reason
  - simulator vs physical device, and the Android declaration
  - As-built: `evidence/g12-g13.md`. G12 and G13 are both AFFECTED. The physical iPhone and Android are UNQUALIFIED.

## Phase 6: User Story 4 — HUD administration (P2)

**Goal**: admin screens for accounts and links, roles, audit, retention and recovery status. Each is refused and audited for non-admins.
**Independent test**: quickstart step 4.

- [x] T029 [US4] Make `account_summary` return a `links[]` array (provider id, issuer host, display name, linked_at, fallback state; no raw subject) in `mcp-servers/protocol-mcp/bgp/federation/local_accounts.py` and its HA counterpart. Tests in `tests/n2n/test_account_links_210.py`
  - As-built (Fork H, 7db7db38): served by a separate admin action `account_links` (standalone `LocalAccounts.account_links`, HA `GroupIdentity.account_links`) rather than inside GET `/accounts`, so the strict directory validator is untouched. Each link has issuer host, issuer, last admitted time and state (active/refused), plus per-account `password_fallback`; never the provider subject. Deviation: no `display_name`/`linked_at` (not stored); the HUD shows the issuer host. 9 tests in `tests/n2n/test_account_links_210.py`.
- [x] T030 [US4] Add the operator actions `retention_read`, `retention_write` (admin, CSRF, audited, CLI validator) and `recovery_status` (admin, read-only), and audit filters plus `scope: workspace`, in `ui/netclaw-visual/src/hud-server/protected-operations.js` and the daemon handlers. Tests in `protected-operations.test.js`, covering the non-admin 403 and the audit record
  - As-built (Fork H, 7db7db38): new daemon method `owner.admin` (`admin_actions.py`) with `account_links`, `identity_audit` (actor/event/outcome/since/until filters, paging), `retention_read`, `retention_write` and `recovery_status`. `retention_write` is validated by `retention.write` with its digest audited, and is refused with `retention_write_group_unsupported` on HA groups because each Border keeps its own file. `recovery_status` is read-only (`actions: host_cli_only`). Every call is admin-gated and CSRF-checked, and refusals are audited as `admin_refused`. The HUD routes these through `/api/hud/operator/access` under `identityAdministration`. Deviation: `scope: workspace` (cross-user workspace audit) is NOT implemented, because it needs a cross-user read design. Filters apply to the identity audit; the R17 named audit keeps its hash-chained time window.
- [x] T031 [P] [US4] Admin screens in `ui/netclaw-visual/src/dashboard/`:
  - Linked accounts inside `AccountManagement.jsx`, with fallback allow/revoke
  - `AuditView.jsx` (paged, filtered table)
  - `RetentionSettings.jsx`
  - `RecoveryStatus.jsx` (status plus host CLI instructions)

  Mount them by capability in `OwnerSessionGate.jsx`
  - As-built (Fork H, 98ff2aaa): one `AdminScreens.jsx` holds the Audit, Retention and Recovery views (not three files) and mounts only for an identity administrator. The linked sign-in column and fallback allow/revoke are in `AccountManagement.jsx`. Break-glass actions stay host-CLI; the Recovery view shows status plus the exact CLI commands.
- [x] T032 [US4] Run the admin journey live on local W0: grant and revoke a role, see both in Audit, change retention, view recovery status, and run a CLI recovery drill (`protected-owner.py open-recovery`/`restore-admin`) that then shows in the HUD. Record it in `specs/210-r20b-closure-2-0/evidence/hud-admin.md`
  - As-built (Fork H): run `r20a-20261209-55e6` (W0, $0). 17/17 steps pass on site `t1admin3` via `labs/cloud/r20a/admin-journey.mjs`; torn down, verified zero. Evidence: `evidence/hud-admin.md`.

## Phase 7: User Story 5 — Runtimes (P2)

**Goal**: OpenClaw and Hermes pass the same isolation cases; the raw harness works and is documented as single-user.
**Independent test**: quickstart step 6.

- [x] T033 [US5] Allow `runtime_kind: hermes` for a control-only protected Border in `scripts/lib/protected_role.py` (border path) and in `ui/netclaw-visual/src/hud-server/protected-server.js` (`kind` in `openclaw|hermes`). Verify that the private workspace worker does not depend on the Border's runtime kind, with tests in `tests/n2n/test_hermes_border_210.py`
  - As-built (Fork R, 39ba0257): `border_harness_check` in `scripts/lib/protected_role.py` accepts a control-only Hermes Border (no `config.yaml`/`config.yml`; an `openclaw.json`, if present, must be the control-only marker). A Hermes member stays limited to the named diagnostic profile (`cloud_harness_unqualified` otherwise). The HUD accepts `kind: hermes`; the private workspace binds openclaw|hermes per binding and never depends on the Border's kind (`workspace-runtime.js`). T034 hook: `NETCLAW_ISOLATION_RUNTIME=openclaw|hermes` in `protected-server.test.js` and `tests/n2n/test_hermes_border_210.py::test_isolation_runtime_border_validates`.
- [x] T034 [US5] Parametrize the Border-side considerations by `runtimes` in `tests/isolation/considerations.json`, add `--runtime` to the runner, and run both runtimes in `isolation-ci.yml`
  - *As built:* Done. `endpoint-authz` and `border-not-admin` declare `runtimes: [openclaw, hermes]`. Their runtime-reading refs (`protected-server.test.js`, filtered, and `tests/n2n/test_hermes_border_210.py`) carry `runtime_param`, so the runner runs each once per runtime: 4 runtime-specific runs in all. Without `--runtime` every declared runtime runs, so `isolation-ci.yml` covers both with no change. Guard test: `test_declared_runtimes_are_exercised_by_a_runtime_param_ref`. The full gate passes locally (74 refs).
- [x] T035 [US5] Bounded loop (≤5) for Hermes member named-execution parity beyond the diagnostic profile. If parity is not shown, record the declared 2.0 limit in `specs/210-r20b-closure-2-0/evidence/runtimes.md` and the Admin guide
  - As-built (Fork R, ecbdcbec): parity not shown after two iterations. It needs a qualified Hermes agent image, pinned Hermes hosted/ollama adapters and a live sandbox qualification. Recorded as the DECLARED 2.0 LIMIT in `evidence/runtimes.md`. The Admin-guide sentence lands with T038, because `docs/ADMIN-GUIDE.md` does not exist yet.
- [x] T036 [P] [US5] Write `docs/RAW-HARNESS.md`: Claude Code and Codex, a `.mcp.json` example, the skills path, and the single-user statement (no multi-user, RBAC or attribution claims)
  - As-built (Fork R, ecbdcbec): `docs/RAW-HARNESS.md`.
- [x] T037 [US5] Verify the raw harness with `claude -p`, running one skill and one stdio MCP tool, and add an import/stdio smoke test to CI in `tests/test_raw_harness_210.py`. Record in `specs/210-r20b-closure-2-0/evidence/runtimes.md`
  - As-built (Fork R, ecbdcbec): `claude -p` ran one skill and one stdio MCP tool (Claude Code 2.1.340; see `evidence/runtimes.md`). The smoke test is `tests/unit/test_raw_harness_210.py`, because CI collects `tests/unit` and not top-level tests. Codex is documented only and stays UNQUALIFIED.

## Phase 8: User Story 6 — Docs and traceability (P2)

- [x] T038 [P] [US6] `docs/ADMIN-GUIDE.md`:
  - providers: Entra, Google, GitHub, Apple and OIDC/Keycloak, each with registration, callback and secret steps
  - roles and grants, approvals, audit, retention, break-glass, HA, upgrade and rollback, recovery, limits (including R20A waivers and Hermes)

  Link the deep docs rather than copying them
  - *As built:* Done. `docs/ADMIN-GUIDE.md`, 14 sections, linking the deep references. Every relative link resolves once T036/T039/T040 land.
- [x] T039 [P] [US6] `docs/USER-GUIDE.md`: sign-in, conversations, memory, knowledge and approvals for the HUD, VS Code and Mobile
  - *As built:* Done. `docs/USER-GUIDE.md`: what is personal vs shared, sign-in and sign-out per client (HUD, VS Code, Mobile, CLI), workspace, memory, knowledge, approvals, Mobile notes, and single-user mode.
- [x] T040 [P] [US6] `docs/MOBILE-PLATFORM-LIMITS.md` (simulator vs physical, iOS vs Android, the T065 UNQUALIFIED journeys) and `docs/UPGRADE-2.0.md` (migration notes, the legacy switch removal, the 1.12 floor)
  - *As built:* Done. `docs/MOBILE-PLATFORM-LIMITS.md` (iOS physical vs simulator per journey; Android declared unqualified; edge-only paths do not apply to a protected Border) and `docs/UPGRADE-2.0.md` (upgrade, rollback, refusal below 1.12, what changes in 2.0).
- [x] T041 [US6] README.md rewrite:
  - a top section covering what NetClaw 2.0 is, the deployment shapes, the enterprise features and the guide links
  - remove duplicate sections and the stale "R15-R17 later" lines (:410, :413, :427)
  - keep the integration catalog below
  - *As built:* Done. A 2.0 top section (what it is, deployment shapes, enterprise features, guide links). The stale "R15-R17 later" lines in the GCP and Azure warnings now state accurately that the scripted cloud path is open-lab and that protected cloud Borders are qualified in the R20A matrix. The duplicate `## Enterprise Security` section is removed, and the integration catalog is unchanged. Admin guide §1 is corrected the same way.
- [x] T042 [US6] Add the #310 traceability table to README.md, copying the rows from `docs/roadmap/issue-310/README.md` "Issue #310 traceability". Link every row to evidence (spec verification.md anchors, R20A receipts, the isolation report). Check that every link resolves (`tests/test_readme_traceability_210.py`)
  - *As built:* Done. The 21-row table, in a collapsible block under the 2.0 section, links each row to its spec verification, R20A receipts, the committed isolation report (`evidence/isolation-report.md`) or the HUD journey. `tests/test_readme_traceability_210.py` (3 pass) checks row parity with the roadmap, that every row has evidence, and that every link resolves. The last row links the release kit until the T046 closing-comment draft lands.

## Phase 9: Carry-overs (hygiene, FR-028–FR-030)

- [x] T043 [P] Team-knowledge scope storage dedup (`scopes/<sha256>` content-addressed, rows reference by hash) in `mcp-servers/protocol-mcp/bgp/federation/team_knowledge.py` and its HA counterpart, with migration of existing inline scopes. Tests in `tests/n2n/test_team_knowledge_dedup_210.py`
  - As-built (Fork R, af699a87): each scope is stored once under `team-knowledge/scopes/<sha256>` with an exact refcount; it is created on the first reference and deleted at zero. Rows carry `_lineage_refs`. Legacy inline rows stay readable, and the expiry sweep migrates them. A missing scope fails closed with `knowledge_scope_missing`. HA parity comes from `named_review_store.group_run`, which joins on the referenced scope keys. 10 tests (standalone and group).
- [x] T044 [P] Listen/advertise split in `labs/cloud/r20a/site.py`: etcd and rqlite listen on `0.0.0.0` or the private address and advertise the public address, so the `lo`/DNAT rewrite is no longer needed. Tests in `tests/test_r20a_campaign_209.py`
  - As-built (Fork R): new option `bundle.py group --listen`, one IP literal per node.
    - A split node binds etcd and rqlite on `listen` and advertises `--address` (`-http-adv-addr`/`-raft-adv-addr` and the etcd advertise URLs).
    - Its Border gets the private HA `listen` override for `cluster` and `in2n`, and reaches its own etcd on 127.0.0.1. `_cohort` uses `local_address()`.
    - The signed manifest is unchanged. A private bind address is added to the node's server certificate SANs. Without `--listen`, nothing changes.
    - Remaining gap, not verified live (zero spend): the HUD dials its own data node at the advertised origin, because `workspace-cohort.js` checks it against rqlite's reported `api_addr`. A NAT'd node therefore still needs a cloud that hairpins to its own public address, or a local OUTPUT DNAT for that one origin.
    - Tests are in `tests/test_r20a_bundle_209.py`, where the bundle tests live; the campaign file covers the cloud CLIs.
- [x] T045 [P] `labs/cloud/r20a/bundle.py` provisions `secrets/runtime.json` worker bindings and an optional `site.teamKnowledge`. Tests in `tests/test_r20a_campaign_209.py`
  - As-built (Fork R):
    - `--workspace-subject` (repeatable) provisions one single-subject mTLS worker per subject on each node, at `workspace/w<k>/worker.json`, with its own CA and a loopback server certificate pinned by fingerprint. It also writes the matching `runtime.json` bindings.
    - `site.py` runs the workers as `workspace<k>` components, started before the HUD.
    - The default harness is `labs/cloud/r20a/runtime/openclaw-unavailable.mjs`: there is no model, and messages and memory are saved before dispatch.
    - `--team-knowledge-python` and `--team-knowledge-model` write `site.teamKnowledge` and the Border's `team-knowledge.json`, which carries the HUD cohort's placement digest. The test checks that digest against the JS computation.
    - Tests are in `tests/test_r20a_bundle_209.py`.

## Phase 10: User Story 7 — Closure and release kit (P3) — ends at the release gate

- [x] T046 [P] [US7] `specs/210-r20b-closure-2-0/release/closing-comment-draft.md`: answers to the five maintainer questions from issue #310, each linking evidence. Not posted
  - *As built:* Done (draft, not posted). Each of the five #310 questions is answered with links to evidence. It is linked from the last README traceability row.
- [x] T047 [P] [US7] `specs/210-r20b-closure-2-0/release/blog-draft.md`: the 2.0 post (Constitution XVII), DRAFT
  - *As built:* Done (DRAFT). The Constitution XVII 2.0 post: features, how we know it holds, how to get it, limits. No IDs, emails or IPs.
- [x] T048 [US7] `scripts/prepare-release.py`, `scripts/test-prepare-release.py` and `.github/workflows/release-metadata.yml` accept `2.x.y` (tag pattern `v[12].*.*`), with tests
  - *As built:* Done. `VERSION_RE` accepts `[12].x.y`, and a new `--bump major` allows only 1.x → 2.0.0. The `release-metadata.yml` tag pattern is `v[12].*.*`. Tests: 7 pass (new: major bump, 2.x patch and minor, refusal of 3.x, rejection of `3.0.0`, `0.9.0` and `2.0.0-rc1`). `--check` on the tree passes.
- [x] T049 [US7] Coordinated bumps to 2.0.0 in `VERSION`, `ui/netclaw-visual/package.json` (+lock), `extensions/netclaw-vscode/package.json` (+lock, README) and `mobile/netclaw-mobile/pubspec.yaml` (`2.0.0+8`). Add changelog entries (root `CHANGELOG.md`, `extensions/netclaw-vscode/CHANGELOG.md`, new HUD and Mobile changelogs) and `docs/releases/2.0.0.md`
  - *As built:* Done. `prepare-release.py --bump major --spec 210 --apply` set VERSION 2.0.0 and created the CHANGELOG and `docs/releases/2.0.0.md` skeletons, which are now completed. HUD `package.json`/lock 1.0.0 → 2.0.0, VS Code `package.json`/lock 1.6.2 → 2.0.0 (README and CHANGELOG), Mobile `pubspec.yaml` 1.0.4+7 → 2.0.0+8. New `ui/netclaw-visual/CHANGELOG.md` and `mobile/netclaw-mobile/CHANGELOG.md`. `prepare-release.py --check` passes at 2.0.0. No tag, publish or upload.
- [x] T050 [US7] Build the artifacts locally (`.vsix`, HUD dist, iOS simulator app, Android debug APK) and run `specs/210-r20b-closure-2-0/release/reverify-checklist.md` against them, including "a 1.x client against a 2.0 Border works within the compatibility statement or shows a clear upgrade message"
  - *As built:* Done (Fork V, 435e5cb9; W0 run torn down, verified zero). VSIX, HUD dist and iOS simulator app: PASS. Android: UNQUALIFIED (no SDK). The live 1.6.2 extension and Mobile 1.0.4 (code reading) cannot sign in to a multi-user 2.0 Border and show no upgrade message. The docs claimed they did, so the docs are corrected in three places. Open-lab with 1.x clients: UNQUALIFIED.
- [x] T051 [US7] Write `specs/210-r20b-closure-2-0/verification.md`, mapping every FR and SC and the brief's acceptance rows to evidence or an explicit UNQUALIFIED or FIXTURE-ONLY. Run the Artifact Coherence Checklist (Constitution XI) and `scripts/reconcile-mcp.py`
  - *As built:* Done. `verification.md`: every FR and SC mapped to evidence or to UNQUALIFIED, FIXTURE-ONLY or DECLARED. Coherence checklist in §6. `reconcile-mcp.py` in §7: only `startup` fails, the same as `origin/main` (host Python environments).
- [x] T052 [US7] Append the GAIT session summary to `specs/210-r20b-closure-2-0/gait-session-log.md`, push the branch and open a PR (not merged). **STOP: report to the owner. Do not tag, publish, upload or announce. R21 follows.**
  - *As built:* Done. `gait-session-log.md` written; branch pushed and PR #398 updated (draft, not merged). STOPPED at the release gate: no tag, publish, upload or announcement. R21 follows.

## Added during implementation

- [x] T053 [US6] Document R17 named member execution as the 2.0 per-installation opt-in in `docs/ADMIN-GUIDE.md`: what it enables, how to set `NETCLAW_R17_NAMED_EXECUTION=1` in a qualified role contract, and how to use it as an emergency off-switch. Make the guided setup summary (`scripts/enterprise-setup.py`) print that step when the role is Border with members planned. Raise the default in the milestone report for the owner to confirm.
  - *As built:* Done. `docs/ADMIN-GUIDE.md` §7 documents the opt-in and the emergency off-switch. The `enterprise-setup.py` summary prints the step, asserted in `tests/test_setup_enterprise_210.py`. It is raised for the owner in the milestone report.
  - *Superseded by T054 (owner decision 2026-12-09: on by default).*
- [x] T054 [US5] Make R17 named member execution on by default (owner decision 2026-12-09) in `scripts/lib/protected_role.py` and `mcp-servers/protocol-mcp/bgp/federation/named_delegation.py`. An absent value means on for eligible profiles, `0` is the off-switch, and an explicit `1` on an ineligible profile is still refused. Update the Admin guide §7, the upgrade doc, the release notes and the setup summary.
  - *As built:* Done. The launcher writes the resolved value into the service environment. `launch_opt_in` treats an absent contract value as on. `tests/n2n/test_named_role_206.py` gains a default-on test, and its `absent` fault becomes `disabled` (`0`, still refused for a Hermes member). Results: role, named and protected suites 923 pass; full `tests/n2n` 3609 pass, 17 skipped, 0 fail; isolation gate PASS 12/12.
- [x] T055 [US3] Client version check with an update option (owner decision 2026-12-09). The Border adds `netclaw: {version, minimumClient}` to `/api/runtime` (`ui/netclaw-visual/src/shared/version-info.js`, `server.js`). VS Code adds `src/client/version.ts`: discovery and connect throw `ClientOutdatedError` with an **Update NetClaw** action, and a 1.x Border gives a warning notice. Mobile adds `lib/cloud/client_version.dart`: a `client_outdated` error, an **Update NetClaw** button to a fixed store listing, and a notice for a 1.x Border.
  - *As built:* Done. HUD 708 tests (707 pass, 1 skipped, 0 fail) including `version-info.test.js`. VS Code `tsc` is clean and 259 tests pass (256 pass, 0 fail) including `version-gate.test.mjs`. Mobile `flutter analyze` is clean and 574 tests pass including `client_version_test.dart`. Released 1.x clients are unchanged and still show their generic refusal.

## Dependencies

- Phase 2 blocks US1 (T006–T012).
- T034 depends on T033 and T009.
- T042 depends on T012, T018–T020, T026, T032 and T037 (the evidence to link).
- T046–T052 depend on all earlier phases.
- US2, US3, US4, US5 and Phase 9 are independent of each other after Phase 2.

## Parallel examples

- After Phase 2: T013/T016 (installer), T021/T022/T025/T027 (clients), T029 (links), T036 (doc), and T043/T044/T045 (carry-overs) touch disjoint files.
- Docs: T038, T039 and T040 together.

## Implementation strategy

MVP = Phases 1–3 (the isolation gate green on the PR). Then US2 and US3 (P1), then US4–US6 and the carry-overs, then US7 up to the release gate.

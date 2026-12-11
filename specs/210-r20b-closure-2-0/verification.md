# Spec 210 verification: R20B, #310 closure and 2.0 release preparation

**Branch:** `210-r20b-closure-2-0` (PR #398, draft, not merged). **Date:** 2026-12-09.

**Status values:**
- **PASS:** shown by the evidence cited.
- **FIXTURE-ONLY:** deterministic tests, with no live run.
- **UNQUALIFIED:** not shown, with the reason given.
- **DECLARED:** a documented 2.0 limit.

No cloud spend was made in R20B. Every live run was local W0 at $0 and was torn down with verified zero.

## 1. Functional requirements

| FR | Status | Evidence |
|---|---|---|
| FR-001 PR isolation suite blocks merge, no cloud credential | PASS | `.github/workflows/isolation-ci.yml`, Actions run 48385028856 (PR #398); [isolation report](evidence/isolation-report.md); `scripts/isolation-suite.py` (a skip counts as a failure) |
| FR-002 Standalone + loopback HA, every provider via fakes, containerized Keycloak | PASS | Manifest `tests/isolation/considerations.json` (74 refs): HA refs per consideration, `sso-session-lifecycle` provider refs (entra, google, github, apple, oidc), real Keycloak in CI (`kc.sh up`) |
| FR-003 Every #310 consideration maps to named tests; the report shows the mapping | PASS | [isolation report](evidence/isolation-report.md) (12/12); manifest validation in `tests/test_isolation_suite_210.py` (24 pass) |
| FR-004 Report links R20A live receipts | PASS | `live_receipts` in the manifest, rendered in the report; FIXTURE-ONLY where no receipt exists |
| FR-005 | Removed | Owner decision 2026-12-09: no nightly run |
| FR-006 SSO client/device-flow tests in CI | PASS | T007: `scripts/lib/sso-client.test.mjs` and `sso-device.test.mjs` in the manifest, run by isolation-ci |
| FR-007 Guided fresh install (role, multi-user, providers, first admin, retention, DefenseClaw) | PASS (scripted) | [fresh-install](evidence/fresh-install.md); `tests/test_setup_enterprise_210.py` (14 pass); contract `contracts/setup-enterprise.md` |
| FR-008 Upgrade retains data; unsupported versions refused | PASS | [upgrade from v1.12.0](evidence/upgrade-1.12.0.md), [from 1.27.1](evidence/upgrade-1.27.1.md); `tests/test_netclaw_upgrade_210.py` |
| FR-009 Rehearsed rollback | PASS | The same two evidence files (rollback with every count kept) |
| FR-010 Interrupted install or upgrade resumable or reversible | PASS | `resume` and `rollback` with the `NETCLAW_UPGRADE_FAIL_AFTER` seam, in `tests/test_netclaw_upgrade_210.py`; setup steps are idempotent |
| FR-011 HUD user and role, Personal/Shared, permitted actions only | PASS | [HUD journey](evidence/hud-admin.md) steps 1, 13, 14; `role-visibility.test.js` (Viewer case). Chat, Canvas and terminal are per-user workspace items, so no role-hidden control exists there (Fork H deviation) |
| FR-012 HUD admin screens; recovery is status plus instructions | PASS | [HUD journey](evidence/hud-admin.md), 17/17 live steps. Deviations: workspace audit is not in the HUD Audit screen; retention on an HA group is refused in the HUD (host CLI) |
| FR-013 VS Code sign-in, current user, Personal/Shared, roles, approvals, memory, knowledge in an actual extension host | PARTIAL | [vscode-host](evidence/vscode-host.md), runs of 2026-12-09 and 2026-12-11. **Shown in the host:** connect, trust, named sign-in; workspace scope labels (Personal/Shared); memory capture, correction and **erase**; knowledge proposals (pending); the independent reviewer's approve and reject decisions, with the author unable to review their own; the engineer/reviewer/owner account-administration comparison. **UNQUALIFIED in the host:** published knowledge search, because the suite searched as the Approver-only reviewer, who lacks `read` by design. An API check on the same group found the approved entry, and not the rejected one, for the engineer. In the final host run (r20a-20261211-2534), memory passed again but the suite stopped earlier, at a Playwright click-stability timeout in the webview, so published search was not reached. It is still UNQUALIFIED. The harness now dispatches webview clicks (not yet exercised). Resource/catalog approvals were not run live (unit tests only). **Chat and Canvas** are refused by design on a cloud Border profile. The harness assertion of that refusal was not reached in the final run. Their labels are unit-tested |
| FR-014 Mobile impact decision per flow (G13) | PASS | [g12-g13](evidence/g12-g13.md); [Mobile platform limits](../../docs/MOBILE-PLATFORM-LIMITS.md) |
| FR-015 Legacy local-HUD switch removed, with migration note | PASS | T024 (Fork H, 7db7db38): `legacy_local_removed`; [Upgrading to 2.0](../../docs/UPGRADE-2.0.md) |
| FR-016 Remove this device deletes the identity key | PASS (simulator/tests) | T027: iOS `SecItemDelete`, Android `KeyStore.deleteEntry`; `test/remove_device_key_test.dart`; flutter test 568 pass; iOS simulator build. Physical device and Android UNQUALIFIED |
| FR-017 OpenClaw and Hermes Borders pass the same cases; Hermes member passes or a limit is documented | PASS / DECLARED | Hermes control-only Border: T033, [runtimes](evidence/runtimes.md); isolation gate runs `endpoint-authz` and `border-not-admin` on both runtimes (T034). Hermes member: DECLARED limit (diagnostic profile), [Admin guide §14](../../docs/ADMIN-GUIDE.md#14-limits-in-20) |
| FR-018 Raw harness keeps working, documented as single-user | PASS (Claude Code) | [RAW-HARNESS.md](../../docs/RAW-HARNESS.md); `claude -p` ran one skill and one stdio MCP tool ([runtimes](evidence/runtimes.md)); `tests/unit/test_raw_harness_210.py`. Codex: documented, not run |
| FR-019 README rewrite for 2.0 | PASS | README "NetClaw 2.0" section; stale R15–R17 lines corrected; duplicate section removed; `tests/test_readme_traceability_210.py` |
| FR-020 Admin guide topics | PASS | [ADMIN-GUIDE.md](../../docs/ADMIN-GUIDE.md), 14 sections |
| FR-021 User guide per client | PASS | [USER-GUIDE.md](../../docs/USER-GUIDE.md) |
| FR-022 Mobile platform limits | PASS | [MOBILE-PLATFORM-LIMITS.md](../../docs/MOBILE-PLATFORM-LIMITS.md) |
| FR-023 Every traceability row links evidence | PASS | 21/21 rows; links resolve (`tests/test_readme_traceability_210.py`) |
| FR-024 Draft closing comment, not posted | PASS | [closing-comment-draft](release/closing-comment-draft.md) |
| FR-025 Coordinated bumps, changelog, notes, migration notes, client re-verification | PASS (with recorded limits) | T049 bumps and changelogs; [release notes](../../docs/releases/2.0.0.md); [re-verification checklist](release/reverify-checklist.md), see §3 |
| FR-026 Stop at the release gate | PASS | No tag, `vsce publish`, store upload, release push or announcement. `git tag --points-at HEAD` is empty |
| FR-027 Blog draft, not published | PASS | [blog-draft](release/blog-draft.md) |
| FR-028 Team-knowledge scope dedup | PASS | T043 (af699a87): `tests/n2n/test_team_knowledge_dedup_210.py` (10 pass); knowledge suites 79/79 on the merged branch |
| FR-029 Listen/advertise split | PASS (offline) | T044 (5f9d0743): `bundle.py --listen`; `tests/test_r20a_bundle_209.py`. Not run live (no cloud spend); the HUD still reaches its own data node at its public address |
| FR-030 Lab bundle provisions workspace runtime and team knowledge | PASS (offline) | T045 (5f9d0743); bundle tests; used live by the T026 run |

## 2. Success criteria

| SC | Status | Evidence |
|---|---|---|
| SC-001 Every consideration mapped; a seeded leak is caught | PASS | 12/12 mutation patches (`tests/isolation/mutations/`), each caught through `--mutate` ([ralph.md](checklists/ralph.md) TG1) |
| SC-002 No credential; same result on three runs | PASS | Three consecutive identical local runs (T012); CI run with no cloud credential |
| SC-003 Receipt or FIXTURE-ONLY per consideration | PASS | [isolation report](evidence/isolation-report.md) |
| SC-004 Fresh install to signed-in admin with SSO in under 30 minutes | UNQUALIFIED (human time) | [fresh-install](evidence/fresh-install.md): the scripted run completes; no person has timed it |
| SC-005 Upgrade keeps 100% of records; rollback restores 1.x | PASS | Upgrade evidence for v1.12.0 and 1.27.1 |
| SC-006 Viewer offered 0 unpermitted actions; user and role visible | PASS (HUD, VS Code) | `role-visibility.test.js`; `scope-labels.test.mjs`; HUD journey steps 13–15. Mobile: physical iPhone shows user and role (R20A T065) |
| SC-007 Same case list on OpenClaw and Hermes; raw harness runs | PASS / DECLARED | Border-side cases on both runtimes (T034). Hermes member DECLARED. Raw harness: Claude Code |
| SC-008 100% traceability rows linked; guide topics exist | PASS | `tests/test_readme_traceability_210.py`; the guides |
| SC-009 Re-verification checklist passes or records reasons; zero tags or uploads | PASS | Every row passes or records its reason ([checklist](release/reverify-checklist.md)); no tags or uploads |

## 3. Release kit (T049–T050)

| Item | Status |
|---|---|
| Version bumps (Border/installer, HUD, VS Code 2.0.0; Mobile 2.0.0+8) | PASS: `prepare-release.py --check` gives "Release metadata: PASS (2.0.0)" |
| Changelogs (root, VS Code, new HUD, new Mobile), release notes, migration notes | PASS |
| VSIX (release build) | **Rebuilt 2026-12-09 from clean commit 4ddc9f35** (includes T054/T055): `netclaw-2.0.0.vsix`, sha256 `6c3b2d4fb0a261fb3d278b999ca03510d200978eaced80742aa118eb44d5442b`. The bundle contains the version gate. It is kept privately and not published (publishing waits for R21 by owner decision). |
| iOS IPA (release build) | **Built 2026-12-09** with `flutter build ipa` at 4ddc9f35: version 2.0.0, build 8, sha256 `7361554459dd0e295c6eead3c58b11a5d86adfba2407d8207f1c30c52588ba49`. Not uploaded (waits for R21). Android is out of scope (owner: not a real mobile client yet) |
| VSIX (first build, superseded) | Built with `npm run package` from clean commit b148371c: `netclaw-2.0.0.vsix`, sha256 `813b2a926b73a925ee33327e7bf685979b0d142bb1d08c32fa17bc70899c16b0` |
| HUD dist | PASS: on a live W0 standalone Border, the owner signed in and the identity bar and administrator screens rendered (Chrome, built dist) |
| iOS simulator app | PASS: installs, reports 2.0.0 (8) and reaches its first screen |
| Android debug APK | UNQUALIFIED: no Android SDK on the build host |
| VSIX install | PASS: installs as `netclaw.netclaw@2.0.0` in an isolated VS Code and activates in the real extension host (101 `netclaw.*` commands) |
| 1.x clients against a 2.0 Border | **Corrected docs, then T055 version check.** The real VS Code 1.6.2 client (live) and Mobile 1.0.4 (code reading) cannot sign in to a multi-user Border, and they show no upgrade message. Named Borders do not issue owner tickets (`ticket_disabled`). The earlier "shows an upgrade message" claim was false, and is replaced in UPGRADE-2.0, the release notes and Mobile limits with the exact messages and an "update clients first" instruction. A 1.x client against an open-lab 2.0 Border: UNQUALIFIED (the lab tooling builds protected Borders only). From 2.0 on, clients check `netclaw.minimumClient` and offer **Update NetClaw** (T055) |
| Teardown | W0 run verified zero; no run processes remain |

## 4. Test baselines on the merged branch

- **Isolation gate:** PASS, 12/12, 74 refs, both runtimes, with real Keycloak.
- **HUD unit suite:** 705/706 pass, 0 fail; after T055, 707/708 pass (1 skipped), 0 fail.
- **Federation `tests/n2n`:** about 3,600 tests, 0 failures beyond the known env-only baseline. After T054: 3609 pass, 17 skipped, 0 fail. One test was deselected because it needs an untracked `netbox-mcp-server` checkout (Fork R).
- **Knowledge suites:** 79/79 after merging Fork C's reviewer-inbox fix.
- **Spec 210 Python suites** (setup, upgrade, traceability, isolation, bundle, Hermes, dedup, raw harness): pass.
- **VS Code:** `tsc` clean; scope-label tests 6/6; affected suites 58/58 (Fork C). After T055: full `npm test` 256 pass, 0 fail.
- **Mobile:** `flutter analyze` clean, `flutter test` 568 pass (Fork C). After T055: 574 pass.

## 5. Defects found and fixed in R20B

0. **CI on PRs #396 and #398 was red, and earlier reports missed it** (found 2026-12-09 after T055). These checks also fail on `main` with identical tests: the `n2n`, `netconverter`, `setup-installer` and `unit` contract suites. Fixed here:
   - **HUD `workspace-cohort` (spec 209 T039 regression):** `verify()` answered from the 1-second leader cache, so after a leader stopped, the next query hit the dead node. `verify()` now always checks the live cohort, and a read retries once after a stale cached leader. This test is skipped without `rqlited`; it was reproduced and fixed in a Linux container with rqlite 10.8.1.
   - **HUD smoke tests (spec 209 FR-004):** `terminal-smoke`, `topology-api` and the real Hermes fixture called the local HUD without the owner key. They now send `X-NetClaw-Local-Key`. The earlier failure had hidden them.
   - **GCP/Azure docs parity:** the README warning edits had to match `scripts/lib/{gcp,azure}_warning.txt` and the guides. They now state the 2.0 position with identical text.
   - **VS Code:** the version gate blocked when the client version was unknown (`0.0.0`) in CI. An unknown version now never blocks.

1. **Team-knowledge reviewer inbox (a spec 209 regression, found live in T026):** the reviewer's inbox was always empty, and approval returned `knowledge_review_required`. Fixed in `team_knowledge.py`, with a regression test. A HUD unit test had mocked the broken call.
2. **VS Code test driver:** it reported success when the macOS launcher detached before the suite ran. It now fails without a report.
3. **Docs:** the scripted cloud guides were described as gaining sign-in with R15–R17. The README and Admin guide now state that those guides still deploy open-lab.

## 6. Artifact coherence (Constitution XI)

- **Spec ↔ tasks:** all 53 tasks map to the FR/SC rows above. T053 was added during implementation, and the spec clarification records the named-execution default.
- **Docs ↔ behaviour:**
  - The Admin guide §7 default-on and off-switch match `protected_role.py` and `named_delegation.py` (T054).
  - The upgrade doc matches `netclaw-upgrade.py` refusals.
  - The legacy-local removal matches the HUD.
  - The 1.x-client statement was checked in T050, found false, and corrected (§3).
- **Every relative link resolves** in README, ADMIN-GUIDE, USER-GUIDE, UPGRADE-2.0, MOBILE-PLATFORM-LIMITS and RAW-HARNESS.
- **`scripts/reconcile-mcp.py`:** see §7.
- **No IDs or emails:** no tenant, client, subject or group IDs, emails or IPs appear in evidence or drafts.

## 7. `reconcile-mcp.py`

- **In a clean checkout of this branch (commit b148371c):** every row passes except `startup` ("registered servers can actually start"). It fails only because this host lacks the per-server Python environments (`fastmcp_tasks`, `fastmcp.utilities.async_utils` and others). `origin/main` fails identically.
- **In the main working tree:** `dependencies` also fails, on `humanrail-mcp-server`. That folder is a gitignored local clone (`.gitignore:74`), not part of the repository, so it is not a branch change.

## 8. Open items for the owner

- **Named member execution:** DECIDED 2026-12-09: on by default (T054).
- **SC-004:** human timing of the fresh install is UNQUALIFIED.
- **FR-013 (updated 2026-12-11):** still PARTIAL.
  - Erase, the review decisions and the account-role comparison now pass in the host.
  - Published search in the host is UNQUALIFIED: the harness searched as a reviewer without `read` (fixed).
  - The final host run stopped earlier, at a webview click-stability timeout in the harness. Its fix is not yet exercised.
  - One more host run is needed.
  - Resource/catalog approvals were not run live.
  - No product defect was found and no extension code changed (§1).
- **Android:** no SDK and no device, so the APK is not built and Android is UNQUALIFIED.
- **1.x clients:** they cannot sign in to a multi-user 2.0 Border, and they give no upgrade hint (docs corrected). DECIDED 2026-12-09: 2.0 clients check the version and offer an update (T055).
- **R20A console clean-up:** the GitHub team and 2 OAuth Apps, the Google OAuth client, the Apple key.
- **PR #396** (R20A) is still open.
- **R21:** the owner-supplied assessment files in `specs/211-security-audit/` are untouched and untracked.

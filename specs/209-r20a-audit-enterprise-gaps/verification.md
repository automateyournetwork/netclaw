# Verification: R20A — audit remediation and enterprise identity gaps (spec 209)

**Status:** FINAL (2026-12-09). T076 reached campaign-wide verified zero on every surface, Entra included; the provider console deletions the owner holds (GitHub team and OAuth Apps, the Google OAuth client, the Apple key) are listed in §9 item 12.

**Branch:** `209-r20a-audit-enterprise-gaps` · **Audited base:** `fd4f42e7` · **Draft written at:** `2f132b0d`; **finalised at:** `15bcf1c9` (2026-12-09)

**Status vocabulary**
- **CLOSED:** fixed, with a regression test in the deterministic suite (cited).
- **LIVE:** also exercised in a real run, with a receipt or a ralph.md record.
- **FIXTURE-ONLY:** proven only by deterministic tests or protocol fakes.
- **UNQUALIFIED:** not proven; the reason is given.
- **DEFERRED:** out of scope by decision.
- **GAP:** a requirement with no evidence. It must be closed or explicitly waived before release (§9).

Every cited file was checked to exist at the draft commit. A test is cited as `file::name` (Python) or `file` "title" (JavaScript, Dart) when one test carries the claim, and as a file when the whole file does. Live evidence is in `receipts/` and in [checklists/ralph.md](checklists/ralph.md), cited by section (TG…). This document contains no tenant, client, subject or group IDs, no email addresses and no IP addresses.

## 1. Suites

| Suite | Baseline (audit.md, `fd4f42e7`) | Last recorded run (`4846f215`, tasks.md T072) | Final |
|---|---|---|---|
| Federation (`tests/n2n` and the docs-parity extras) | 3212 passed, 14 skipped | 4030 passed, 59 skipped, 28 failed (all environment-only, pre-existing) | CLOSED: 18 failures need the uninstalled `gcf` package (`test_gcf_serializer`, `test_bpp_tabular`); 10 are setup tests that fail identically on origin/main. T050a adds 14 tests; its affected files pass (52) in the main checkout (tasks.md T072) |
| HUD (`ui/netclaw-visual`) | 613 passed, 1 skipped | 696 tests; 1 timing-sensitive failure under parallel load | CLOSED: `src/dashboard/pal-avatar.test.js` passes 3/3 when run alone; the LB-probe regression (`5041bace`) adds 1 test (tasks.md T072) |
| VS Code (`check` + tests) | 238 passed, 3 skipped | check clean, 248 passed | CLOSED (tasks.md T072); the actual extension host is §7 (T073) |
| Flutter (`analyze` + tests) | analyze clean, 550 passed | analyze clean, 564 passed | CLOSED (tasks.md T072) |
| `scripts/verify-catalog-coverage.py` | — | PASS | CLOSED |
| `scripts/verify-spec-artifacts.py` | — | PASS | CLOSED |
| `scripts/reconcile-mcp.py` | fails locally on environment rows | fails locally only on `startup` and `dependencies` (the gitignored humanrail clone's unbounded `mcp` pin), as on main | CLOSED (environment-only; CI runs it on a clean checkout) |

## 2. Audit findings (SC-001)

| ID | Finding (short) | Status | Evidence |
|---|---|---|---|
| A-01 | Identity database read whole on every lock; no pruning | CLOSED | T010/T011, T028/T029 (`a27650c4`, `8a6d04b2`): `tests/n2n/test_identity_retention_209.py` (23 tests: zero content read, 100 MiB database, scrypt off the lock, per-table pruning). Growth: `tests/n2n/test_growth_standalone_209.py` (SC-005) |
| A-02 | Open-lab is anonymous | CLOSED | T013–T015 (`108d2e17`): `tests/n2n/test_open_lab_exclusion_209.py` (exclusion, read-only opt-in, strict-all), `ui/netclaw-visual/src/hud-server/protected-server.test.js`; `docs/SECURITY-MODES.md`. Open-lab is kept as an exclusive, read-only opt-in (Clarifications) |
| A-03 | Daemon HTTP API unauthenticated | CLOSED | T004–T007 (`0fdfe635`): `tests/n2n/test_daemon_api_auth_209.py::test_dangerous_routes_refused_without_key_and_state_unchanged`, `::test_refusals_never_reach_a_handler`, `tests/n2n/test_daemon_api_callers_209.py`, `ui/netclaw-visual/src/hud-server/runtime/daemon-key.test.js`; sweep `tests/n2n/test_route_inventory_209.py::test_daemon_route_refuses_forged_cross_origin_and_keyless` |
| A-04 | Legacy R14 path bypasses R17 and separation | CLOSED | T016/T017 (`6cd7c4bc`): `tests/n2n/test_legacy_path_named_209.py::test_named_mode_refuses_new_legacy_work_and_writes_nothing`, `::test_an_approval_issued_before_the_upgrade_fails_at_effect_time` |
| A-05 | Enrolled phone is owner-equivalent | CLOSED (deterministic); physical device UNQUALIFIED (edge-only, §7) | T018/T019 (`7b26b714`): `tests/n2n/test_device_binding_209.py::test_named_mode_suspends_every_phone_until_it_is_bound`, `tests/n2n/test_ha_device_binding_209.py` |
| A-06 | Linked local password survives IdP removal | CLOSED + LIVE | T020–T022 (`18bb5b92`): `tests/n2n/test_sso_password_lifecycle_209.py`, `tests/n2n/test_ha_sso_password_lifecycle_209.py`; `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 FR-007: a verified person refused by policy…". Live FR-007 (private run-tooling script, not in the repository) on T3a, T3c, T4a and T4c (ralph TG7-US3e) and T3b, T4b and T5 (TG7-US3g) |
| A-07 | Border holds ISE/NetBox credentials | CLOSED (NetBox, ISE and ServiceNow) | T047–T050 (`3c97df0a`): `tests/n2n/test_integration_reads_member_209.py` (SC-007 scan), `tests/n2n/test_ha_integration_reads_209.py`. ServiceNow: T050a (`4fe2daac`): the member signs its own change-record read (`netclaw.named.change-control.v1`); the Border holds only `{origin}` and refuses a token, CA or credential file with `integration_secret_on_border`; `tests/n2n/test_servicenow_member_read_209.py` (14) plus the updated 206 change tests; `docs/INTEGRATION-CREDENTIALS.md` |
| A-08 | Local HUD authenticates only by loopback and Origin | CLOSED (deterministic) + LIVE in VS Code (T073) | T008/T009/T009a (`de52172f`): `ui/netclaw-visual/src/security/local-auth.test.js`, `ui/netclaw-visual/src/security/server-access.test.js`, `extensions/netclaw-vscode/test/local-key.test.mjs`; `docs/LOCAL-ACCESS-KEYS.md`. The `NETCLAW_HUD_LEGACY_LOCAL=1` path is still present by design (FR-004) and is removed in R20B |
| A-09 | HA keys grow forever; snapshot export limit | CLOSED | T012, T030/T031 (`20896710`): `tests/n2n/test_ha_store_primitives_209.py`, `tests/n2n/test_ha_retention_209.py` (paging past 40,000 keys and 20 MiB); growth `tests/n2n/test_growth_ha_209.py` |
| A-10 | HA audit ring freezes the identity plane | CLOSED | T032/T033 (`12887433`): `tests/n2n/test_ha_audit_ring_209.py::test_sessions_keep_working_and_revocations_overflow_while_gait_is_stalled` |
| A-11 | GAIT append is O(N); audit greps the full history | CLOSED | T034/T035 (`77643f7f`): `tests/n2n/test_gait_segments_209.py` (11 tests), plus additions to `tests/n2n/test_protected_audit_171.py` and `tests/n2n/test_named_reviews_206.py` |
| A-12 | Team knowledge makes one call per entry | CLOSED | T038–T040 (`7c4bfde4`): `tests/n2n/test_team_knowledge_scale_209.py`, `ui/netclaw-visual/src/hud-server/team-knowledge.test.js` (10,000 entries, one embed call), `ui/netclaw-visual/src/hud-server/team-embedding.test.js`, `ui/netclaw-visual/src/hud-server/workspace-cohort.test.js` |
| A-13 | Recovery reason can carry the live factor | CLOSED | T043/T044 (`5a3c2975`): `tests/n2n/test_recovery_screening_209.py`, `ui/netclaw-visual/src/hud-server/secret-screen.test.js`, shared fixture `tests/fixtures/secret-screen-209.json` |
| A-14 | Team knowledge has a 1,024-entry hard cap and no delete | CLOSED | T038–T040: `tests/n2n/test_team_knowledge_scale_209.py` (quotas, delete, expiry, purged feed) |
| A-15 | No retention for conversations, workspace or audit; 30-day memory | CLOSED | T026/T027, T041/T042 (`c5c95c6d`, `5a3c2975`): `tests/n2n/test_retention_config_209.py`, `ui/netclaw-visual/src/hud-server/retention-config.test.js`, `ui/netclaw-visual/src/hud-server/retention.test.js`, `ui/netclaw-visual/src/hud-server/retention-growth.test.js`; `docs/RETENTION.md` |
| A-16 | R08 evidence over-claimed | CLOSED (documents corrected) | T067 (`4d7d0667`): dated amendments in `specs/179-border-ha-authority/verification.md`, `acceptance.md` and `evidence-matrix.md` |
| A-17 | R09 live claims exist only as prose; SC-002 not passed | CLOSED (documents corrected) | T068: amendments in `specs/182-multi-region-ha-borders/spec.md`, `live-evidence.md` and `verification.md`, and the "proven" wording in specs 185, 193 and 198 |
| A-18 | R09A SC-003 refusals not recorded | CLOSED (documents corrected) | T069: amendment in `specs/185-openshell-defenseclaw-gcp/spec.md` and `verification.md` (SC-003 UNQUALIFIED as recorded) |

### Selected MEDIUM findings

| Source | Status | Evidence |
|---|---|---|
| HUD-05, BDR-16 (global throttles) | CLOSED | T051 (`69265329`): `ui/netclaw-visual/src/hud-server/rate-limit.test.js` (8 tests), `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T051: one address flooding SSO starts…" |
| HUD-07, CLI-05 (device-code phishing) | CLOSED (deterministic) + LIVE in VS Code (T073) | T052 (`69265329`, `95a40573`): `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T052…" (2) and "spec 209 FR-028…", `scripts/lib/sso-device.test.mjs`, `tests/n2n/test_sso_device_event_209.py`. The Border-side audit that T052 lists as not done was added in `95a40573` |
| HUD-08, BDR-15 (knowledge injected as `role:user`) | CLOSED | T053 (`758ad442`): `ui/netclaw-visual/src/hud-server/private-workspace.test.js`, `tests/test_workspace_runtime_209.py` (7) |
| HUD-11, BDR-24 (raw cookie in the replicated grant store) | CLOSED | T054: `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T054…" (2), `tests/n2n/test_sso_refresh_hash_209.py` |
| BDR-06 (deny on an unfilled dimension) | CLOSED | T055 (`3f7a3abf`): `tests/n2n/test_resource_policy_failclosed_209.py` |
| BDR-07 (one manager creates sock-puppets) | CLOSED | T055: `tests/n2n/test_attestation_independence_209.py` |
| BDR-08 (delegate grants outlive the role) | CLOSED | T055: `tests/n2n/test_delegate_grant_review_209.py` |
| CLI-01 (VS Code drops the session on a transient error) | CLOSED (deterministic) + LIVE in VS Code (T073) | T023 (`62de0667`): `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-01: a transient session-check failure keeps the saved session; a 401 ends it" |
| CLI-03, CLI-06, CLI-19 (Mobile biometric labeling and gating) | CLOSED (deterministic); physical UNQUALIFIED by owner decision (T065) | T024/T024a (`eeef4dfd`, `43503c6a`): `mobile/netclaw-mobile/test/approval_confirmation_test.dart` "spec 209 CLI-03…" (2), `tests/n2n/test_confirmation_method_209.py` |
| CLI-04, CLI-08, CLI-09 (sign-out and remove do not revoke) | CLOSED (deterministic) + LIVE in VS Code (T073) and iPhone sign-out (T065); iPhone Remove connection UNQUALIFIED by owner decision | T023–T025: `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-08/CLI-09…", `mobile/netclaw-mobile/test/phone_binding_209_test.dart` "Remove this device deletes every saved cloud session and nothing else", `scripts/lib/sso-client.test.mjs`. CLI-04's last item (deleting the device identity key on removal) is deferred to the CLI-04 follow-up (tasks.md T024) |
| OPT-11 (sequential IdP calls; 429 becomes 503) | CLOSED | T045: `ui/netclaw-visual/src/hud-server/sso-providers.test.js` (4 new), `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T045: a throttled identity provider gives 503…" |
| OPT-12 (5-minute SSO sessions renewed by full redirect) | CLOSED by decision | Clarifications: the 5-minute re-check and 8-hour absolute limit are kept, and renewal stays a provider round trip. No code change |

## 3. Functional requirements

| FR | Status | Evidence |
|---|---|---|
| FR-001 | CLOSED | A-03 row |
| FR-002 | CLOSED | A-04 row; R17 separation `tests/n2n/test_attestation_independence_209.py` |
| FR-003 | CLOSED (deterministic); physical UNQUALIFIED (edge-only) | A-05 row; §7 |
| FR-004 | CLOSED + LIVE in VS Code (T073); the legacy flag's removal is an R20B obligation | A-08 row. The SC-002 sweep runs with the flag off and on: `ui/netclaw-visual/src/security/route-inventory.test.js` |
| FR-005 | CLOSED | A-02 row; warning in `/api/runtime`, Dashboard, VS Code and Mobile (T014) |
| FR-006 | CLOSED + LIVE | `tests/n2n/test_sso_password_lifecycle_209.py`, `tests/n2n/test_keycloak_matrix_209.py::test_the_revocation_bound_fits_the_matrix_contract`, `::test_explicit_refusal_ends_sessions_a_bound_phone_and_the_fallback_password`. Live revocation in receipts: Keycloak back-channel on T2, T4a, T4b, T4c and T5 (0.2–1.8 s); Entra group removal on T2, T4b and T5 (about 298–301 s, bound 330 s) |
| FR-007 | CLOSED + LIVE | A-06 row |
| FR-008 | CLOSED + LIVE | `tests/n2n/test_keycloak_matrix_209.py::test_back_channel_logout_ends_the_session_on_every_border`; live on T2 (3 nodes), T4a/T4b/T4c (3 regions or AZs) and T5 (3 clouds) (ralph TG7-US3d, TG7-US3e, TG7-US3g) |
| FR-009 | CLOSED + LIVE: VS Code sign-out refused on all 3 T2 nodes and a pending revocation retried on reconnect (T073); iPhone sign-out logged out server-side (T065) | CLI-04/08/09 row; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`; `scripts/lib/sso-client.test.mjs` (not yet in CI; R20B isolation suite) |
| FR-010 | CLOSED | `docs/IDENTITY-LIFECYCLE.md` (`f89df61b`): the FR-006/FR-008 bounds, the measured Keycloak and Entra revocation times, and SCIM out of scope for 2.0; linked from `docs/HUD-ACCESS.md` |
| FR-011 | CLOSED: every cell is LIVE, FIXTURE, DEFERRED or UNQUALIFIED | [matrix.md](matrix.md) (live 31, fixture 47, deferred 9, unqualified 3); `contracts/matrix-cell.md` (90 cells); `labs/cloud/r20a/matrix.py`; `tests/test_r20a_matrix_209.py` |
| FR-012 | PARTIAL: Google groups UNQUALIFIED (waived, §9) | Entra app roles LIVE (`receipts/T1__entra__app-roles.json`, `receipts/T3b__entra__app-roles.json`); GitHub team LIVE (`receipts/T1__github__github-team.json`, `receipts/T3c__github__github-team.json`); GitHub org LIVE on T1 (`receipts/T1__github__github-org.json`, run r20a-20261209-b57b, role only from the `org:` binding; `a9537693`); Google groups UNQUALIFIED (provider anti-automation; Workspace cancelled). Deterministic: `tests/n2n/test_keycloak_matrix_209.py::test_github_hidden_team_keeps_its_deny_and_org_only_grants_nothing_more`, `ui/netclaw-visual/src/hud-server/sso-providers.test.js` |
| FR-013 | PARTIAL: no AWS load balancer (waived, §9) | GCP passthrough NLB (T3a, T4a) and Azure Standard LB (T3b, T4b, T5 node 0) LIVE. The AWS account refuses load balancers (`OperationNotPermitted`), so T3c and T4c run as `aws-instance-direct` and claim no load balancer (ralph TG7-US3e iteration 3). TLS terminates in NetClaw on every cell (G2) |
| FR-014 | DEFERRED | The 9 `T4d/*` cells (§6) |
| FR-015 | CLOSED | `matrix.py` refuses a live row without a real receipt and never hides a failure as unqualified: `tests/test_r20a_matrix_209.py`; reasons in `receipts/unqualified.json` |
| FR-016 | CLOSED | A-01, A-09, A-10 and A-11 rows; growth `tests/n2n/test_growth_standalone_209.py`, `tests/n2n/test_growth_ha_209.py` |
| FR-017 | CLOSED | A-15 row; knowledge expiry in `tests/n2n/test_team_knowledge_scale_209.py`; `ui/netclaw-visual/src/hud-server/retention.test.js` |
| FR-018 | CLOSED | `tests/n2n/test_gait_segments_209.py::test_prune_respects_cutoff_and_watermark`, `::test_audit_sweep_does_nothing_when_export_is_off`; `tests/n2n/test_audit_forwarding_209.py` (HEC, OTLP, per-sink cursors); `docs/RETENTION.md`, `docs/DEFENSECLAW.md` |
| FR-019 | CLOSED | A-10 row; `tests/n2n/test_audit_forwarding_209.py::test_an_overdue_gait_export_raises_the_alarm` |
| FR-020 | CLOSED | A-12 and A-14 rows |
| FR-021 | CLOSED | A-13 row |
| FR-022 | CLOSED | `ui/netclaw-visual/src/hud-server/retention.test.js` "D-6: an erased memory and the replies to it leave model history; the user still sees their text" |
| FR-023 | CLOSED | A-07 row (T050a, `4fe2daac`) |
| FR-024 | CLOSED | T049: `tests/n2n/test_integration_reads_member_209.py` (verify limits, standalone and group) |
| FR-025 | CLOSED | A-16 to A-18 rows |
| FR-026 | CLOSED | T070: `docs/roadmap/issue-310/README.md` "Evidence corrections · 2026-12-06"; amendments in `docs/NETCLAW-IN-GCP.md`, `docs/NETCLAW-IN-AZURE.md` and `docs/NETCLAW-MULTICLOUD-MESH.md` |
| FR-027 | CLOSED | HUD-05 row |
| FR-028 | CLOSED + LIVE in VS Code (T073: code checked first; the start time on the Border page matches VS Code's) | HUD-07 row |
| FR-029 | CLOSED | HUD-08 row |
| FR-030 | CLOSED | HUD-11 row |
| FR-031 | CLOSED | BDR-06, BDR-07 and BDR-08 rows |
| FR-032 | CLOSED | OPT-11 row |
| FR-033 | CLOSED + LIVE in VS Code (T073) and on the iPhone (T065: current user and role shown) | T023: `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-01…", "CLI-08/CLI-09…" and "CLI-10: the session label names the person, role and provider…" |
| FR-034 | CLOSED (deterministic); HTTPS path on a physical device UNQUALIFIED by owner decision (T065); edge parts UNQUALIFIED | T024/T024a: `mobile/netclaw-mobile/test/approval_confirmation_test.dart`, `phone_binding_209_test.dart`, `device_deep_link_test.dart` "run only after the person confirms"; `tests/n2n/test_confirmation_method_209.py` |

## 4. Success criteria

| SC | Status | Evidence |
|---|---|---|
| SC-001 | CLOSED | §2 (A-07 closed for ServiceNow by T050a) |
| SC-002 | CLOSED | `tests/n2n/test_route_inventory_209.py` (92: every daemon route and edge method classified; an unclassified route fails), `ui/netclaw-visual/src/security/route-inventory.test.js` (115 local routes plus `/ws`, and every protected route, with the flag off and on) |
| SC-003 | CLOSED + LIVE | FR-006 row. Keycloak live on T1, T2 and T3a–T5; a public provider live: Entra group removal on T2, T4b and T5. Explicit-refusal immediacy is deterministic (`tests/n2n/test_keycloak_matrix_209.py`) and ran against a real Keycloak (`-m keycloak`, `::test_real_group_removal_is_visible_in_the_next_signed_token`) |
| SC-004 | PARTIAL (waived, §9) | [matrix.md](matrix.md): every cell has a status (90/90). A live cloud cell behind a load balancer exists for Keycloak, Entra and Apple. **GitHub** is live in the cloud only on T3c (`aws-instance-direct`, no LB) and locally on T1 (team and org). **Google** has no live cell. Each cloud has a live SSO cell (GCP T3a, Azure T3b, AWS T3c, the last without an LB). Live revocation propagation: multi-region T4a/T4b/T4c, multi-cloud T5 |
| SC-005 | CLOSED | `tests/n2n/test_growth_standalone_209.py`, `tests/n2n/test_growth_ha_209.py`, `ui/netclaw-visual/src/hud-server/retention-growth.test.js` (timings in tasks.md T046) |
| SC-006 | CLOSED | 15-minute sweep (`docs/RETENTION.md`; `tests/n2n/test_retention_config_209.py::test_the_scheduler_loop_survives_a_failing_pass`); expiry with indexes `ui/netclaw-visual/src/hud-server/retention.test.js`, `tests/n2n/test_team_knowledge_scale_209.py` |
| SC-007 | CLOSED | `tests/n2n/test_integration_reads_member_209.py` (scan of the Border state directory, NetBox and ISE); `tests/n2n/test_servicenow_member_read_209.py` (a ServiceNow secret in `named-servicenow.json` refuses startup) |
| SC-008 | CLOSED | A-16 to A-18 rows |
| SC-009 | MET (T076) | Final conservative wall-clock ledger totals, all 15 entries per cloud stopped: GCP $9.38, AWS $7.77, Azure $8.70 (including the T065 window, r20a-20261209-a2ec); burn rate 0 on all three. All are under the $25 cap and the $20 projected stop. Every closed run ended with verified zero (tasks.md T058, T062, T064, T065). W1 ran without budget alerts (`11f34aaf`); the $20 projected stop still applied |
| SC-010 | PARTIAL (owner decision, §9) | Tethered iPhone 13 (iOS 27.2.1), release build of the native app against T3b over HTTPS (tasks.md T065): sign-in with user and role, personal vs shared views, reconnect after airplane mode, Wi-Fi loss and lock, and sign-out revoked server-side. Face ID vs passcode approvals, memory and knowledge read and erase, and Remove connection are UNQUALIFIED on a physical device by owner decision (Flutter and Border tests T024/T024a). Entra SSO on the iPhone was shown in the web client. Android UNQUALIFIED by declaration |

## 5. Edge cases (spec)

| Edge case | Status | Evidence |
|---|---|---|
| IdP unreachable during renewal | CLOSED | `tests/n2n/test_sso_password_lifecycle_209.py::test_without_a_renewal_the_sso_session_ends_and_is_not_extended` |
| Clock skew beyond tolerance | CLOSED | `tests/n2n/test_sso_password_lifecycle_209.py::test_proof_bounds_and_clock_skew_are_enforced_and_audited` |
| Quorum lost mid-revocation | CLOSED | `tests/n2n/test_ha_retention_209.py::test_quorum_lost_mid_revocation_admits_nothing_and_the_revocation_lands_first` |
| Retention purge while a user reads | CLOSED | `ui/netclaw-visual/src/hud-server/retention.test.js` "a tree past its retention reads as expired, never as a partial tree" (410 `workspace_expired`) |
| Audit export destination down when retention is due | CLOSED | `tests/n2n/test_gait_segments_209.py::test_prune_respects_cutoff_and_watermark`; `tests/n2n/test_audit_forwarding_209.py::test_an_overdue_gait_export_raises_the_alarm` |
| Removing the last owner-role account | CLOSED | `tests/n2n/test_sso_password_lifecycle_209.py::test_the_last_administrator_cannot_be_disabled` |
| Lost phone revoked server-side | CLOSED (deterministic); physical UNQUALIFIED (edge-only) | `tests/n2n/test_device_binding_209.py::test_device_list_and_revoke_through_owner_access` |
| Load-balancer health check reaches the HUD | CLOSED + LIVE on GCP and Azure; AWS not applicable (no LB) | `ui/netclaw-visual/src/hud-server/protected-server.test.js` "load-balancer health probe: a bare connect gets no bytes…" (`5041bace`); live: ralph TG7-US3e (GCP TCP:443 check, 0 bytes; anonymous request 403 with no identity markers) and TG7-US3g (Azure Standard LB probe, same result) |

## 6. Identity × topology × authorization matrix

The generated matrix is [matrix.md](matrix.md), with receipts indexed in [receipts/receipt-index.json](receipts/receipt-index.json) (T066, `15bcf1c9`). `matrix.py --check` exits 0, also with the campaign-wide private deny list.

Totals: **live 31, fixture 47, deferred 9, unqualified 3** (90 cells). Topologies:
- T1 standalone (local).
- T2 HA group (local, 3 nodes).
- T3a GCP, T3b Azure and T3c AWS (single region).
- T4a GCP and T4b Azure (3 regions); T4c AWS (3 AZs); T4d AWS cross-region (deferred, FR-014).
- T5 multi-cloud (Azure, GCP and AWS).

Unqualified cells: T1 and T3a `google/google-groups` (Google refused the automated sign-in, not circumvented; the Workspace trial was cancelled) and T3c `github/github-org` (not run; the org binding is live on T1 and the team binding is live on T3c). The Google fixture rows now state that no live Google cell exists and that they rest on the deterministic test only (`f89df61b`). The GitHub org fixture reason holds again now that T1/github-org is live.

## 7. G12 / G13

| Client | Path | Impact | Implementation | Qualification |
|---|---|---|---|---|
| VS Code (G12) | Local HUD key (FR-004) | Affected | T009a (`extensions/netclaw-vscode/test/local-key.test.mjs`) | LIVE (T073, `73778ecd`): actual extension host, VS Code 1.141.0, against the local 3-node T2 with Keycloak; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`, ralph TG8-US7 |
| VS Code (G12) | SSO device flow with the approval page (FR-028) | Affected | T052 (`owner.test.mjs`, `scripts/lib/sso-device.test.mjs`) | LIVE (T073, `73778ecd`): actual extension host, VS Code 1.141.0, against the local 3-node T2 with Keycloak; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`, ralph TG8-US7 |
| VS Code (G12) | Current user and role (FR-033, CLI-10) | Affected | T023 (`owner.test.mjs` "CLI-10…") | LIVE (T073, `73778ecd`): actual extension host, VS Code 1.141.0, against the local 3-node T2 with Keycloak; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`, ralph TG8-US7 |
| VS Code (G12) | Session kept through a transient error (CLI-01) | Affected | T023 (`owner.test.mjs` "CLI-01…") | LIVE (T073, `73778ecd`): actual extension host, VS Code 1.141.0, against the local 3-node T2 with Keycloak; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`, ralph TG8-US7 |
| VS Code (G12) | Sign-out revocation and Remove connection (FR-009, CLI-08, CLI-09) | Affected | T023 (`owner.test.mjs` "CLI-08/CLI-09…") | LIVE (T073, `73778ecd`): actual extension host, VS Code 1.141.0, against the local 3-node T2 with Keycloak; `extensions/netclaw-vscode/test/editor-r20a-t2.cjs`, ralph TG8-US7 |
| Mobile (G13) | HTTPS named session: sign-in (local, then SSO), current user and role | Affected | T024; `mobile/netclaw-mobile/test/cloud_owner_test.dart` | LIVE on the tethered iPhone for local sign-in with user and role (T065); Entra SSO shown in the iPhone web client, not the app |
| Mobile (G13) | Personal vs shared views; memory and knowledge read and erase | Affected | T024 and the R18/R19 views | Views LIVE (T065); memory and knowledge read and erase UNQUALIFIED on a physical device by owner decision |
| Mobile (G13) | Approval confirmed with Face ID recorded as `biometric`, passcode as `passcode` (HTTPS) | Affected | T024/T024a (`approval_confirmation_test.dart`, `tests/n2n/test_confirmation_method_209.py`) | UNQUALIFIED on a physical device by owner decision (T065, 2026-12-09) |
| Mobile (G13) | Reconnect after airplane mode and after the phone is locked | Affected | existing reconnection paths | LIVE (T065: airplane mode, Wi-Fi loss and lock) |
| Mobile (G13) | Sign-out and Remove connection revoke the server session (HTTPS) | Affected | T024 (`phone_binding_209_test.dart`) | Sign-out LIVE (server-side logout in the Border audit, T065); Remove connection UNQUALIFIED by owner decision |
| Mobile (G13) | **Device binding (FR-003)**, edge-only | Affected | T018/T024 (`tests/n2n/test_device_binding_209.py`, `phone_binding_209_test.dart`) | **UNQUALIFIED and open on a physical device**: a protected named Border issues no new edge enrollment (`owner_issuance_unqualified`) |
| Mobile (G13) | **Edge-path confirmation-method recording**, edge-only | Affected | T024a (edge decision field maps) | **UNQUALIFIED and open on a physical device** (same reason) |
| Mobile (G13) | **"Remove this device" edge-membership revocation (FR-009, FR-034, CLI-04)**, edge-only | Affected | T024 (`n2n/edge/operations/unbind`) | **UNQUALIFIED and open on a physical device** (same reason) |
| Mobile (G13) | Android | Not qualified | — | UNQUALIFIED by declaration (SC-010) |

## 8. G10 portfolio (per platform and transport)

| Platform | Transport | R20A change | Status | Evidence |
|---|---|---|---|---|
| HUD Chat | Local single-user HUD over loopback | Local HUD key on every `/api` route and `/ws`; client `assistant` turns refused | Qualified (deterministic) | `ui/netclaw-visual/src/security/local-auth.test.js`, `server-access.test.js`, `route-inventory.test.js` |
| HUD Chat | Protected named HUD over HTTPS (standalone, HA, cloud load balancer) | Untrusted references, retention, throttles | Qualified (deterministic and live) | `ui/netclaw-visual/src/hud-server/private-workspace.test.js`, `tests/test_workspace_runtime_209.py`; live sign-in on 30 cells (§6) |
| HUD Canvas | Local and protected HUD | Canvas branch seeds allowed only on a new thread | Qualified (deterministic) | `ui/netclaw-visual/src/security/server-access.test.js` (ralph TG1b, finding 1) |
| Gateway (OpenClaw, Hermes) | Workspace runtime worker | References accepted only on `message`, rendered as untrusted | Qualified (deterministic) | `tests/test_workspace_runtime_209.py` |
| Skills/MCPs | Daemon API callers (n2n-mcp, protocol-mcp, comfyui skill, hermes-hud-mcp) | Send the daemon API key | Qualified (deterministic) | `tests/n2n/test_daemon_api_callers_209.py` (real callers against the real gate, plus a static sweep) |
| Skills/MCPs | All others | No change | Retained | R20A changed no other skill or MCP |
| Zoom | Zoom RTMS MCP and channel | No change | Retained | No R20A diff touches a Zoom path |
| Mobile | HTTPS named session | Confirmation method, pending revocation, Remove this device | Qualified (Flutter tests); physical: sign-in, views, reconnect and sign-out LIVE, the rest UNQUALIFIED by owner decision (T065) | §7 |
| Mobile | Edge WebSocket | Device binding and unbind | Qualified (deterministic); physical UNQUALIFIED | §7 |
| Mobile | Android | — | Unqualified | SC-010 declaration |
| VS Code | Local HUD and protected Border | Local key, session lifecycle, device-code start time | Qualified (extension tests) + LIVE in an actual extension host (T073) | §7 |
| CLI SSO client | HTTPS | Pending revocation, device-code start time | Qualified (deterministic) | `scripts/lib/sso-client.test.mjs`, `scripts/lib/sso-device.test.mjs` (not yet in CI; R20B) |

## 9. Gaps and open items

**Closed during finalisation (2026-12-09)**
1. FR-010, admin documentation: `docs/IDENTITY-LIFECYCLE.md` (`f89df61b`).
2. FR-023, A-07 and SC-007, ServiceNow: the member reads and signs the change record; the Border holds no ServiceNow secret (T050a, `4fe2daac`).
3. FR-012, GitHub org: live on T1 (`receipts/T1__github__github-org.json`, `a9537693`).
4. Matrix fixture reason: the Google fixture rows now say there is no live Google cell (`f89df61b`); the GitHub org reason holds again.
5. Load-balancer health-check edge case: deterministic regression added (`5041bace`).
6. Teardown tooling: a run-scoped teardown finds a run's components started from an agent worktree, and never touches the campaign-wide Keycloak or another run (`ee6f3071`, `a9537693`).

**Open, owner decision recorded**
7. **SC-010 / G13, physical iPhone journeys** (T065, owner decision 2026-12-09): Face ID vs passcode approval recording, memory and knowledge read and erase, and Remove connection are UNQUALIFIED on a physical device. They are covered by the Flutter and Border tests (T024/T024a). Native-app Entra SSO is not separately evidenced (shown in the iPhone web client).

**Waived by the owner (T077, 2026-12-09): documented 2.0 limitations**
8. **FR-012 and SC-004, Google groups:** no live Google cell on any topology. Google refused the automated sign-in (not circumvented) and the Workspace trial was cancelled. Deterministic tests only.
9. **FR-013 and SC-004, AWS load balancer:** the AWS account cannot create load balancers, so AWS cells run `aws-instance-direct` and claim no LB. T3c `github/github-org` stays UNQUALIFIED (the org binding is live on T1).

**Open by design (not R20A defects)**
10. Edge-only Mobile paths (device binding FR-003, edge confirmation recording, "Remove this device"): UNQUALIFIED on a physical device because a protected named Border issues no edge enrollment (§7). Android UNQUALIFIED by declaration.
11. **Carried to R20B:**
   - removing `NETCLAW_HUD_LEGACY_LOCAL` (FR-004);
   - `sso-client.test.mjs` and `sso-device.test.mjs` in CI;
   - CLI-04's device-key deletion;
   - team-knowledge scope storage dedup (T038 "Not done");
   - the `site.py` listen/advertise split (ralph TG7-US3g, iteration 4);
   - the R20A lab bundle's missing workspace runtime and team-knowledge provisioning, found in T065 (tasks.md T065; `hud.mjs` team-knowledge pass-through landed in `58afe3dd`).

**T076 (done 2026-12-09)**
12. `teardown.py --apply --all --entra` then `--inventory --all --verify-zero`: GCP, Azure, AWS, DNS, Entra (app, service principal, 202 groups, 3 users purged) and local (processes, containers, watchdogs) all 0; sanitized receipt in the private campaign directory. The GCP IAM grant was already revoked and `cloudidentity.googleapis.com` was disabled. Owner console actions outside the tooling: delete the GitHub team `netclaw-r20a-engineers` and the two R20A OAuth Apps (the agent's token lacks org-admin scope), the Google OAuth client "NetClaw R20A", and revoke the R20A Apple key.

## 10. Artifact Coherence Checklist (Constitution XI)

Run 2026-12-09 (T075). R20A adds no new MCP server, skill or installer component; it hardens existing ones. Items from `.specify/memory/constitution.md`:

```
[x] README.md updated: 90-day retention text (T071); doc links for identity lifecycle, local access keys, integration credentials and retention (T075)
[-] scripts/lib/catalog.sh: not applicable (no new component)
[-] scripts/lib/install-steps.sh: not applicable (no new component; the installer skill documents the local access keys, T071)
[x] scripts/verify-catalog-coverage.py passes (exit 0)
[x] ui/netclaw-visual/ updated (local HUD key, retention, throttles, device-code page, team-knowledge scale, LB-probe regression)
[-] SOUL.md: not applicable (no skill or capability change)
[-] workspace/skills/<name>/SKILL.md: not applicable (no new skill); comfyui federated_generation sends the daemon API key (T053)
[x] .env.example updated (retention, T071)
[x] TOOLS.md updated (T071)
[-] config/openclaw.json: not applicable (no new MCP registration)
[-] mcp-servers/<name>/README.md: not applicable (no new MCP server)
[x] GAIT session log recorded: `gait-session-log.md` (append-only), committed with T077 as the session-end GAIT summary commit
[x] Existing skills verified unbroken: reconcile-mcp portability, packages, docs and skill-limits pass; startup and dependencies fail only on the local environment rows, as on main
[x] WordPress blog post drafted: milestone-draft.md (T077, not published)
```

**Cross-artifact consistency (spec, plan, tasks, data-model, contracts, quickstart, research, matrix, verification, docs)**
- tasks.md: every task except T076 and T077 is checked, each with an *As built* note. T050a (ServiceNow) was added as a closing task for the A-07 open risk.
- `contracts/matrix-cell.md`, `matrix.md` and `receipts/`: `matrix.py --check` exits 0 (live 31, fixture 47, deferred 9, unqualified 3); the Google fixture reasons were corrected (`f89df61b`).
- quickstart.md: the iPhone install step now reflects T065 (release build with `devicectl`; workspace runtime, team knowledge and a reviewer account are prerequisites).
- docs: `IDENTITY-LIFECYCLE.md` (FR-010) is linked from `HUD-ACCESS.md` and the README; `INTEGRATION-CREDENTIALS.md` (T047–T050a) and `LOCAL-ACCESS-KEYS.md` (T071) are now linked from the README and from each other.
- spec.md: FR-010 says SCIM is out of scope and the bounds are documented, which `IDENTITY-LIFECYCLE.md` now does. FR-023 is met for every integration. No requirement text changed; the open items are listed in §9 with their decisions.
- `scripts/verify-spec-artifacts.py` exits 0.

Result: coherent. One item stays open (the GAIT session summary, at T077).

## 11. Owner decisions at T077 (2026-12-09)

- **Constitution IV:** option 2 adopted. The constitution goes from 1.2.1 to 1.3.0 with a retention clause: a sealed GAIT segment may leave the local store only below a verified export watermark and after its retention period; no record is edited; NetClaw never deletes an exported archive; with export off, nothing is removed. This matches the shipped behaviour in `docs/RETENTION.md`.
- **Waivers:** §9 items 8 (no live Google cell) and 9 (no AWS load balancer) are accepted as documented 2.0 limitations.
- **Milestone post:** `milestone-draft.md` stays a draft for the owner to publish manually (Constitution XVII; the WordPress MCP is not used in this shell).

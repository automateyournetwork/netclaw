# Verification: R20A — audit remediation and enterprise identity gaps (spec 209)

**Status:** DRAFT for T074. T075 (the coherence checklist) has not run yet. Rows marked `PENDING (…)` wait on work that is still running: T065 (physical iPhone), T073 (VS Code extension host), T066 (final matrix), T072 (final suite counts) and T076 (final teardown).

**Branch:** `209-r20a-audit-enterprise-gaps` · **Audited base:** `fd4f42e7` · **Draft written at:** `2f132b0d` (2026-12-09)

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
| Federation (`tests/n2n` and the docs-parity extras) | 3212 passed, 14 skipped | 3779 passed, 17 skipped | PENDING (T072 suite counts) |
| HUD (`ui/netclaw-visual`) | 613 passed, 1 skipped | 694 passed, 1 skipped | PENDING (T072 suite counts) |
| VS Code (`check` + tests) | 238 passed, 3 skipped | check clean, 245 passed, 3 skipped | PENDING (T072 suite counts) |
| Flutter (`analyze` + tests) | analyze clean, 550 passed | analyze clean, 564 passed | PENDING (T072 suite counts) |
| `scripts/verify-catalog-coverage.py` | — | PASS | PENDING (T072 suite counts) |
| `scripts/verify-spec-artifacts.py` | — | PASS (201 specs) | PENDING (T072 suite counts) |
| `scripts/reconcile-mcp.py` | fails locally on environment rows | fails locally on the same two environment-only rows (`startup`, `dependencies`), as main does | PENDING (T072 suite counts) |

## 2. Audit findings (SC-001)

| ID | Finding (short) | Status | Evidence |
|---|---|---|---|
| A-01 | Identity database read whole on every lock; no pruning | CLOSED | T010/T011, T028/T029 (`a27650c4`, `8a6d04b2`): `tests/n2n/test_identity_retention_209.py` (23 tests: zero content read, 100 MiB database, scrypt off the lock, per-table pruning). Growth: `tests/n2n/test_growth_standalone_209.py` (SC-005) |
| A-02 | Open-lab is anonymous | CLOSED | T013–T015 (`108d2e17`): `tests/n2n/test_open_lab_exclusion_209.py` (exclusion, read-only opt-in, strict-all), `ui/netclaw-visual/src/hud-server/protected-server.test.js`; `docs/SECURITY-MODES.md`. Open-lab is kept as an exclusive, read-only opt-in (Clarifications) |
| A-03 | Daemon HTTP API unauthenticated | CLOSED | T004–T007 (`0fdfe635`): `tests/n2n/test_daemon_api_auth_209.py::test_dangerous_routes_refused_without_key_and_state_unchanged`, `::test_refusals_never_reach_a_handler`, `tests/n2n/test_daemon_api_callers_209.py`, `ui/netclaw-visual/src/hud-server/runtime/daemon-key.test.js`; sweep `tests/n2n/test_route_inventory_209.py::test_daemon_route_refuses_forged_cross_origin_and_keyless` |
| A-04 | Legacy R14 path bypasses R17 and separation | CLOSED | T016/T017 (`6cd7c4bc`): `tests/n2n/test_legacy_path_named_209.py::test_named_mode_refuses_new_legacy_work_and_writes_nothing`, `::test_an_approval_issued_before_the_upgrade_fails_at_effect_time` |
| A-05 | Enrolled phone is owner-equivalent | CLOSED (deterministic); physical device UNQUALIFIED (edge-only, §7) | T018/T019 (`7b26b714`): `tests/n2n/test_device_binding_209.py::test_named_mode_suspends_every_phone_until_it_is_bound`, `tests/n2n/test_ha_device_binding_209.py` |
| A-06 | Linked local password survives IdP removal | CLOSED + LIVE | T020–T022 (`18bb5b92`): `tests/n2n/test_sso_password_lifecycle_209.py`, `tests/n2n/test_ha_sso_password_lifecycle_209.py`; `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 FR-007: a verified person refused by policy…". Live FR-007 (private run-tooling script, not in the repository) on T3a, T3c, T4a and T4c (ralph TG7-US3e) and T3b, T4b and T5 (TG7-US3g) |
| A-07 | Border holds ISE/NetBox credentials | CLOSED for NetBox and ISE; **GAP** for ServiceNow | T047–T050 (`3c97df0a`): `tests/n2n/test_integration_reads_member_209.py` (SC-007 scan), `tests/n2n/test_ha_integration_reads_209.py`. The Border's ServiceNow change-permit read (`named-servicenow.json`) still uses a Border token (tasks.md T047 "Not covered"); see §9 |
| A-08 | Local HUD authenticates only by loopback and Origin | CLOSED (deterministic); VS Code live PENDING (T073) | T008/T009/T009a (`de52172f`): `ui/netclaw-visual/src/security/local-auth.test.js`, `ui/netclaw-visual/src/security/server-access.test.js`, `extensions/netclaw-vscode/test/local-key.test.mjs`; `docs/LOCAL-ACCESS-KEYS.md`. The `NETCLAW_HUD_LEGACY_LOCAL=1` path is still present by design (FR-004) and is removed in R20B |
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
| HUD-07, CLI-05 (device-code phishing) | CLOSED (deterministic); VS Code live PENDING (T073) | T052 (`69265329`, `95a40573`): `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T052…" (2) and "spec 209 FR-028…", `scripts/lib/sso-device.test.mjs`, `tests/n2n/test_sso_device_event_209.py`. The Border-side audit that T052 lists as not done was added in `95a40573` |
| HUD-08, BDR-15 (knowledge injected as `role:user`) | CLOSED | T053 (`758ad442`): `ui/netclaw-visual/src/hud-server/private-workspace.test.js`, `tests/test_workspace_runtime_209.py` (7) |
| HUD-11, BDR-24 (raw cookie in the replicated grant store) | CLOSED | T054: `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T054…" (2), `tests/n2n/test_sso_refresh_hash_209.py` |
| BDR-06 (deny on an unfilled dimension) | CLOSED | T055 (`3f7a3abf`): `tests/n2n/test_resource_policy_failclosed_209.py` |
| BDR-07 (one manager creates sock-puppets) | CLOSED | T055: `tests/n2n/test_attestation_independence_209.py` |
| BDR-08 (delegate grants outlive the role) | CLOSED | T055: `tests/n2n/test_delegate_grant_review_209.py` |
| CLI-01 (VS Code drops the session on a transient error) | CLOSED (deterministic); live PENDING (T073) | T023 (`62de0667`): `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-01: a transient session-check failure keeps the saved session; a 401 ends it" |
| CLI-03, CLI-06, CLI-19 (Mobile biometric labeling and gating) | CLOSED (deterministic); physical PENDING (T065) | T024/T024a (`eeef4dfd`, `43503c6a`): `mobile/netclaw-mobile/test/approval_confirmation_test.dart` "spec 209 CLI-03…" (2), `tests/n2n/test_confirmation_method_209.py` |
| CLI-04, CLI-08, CLI-09 (sign-out and remove do not revoke) | CLOSED (deterministic); live PENDING (T073, T065) | T023–T025: `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-08/CLI-09…", `mobile/netclaw-mobile/test/phone_binding_209_test.dart` "Remove this device deletes every saved cloud session and nothing else", `scripts/lib/sso-client.test.mjs`. CLI-04's last item (deleting the device identity key on removal) is deferred to the CLI-04 follow-up (tasks.md T024) |
| OPT-11 (sequential IdP calls; 429 becomes 503) | CLOSED | T045: `ui/netclaw-visual/src/hud-server/sso-providers.test.js` (4 new), `ui/netclaw-visual/src/hud-server/sso-routes.test.js` "spec 209 T045: a throttled identity provider gives 503…" |
| OPT-12 (5-minute SSO sessions renewed by full redirect) | CLOSED by decision | Clarifications: the 5-minute re-check and 8-hour absolute limit are kept, and renewal stays a provider round trip. No code change |

## 3. Functional requirements

| FR | Status | Evidence |
|---|---|---|
| FR-001 | CLOSED | A-03 row |
| FR-002 | CLOSED | A-04 row; R17 separation `tests/n2n/test_attestation_independence_209.py` |
| FR-003 | CLOSED (deterministic); physical UNQUALIFIED (edge-only) | A-05 row; §7 |
| FR-004 | CLOSED; the legacy flag's removal is an R20B obligation; VS Code live PENDING (T073) | A-08 row. The SC-002 sweep runs with the flag off and on: `ui/netclaw-visual/src/security/route-inventory.test.js` |
| FR-005 | CLOSED | A-02 row; warning in `/api/runtime`, Dashboard, VS Code and Mobile (T014) |
| FR-006 | CLOSED + LIVE | `tests/n2n/test_sso_password_lifecycle_209.py`, `tests/n2n/test_keycloak_matrix_209.py::test_the_revocation_bound_fits_the_matrix_contract`, `::test_explicit_refusal_ends_sessions_a_bound_phone_and_the_fallback_password`. Live revocation in receipts: Keycloak back-channel on T2, T4a, T4b, T4c and T5 (0.2–1.8 s); Entra group removal on T2, T4b and T5 (about 298–301 s, bound 330 s) |
| FR-007 | CLOSED + LIVE | A-06 row |
| FR-008 | CLOSED + LIVE | `tests/n2n/test_keycloak_matrix_209.py::test_back_channel_logout_ends_the_session_on_every_border`; live on T2 (3 nodes), T4a/T4b/T4c (3 regions or AZs) and T5 (3 clouds) (ralph TG7-US3d, TG7-US3e, TG7-US3g) |
| FR-009 | CLOSED (deterministic); live PENDING (T073, T065) | CLI-04/08/09 row; `scripts/lib/sso-client.test.mjs` (not yet in CI; R20B isolation suite) |
| FR-010 | **GAP** | No admin document states the refresh- and TTL-based revocation bound or that SCIM is out of scope. "SCIM" does not appear in `docs/`, and T071's commit `4846f215` added no lifecycle-bounds section. See §9 |
| FR-011 | LIVE, FIXTURE, DEFERRED or UNQUALIFIED per cell; final PENDING (T066 final matrix) | §6; `contracts/matrix-cell.md` (90 cells); `labs/cloud/r20a/matrix.py`; `tests/test_r20a_matrix_209.py` |
| FR-012 | PARTIAL: **GAP** for Google groups and GitHub org | Entra app roles LIVE (`receipts/T1__entra__app-roles.json`, `receipts/T3b__entra__app-roles.json`); GitHub team LIVE (`receipts/T1__github__github-team.json`, `receipts/T3c__github__github-team.json`); Google groups UNQUALIFIED (provider anti-automation); GitHub org UNQUALIFIED (not run). Deterministic only: `tests/n2n/test_keycloak_matrix_209.py::test_github_hidden_team_keeps_its_deny_and_org_only_grants_nothing_more`, `ui/netclaw-visual/src/hud-server/sso-providers.test.js` |
| FR-013 | PARTIAL: **GAP** on AWS | GCP passthrough NLB (T3a, T4a) and Azure Standard LB (T3b, T4b, T5 node 0) LIVE. The AWS account refuses load balancers (`OperationNotPermitted`), so T3c and T4c run as `aws-instance-direct` and claim no load balancer (ralph TG7-US3e iteration 3). TLS terminates in NetClaw on every cell (G2) |
| FR-014 | DEFERRED | The 9 `T4d/*` cells (§6) |
| FR-015 | CLOSED | `matrix.py` refuses a live row without a real receipt and never hides a failure as unqualified: `tests/test_r20a_matrix_209.py`; reasons in `receipts/unqualified.json` |
| FR-016 | CLOSED | A-01, A-09, A-10 and A-11 rows; growth `tests/n2n/test_growth_standalone_209.py`, `tests/n2n/test_growth_ha_209.py` |
| FR-017 | CLOSED | A-15 row; knowledge expiry in `tests/n2n/test_team_knowledge_scale_209.py`; `ui/netclaw-visual/src/hud-server/retention.test.js` |
| FR-018 | CLOSED | `tests/n2n/test_gait_segments_209.py::test_prune_respects_cutoff_and_watermark`, `::test_audit_sweep_does_nothing_when_export_is_off`; `tests/n2n/test_audit_forwarding_209.py` (HEC, OTLP, per-sink cursors); `docs/RETENTION.md`, `docs/DEFENSECLAW.md` |
| FR-019 | CLOSED | A-10 row; `tests/n2n/test_audit_forwarding_209.py::test_an_overdue_gait_export_raises_the_alarm` |
| FR-020 | CLOSED | A-12 and A-14 rows |
| FR-021 | CLOSED | A-13 row |
| FR-022 | CLOSED | `ui/netclaw-visual/src/hud-server/retention.test.js` "D-6: an erased memory and the replies to it leave model history; the user still sees their text" |
| FR-023 | PARTIAL: **GAP** for ServiceNow | A-07 row |
| FR-024 | CLOSED | T049: `tests/n2n/test_integration_reads_member_209.py` (verify limits, standalone and group) |
| FR-025 | CLOSED | A-16 to A-18 rows |
| FR-026 | CLOSED | T070: `docs/roadmap/issue-310/README.md` "Evidence corrections · 2026-12-06"; amendments in `docs/NETCLAW-IN-GCP.md`, `docs/NETCLAW-IN-AZURE.md` and `docs/NETCLAW-MULTICLOUD-MESH.md` |
| FR-027 | CLOSED | HUD-05 row |
| FR-028 | CLOSED; VS Code live PENDING (T073) | HUD-07 row |
| FR-029 | CLOSED | HUD-08 row |
| FR-030 | CLOSED | HUD-11 row |
| FR-031 | CLOSED | BDR-06, BDR-07 and BDR-08 rows |
| FR-032 | CLOSED | OPT-11 row |
| FR-033 | CLOSED (deterministic); live PENDING (T073) | T023: `extensions/netclaw-vscode/test/owner.test.mjs` "CLI-01…", "CLI-08/CLI-09…" and "CLI-10: the session label names the person, role and provider…" |
| FR-034 | CLOSED (deterministic); HTTPS path physical PENDING (T065); edge parts UNQUALIFIED | T024/T024a: `mobile/netclaw-mobile/test/approval_confirmation_test.dart`, `phone_binding_209_test.dart`, `device_deep_link_test.dart` "run only after the person confirms"; `tests/n2n/test_confirmation_method_209.py` |

## 4. Success criteria

| SC | Status | Evidence |
|---|---|---|
| SC-001 | CLOSED except the ServiceNow part of A-07 (GAP) | §2 |
| SC-002 | CLOSED | `tests/n2n/test_route_inventory_209.py` (92: every daemon route and edge method classified; an unclassified route fails), `ui/netclaw-visual/src/security/route-inventory.test.js` (115 local routes plus `/ws`, and every protected route, with the flag off and on) |
| SC-003 | CLOSED + LIVE | FR-006 row. Keycloak live on T1, T2 and T3a–T5; a public provider live: Entra group removal on T2, T4b and T5. Explicit-refusal immediacy is deterministic (`tests/n2n/test_keycloak_matrix_209.py`) and ran against a real Keycloak (`-m keycloak`, `::test_real_group_removal_is_visible_in_the_next_signed_token`) |
| SC-004 | PARTIAL: **GAP**; final PENDING (T066 final matrix) | Every cell has a status (90/90). A live cloud cell behind a load balancer exists for Keycloak, Entra and Apple. **GitHub** is live in the cloud only on T3c (`aws-instance-direct`, no LB). **Google** has no live cell. Each cloud has a live SSO cell (GCP T3a, Azure T3b, AWS T3c, the last without an LB). Live revocation propagation: multi-region T4a/T4b/T4c, multi-cloud T5 |
| SC-005 | CLOSED | `tests/n2n/test_growth_standalone_209.py`, `tests/n2n/test_growth_ha_209.py`, `ui/netclaw-visual/src/hud-server/retention-growth.test.js` (timings in tasks.md T046) |
| SC-006 | CLOSED | 15-minute sweep (`docs/RETENTION.md`; `tests/n2n/test_retention_config_209.py::test_the_scheduler_loop_survives_a_failing_pass`); expiry with indexes `ui/netclaw-visual/src/hud-server/retention.test.js`, `tests/n2n/test_team_knowledge_scale_209.py` |
| SC-007 | CLOSED for NetBox and ISE | `tests/n2n/test_integration_reads_member_209.py` (scan of the Border state directory). ServiceNow is outside that scan's configuration (GAP, §9) |
| SC-008 | CLOSED | A-16 to A-18 rows |
| SC-009 | Within the cap; final PENDING (T076) | Conservative wall-clock ledger estimates at draft time: GCP about $9.38, AWS about $7.77, Azure about $8.39 with one run still open (the T065 window). All are under the $25 cap and the $20 projected stop. Every closed run ended with verified zero (tasks.md T058, T062, T064). W1 ran without budget alerts (`11f34aaf`); the $20 projected stop still applied |
| SC-010 | PENDING (T065) | Android UNQUALIFIED by declaration |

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
| Load-balancer health check reaches the HUD | LIVE on GCP and Azure; AWS not applicable (no LB) | ralph TG7-US3e (GCP TCP:443 check: 0 bytes exchanged; an anonymous request gets 403 with no identity markers) and TG7-US3g (Azure Standard LB probe, same result). There is no deterministic test (§9) |

## 6. Identity × topology × authorization matrix

PENDING (T066 final matrix): this table is generated from `labs/cloud/r20a/matrix.py` at the draft commit. T066 writes `matrix.md` and `receipts/receipt-index.json`, and this section then links to them.

Totals at draft time: **live 30, fixture 47, deferred 9, unqualified 4** (90 cells). Topologies:
- T1 standalone (local).
- T2 HA group (local, 3 nodes).
- T3a GCP, T3b Azure and T3c AWS (single region).
- T4a GCP and T4b Azure (3 regions); T4c AWS (3 AZs); T4d AWS cross-region (deferred).
- T5 multi-cloud (Azure, GCP and AWS).

The fixture rows for `google/google-groups` and `github/github-org` cite the Clarifications reason "provider protocol path is … live-proven elsewhere". For those two authorization sources that reason no longer holds, because their only live-planned cells are UNQUALIFIED (§9 item 6).

| Cell | Status | Evidence or reason |
|---|---|---|
| `T1/local/local-roles` | live | `receipts/T1__local__local-roles.json` (r20a-20261207-ddca, loopback) |
| `T2/local/local-roles` | live | `receipts/T2__local__local-roles.json` (r20a-20261207-ddca, loopback) |
| `T3a/local/local-roles` | live | `receipts/T3a__local__local-roles.json` (r20a-20261207-1e16, gcp-passthrough-nlb) |
| `T3b/local/local-roles` | live | `receipts/T3b__local__local-roles.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T3c/local/local-roles` | live | `receipts/T3c__local__local-roles.json` (r20a-20261207-1e16, aws-instance-direct) |
| `T4a/local/local-roles` | live | `receipts/T4a__local__local-roles.json` (r20a-20261207-1e16, gcp-passthrough-nlb) |
| `T4b/local/local-roles` | live | `receipts/T4b__local__local-roles.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T4c/local/local-roles` | live | `receipts/T4c__local__local-roles.json` (r20a-20261207-1e16, aws-instance-direct) |
| `T4d/local/local-roles` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/local/local-roles` | live | `receipts/T5__local__local-roles.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T1/keycloak/oidc-groups` | live | `receipts/T1__keycloak__oidc-groups.json` (r20a-20261207-ddca, loopback) |
| `T2/keycloak/oidc-groups` | live | `receipts/T2__keycloak__oidc-groups.json` (r20a-20261207-ddca, loopback) |
| `T3a/keycloak/oidc-groups` | live | `receipts/T3a__keycloak__oidc-groups.json` (r20a-20261207-1e16, gcp-passthrough-nlb) |
| `T3b/keycloak/oidc-groups` | live | `receipts/T3b__keycloak__oidc-groups.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T3c/keycloak/oidc-groups` | live | `receipts/T3c__keycloak__oidc-groups.json` (r20a-20261207-1e16, aws-instance-direct) |
| `T4a/keycloak/oidc-groups` | live | `receipts/T4a__keycloak__oidc-groups.json` (r20a-20261207-1e16, gcp-passthrough-nlb) |
| `T4b/keycloak/oidc-groups` | live | `receipts/T4b__keycloak__oidc-groups.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T4c/keycloak/oidc-groups` | live | `receipts/T4c__keycloak__oidc-groups.json` (r20a-20261207-1e16, aws-instance-direct) |
| `T4d/keycloak/oidc-groups` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/keycloak/oidc-groups` | live | `receipts/T5__keycloak__oidc-groups.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T1/entra/entra-groups` | live | `receipts/T1__entra__entra-groups.json` (r20a-20261209-2f79, loopback) |
| `T2/entra/entra-groups` | live | `receipts/T2__entra__entra-groups.json` (r20a-20261209-2f79, loopback) |
| `T3a/entra/entra-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3b/entra/entra-groups` | live | `receipts/T3b__entra__entra-groups.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T3c/entra/entra-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4a/entra/entra-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4b/entra/entra-groups` | live | `receipts/T4b__entra__entra-groups.json` (r20a-20261208-f70f, azure-standard-lb) |
| `T4c/entra/entra-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4d/entra/entra-groups` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/entra/entra-groups` | live | `receipts/T5__entra__entra-groups.json` (r20a-20261209-2f79, azure-standard-lb) |
| `T1/entra/graph-overage` | live | `receipts/T1__entra__graph-overage.json` (r20a-20261209-2f79, loopback) |
| `T2/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3a/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3b/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3c/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4a/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4b/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4c/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4d/entra/graph-overage` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/entra/graph-overage` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T1/entra/app-roles` | live | `receipts/T1__entra__app-roles.json` (r20a-20261209-2f79, loopback) |
| `T2/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T3a/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T3b/entra/app-roles` | live | `receipts/T3b__entra__app-roles.json` (r20a-20261209-2f79, azure-standard-lb) |
| `T3c/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4a/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4b/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4c/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4d/entra/app-roles` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/entra/app-roles` | fixture | FIXTURE-ONLY: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T1/google/google-groups` | unqualified | UNQUALIFIED: Google refused the test user's sign-in in the automated browser (provider anti-automation, not circumvented); Workspace trial cancelled 2026-12-08 |
| `T2/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T3a/google/google-groups` | unqualified | UNQUALIFIED: same as T1/google/google-groups |
| `T3b/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T3c/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4a/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4b/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4c/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4d/google/google-groups` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/google/google-groups` | fixture | FIXTURE-ONLY: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T1/github/github-org` | unqualified | UNQUALIFIED: not run in sitting A; GitHub refused a throwaway outsider account in the automated browser (not circumvented). Team binding live on this topology |
| `T2/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3a/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3b/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3c/github/github-org` | unqualified | UNQUALIFIED: same as T1/github/github-org; team binding live on this topology |
| `T4a/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4b/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4c/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4d/github/github-org` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/github/github-org` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T1/github/github-team` | live | `receipts/T1__github__github-team.json` (r20a-20261207-1e16, loopback) |
| `T2/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3a/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3b/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3c/github/github-team` | live | `receipts/T3c__github__github-team.json` (r20a-20261207-1e16, aws-instance-direct) |
| `T4a/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4b/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4c/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4d/github/github-team` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/github/github-team` | fixture | FIXTURE-ONLY: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T1/apple/prelinked` | live | `receipts/T1__apple__prelinked.json` (r20a-20261207-1e16, loopback) |
| `T2/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T3a/apple/prelinked` | live | `receipts/T3a__apple__prelinked.json` (r20a-20261207-1e16, gcp-passthrough-nlb) |
| `T3b/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T3c/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4a/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4b/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4c/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4d/apple/prelinked` | deferred | DEFERRED: FR-014, AWS cross-region |
| `T5/apple/prelinked` | fixture | FIXTURE-ONLY: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |

## 7. G12 / G13

| Client | Path | Impact | Implementation | Qualification |
|---|---|---|---|---|
| VS Code (G12) | Local HUD key (FR-004) | Affected | T009a (`extensions/netclaw-vscode/test/local-key.test.mjs`) | PENDING (T073) |
| VS Code (G12) | SSO device flow with the approval page (FR-028) | Affected | T052 (`owner.test.mjs`, `scripts/lib/sso-device.test.mjs`) | PENDING (T073) |
| VS Code (G12) | Current user and role (FR-033, CLI-10) | Affected | T023 (`owner.test.mjs` "CLI-10…") | PENDING (T073) |
| VS Code (G12) | Session kept through a transient error (CLI-01) | Affected | T023 (`owner.test.mjs` "CLI-01…") | PENDING (T073) |
| VS Code (G12) | Sign-out revocation and Remove connection (FR-009, CLI-08, CLI-09) | Affected | T023 (`owner.test.mjs` "CLI-08/CLI-09…") | PENDING (T073) |
| Mobile (G13) | HTTPS named session: sign-in (local, then SSO), current user and role | Affected | T024; `mobile/netclaw-mobile/test/cloud_owner_test.dart` | PENDING (T065), tethered iPhone against T3b |
| Mobile (G13) | Personal vs shared views; memory and knowledge read and erase | Affected | T024 and the R18/R19 views | PENDING (T065) |
| Mobile (G13) | Approval confirmed with Face ID recorded as `biometric`, passcode as `passcode` (HTTPS) | Affected | T024/T024a (`approval_confirmation_test.dart`, `tests/n2n/test_confirmation_method_209.py`) | PENDING (T065); the decision audit is read on T3b after the sitting |
| Mobile (G13) | Reconnect after airplane mode and after the phone is locked | Affected | existing reconnection paths | PENDING (T065) |
| Mobile (G13) | Sign-out and Remove connection revoke the server session (HTTPS) | Affected | T024 (`phone_binding_209_test.dart`) | PENDING (T065) |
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
| Mobile | HTTPS named session | Confirmation method, pending revocation, Remove this device | Qualified (Flutter tests); physical PENDING (T065) | §7 |
| Mobile | Edge WebSocket | Device binding and unbind | Qualified (deterministic); physical UNQUALIFIED | §7 |
| Mobile | Android | — | Unqualified | SC-010 declaration |
| VS Code | Local HUD and protected Border | Local key, session lifecycle, device-code start time | Qualified (extension tests); actual extension host PENDING (T073) | §7 |
| CLI SSO client | HTTPS | Pending revocation, device-code start time | Qualified (deterministic) | `scripts/lib/sso-client.test.mjs`, `scripts/lib/sso-device.test.mjs` (not yet in CI; R20B) |

## 9. Gaps and open items (no evidence; close or waive before release)

1. **FR-010, admin documentation.** No document states the refresh- and TTL-based revocation bounds (SSO 5 min + 30 s; explicit refusal immediate; fallback password and bound phone 8 h; local disable immediate), or that SCIM is out of scope for 2.0. T071 lists "lifecycle bounds", but its commit added none.
2. **FR-023, A-07 and SC-007, ServiceNow.** The Border's change-permit read (`named-servicenow.json`) still holds a Border token. D-10 scoped the move to NetBox and ISE, so FR-023 ("the Border MUST hold no integration secret") is not met for ServiceNow.
3. **FR-012.** Google groups and GitHub org R17 mapping are not live-qualified. Google refused the automated sign-in (not circumvented) and the Workspace trial was cancelled; GitHub org was not run.
4. **FR-013 and SC-004, AWS.** The AWS account cannot create load balancers, so no AWS cell signs in through one, and GitHub's only cloud cell (T3c) has no load balancer.
5. **SC-004, Google.** There is no live Google cell on any topology.
6. **Matrix fixture reason.** The 16 fixture rows for `google/google-groups` and `github/github-org` cite "live-proven elsewhere", which no longer holds. Either the reason names only the deterministic tests, or the cells read UNQUALIFIED.
7. **Load-balancer health-check edge case.** It is proven live only; there is no deterministic regression test.
8. **Carried to R20B by design (not gaps in R20A scope):**
   - removing `NETCLAW_HUD_LEGACY_LOCAL` (FR-004);
   - `sso-client.test.mjs` and `sso-device.test.mjs` in CI;
   - CLI-04's device-key deletion;
   - team-knowledge scope storage dedup (T038 "Not done");
   - the `site.py` listen/advertise split (ralph TG7-US3g, iteration 4).
9. **Pending at draft time:**
   - T065, T066, T072 and T073;
   - T076: the Entra purge, the final verified zero, and the final SC-009 figures.

## 10. Artifact Coherence Checklist (Constitution XI)

Not yet run (T075). Items from `.specify/memory/constitution.md`:

```
[ ] README.md updated (description, architecture, counts)
[ ] scripts/lib/catalog.sh updated (new component entry)
[ ] scripts/lib/install-steps.sh updated (new component_install_<id>())
[ ] scripts/verify-catalog-coverage.py passes (zero unexplained gaps)
[ ] ui/netclaw-visual/ updated (new HUD node or panel)
[ ] SOUL.md updated (skill definition, capability summary)
[ ] workspace/skills/<name>/SKILL.md created (full documentation)
[ ] .env.example updated (new variables with descriptions)
[ ] TOOLS.md updated (infrastructure reference)
[ ] config/openclaw.json updated (MCP server registration)
[ ] mcp-servers/<name>/README.md created (if new MCP server)
[ ] GAIT session log recorded
[ ] Existing skills verified unbroken
[ ] WordPress blog post drafted (for significant milestones)
```

# Tasks: R20A — audit remediation and enterprise identity gaps

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [research-authz.md](research-authz.md), [research-retention.md](research-retention.md), [research-cloud.md](research-cloud.md), [data-model.md](data-model.md), [contracts/](contracts/)
**Tests**: Required. Every CRITICAL and HIGH finding closes with a regression test (SC-001).
**Format**: `[ID] [P?] [Story] Description — closes <audit/FR>`. Task groups TG1 to TG7 (distinct from roadmap invariants G1 to G13) are the units for the Ralph loop (at most 5 iterations each, recorded in [checklists/ralph.md](checklists/ralph.md)).

## Phase 1: Setup

- [x] T001 Create `checklists/ralph.md`, `receipts/` and `receipts/receipt-index.json`. Record the baseline suite counts from audit.md (federation 3212/14, HUD 613/1, VS Code 238/3, Flutter 550).
- [x] T002 [P] Add the `growth` and `keycloak` pytest markers in `tests/n2n/conftest.py` (or `pytest.ini`), and the profile switch `NETCLAW_GROWTH_PROFILE`.
- [x] T003 [P] Add `tests/fixtures/secret-screen-209.json`, shared positive and negative cases for the Python and JS secret screens.

## Phase 2: Foundational (blocks everything else)

**TG1a: per-install keys, because every later fixture needs them**

- [x] T004 [US1] Add `F/daemon_api_auth.py`: key file create and validate, gate checks in contract order, and `key_for(runtime)`/`headers()`. Wire it into `bgp-daemon-v2.py` `handle_http` and startup — closes A-03, FR-001.
- [x] T005 [US1] `tests/n2n/test_daemon_api_auth_209.py`: every refusal code; constant-time compare; for each dangerous route, no handler runs and the database is unchanged; unsafe key files stop startup; key rotation — A-03.
- [x] T006 [P] [US1] Update every daemon API caller listed in research-authz.md §1 to send the key:
  - n2n-mcp
  - protocol-mcp `server.py`
  - HUD `server.js` (`daemonFetch`), `runtime/federation.js`, `mobile-enrollment.js`, `protected-server.js`
  - `scripts/lib/claw-services.mjs` and `claw-process.mjs`
  - `federation-control.py` (plus `rotate-api-key`)
  - `scripts/netclaw` (curl header file, `netclaw daemon-api`)
  - `edge-*.py` and `patch-claw-certs.sh`
  - the comfyui skill
  - hermes-hud-mcp `policy.py`
  - documentation text, including removing the cloudflared `--port 8179` example
- [x] T007 [P] [US1] Update the tests, fixtures and labs that call the daemon (list in research-authz.md §1), and add `tests/n2n/test_daemon_api_callers_209.py` plus `H/runtime/daemon-key.test.js`.
- [x] T008 [US1] Add the local HUD key, the open URL, the global middleware, the `/ws` check, the `ENV_MAP` restriction and the refusal of client `assistant` turns in `ui/netclaw-visual/server.js` and `src/security/*`. Update `scripts/hud-launch.mjs`, add `netclaw hud open`, update `Start-NetClaw.ps1`, and remove `HUD_API_KEY` from `setup_effects.py`. Add the time-limited `NETCLAW_HUD_LEGACY_LOCAL=1` deprecation path for released clients (plan XV), off by default — closes A-08, FR-004, HUD-12.
- [x] T009 [US1] `ui/netclaw-visual/src/security/local-auth.test.js`; update the HUD and Hermes HUD fixtures and the VS Code `real-hud-fixture.mjs` and `claw-hud-launch.test.mjs` — A-08.
- [x] T009a [US1] [US7] VS Code production client for the local HUD key:
  - `extensions/netclaw-vscode/src/client/hud.ts` reads `<home>/netclaw-hud/local-access.json` for the discovered target, caches it in SecretStorage per installation, and sends `X-NetClaw-Local-Key` on `POST /api/hud/session`;
  - the "open native UI" command (`src/extension.ts:508-517`) opens a freshly minted `/api/hud/local/open` URL instead of the bare HUD URL;
  - tests in `test/client.test.mjs` and `test/hud-open.test.mjs`.
  - *As built:* the "open native UI" command opens the gateway's own Control UI (its own token), not the HUD, and no webview embeds the HUD, so no minted URL is needed there. The key is read from the owner-private file for each session instead of being copied into SecretStorage (a second copy only widens exposure). Custom homes are found through `NETCLAW_LOCAL_HUD_HOMES`. A 401 `local_auth_required` re-establishes the session once. Tests are in `test/local-key.test.mjs`.
  
  G12, FR-004.
- [x] T009b [US1] Route-inventory authorization sweep (SC-002):
  - `tests/n2n/test_route_inventory_209.py` enumerates every daemon `handle_http` route by driving the dispatcher with the route table extracted from the source;
  - `ui/netclaw-visual/src/security/route-inventory.test.js` enumerates every Express route and WebSocket path of `server.js` and the protected server at runtime (`app._router.stack`).
  
  It also covers the Border edge WebSocket upgrade and every edge RPC method, including the new `n2n/edge/operations/bind`. Each route or method is classified as public, local-key, named-session, device-bound or admin. The tests assert that a forged, cross-origin, no-key or wrong-role request is refused for every route that is not public, and **fail on any route with no classification**. The sweep runs with `NETCLAW_HUD_LEGACY_LOCAL` off (authoritative) and on (only legacy cookie minting is relaxed). The classifications are seeded from the inventories in audit/hud.md and audit/border.md.

  *As built (2026-12-06):*
  - The HUD routes are recorded by a test-only preload, `src/security/fixtures/route-dump.preload.cjs`, which wraps Express `Router.prototype.route`. `app._router.stack` alone misses the routers mounted inside closures (protected operations, mobile enrollment).
  - The sweep drives 115 local routes plus `/ws`, and every protected route.
  - The protected server has two pre-authentication exceptions: `GET /api/hud/mobile/enrollment` (it reports `available:false` while issuance is disabled) and the `owner.features` capability probe.
  - Wrong-role coverage at the HUD is limited to the account directory. Admin changes are forwarded to `owner.manage` and enforced on the Border (`local_accounts.py`).
  - A mutation run (strict sweep started with the legacy flag on) fails as intended.

**TG3a: store primitives and the CRITICAL identity database fix**

- [x] T010 [US4] Change `F/protected_owner.py`:
  - add `private_database()` (safe open with no content read, plus a size alarm);
  - refresh `last_seen` at most once per 60 s;
  - run scrypt outside the lock in `authenticate`, `_change` and `insert` (`local_accounts.py`);
  - coalesce refusals through `identity_refusal`.
  
  Closes A-01, OPT-10 and BDR-18.
- [x] T011 [US4] `tests/n2n/test_identity_retention_209.py`, part 1: zero content bytes read; sign-in works on a 100 MiB database; refusal of symlinked, hard-linked, 0644 and foreign-owned files; refusal coalescing; scrypt runs outside the lock; no write within 60 s — A-01.
- [x] T012 [US4] `F/ha/store.py`: add the `DELETE` sentinel and `range_keys`. Mirror them in both `MemoryStore` test doubles (`tests/n2n/test_ha_authority_179.py` and `tests/n2n/test_ha_recovery_179.py`), and add `tx.delete` in `GroupIdentity`/`GroupView` — prerequisite for A-09.

  *As built (2026-12-06), TG3a:*
  - `private_database()` also checks `-journal`, `-wal` and `-shm` sidecars and refuses a swap between check and connect by inode. The size alarm fires once per process.
  - `administer` and `restore` run a short locked authorization preflight before hashing, so an unauthenticated caller cannot buy scrypt CPU.
  - A password changed between the hash and the locked check is refused without a lockout strike.
  - HA: scrypt is memoized per salt across `_run` retries and deferred past the authorization check (`_once`).
  - The `DELETE` sentinel lives in `ha/config.py` (re-exported by `ha/store.py`), so the standalone path never imports httpx. The 198 admission-latency double keeps its own `txn`; it never deletes.

**Checkpoint:** keys and safe-open have landed, and the full suites are green again.

## Phase 3: US1 — every protected surface needs an authorized identity (P1), TG1b

- [x] T013 [US1] Open-lab:
  - exclusion with named or SSO mode in `protected_service.from_service`, `scripts/lib/protected_role.py` and the HUD `readProtectedServerConfig` (`open_lab_conflict`);
  - the `protected_execution:'read-only'` opt-in in `protected_access.py`, `ha/factory.py check_group_policy` and the HUD;
  - `READ_ONLY_TOOLS` in `protected_contract.py`, enforced in prepare, combined_prepare and decision;
  - phone enrollment only with the opt-in.
  
  Closes A-02, FR-005.
- [x] T014 [US1] Show the persistent unauthenticated-deployment warning: `capabilities.unauthenticatedDeployment` in `/api/runtime` (`protected-server.js`, `server.js`), the Dashboard banner, VS Code `extensions/netclaw-vscode/src/views/owner.ts`, Mobile `owner_client.dart`, and DEGRADED in `posture.py` — FR-005.
- [x] T015 [US1] `tests/n2n/test_open_lab_exclusion_209.py` and `protected-server.test.js` additions — A-02.

  *As built (2026-12-06), T013–T015:*
  - The exclusion rule is "no owner identity database exists" (`protected-owner.sqlite`), applied identically by the standalone factory, the HA factory, `protected_role.py` and the HUD. It is stricter than checking for named, SSO or session rows, and the HUD needs no SQLite reader. The HUD also refuses open-lab with `sso`, `privateWorkspace` or `teamKnowledge` (`open_lab_conflict`).
  - `READ_ONLY_TOOLS` adds `subnet_calculator_v6`, the pure IPv6 calculator the combined summary uses.
  - The gate applies to every principal on an open-lab Border, phones included.
  - HA re-checks the opt-in, not the tool, on `decision(approve)`, because HA rows can only be prepared through the tool check.
  - Posture adds `authenticated-access` (kind `identity`): state DEGRADED. Delegation is allowed and flagged `unauthenticated-lab`, and refused under strict-all. This fixes a latent `IndexError` in the strict-all branch.
  - `unauthenticatedDeployment` is not advertised for the ordinary-federation HUD (no protected operations). The local `server.js` advertises it only under `NETCLAW_HUD_LEGACY_LOCAL=1`.
  - The R09 lab writers (`labs/ha/*`) and the open-lab test fixtures now carry the opt-in. The 174 posture test now expects DEGRADED. Documented in `docs/SECURITY-MODES.md`.
- [x] T016 [US1] Legacy R14 path:
  - add `ProtectedOperations._named()`;
  - in named mode, refuse catalog, prepare, combined_prepare and approve with `named_review_required`;
  - refuse `bind_approval` and `effect_authority` in named mode;
  - `owner.features` requires a session;
  - HUD `ApprovedOperationsView` hides the legacy view when `identityAdministration` is set.
  
  Closes A-04, FR-002, BDR-29.

  *As built (2026-12-06):*
  - `owner.features` returns only `{named}` without a valid session; `resourceAuthorization` needs one. The sign-in form still needs `named` before anyone signs in, so that one bit stays public.
  - The HUD asks `owner.features` with the caller's own cookie and adds `resource_authorization: true` to the authenticated session response. VS Code and Mobile read it from the session. The public `/api/runtime` probe still never carries a cookie, as before. Older Borders that advertise the capability in `/api/runtime` keep working.
  - `effect_authorize` re-checks named mode, so an R14 approval issued before named accounts were turned on never takes effect.
  - The HUD lab opt-in moved to a boolean `labReadOnlyExecution` on the HUD config, because the HUD's `access` shape is pinned to `{mode, principal}`.
  - The VS Code and Mobile clients show messages for `named_review_required`, `open_lab_execution_disabled` and `open_lab_tool_refused`.
- [x] T017 [US1] `tests/n2n/test_legacy_path_named_209.py` (with HA parity), plus HUD `protected-operations.test.js` — A-04.
  *As built:* 7 federation tests, 1 HUD test, 1 VS Code test.
- [x] T018 [US1] Device binding:
  - the `device_binding` and `device_bind_ticket` tables and the HA `identity/device-bindings/*` records;
  - the `device_bind_ticket` action in `owner.access`;
  - the `n2n/edge/operations/bind` edge RPC;
  - `DeviceAuthority.principal()` acts as the bound account and refuses unbound devices;
  - `bootstrap` suspends phones when named mode is enabled;
  - offboarding revokes bindings;
  - `device_list` and `device_revoke` actions;
  - HA `_check_work_context` refuses cluster-device-proof for R14 in named mode.
  
  Closes A-05, FR-003.

  *As built (2026-12-06):*
  - Standalone: `device_binding.py` (a `LocalAccounts` mixin). HA: `ha/device_binding.py` (a `GroupIdentity` mixin) over `identity/device-bindings/<sha256(member_id)>` and `identity/device-tickets/<sha256(ticket)>`. The account record lists its bindings and pending tickets, which bounds both without a key scan.
  - `enrollment_generation` is the enrollment UUID string, not an integer as the data model said.
  - A bound phone's principal is the account principal unchanged, with no `via` field, because the review and receipt validators pin the principal's exact key set. The `device_bound` audit row records the device instead.
  - `device_list` returns the caller's own phones. An administrator removes another person's phone by member ID with `device_revoke`. HA has no listing across accounts.
  - The phone-binding actions are routed before the R17 policy gate, in both the HUD and `owner.access`, because binding needs named accounts but not a resource policy.
  - Offboarding: standalone `disable` and `revoke` revoke bindings, and re-enabling an account does not restore them. HA bindings follow the account epoch, so any session-invalidating change, including a password reset, ends them.
  - HA `bootstrap` writes no `device_authority_suspended` row. HA phones are unbound by construction in named mode.
  - The Mobile binding UI is T024.
- [x] T019 [US1] `tests/n2n/test_device_binding_209.py` and `tests/n2n/test_ha_device_binding_209.py` — A-05.
  *As built:* 9 standalone tests, 7 HA tests and 1 HUD route test.

## Phase 4: US2 — identity changes end access within a stated bound (P1), TG2

- [x] T020 [US2] Linked-account lifecycle (includes the bound-phone rule: device-key authority for an SSO-linked account requires `last_admitted_ms ≥ now−8 h`, otherwise `device_reauth_required`):
  - `identity_sso_link_state`, `local_password_fallback` and HA link and account fields;
  - `authenticate` refuses `sso_password_disabled`;
  - fallback window;
  - `session_permissions(linked_issuers)` treats group evidence as unknown (`resource_policy.py`);
  - `sso_denied` suspends the account and revokes its sessions and devices; JIT accounts are disabled;
  - admin `enable`;
  - BDR-20 `fresh_until_ms` check in `sso_identity.py`.
  
  Closes A-06, FR-006, FR-007, OPT-09, BDR-20.

  *As built:* the fallback is granted and revoked with the account changes `allow-password-fallback` and `revoke-password-fallback`. External (JIT) accounts never get it. A fallback session expires at `min(normal, last_admitted + 8 h)`. Linked issuers reach the policy as the reserved evidence entry `linked_issuers`: their denies apply and their allows do not. HA keeps the same state on the account record as aggregated `sso_state` and `sso_links`. HA accounts linked before 209 are indexed at their next link change or admission. Admin `enable` does not clear `refused_ms`; the next admission supersedes it. BDR-20 runs after `validate_proof_time`, with the clock-skew allowance. Stale proofs are audited as `sso_admission_refused` with the refusal code as detail.
- [x] T021 [US2] In `H/sso-providers.js` and `sso-routes.js`, split `deny()` into an invalid-token case and `policy_denied`, which carries the verified subject, and call `owner.sso_denied` — FR-007.
- [x] T022 [US2] `tests/n2n/test_sso_password_lifecycle_209.py` and `tests/n2n/test_ha_sso_password_lifecycle_209.py` cover:
  - linked password refused;
  - fallback window of 8 h;
  - bound-phone authority refused with `device_reauth_required` 8 h after the last admission;
  - explicit refusal ends sessions, phone and fallback immediately;
  - the FR-008 HA back-channel logout bound;
  - IdP unreachable during renewal, so the session ends and is not extended;
  - clock skew beyond tolerance is refused and audited;
  - removing the last owner-role account is refused.

  Also add to HUD `sso-providers.test.js` and `sso-routes.test.js`. Closes A-06, H1.

  *As built (T021/T022):* explicit policy refusals throw `sso_policy_denied` with the verified subject. These cover allowlists, domains, roles, groups and GitHub membership. A token that fails validation stays an anonymous refusal. The HUD clamps `validUntilMs` to the proof's `iat` + TTL. `test_team_knowledge_208` now grants the fallback explicitly before its password sign-in.
- [x] T023 [P] [US2] [US7] VS Code: pending revocation on sign-out (CLI-08), keeping the session on transient errors (CLI-01), clearing secrets on Remove connection (CLI-09), and a persistent current-user and role indicator (CLI-10). Changes go in `extensions/netclaw-vscode/src/client/owner.ts`, `extensions/netclaw-vscode/src/views/owner.ts` and `extensions/netclaw-vscode/src/setup/connections.ts`, with tests in `test/owner.test.mjs` — FR-009, FR-033.

  *As built:* the derived keys moved to `sessionKeys()` in `src/connection/connect.ts`, not `setup/connections.ts`. Sign-out returns `{revoked:false, pending}` when the Border does not confirm. The pending record (cookie and expiry only; the CSRF token is never persisted) is kept as `pending-revoke.<hash>`. It is retried on connect through a dedicated client and dropped at expiry. A 401 counts as revoked. Remove connection signs out and deletes the `owner-session.`, `pending-revoke.` and `session.` keys. The tree and status bar show "Name · Administrator/Operator · via provider" with the expiry, and only the sign-in or sign-out action that applies.
- [x] T024 [P] [US2] [US7] Mobile:
  - logout with pending revocation in `owner_client.dart`;
  - "Remove this device" calls `device_revoke` (CLI-04);
  - the real confirmation method is recorded on both the edge path and the HTTPS named-session path, and every protected approval is gated the same way (CLI-03, CLI-06, CLI-19). The HTTPS decide calls in `cloud/resource_review.dart` and `cloud/owner_client.dart` send `confirmation_method: biometric|passcode`;
  - confirm before acting on a deep link (CLI-02);
  - hide legacy operations in named mode;
  - the "Bind this phone" flow.
  
  Flutter tests cover all of these — FR-003, FR-009, FR-034.

  *As built:*
  - **One gate:** every protected approval goes through `PersonConfirmer` (`lib/ncfed/person_confirmation.dart`). It reports `biometric` when an enrolled biometric confirmed the person, or `passcode` on a phone with no enrolled biometric. A cancelled biometric never falls back to the passcode. This covers edge approvals, single-owner and combined decides, named-review decides and team-knowledge decides; `CloudOwnerClient.confirmPerson` keeps the session through the system prompt.
  - **Edge approvals:** the Border now accepts only `biometric`, `passcode` or `watch_passcode` (CLI-03).
  - **Pending revocation:** logout keeps `pending-revoke.<profile>` (cookie and expiry, no CSRF) and retries it on the next `initialize` with a direct transport call that never touches the saved session.
  - **Remove this device** (Settings) calls the new edge RPC `n2n/edge/operations/unbind` (standalone and HA, idempotent, audited `device_revoked` with detail `by_device`; best effort, 5 s). It then clears chat, feed and every `netclaw.cloud.v1.*` key, and warns when the Border was unreachable. The signed-in "Phones on this account" panel lists, binds ("Bind a phone" issues the 60 s code) and removes phones through `device_list`, `device_bind_ticket` and `device_revoke`.
  - **Bind this phone:** on the device screen it presents the code over the edge channel.
  - **Deep links:** OS-delivered device links and QR scans ask before running a turn; links arriving while a confirmation is open are dropped.
  - **Named mode:** `named_review_required` on the catalog sets `namedReviewRequired`, which hides legacy operations instead of failing the connection.
  - **CLI-10:** the role is shown as "Name · Administrator/Operator · via provider".
  - **Deferred:** deleting the device identity key on removal (CLI-04's last item) is a re-enrollment concern, left with the CLI-04 follow-up in verification.md.
- [x] T024a [US2] [US7] Border side of the confirmation method:
  - the named-review and team-knowledge decide contracts (`F/named_reviews.py`, `F/team_knowledge.py`, HA equivalents) accept an optional `confirmation_method` in `{biometric, passcode, none}`;
  - all three HTTPS decide routes carry it: resource access through `owner.access` (`protected-operations.js:151-158`, whole body already forwarded); the `team-knowledge.js` `knowledge_decide` schema (`:38`, `:266`) gains the optional field, with `team_knowledge_panel.dart:304` sending it; and the legacy `/api/hud/operations/:id/decision` schema (`protected-operations.js:238`) accepts it too, so single-owner Mobile approvals from `owner_client.dart` `decide()` keep working;
  - a HUD test per route shows the field accepted, forwarded and an unknown value refused;
  - it is recorded in the decision's audit event as a **client-asserted** attestation, never used for authorization;
  - unknown values are refused.

  Tests in `tests/n2n/test_confirmation_method_209.py` — FR-034, CLI-03.

  *As built:* `protected_contract.confirmation_method()` is the one validator (`invalid_confirmation_method`). It covers the named-review and team-knowledge decide contracts (shared by standalone and HA), the legacy decision (`protected_service`, HA `_local_decision`) and both edge decision field maps. The named audit carries `confirmation_method` (now in `AUDIT_FIELDS`). The legacy and HA GAIT records carry it as an extra field. Cross-group HA relays drop it, because it attests only the local person. The HUD validates it on all three routes through `protected-client.confirmationMethod`. An unknown value never reaches the Border.
- [x] T025 [P] [US2] CLI `scripts/sso-client.mjs`: pending-revoke record on logout — FR-009.

  *As built:* logout always clears the local file. When the Border is unreachable or refuses the DELETE, it keeps `<key>.pending-revoke.json` (0600, cookie and expiry, no CSRF). Every later run for that Border retries it first, and it is dropped at expiry or on 401. `scripts/lib/sso-client.test.mjs` runs the real CLI against a local HTTPS fixture. It is not yet in CI (add it to the R20B CI isolation suite with `sso-device.test.mjs`).

## Phase 5: US4 — bounded growth, availability and retention (P2), TG3b and TG4

- [x] T026 [US4] Shared retention config: `F/retention.py` (`load`, `cutoffs`, `standalone_sweep`, `group_sweep`, the 15-minute scheduler, `owner.retention_status`), `H/retention-config.js`, the `memoryRetentionDays` alias, a single `purgeRetention` timer, and the installer writer — FR-017, A-15.

  *As built:*
  - **Border:** `retention.Sweeper` runs registered per-store sweeps in batches of 2,000 (at most 50 per store per pass), and a failing store never stops the others.
    - An invalid file prunes nothing and records `retention_config_invalid` against every store. `export:none` skips only the audit sweep (`audit_export_disabled`).
    - Standalone status goes in the owner database's `retention_state` table. `group_sweep` runs only on the elected leader; its etcd status and the per-store compaction arrive with T030.
    - The scheduler starts in `ProtectedOperations.start()` and `ClusterBorderOperations.start()`. No store sweeps are registered yet: T028, T030, T034, T038 and T041 register them.
  - **`owner.retention_status`:** exact `{cookie}`, administrators only, through the new `require_administrator` (standalone and HA).
  - **HUD:** `readRetention(home, {alias})` uses the same rules as the Border.
    - Without a file, the alias applies. When the alias and the file disagree, the shorter value applies and `retention_conflict` is raised.
    - An invalid file disables the single `purgeRetention` timer (15 minutes, single-flight), and new captures use the alias, or 90 days.
  - **Installer writer:** `scripts/retention-config.py write|show`, using the Border's validator. The installer skill gains a retention step, and TOOLS.md is updated.
- [x] T027 [US4] `tests/n2n/test_retention_config_209.py` and `H/retention-config.test.js`.

  *As built:* 29 Python tests (parsing, bounds, unsafe file and directory, writer and script, scheduler, standalone status, the admin-only RPC over the real bridge, the HA admin check) and 18 HUD tests (the same parsing cases, alias rules, timer).
- [x] T028 [US4] Standalone drain and sweep:
  - `local_audit_delivery.drain_all`, so every event is delivered (OPT-13);
  - the cursor is keyed by endpoint hash, and stale cursors are pruned;
  - per-table sweep, keeping the highest sequence;
  - incremental vacuum.
  
  Closes A-01 growth and BDR-12.

  *As built:*
  - **Delivery** (`local_audit_delivery.drain_all`): every pending event reaches GAIT, 100 per batch and at most 50 batches per pass, as `standalone-identity-audit`. `gait.emit_protected` now requires `named_audit` exactly for named decision events.
  - **Delivery time:** `identity_event.delivered_ms` is a new column. Rows delivered before it existed are stamped with the migration time, which is later than their real delivery, so they are never pruned early.
  - **Notification sink:** its cursor is keyed by `sha256({endpoint})`. A pre-209 whole-config cursor is adopted, stale cursors are deleted, and `current_sink` treats an unreadable sink file as "nothing confirmed".
  - **`identity_retention.py`:**
    - Housekeeping removes ended sessions and their side tables, orphan `named_approval` rows, tickets, recovery grants, restore markers and logout replay entries, each 24 h after it ends.
    - `sweep_audit` requires a verified watermark (`audit-export-state.json`, written by T034), `days.audit`, the sink floor, and `seq < max(seq)`. Until T034 lands, no audit row is pruned.
  - **Disk space:** `PRAGMA incremental_vacuum(2048)` runs after removals. New databases are created with `auto_vacuum=INCREMENTAL`; existing ones need a one-time VACUUM (runbook in T071).
  - **Wiring:** `ProtectedOperations.start()` uses `standalone_sweeper`, whose housekeeping steps are `audit_drain` then `identity`, followed by the audit store.
  - **Moved to T034:** `named_review_data` terminal-item and page pruning, which depends on the audit floor (§5).
- [x] T029 [US4] `test_identity_retention_209.py`, part 2: per-table pruning, no sequence reuse, undelivered or unexported rows survive.

  *As built:* 11 tests appended to the T011 file (23 in total).
- [x] T030 [US4] HA:
  - coarse session touch;
  - `group_sweep` compaction for reviews, receipts, audit, knowledge and SSO links;
  - paged snapshot export pinned to a revision, with schema v2 and new limits in `ha/recovery.py`;
  - update the `scripts/lib/ha_cluster.py` and `scripts/ha-cluster.py` decoders;
  - raise etcd auto-compaction to 10 minutes;
  - quota alarm.
  
  Closes A-09.

  *As built:*
  - **Session touch:** an HA session check writes at most once per `TOUCH_MS` (60 s).
  - **Snapshot export:**
    - Paged at one pinned revision (`EtcdStore.range_values`), starting at 256 per page and halving on `etcd_response_capacity`.
    - On `etcd_revision_compacted` (a new store refusal), the export retries once, then fails with `snapshot_compacted`.
    - Schema 2, with limits of 262,144 keys and 256 MiB; schema 1 still validates.
  - **Snapshot codec:** the contract encoder caps any dict at 10,000 entries, so the old 16,384-key limit could never actually be reached. New `snapshot_bytes`, `snapshot_sha256` and `decode_snapshot` are byte-identical to the contract encoder wherever it applies, so existing receipts and hashes are unchanged.
    - Used in `recovery.py`, `scripts/ha-cluster.py`, `scripts/lib/ha_cluster.py`, `labs/ha/matrix.py`, `labs/ha/real_restore.py` and `labs/ha/recovery_lab.py`.
  - **Operations:** etcd auto-compaction is raised to 10 minutes in both scripts. `EtcdStore.status()` reports `quota_alarm` (50% and 80%). There is a defrag runbook in `docs/RETENTION.md`.
  - **`ha/retention.py`:** leader-only, guarded direct transactions. Each compares the mod_revision of every deleted key plus `control` and `leader`, and never calls `mutate`, which would add a decision record per call.
    - `compact_reviews`: terminal or expired items older than `days.audit`, at most 15 per transaction.
    - `prune_sso_links`: inactive links whose account is gone or disabled; frees `policy.sso_bindings`.
    - Registered on the HA sweeper by `ClusterBorderOperations.start()`.
  - **Moved:** receipts, audit pages and the audit floor go to T034; team-knowledge expiry and the daily export counter to T038; publishing HA status at `identity/retention/status` and the policy digest to T032, with the audit ring.
- [x] T031 [US4] `tests/n2n/test_ha_retention_209.py`, including the edge case "quorum lost mid-revocation": no new protected execution, and the revocation applies before any new session is admitted on recovery — A-09.

  *As built:* 15 tests (touch, paging at 40,000 keys and more than 20 MiB, halving, compaction retry, capacity, schema 1 hash compatibility, quota, scripts, review compaction, the leader-only guard, the concurrent-write cancel, link pruning, sweeper wiring). The last is the "quorum lost mid-revocation" case: without quorum, no session check, authorization or login succeeds. On recovery, the retried disable commits (with a lost reply reconciled by the witness) before anything is admitted for the account.
- [x] T032 [US4] HA audit ring: separate required and optional sinks, evict lagging sinks with an alarm, sessions never blocked by audit capacity, overflow pages for security-reducing events, coalesced refusals, alarms exposed. Changes in `ha/identity.py` and `ha/identity_delivery.py` — closes A-10, FR-019, BDR-10.

  *As built:*
  - **Sinks:** only `group-gait` (`REQUIRED_KEY`) holds the ring.
    - An optional sink is evicted on any append when it would lose overwritten events, lags more than 75% of the ring, or has not moved for 24 h while behind. The gap range goes in `head.lagged` (bounded to 16), which raises `audit_sink_lagged`.
    - A newly registered optional sink starts within the lag limit, and any skipped backlog is recorded as a gap. The required sink still takes the whole backlog.
  - **Session checks** (`_active`) no longer consult audit capacity.
  - **Overflow:** when the required sink is stalled at a wrap, `logout`, `disable`, `revoke`, `sso_provider_logout`, `sso_account_suspended`, `sso_unlink`, `device_revoked` and `revoke-password-fallback` go to `identity/audit/overflow/<n>`.
    - At most 8 pages, in a separate sequence space above 2^40, so event ids stay integer and unique.
    - Every other event is refused at this hard limit with `identity_audit_capacity`.
    - `drain_gait` delivers overflow first (`pending_overflow` and `ack_overflow`).
  - **Refusals:** at most one `login_refused` per subject per minute, tracked in the head (64 entries).
  - **`forward_pending`** deregisters unconfigured optional cursors (`retain_sinks`).
  - **`audit_status()`** reports fill, alarms (`identity_audit_fill` at 50%, `audit_sink_lagged`, `identity_audit_overflow`), lagged gaps and overflow pending. HA `owner.retention_status` includes it under `audit`, through the new `Sweeper.extra`.
  - **Ring sizes** are computed at call time, so tests can shrink the ring.
  - **Exposure:** status goes through `owner.retention_status` only (administrators). `owner.features` stays limited to what a client needs before or at sign-in (BDR-29).
  - **Test change:** R16's `test_audit_backpressure_blocks_session_use_until_durable_delivery` asserted the freeze this task removes. It is replaced by `test_audit_backpressure_never_blocks_sessions_and_revocations_overflow`.
- [x] T033 [US4] `tests/n2n/test_ha_audit_ring_209.py` — A-10.

  *As built:* 9 tests: eviction with a gap, stale eviction, a late optional sink, sessions working with revocations overflowing, the overflow hard limit, refusal coalescing, deregistration, GAIT draining overflow first, and the ring alarms in the retention report.
- [x] T034 [US4] GAIT:
  - segment repositories and the checkpoint chain;
  - `index.sqlite`, with `lookup`, `recent` and `iter_records`;
  - `named_head` across segments;
  - `export_sealed` and `prune_sealed`;
  - legacy segment 0 migration;
  - `scripts/workspace-audit.py` uses `lookup`;
  - named-review audit floor;
  - `labs/ha/real_runtime.py` uses `iter_records`.
  
  Closes A-11, D-3.

  *As built:*
  - **`F/gait_segments.py`:** segment 0 is the legacy root; its seal appends one commit (`.gitignore`) and never rewrites history. Later segments live in `segments/NNNNNN/`, each opening with the previous checkpoint. `checkpoints.jsonl` is hash-chained (`verify_chain`) and carries the cumulative named heads. `index.sqlite` (0600) holds `gait_index`, `segment_meta` and `exports`, and is rebuilt from git by `reconcile` when it lags.
  - **Append path:** `_emit_unlocked` appends to the active segment and seals under the audit lock when a limit is reached.
  - **Reads:** `gait.recent` reads only as many segments as it needs; `gait.lookup` (indexed, replaces `git log --grep` in `scripts/workspace-audit.py`); `gait.iter_records`; `trail_at(commit)` (used by `labs/ha/real_runtime.py`, which also reads the active segment).
  - **`named_head`:** verifies across retained segments and bridges pruned gaps with the checkpoint chain. An anchor inside a gap is `named_audit_checkpoint_pruned` (409).
  - **Export and prune:** `export_sealed` writes `gait-segment-NNNNNN.bundle` (0600, `git bundle verify`) and a checkpoint sidecar to the 0700 archive, never overwrites a bundle, then writes `audit-export-state.json` for the highest contiguous exported segment. `prune_sealed` removes whole sealed segments past the cutoff and at or below the watermark; never segment 0, the active segment or checkpoints. `audit_sweep` does nothing when `export` is `none`.
  - **Named audit floor (`F/named_retention.py`):** a whole page goes when every event is delivered (receipt), older than `days.audit`, and not needed by a live (approved or claimed, unexpired) review. The floor records the last hash; the audit listing stops there and verifies it. Expired or terminal standalone review items are removed too. HA uses guarded transactions (page, 8 receipts, floor, control, leader).
  - **Wiring:** the standalone audit sweep runs GAIT export/prune, identity rows, then the named floor. The HA audit sweep runs review compaction, GAIT export/prune, then the floor. The HA leader publishes `identity/retention/status` (policy digest, alarms, watermark) as a housekeeping step; the retention report gains `policy_digest`.
  - `scripts/workspace-audit.py` accepts `retention_purge`, `memory_source_redacted`, `knowledge_delete`, `knowledge_expire` and `memory_retention_changed`.
- [x] T035 [US4] `tests/n2n/test_gait_segments_209.py` covers the default config writing bundles to the 0700 archive, prune only at or below the verified watermark, `export:none` meaning no prune, archive bundles never deleted, an unsafe export directory or a schema/bounds failure giving `retention_config_invalid`, and `export:none` with an audit retention value accepted (audit simply not pruned). Also add to `test_protected_audit_171.py` and `test_named_reviews_206.py` — A-11, Constitution IV.

  *As built:* 11 tests in `test_gait_segments_209.py` (rotation, chain tamper, index rebuild, export then prune, cutoff and watermark, unsafe archive and existing bundle, `export:none`, `named_head` across a pruned gap, and the floor keeping live receipts, for standalone and group). Plus a rotation-race test in `test_protected_audit_171.py` and a forged-floor test in `test_named_reviews_206.py`. The config-invalid cases are covered by `test_retention_config_209.py`.
- [x] T036 [US4] Audit forwarders in `F/audit_forwarders.py` (Splunk HEC, OTLP/HTTP, mTLS JSON). Each sink's cursor feeds the watermark, and a stalled export raises an alarm. Document the DefenseClaw pairing — FR-018.

  *As built:*
  - **Sink file:** the R16 single-sink format still works; a new `{"schemaVersion":1, <audience>, "sinks":[...]}` lists up to 4 sinks with distinct endpoints, each with `kind` (`mtls-json` default, `splunk-hec`, `otlp-http`). HA uses `cluster_id` and `generation` as the audience.
  - **HEC:** `/services/collector/event`, `Authorization: Splunk <token>` from a private `token_file`, a required `channel`; when the reply carries `ackId`, it polls `/services/collector/ack` (5 tries) and counts the event only once acknowledged.
  - **OTLP/HTTP:** JSON log records at `<endpoint>/v1/logs`, an optional header whose value comes from a private file, optional mTLS; a partial-success rejection is a failure.
  - **Cursors:** one per sink, keyed by endpoint (standalone `identity_forward_cursor`, HA `https-<sha256(endpoint)>`). One failing sink does not stop the others. `sink_floor` is the lowest cursor; removed sinks lose their cursor.
  - **`audit_export_stalled`:** raised by a new `export_health` housekeeping step (a sink holding an event over 1 h, or a sealed GAIT segment unexported over 24 h when export is on) and by an export failure during the audit sweep, which still prunes what is already exported.
  - **Docs:** `docs/RETENTION.md` (forwarding section) and `docs/DEFENSECLAW.md` (pairing note).
- [x] T037 [US4] `tests/n2n/test_audit_forwarding_209.py` with fake HEC and OTLP servers.

  *As built:* 6 tests against fake HTTPS collectors: HEC token, channel and indexer ack (and an unacknowledged event failing); OTLP records and partial-success rejection; strict sink configs (http, query strings, inline tokens, unknown kinds, unsafe token files, duplicate or too many sinks); per-sink cursors with the lowest holding the prune and the stall alarm; an overdue GAIT export; and an HA sink list with audience binding.
- [x] T038 [US4] Team knowledge authority:
  - sharded index and scope dedup;
  - one grant evaluation per distinct scope;
  - capacity counts only active entries, with per-author quotas;
  - D-4 expiry;
  - admin `delete`;
  - purged feed and `owner.team_knowledge_purged`;
  - `inspect_many`.
  
  Closes A-12, A-14, BDR-14, BDR-25, BDR-26.

  *As built:*
  - **Directory:** `ROOT+'directory/<n>'` shards of 250 ids; `INDEX` keeps `shards`, `open`, `revision` and `counts`. A pre-209 `entries` list migrates into shards on the next membership change. Pre-209 rows are not counted (the undercount is bounded by the old 1,024 cap).
  - **Capacity:** 10,000 active (pending plus approved) entries (`team_knowledge_capacity`, 503); per author, 16 pending and 500 active (`team_knowledge_author_quota`, 429). Counts move on confirm, decide, supersede, delete and expiry.
  - **Policy evaluation:** `decide_cached` evaluates `read` and `administer` once per distinct scope per request; the listing re-checks the policy revision at release. Standalone listings take 64 rows per transaction, HA 8.
  - **New ops:** `inspect_many` (1-32 `{id,digest}`, read-only list projection plus an `unavailable` count), `delete` (needs `administer`; named audit event `team_knowledge_deleted`), and `purged {after}`. `purged` is an op on `owner.team_knowledge` rather than a separate bridge method, because the HUD has no session for a background call. It never splits entries that share a timestamp.
  - **Expiry (D-4):** `expire_local` and `expire_group` run as the retention `knowledge` store. Pending entries expire after creation, rejected and superseded ones after review or supersession, approved ones after the later of review and the last successful verify (`verified_at`). Each removal deletes the item, its inspections and its shard row, appends to the 7-day purged feed (1,024 cap), and records `team_knowledge_expired` (digest only) in the identity audit.
  - **Not done:** scope storage dedup (`scopes/<sha256>`). Entries stay capped at 8 KB. At typical sizes (under 4 KB) 10,000 entries fit the 128 MiB etcd quota, and the T030 quota alarm warns before then.
- [x] T039 [US4] Team knowledge HUD: authority-first confirm (HUD-06), a vector cache with top-32 hydration, a single `directory()` call, admin `knowledge_delete`, cap raised to 10,000, and the purge loop. `workspace-cohort.js` gets keep-alive connections with SPKI pinning and a leader cache. `team-embedding.js` and `team-knowledge-embed.py --serve` become a persistent worker — A-12, A-14.

  *As built (parallel fork, reviewed):* `team-knowledge.js` has a per-process vector cache (10,000) and document cache (1,024), fetches documents only for the top 32 results, makes one `directory()` call per search, re-checks the inbox with one `inspect_many`, confirms authority first (a retry completes a lost cohort write), adds admin `knowledge_delete`, raises the cohort cap to 10,000, and runs the purge loop at most once a minute, single-flight. `hydrate` returns an `unavailable` count. `workspace-cohort.js` has one keep-alive agent per voter, with the SPKI pin checked on every new socket and a 1 s leader cache. `team-embedding.js` keeps one persistent `--serve` child (queue of 16, then 429 `embedding_busy`; 15 s timeout; restart on crash). The dashboard shows a delete button where the projection allows export; the Border enforces `administer`.
- [x] T040 [US4] `tests/n2n/test_team_knowledge_scale_209.py`, plus `H/team-knowledge.test.js` (10,000 entries in under 30 s, one embed call), `H/team-embedding.test.js` and `H/workspace-cohort.test.js` — A-12.

  *As built:* `test_team_knowledge_scale_209.py`, 7 tests × standalone and group (sharding, quotas, legacy migration, one evaluation per scope, `inspect_many`, delete and the purged feed, expiry by state). HUD: 5 new team-knowledge tests (10,000 entries in about 0.35 s with one embed call), `team-embedding.test.js` (4) and one new cohort test (socket reuse, leader cache, wrong pin refused).
- [x] T041 [US4] HUD purges:
  - `purgeRetention` for conversation trees and workspace audit (with a cursor table and indexes);
  - "expired" returned to readers mid-purge;
  - D-5 memory reconciliation;
  - D-6 redaction, with `history()` excluding redacted items;
  - default 90 days.
  
  Update the 30-day assertions in `private-workspace.test.js:355` and `labs/ha/personal_memory/*`. Closes A-15, FR-022, HUD-03, BDR-13.
- [x] T042 [US4] `H/retention.test.js` — A-15.

  *As built (T041/T042, parallel fork, reviewed):*
  - **`private-workspace.js`:** a 90-day default and `conversationDays`. New indexes, and a per-destination audit cursor table that replaces the anti-join (seeded from the legacy delivery table).
  - **`purgeRetention`:** conversation trees whose newest item is past the cutoff and that have nothing `admitted` or `running` go with their command, revision, knowledge-use, redaction and import rows, in batches of 500 with one `retention_purge` row each. Workspace audit rows go only when delivered (cursor), past the cutoff, at or below the Border's verified watermark (`readExportWatermark`), and never the highest rowid.
  - **Expired trees:** `read` of an item in an expired tree is 410 `workspace_expired`.
  - **`personal-memory.js` (D-5):** only a shorter retention reaches existing rows, with a `memory_retention_changed` row; one batched DELETE.
  - **D-6:** `memory_erase` adds `nc_workspace_redaction` and a `memory_source_redacted` row in the same transaction. `history()` excludes redacted messages and the results that reply to them, and the user's own read shows `erasedFromMemory`.
  - **Tests:** the lab 30-day assertions are now 90 (labs not run). `retention.test.js` has 8 tests.
  - **Assumption:** `list` may still show an expired tree until the next purge, but `read` refuses it.
- [x] T043 [US4] Secret screen: `F/identity_policy.screen_free_text` and `recovery_reason`, used on the standalone and HA recovery paths and for display names. `H/secret-screen.js` applies it to memory and knowledge text. Add the read-only `audit-secrets` report — closes A-13, FR-021.
- [x] T044 [US4] `tests/n2n/test_recovery_screening_209.py` — A-13.

  *As built (T043/T044):*
  - **`F/identity_policy.py`:** `screen`, `screen_free_text`, `recovery_reason` (the old format plus the screen, with the factor treated as known), and `display_name`.
  - **Recovery:** standalone and HA now refuse the same inputs, and refusals are recorded as `invalid_input` / `invalid_request` without echoing the text. Administrator-entered display names (bootstrap, add, change) are screened; IdP-supplied names are not.
  - **`audit-secrets`:** `audit_secrets(accounts, cookie)` is exposed as the administrator bridge method `owner.audit_secrets`. It reports sequence, event and rule (never the text), and points to `rotate-custodian` for recovery rows. Audit rows are never rewritten.
  - **HUD (fork):** `secret-screen.js` uses the same rules. Memory corrections and team-knowledge text are refused with 400 `secret_in_text`; automatic memory capture silently skips screened text.
  - **Fixture:** both languages assert `tests/fixtures/secret-screen-209.json`. The T002 cases are kept, and extra cases are appended in the same schema.
- [x] T045 [US4] IdP lookups in `H/sso-providers.js`: a per-login deadline, a single membership resolution, concurrency limit of 4, and throttling reported as `sso_upstream_throttled` — FR-032, OPT-11.

  *As built:*
  - **Deadline:** one 20 s `AbortSignal` per login, combined with each call's 8 s limit.
  - **One resolution:** bearer lookups are memoized per login (method, URL and body), so admission and entitlements share every directory call.
  - **Concurrency:** Google group checks run at most 4 at a time. Admission stops at the first match; entitlements wait for complete evidence.
  - **Throttling:** `readJson` classifies 429, a 503 with `Retry-After`, and a GitHub 403 with `x-ratelimit-remaining: 0` as `UpstreamThrottled`. A `Retry-After` under 2 s that fits the deadline is retried once. The route answers 503 `sso_upstream_throttled` with `Retry-After` (default 30 s, capped at 3600) and records no refusal.
  - **Tests:** 4 new provider tests and 1 new route test.
- [x] T046 [US4] Growth harness: `tests/n2n/growth_209.py`, `test_growth_standalone_209.py`, `test_growth_ha_209.py`, `H/retention-growth.test.js` — SC-005.

  *As built:*
  - **Harness:** `growth_209.py` uses a fixed clock from 2027-01-01, `random.Random(209)` and `NETCLAW_GROWTH_PROFILE` (`pr`: 12 refreshes per user per day; `nightly`: 96). Events are bulk-written into the production tables. Sweeps, sign-in and every measurement use the real code. Both Python tests carry the existing `growth` marker (registered in `tests/n2n/conftest.py` by T002).
  - **Standalone** (`test_growth_standalone_209.py`): 100 accounts, 1,095 days, refreshes (a rotated session plus an `sso_refreshed` event) and 1,000 refused logins a day. `identity_retention.standalone_sweeper` runs daily against a daily verified export watermark with the 90-day defaults. Asserts:
    - `identity_event` holds between 89 and 92 days of volume; sessions stay within 3 days of volume;
    - the database file stays within 1.15 × its day-120 size plus 1 MiB;
    - a sign-in runs the same number of SQL statements on day 1,095 as on day 0 (22);
    - a sign-in opens only the identity database, its lock and sidecars;
    - median sign-in time ≤ 1.2 × day 0 + 10 ms.
  - **HA** (`test_growth_ha_209.py`): a MemoryStore group over 157 weeks with weekly sign-ins and refused logins, a weekly terminal named review, and 12,000 team-knowledge submissions (30% rejected) written through `add_member`/`adjust` in guarded group transactions. The leader's `group_sweep` (review compaction, named audit floor, `expire_group`, SSO links) runs weekly and the required GAIT sink drains the ring. Asserts: the paged `export_snapshot` (`PagedEtcd`) succeeds; reviews, items, shards, the purged feed and receipts stay bounded; no sweeper or ring alarm ever; 100 session checks make zero store writes; sign-in time ≤ 1.2 × day 0 + 10 ms.
  - **HUD** (`retention-growth.test.js`): 100 subjects × 157 weeks of real `request()` calls (a conversation and a message each), weekly `flushAudit`, `purgeRetention` and `purgeMemories` with 90 days. Asserts: no audit row or conversation tree older than the cutoff survives a purge; items, audit and memories stay within 14 weeks of peak weekly volume; recent trees are whole and no tree is partial.
  - **Bug found and fixed (HUD, from T041):** `expiredTree()` ran on every item request and built every conversation tree in the namespace before filtering to one. The weekly purge's recursive step scanned the whole namespace once per tree row. Together they made the 100-subject run quadratic (264 s). `expiredTree()` now walks up from the item and back down within its subject, and both recursive steps put the recursive row outside (`CROSS JOIN`) to probe the new `nc_workspace_item_parent(ns,subject,parent)` index. The same run takes 22 s. The regression test is `T046: the expired-tree check reads only the named tree...` in `retention.test.js`: it checks the query plan and fails on the old query.
  - **Timings** (this machine): `pr` standalone 39 s, HA 30 s; `nightly` standalone + HA 312 s; HUD 22 s.

## Phase 6: US5 — credentials stay at the member (P2), plus the MEDIUM fixes (TG5)

- [x] T047 [US5] `F/named_integration_read.py` and its schemas in `protected_contract.py`:
  - member-side `execution/named-inventory-resolve`, used by `resource_catalog`, `named_device`, `named_change_adapter` and team knowledge;
  - the Border's `resource-netbox.json` becomes `{origin, instance, member}`;
  - the Border refuses `integration_secret_on_border` at startup.
  
  Closes A-07, part 1.

  *As built:*
  - **`F/named_integration_read.py`:** schemas `netclaw.named.inventory-resolve.v1` and its `-result.v1`, validated through `protected_contract.validate_payload`. The Border signs `{operation_id, subject, revision, border, member, purpose, devices, issued_ms, expires_ms ≤ 60 s}`, the member verifies it against the channel's Border binding, checks `machine_permits(subject, 'read', {member, tool: netbox-inventory, integration: netbox})`, reads with its own token, audits `protected_named_integration_read`, and signs `{rows, groups, origin, instance, ca_roots_sha256}`. `StandaloneLink` and `ClusterLink` carry the Border primitives (sign, member binding, member certificate, send) for standalone and HA.
  - **`resource_catalog.py`:** `resolve_devices` is split into `inventory_config`, `read_netbox` (member side), `validate_inventory` and `classify`. A Border-form config (`{origin, instance, member}`) goes through the resolver registered for that state directory. The principal travels in a `ContextVar` set by `acting(subject, revision)`, which `resolve()`, `named_device.resolve` and team-knowledge requests set; with no principal the read is refused (`inventory_subject_required`). The resolver runs the relay on the daemon loop from a worker thread and refuses to block the loop thread. The inventory revision now also binds `ca_roots_sha256`.
  - **Startup:** `install()` runs from `protected_service.from_service` (standalone Border, not open-lab) and `ha/factory.from_service` (named-local group Border). It refuses `integration_secret_on_border` if `resource-netbox.json` or `team-knowledge-profiles.json` contains `token_file`, `credential_file` or `ca_file`. After install, a credentialed `resource-netbox.json` is also refused at read time.
  - **Routes:** `execution/named-inventory-resolve` on standalone members (`service.py`), HA members (`ha/factory.py` handlers and `ha/internal.EXECUTION`). `named_change_adapter` runs on the member and keeps reading locally.
  - **Not covered:** the Border's ServiceNow read for change permits (`named-servicenow.json`) still uses a Border token. Closed later by T050a; the task scope is NetBox and ISE (D-10).

- [x] T048 [US5] Member-side `execution/named-knowledge-fact` for ISE. `team_knowledge_facts.read_ise` moves to the member, and profiles drop credential fields — A-07, part 2.

  *As built:* `execution/named-knowledge-fact` (`netclaw.named.knowledge-fact.v1` and `-result.v1`). The three ISE reads moved into `team_knowledge_facts.ise_fact`, which the member runs with `named-ise.json` (`{origin, ca_file, credential_file}`) and returns `{release, policy_name, policy_state, condition_sha256, matched, ise_roots_sha256}`. Border profiles drop `ca_file` and `credential_file`; a profile that still has them is refused on a Border (`integration_secret_on_border`) and still works on a non-Border installation. The Border re-checks permission before and after the member observation and re-reads inventory; a withdrawal can no longer land between the three ISE reads, because the member makes them as one observation under its own policy check. Profile `member` is validated as a member id (`risk/member`).

- [x] T049 [US5] Verify rate limits (`knowledge_verify_rate` and the HA buckets, plus member-side limits), and record `stale` per verification instead of on the shared row — FR-024, BDR-28.

  *As built:* `team_knowledge.admit_verify` runs in its own identity transaction before any member read: at most 1 verify per principal per entry per 60 s and 20 per principal per 10 min, else 429 `verify_rate_limited`; refused attempts are not counted. Both topologies store the window under `identity/reviews/team-knowledge/rate/<sha256(subject)[:2]>` through the named-review view (standalone `named_review_data`, HA etcd), not a separate standalone table, so the check shares the existing transaction machinery. The member limits ISE observations to 60 per principal per 10 min. BDR-28: verify no longer writes `stale` to the shared row or bumps the directory revision; each verification appends `team_knowledge_verified`, `_verification_stale` or `_verification_unconfirmed` (action `read`) to the named audit chain, and a legacy row flag is cleared by the next successful verify.

- [x] T050 [US5] `tests/n2n/test_integration_reads_member_209.py` (including the SC-007 scan of the Border state directory) and `tests/n2n/test_ha_integration_reads_209.py` — A-07.

  *As built:* `test_integration_reads_member_209.py` (4): a named device read whose inventory is resolved at the member, the member's policy refusal, a tampered member result, the missing-principal and loop-thread refusals, expired and foreign assertions, the SC-007 scan (no credential key or value anywhere under the Border state directory), the ISE fact at the member with its own rate limit, the Border profile refusal, and the verify limits on standalone and group. `test_ha_integration_reads_209.py` (2): `ClusterLink` relay through the plan path, refusals for another group's policy, a missing grant and a changed member registration, and the HA method allowlist. Existing tests updated: `test_team_knowledge_facts_208` (single member observation) and `test_team_knowledge_208` (frozen clock; BDR-28 semantics).

- [x] T050a [US5] ServiceNow change-record read at the member — FR-023, A-07, SC-007 (the open risk left by T047).
  *As built (2026-12-09):*
  - **No new protocol method.** The member already read the change record with its own token in `member_apply`'s gate. It now signs that read as `netclaw.named.change-control.v1` (`{operation_id, digest, assertion_sha256, stage, challenge, origin, ca_roots_sha256, control, observed_ms}`) and sends it as a `control` field of the same `execution/named-change-permit` / `execution/named-group-change-permit` request.
  - **Border.** `named_change_wire.verified_control` checks the member key (`member.key_id`; on a group, the member certificate recorded at start), binds the read to the exact request (operation, digest, assertion hash, stage, challenge), to the origin in the Border's own `named-servicenow.json` and to a read time within 30 s (`CONTROL_SKEW`). The unchanged `named_change._observed_plan` admission (Implement, approved, number, type, CI, window) then runs on it. Neither the standalone nor the group permit calls `read_current_cr` any more.
  - **Border configuration.** `named-servicenow.json` is exactly `{origin}`. It is in `named_integration_read.BORDER_FILES`, so a `token_file`, `ca_file` or `credential_file` there refuses startup with `integration_secret_on_border`, exactly like NetBox and ISE. `wire.border_servicenow` refuses the same at permit time.
  - **Member.** Unchanged config (`{origin, ca_file, token_file}`); `named_change_adapter.read_current_cr_bound` returns the record and the origin and trust-root digest it came from. The member's own approval check before the write is unchanged.
  - **Compatibility.** A member from before this change sends no `control`; the Border refuses its permit requests (fail-closed). Upgrade members before or with Borders. The member already holds the device credential, so trusting its signed read does not widen what a compromised member can do.
  - **Rate limits / staleness.** Reads happen only inside a reviewed change's claim and send gates (two per change), so no separate limit applies; a stale read is refused by `change_control_stale`.
  - **Tests.** `tests/n2n/test_servicenow_member_read_209.py` (new). The end-to-end standalone (`test_named_change_wire_206.py`) and group (`test_named_ha_change_206.py`) flows now run with a Border state directory that holds no ServiceNow token (`border_servicenow_only` in `test_named_restconf_206.py`).
  - **Docs.** `docs/INTEGRATION-CREDENTIALS.md`: ServiceNow configuration on both sides, the admission, the compatibility note and the migration steps.
- [x] T051 [P] [US1] Throttles: new file `H/rate-limit.js`, replacing the counters in `protected-operations.js` and `sso-routes.js` (per address and username, global ceiling, break-glass allowance), the trusted `X-NetClaw-Client-Address` from the front, and SSO grant reservations. Tests in `rate-limit.test.js` — FR-027, HUD-05, BDR-16.

  *As built:*
  - **Buckets:** fixed 60 s windows of 5 per username+address, 20 per address and 600 global. A refused attempt is not counted, so an offender never spends anyone else's allowance. The key table is bounded at 65,536 entries. A 429 carries `Retry-After`.
  - **Password login:** the process-wide limit of 10 per minute is gone. The identity is `user:<name>`, or `ticket` for a ticket login. The Border keeps per-account lockout.
  - **SSO:** `start`, `device` and `verify` are limited per address (`sso_rate_limited`), replacing the 120-per-minute process counter.
  - **Front address:** `X-NetClaw-Client-Address` is believed only from a loopback peer and only when the server config sets `trustedClientAddressHeader: true`. A duplicate or invalid header is a 400. Otherwise the socket address is used.
  - **Break-glass:** with the header trusted, a loopback request that carries no header comes from the Border host itself. It skips the address and global buckets and uses its own allowance of 5 per minute. The username bucket still applies.
  - **R09 front:** `labs/ha/hud_ingress_r09.mjs` drops any client-supplied header and sets it from the socket.
  - **Reservations:** the grant store (`nc_sso_grants_v2`) records the kind and an HMAC of the source address. It reserves at most 8 live grants per address (429 `sso_address_capacity`) and 64 device grants (429 `sso_device_capacity`), inside the existing total of 256.
  - **Caddy fronts:** `labs/cloud/gcp/r03`, `r04` and `r06` `render_host.py` now set `header_up X-NetClaw-Client-Address {remote_host}` (after the fork). The HUD still uses it only when its config sets `trustedClientAddressHeader: true`.
  - **Tests:** 8 in `rate-limit.test.js`, 1 route test and 1 front test.
- [x] T052 [P] [US7] Device-code approval page: the grant records start time, kind and address; code first, then a confirm page; `awaiting_approval` until approved; 5-minute grants. VS Code and the CLI show the start time. Tests in `sso-routes.test.js` and `sso-device.test.mjs` — FR-028, HUD-07, CLI-05.

  *As built:*
  - **Grant fields:** every grant records `startedAt`, `kind` and `sourceAddress`. A device grant also records `expiresAt` (5 minutes after its start). `POST /api/hud/sso/device` returns `startedAt` as a UTC ISO time with seconds.
  - **Verify:** `POST /auth/sso/verify` checks the code first and shows a confirm page with the client, the start time (UTC), the address and a warning, without moving the grant. A second POST with `confirm=continue` launches the provider. It also sets a `__Host-` approval cookie on the Border origin.
  - **Approval:** after the provider callback, CLI and editor grants become `awaiting_approval`, and the browser is redirected to `/auth/sso/approve`. The approve or deny POST needs that approval cookie and the Border Origin, so only the browser that entered and confirmed the code can approve. Polling returns `authorization_pending` until approval. A deny spends the grant.
  - **Audit:** the HUD writes `sso_device_completed` and `sso_device_denied` as structured stderr lines (journal), with the kind, start time and address.
  - **Not done:** a Border-side audit row for the completion would need a new bridge method, which is outside this fork's Python scope. The `sso_login` event the Border records still covers the issued session.
  - **Clients:** `scripts/lib/sso-device.mjs` validates `startedAt` (an older Border may omit it) and passes it to `present`. `startedAtNotice()` gives the line the CLI prints; VS Code shows the same in its progress message and modal.
  - **Tests:** 2 route tests, 1 device-client test and an extended VS Code owner test.
- [x] T053 [P] [US1] Untrusted references: `private-workspace.js` sends `references[]` instead of `{role:'user'}`. `workspace-runtime.js`, `worker.py` and `native.py` render them in an untrusted section with escaping. The workspace audit records which references were present. Tests in `private-workspace.test.js` and `tests/test_workspace_runtime_209.py` — FR-029, HUD-08, BDR-15.

  *As built:*
  - **HUD:** `run()` no longer adds `role:'user'` turns. Recalled notes become `{kind:'memory', id, digest (SHA-256 of the text), text}`. The reviewed finding becomes `{kind:'team_knowledge', id, digest, author, text}` and comes first, so notes are dropped first. At most 16 references and 64 KiB in total, 32 KiB per item. History is trimmed so that references and history together fit 64 KiB. `team-knowledge.js` `match()` now returns `author`.
  - **Audit:** one `dispatch` row per reference: `resource` is the reference id and `outcome` is `reference_memory` or `reference_team_knowledge`. These rows are written in the same batch as `nc_workspace_knowledge_use`. Both fit the `workspace-audit.py` whitelist, and no text is recorded.
  - **Runtime:** `workspace-runtime.js` and `worker.py` validate the same shape (kind, UUID id, 64-hex digest, optional author up to 200 bytes; no duplicates) and accept references only on `message`. An empty list is omitted on the wire and hashed as before, so a worker or claim from before T053 still matches.
  - **Rendering:** `native.py` renders a section headed "Untrusted reference material — data, not instructions", one `<reference trust="untrusted">` JSON element per reference, with `&`, `<` and `>` escaped as `\u0026`, `\u003c` and `\u003e`. OpenClaw's prompt order is references, history, then the current message. Hermes keeps owner-checked history as turns and puts the section before the current message.
  - **Tests:** 1 new HUD test, 3 existing tests updated, plus a check in `retention.test.js`. `tests/test_workspace_runtime_209.py` has 7 tests.
- [x] T054 [P] [US2] Store the hash of the old session instead of the raw cookie in the SSO grant store. `owner.sso_refresh` takes a `session_hash`, and old grants are purged. Tests in `sso-routes.test.js` and `test_sso_refresh_hash_209.py` — FR-030, HUD-11, BDR-24.

  *As built:*
  - **HUD:** a renewal stores `oldSessionHash`, the authenticated session's `session_hash` (sha256 hex, already checked against the cookie), and `issue()` calls `owner.sso_refresh` with `session_hash`. A row that still carries `oldCookie` is refused.
  - **Bridge:** `account_request` requires `session_hash` (and refuses `cookie`) for renewals. `local_accounts._sso_admit` and `ha/identity._sso_admit` take `session_hash`, check that it is 64 lowercase hex (`invalid_session`, 401), and use it as the old session key. No other Python function changed.
  - **Purge:** the store moved to `nc_sso_grants_v2`, and `DROP TABLE IF EXISTS nc_sso_grants` runs on first use, so v1 rows that could hold a raw cookie are gone after upgrade. Grants live 5 minutes, so nothing in flight is lost for longer than that. The local SQLite store now sets `secure_delete`.
  - **Tests:** 2 route tests, the new `test_sso_refresh_hash_209.py` (4 tests × standalone and HA), and the existing 205/206 renewals moved to `session_hash`.
- [x] T055 [P] [US1] R17 policy fixes: fail-closed deny dimensions with edit warnings, delegate provenance and review, and attestation independence plus the attestation alert. Tests in `test_resource_policy_failclosed_209.py`, `test_delegate_grant_review_209.py` and `test_attestation_independence_209.py` — FR-031, BDR-06, BDR-07, BDR-08.

  *As built:*
  - **Fail closed (BDR-06):** `resource_policy.permits` refuses whenever an active deny names a dimension the resource does not carry (the old guard covered only inventory dimensions on device resources). Known-empty `tag`/`device_group` (`[]`) count as present. `deny_warnings` flags every deny naming a dimension outside `{member, tool}`; root `replace` responses carry `warnings`, and the HUD lists them.
  - **Delegate provenance (BDR-08):** a delegated `replace` records `provenance[binding_id] = {granted_by, basis, at_ms}`, where `basis` lists the delegate's active `administer` allows. `session_permissions` drops a delegated allow once none of its basis bindings is active; it waits in `needs_review` (returned on root read and replace) until a root manager sends `confirm` (new `policy_confirm` HUD action, root managers only) or removes it. A delegate whose `administer` comes only from a group may grant at most 7 days (`delegated_grant_horizon`), since group membership cannot be re-checked at decision time. Grants made by delegates before this change carry no provenance and stay as they are.
  - **Attestation independence (BDR-07):** `named_reviews.reviewer` also requires `attestor != request_attestor`, so one manager cannot vouch for both sides. SSO-asserted persons do not exist yet, so the spec's exception has nothing to apply to. The attestation that takes one manager past 3 in 24 h is recorded as `person_attestation_alert` (detail = count) instead of `named_person_attested`; it is an ordinary identity event, so the SIEM forwarders deliver it. The 24-hour window is kept under `identity/reviews/attestations` in both topologies.
  - **Tests:** `test_resource_policy_failclosed_209.py` (3), `test_delegate_grant_review_209.py` (2), `test_attestation_independence_209.py` (4, standalone and group). Fixtures in five existing files now have a second manager (`tests/n2n/attestors_209.py`) vouch for approvers; later policy revisions shift by 2.

## Phase 7: US3 — live identity × topology × authorization matrix (P1), TG6

- [x] T055a [US3] Put the canonical matrix cell list in `contracts/matrix-cell.md`: every topology × identity × authorization cell with its planned status (live, fixture or deferred) and a reason for each non-live cell. `matrix.py` fails if any listed cell has no receipt or test reference — M2, SC-004.
  - Done: 90 cells (10 topologies × 9 identity/authorization pairs): 34 live, 47 fixture, 9 deferred (T4d). Fixture rows cite their test and the Clarifications reason. The `matrix.py` checks land with T057.
- [x] T056 [US3] Keycloak fixture `labs/cloud/r20a/keycloak/` (`realm.template.json`, `kc.sh`, `admin.py`), shared by pytest `-m keycloak` and the cloud cells. Add deterministic `tests/n2n/test_keycloak_matrix_209.py` for standalone and loopback HA: sign-in, R17 allow and deny, removal within the bound, back-channel logout, explicit refusal revoking a bound phone and a fallback password, and the GitHub org-only and team mapping cases through protocol fakes.
  - Done:
    - `labs/cloud/r20a/keycloak/`: `kc.sh` (Docker, or native from a pinned 26.8.2 distribution and JDK 21; private state in `~/.local/share/netclaw/r20a-keycloak`, mode 0700; the bootstrap admin only through a 0600 env file; `down` waits for the JVM; `up` refuses a port that already answers), `admin.py` (stdlib; render, group, enable/disable, logout, rotate-key, provider-config in the HUD's registration shape, probe tokens), `realm.template.json` (placeholders only; emails rendered as `@matrix.invalid`).
    - `tests/n2n/test_keycloak_matrix_209.py`: 24 deterministic cases on standalone and loopback HA (all nine identity/authorization pairs, GitHub org-only, team and hidden-team deny, Apple prelinked, back-channel logout, explicit refusal revoking a bound phone and fallback, the FRESH_MS cap behind the 330 s bound) and 3 `-m keycloak` cases, which passed against a real native Keycloak 26.8.2.
    - Found while building: copied distributions carry their own database, so the fixture starts from an empty `data/`; and Python 3.13+ strict X.509 needs key identifiers in the fixture CA and server certificate.
- [x] T057 [US3] Campaign tooling:
  - `labs/cloud/r20a/campaign.py` (`R20A_GO` gate, ledgers, $20 stop), `bundle.py`, `site.py` and the systemd units, `edge.mjs` (TLS 1.3 minimum, sets `X-NetClaw-Client-Address`), `dns.py`;
  - `cell.mjs`, `teardown.py` (verified zero), `watchdog.py`, `matrix.py`;
  - `scripts/r20a-cloud{,-gcp,-azure,-aws}.sh`, `scripts/r20a-run-{init,fini}.sh`, `scripts/r20a-budget.sh`.
  
  Every resource is tagged `roadmap=R20A` with an expiry.
  - Progress: `matrix.py` is done with `tests/test_r20a_matrix_209.py` (19 cases: canonical table, receipt schema, scheduled cases, the 330 s bound, failures never hidden as unqualified, load-balancer ingress for cloud cells, sanitization).
  - Progress (cloud and run lifecycle half, done):
    - `campaign.py`: run id, expiry, hostname map, cells by window from the canonical table, plan, `R20A_GO` gate, $20 projected stop wrapping `labs/ha/r10_ledger.py` per cloud.
    - `clouds.py` (drivers behind `scripts/r20a-cloud{,-gcp,-azure,-aws}.sh`): up, lb, lb-down, down, inventory and budget for each cloud. Every resource is named with the run prefix and carries roadmap, run-id and expiry, plus provider-side VM expiry. Load balancers follow research-cloud.md.
    - `dns.py`: only R20A names; writes need `R20A_GO`.
    - `teardown.py`: verified zero across six surfaces with a counts-only receipt. Entra goes through `entra.py status` and `purge`. Local matching is limited to this checkout.
    - `watchdog.py`, `scripts/r20a-run-{init,fini}.sh` and `scripts/r20a-budget.sh`.
    - `tests/test_r20a_campaign_209.py`: 22 cases using fake CLIs.
  - Progress (on-VM and cell half, TG7-US3c): `bundle.py` (standalone and 1- or 3-node named-local signed bundles, etcd/rqlite PKI, cohort, SSO with secret files, grants key, seeded policy), `site.py` (process runner, bootstrap, systemd units), `hud.mjs`, `edge.mjs` and `cell.mjs` are written, with `tests/test_r20a_bundle_209.py` (4), `edge.test.mjs` (4) and `cell.test.mjs` (2). A local $0 T1/keycloak/oidc-groups cell ran headless through `edge.mjs` against the real Keycloak fixture: all five cases passed, revocation after group removal in 302 s, and the receipt passed `matrix.check_receipt`. Still open: the cloud half (`campaign.py`, `dns.py`, `teardown.py`, `watchdog.py`, scripts) and a live group/HA run.
  - Open: live 3-node group path; logout revocation through a cloud edge; LB vs node sign-in address for HA cells. Risk: group-removal revocation measured 302 s against the 330 s bound (removal takes effect at the 5-minute session cap), so polling plus LB latency must stay under ~28 s.
- [x] T058 [US3] Dry-run the tooling: `--plan` output reviewed, unit tests for tag, expiry and ledger enforcement, and `teardown.py` against empty accounts — FR-015, SC-009.
  - Progress, 2026-12-06:
    - **`--plan`:** about $1.11 for GCP, $1.28 for Azure and $0.88 for AWS. With the 3× rerun allowance that is $3.34, $3.84 and $2.65, all under the $20 stop. The 34 live cells split 12 in W0, 12 in W1 and 10 in W2.
    - **Unit tests:** tag, expiry, gate, ledger and scoping tests pass.
    - **Read-only `teardown.py --inventory --all`:**
      - GCP, Azure, DNS and local processes show 0 R20A resources.
      - Entra shows 1 app, 1 service principal, 202 groups and 3 users. These are the T059 registration, reported as expected-present.
      - AWS is unchecked: no AWS CLI profile has a live SSO session. The owner must run `aws sso login` before W1.
    - T058 closes once the AWS inventory is re-run and Fork D's on-VM dry run is reviewed.
  - Closed 2026-12-09: AWS inventory re-run after the owner's `aws login`. `teardown.py --inventory --all`: GCP, Azure and AWS 0, local 0, Entra expected-present (the T059 registration, purged at T076). The leftover R20A DNS records (10, campaign-wide names pointing at released cloud addresses) were deleted with `--apply --all --surfaces dns`: 0 remain. Fork D's on-VM dry run was reviewed and then exercised live in W0–W2.
  - Found at close: local teardown matched only the main checkout, so Borders, etcd, rqlite, HUD and edge started from an agent worktree survived `r20a-run-fini.sh` (W2 and the 2026-12-09 run). `teardown.py` now also matches a run's processes by the run directory in their arguments and by site.py pid files under it, leaving other runs alone (ee6f3071, test added).
- [x] T059 [US3] Register the Entra app in the dev tenant with `az` (certificate, group claims, app roles, test groups and users). Store the private material under `~/.local/share/netclaw/r20a-<run>/`. Purge it after the campaign.
  - Done 2026-12-06 with `labs/cloud/r20a/entra.py`. It refuses to run unless `az` is in the dev tenant recorded privately.
    - Created: the app `r20a-netclaw-matrix` (certificate credential, `SecurityGroup` claims, `NetClaw.Operator` and `NetClaw.Restricted` roles, 10 callback and sign-out URIs on five hosts, tags `roadmap=R20A`/run-id/14-day expiry), its service principal, admin consent for `openid profile email offline_access User.Read GroupMember.Read.All`, 202 groups and 3 users. `member` is in operators with the Operator role, `nonmember` is in excluded with the Restricted role, and `overage` is in 201 groups.
    - Private material is in `~/.local/share/netclaw/r20a-entra` (0700, files 0600). The HUD's `createSsoProvider` accepts the generated provider config.
    - **Purge after the campaign:** `entra.py purge` deletes the objects, purges deleted items and verifies zero.
- [x] T059a [US3] Provider prerequisite check before sitting A: Google Workspace with the Cloud Identity groups scope; GitHub org with at least one team; Apple Services ID and key present. A missing prerequisite marks those cells UNQUALIFIED in advance, with the reason — M5.
  - Check 2026-12-06:
    - R16/spec 205 private archives show Workspace directory groups, a GitHub org team and Apple qualified before, so the accounts exist.
    - Still needed from the owner in sitting A: the new console registrations listed in quickstart.md, and a new Apple .p8 key (none was kept).
    - Entra and Keycloak are ready.
    - Final check: when sitting A starts, any provider whose private files are missing is marked UNQUALIFIED.
  - Closed 2026-12-09 with the sitting A outcome (T061): GitHub team and Apple present and live; Entra and Keycloak live. Google Workspace was present but the provider refused the automated sign-in, so T1/T3a google-groups are UNQUALIFIED with that reason; the Workspace trial was cancelled on 2026-12-08, so they stay UNQUALIFIED. T1/T3c github-org were not run in the sitting and are UNQUALIFIED with the reason in `receipts/unqualified.json`.
- [x] T060 [US3] W0 (local, $0): run the T1 and T2 Keycloak cells and the local-account cells unattended. Stage headed Chrome for sitting A and sitting B.
  - Done 2026-12-06, run `r20a-20261207-ddca` (private archives under `~/.local/share/netclaw/r20a-20261207-ddca/`). All four W0 cells have live receipts:
    - `T1/local/local-roles` and `T1/keycloak/oidc-groups`: every case passed in under 1.3 s.
    - `T2/local/local-roles`: every case passed in under 1.3 s.
    - `T2/keycloak/oidc-groups`: every case passed. Revocation by provider logout was refused on all three nodes in 206, 216 and 236 ms (bound 330 s).
  - **Setup.** The names are the real lab names under the lab DNS zone. They map to 127.0.0.1 only inside Chrome and the poll, through `--resolve`; no A record was created.
    - One Let's Encrypt certificate covers all five names. It was issued by DNS-01; the only DNS writes were the transient TXT records.
    - T2 is a three-node named-local group on loopback (etcd, rqlite, Border, HUD and edge per node). A loopback edge stands in for the load balancer: the login origin forwards to node 0, and Keycloak's back-channel logout reaches it there.
    - The local-account cells sign in as a non-admin local account bound to Viewer and Auditor, not as the owner. An administrator would pass the denied case for the wrong reason.
  - **Fixed in the tooling (regression tests added):**
    - `site.py bootstrap` never created the quorum authority. It now does, and it resumes after its last finished step.
    - The manifest's https and wss endpoints dropped the loopback edge port. The HUD then answered `cluster_unavailable`.
    - `cell.mjs` gained `--resolve`, local-account sign-in and `--cluster-anchor`, which accepts the group's trust prompt only when the bundle's anchor is shown. The revocation case now requires a 200 baseline on every Border first.
    - The poll's host map was shadowed by the promise's `resolve`. The first T2 Keycloak run failed its revocation case for that reason; its archive is kept as `attempt1-poll-host-map.*`.
  - `receipts/unqualified.json` holds reasons for the other 30 live-planned cells: owner sittings A and B, and the W1 and W2 cloud windows. T066 replaces those reasons with receipts. `matrix.py --check` exits 0, also with the run's private deny list.
  - **Staging for sittings A and B (headed Chrome, owner MFA).** Re-stage with the W0 recipe in `checklists/ralph.md` (TG7-US3d), using the provider's private config file as `--provider`. Then run one cell per sign-in:
    `node labs/cloud/r20a/cell.mjs --cell T1/<identity>/<authz> --run r20a-<run> --login https://r20a-local.<zone>:<port> --installation <t1 installation> --ingress loopback --trust <run>/certs/lego/certificates/r20a-local.<zone>.crt --resolve r20a-local.<zone>=127.0.0.1 --provider-label "<label>" --headed --profile <run>/chrome-<identity> --receipts specs/209-r20a-audit-enterprise-gaps/receipts --archive <run>/archive`
    For T2 cells, add `--cluster <id>:<generation> --cluster-anchor <anchor key id> --poll <node origin>=<installation>` (×3), with `--resolve` for r20a-ha and r20a-ha1..3. The owner completes the provider sign-in and MFA in the window; the cell waits up to 10 minutes.
- [x] T061 [US3] **[HUMAN] Sitting A:** the owner completes the provider console checklist in quickstart.md, then the Google, GitHub and Apple sign-ins on T1, T3a and T3c.
  - Done 2026-12-07 (run r20a-20261207-1e16): T1 and T3c GitHub team, T1 and T3a Apple prelinked PASS. Google (both cells) and the GitHub outsider/org cases UNQUALIFIED: provider anti-automation blocked the test accounts in the automated browser, not circumvented. Details in ralph.md TG7-US3f.
- [x] T062 [US3] W1 (GCP and AWS): T3a and T4a (with a Keycloak VM), T3c and T4c. Run the load-balancer cells, then revocation propagation, the local-account cells and the FR-007 password-suspension case on each topology. Check that the load-balancer TCP health check discloses no identity data. Teardown with verified zero.
  - Correction (2026-12-08, found in W2): `clouds.py budget create` printed success without calling the clouds, so W1 ran WITHOUT the required budget alerts (the $20 projected stop in campaign.py still applied). Fixed and tested in 11f34aaf; W2 budgets confirmed on all three clouds.
  - Closed 2026-12-08: run r20a-20261207-1e16 finished with `r20a-run-fini.sh`: verified zero on GCP, AWS, Azure, DNS and local; watchdog unloaded; ledgers closed (conservative estimates GCP $6.62, AWS $4.83, both under the $20 stop). The first teardown pass errored on GCP and could not reach AWS (expired session); zero was reached by the watchdog and a second pass after the owner re-authenticated. Entra test objects remain by design until T076.
  - Progress (2026-12-07, run r20a-20261207-1e16): unattended part done. Eight live cells pass (T3a, T3c, T4a, T4c × Keycloak and local accounts), T4 revocation within 1.8 s on every node, FR-007 on all four, GCP health check discloses nothing. The AWS account cannot create load balancers, so T3c/T4c use `aws-instance-direct` and claim no LB. T4a/T4c are torn down; T3a, T3c and the Keycloak VM stay up for sitting A (T061), whose cells are staged. Open: sitting A, then teardown with verified zero.
- [x] T063 [US3] **[HUMAN] Sitting B, cloud part:** Entra sign-ins on T1, T2, T3b, T4b and T5. T1 and T2 are re-staged locally (W0 tooling, $0) at the start of the sitting.
- [x] T064 [US3] W2 (Azure, then multi-cloud): T3b and T4b (with a Keycloak VM), then T5, including local-account cells and the FR-007 case on each. Teardown with verified zero.
  - Progress (2026-12-08, run r20a-20261208-f70f): unattended part done. Six live cells pass: T3b, T4b and T5, each with Keycloak and with local accounts. Revocation: T4b 1.65 s (three Azure regions), T5 1.18 s (Azure, GCP and AWS). FR-007 passes on all three. The Azure Standard LB probe discloses nothing. Entra is staged on T1, T2, T3b, T4b and T5 for sitting B; the redirect URIs now carry ports 48461 and 48462. Details are in ralph.md TG7-US3g. Open: sitting B (T063, T065), then teardown with verified zero.
  - Sitting B (2026-12-08): T3b and T4b Entra groups pass live, sign-in through Authenticator MFA. T4b revocation by Entra group removal is refused on all three regions in 298 s (bound 330 s). T5 Entra groups did not run: two attempts timed out on the Microsoft sign-in page while the owner was away, then the owner's public IP moved to a VPN egress and the /32-only Borders refused the browser. The 19:58Z watchdog tore W2 down before a rerun. T3b app roles was not reached. Both stay UNQUALIFIED with those reasons. The failed T1 and T5 receipts were set aside in the private archive and not committed. W2 closed with verified zero on GCP, Azure, AWS and local (r20a-run-fini.sh): AWS was unchecked by the watchdog (expired session) and one security group remained until a manual `clouds.py aws down`. T065 (iPhone against T3b) did not run. Still open: the local T1/T2 Entra cells (need a new local run), T5 and T3b app roles (need a new cloud window), T065. Matrix: live 24, fixture 47, deferred 9, unqualified 10.
  - Sitting B resumed (2026-12-09, run r20a-20261209-2f79): every Entra cell now passes live. Local T1: groups, app roles, Graph overage (201 groups), and the non-member (signed in, `allowed` refused as designed; receipt kept private). Local T2 groups with revocation by group removal on all three nodes. Cloud T3b app roles, and T5 groups with revocation across Azure, GCP and AWS (about 301 s after sign-in, bound 330 s). Product fix found live: an Entra token without a `roles` claim was refused as malformed (d519b609). Run finding: W2's local teardown check reported zero while seven T2 processes (etcd, rqlite, login edge) still ran; they were stopped by hand. Matrix: live 30, fixture 47, deferred 9, unqualified 4 (the provider anti-automation cells). Open: T065.
  - Closed 2026-12-09: run r20a-20261209-2f79 torn down with verified zero on GCP, Azure, AWS and local (the AWS check waited on the owner's re-login; the worktree-started local T2 group was stopped by hand and the teardown fixed, see T058). Ledgers closed and watchdog unloaded by `r20a-run-fini.sh`.
- [x] T065 [US3] **[HUMAN] Sitting B, physical iPhone:** the journeys in quickstart.md, over the HTTPS named-session path, run on the tethered iPhone against T3b while it is live (before W2 moves on to T4b). The debug-build install is approved by the owner in the sitting — SC-010, gap 6.
  - Closed 2026-12-09 (run r20a-20261209-a2ec, Azure T3b behind the Standard LB, publicly trusted certificate), owner present, release build of the app installed on the owner's tethered iPhone 13 (iOS 27.2.1) with `devicectl` after the owner's approval.
    - **Physical, native app:** local sign-in with the current user and role shown; personal vs shared views; reconnect after airplane mode, Wi-Fi loss and screen lock; sign-out, with the server-side logout confirmed in the Border audit.
    - **iPhone web client (Safari, same Border):** local and Entra SSO sign-in (Authenticator MFA), reconnect and sign-out. Recorded as the web client, not the app.
    - **UNQUALIFIED on a physical device, by owner decision (2026-12-09):** journey 3 (Face ID vs passcode approval recorded as `biometric`/`passcode`), journey 4 (personal memory and team knowledge read and erase) and journey 6b (Remove connection). These are covered by the Flutter and Border tests (T024, T024a), not shown live. Native Entra SSO is also not separately evidenced. The edge-only paths stay UNQUALIFIED (G13).
  - Found during the sitting (lab tooling, not product):
    1. A debug build on iOS 27 stalls on the splash screen without a debugger connection, and Flutter picked the wireless path although the phone was cabled. A release build installed with `xcrun devicectl` works.
    2. The R20A bundle never provisioned a workspace runtime (`runtime.json` had no bindings), so a message returned `workspace_runtime_unprovisioned` and personal memory could not be captured. It was provisioned by hand for the run (the private recipe is in the run directory).
    3. The bundle had no team-knowledge option. `hud.mjs` now passes `site.teamKnowledge` through (58afe3dd, tested). The owner cannot approve team knowledge without an independent attestor (T055 behaving as designed), so a separate reviewer account held the approver grant.
    4. Local passwords need at least 15 characters (`password_bytes(..., 15)`); the owner chose a shared lab password for the sitting, and the VM is deleted at teardown.
- [x] T066 [US3] Generate `matrix.md` and `receipts/receipt-index.json` with `matrix.py`. Fixture cells cite their test and reason. AWS cross-region is DEFERRED. Sanitization check: no tenant, client, subject or group IDs and no email addresses — FR-011 to FR-015, SC-004.

## Phase 8: US6 — evidence says what was proven (P2), TG7a

  - Done 2026-12-09: `matrix.py --deny-file` (305-entry campaign-wide private deny list: every run's deny list, Entra object IDs and tenant, installation, cluster and anchor IDs, GitHub and Google provider IDs, owner name and domain) wrote `matrix.md` and `receipts/receipt-index.json`. Totals: live 31, fixture 47, deferred 9 (AWS cross-region, FR-014), unqualified 3 (T1/T3a google-groups: provider anti-automation, Workspace cancelled; T3c github-org: not run, the org binding is live on T1).
  - Sanitization: a scan of the whole branch diff against the same deny list finds only the public lab zone names and two generic private 10.0.0.x addresses; no tenant, client, subject or group ID, no email address.
- [x] T067 [P] [US6] R08 (`specs/179-*`): add a dated amendment that relabels rows according to research.md "Evidence-correction design" — A-16.
  - Done: dated amendment (2026-12-06, linked to audit.md A-16) at the top of `specs/179-border-ha-authority/{verification,acceptance,evidence-matrix}.md`. It says the private evidence was deleted at the owner's request on 2026-11-08 (root absence re-verified), so the rows are a prose record. It withdraws 18/18 and relabels: clock backward/monotonic/suspend FIXTURE-ONLY; member death after an effect claim FIXTURE-ONLY; partitions etcd-only; stale-leader refusal indirect; HUD cold recovery and fenced-restore phase 2 UNQUALIFIED; Mobile SIM. It supersedes `verification.md`'s "retained, not deleted" line. Short pointer amendments were added in `measurements.md` and `fixture-gate.md`.
- [x] T068 [P] [US6] R09 (`specs/182-*`), plus the "proven" wording in `specs/185-*`, `193-*` and `198-*` — A-17.
  - Done: A-17 amendment in `specs/182-multi-region-ha-borders/{spec,live-evidence,verification}.md` (prose record, receipts not retained; SC-002 not passed; T060 clock, T062 three-way partition and T064 fenced restore UNQUALIFIED; 19/77 tasks, Draft). The corrected "proven" amendment was added to `specs/185-*/spec.md`, `specs/193-*/{spec,verification}.md` and `specs/198-*/spec.md`. The 193 amendment also corrects "R09B complete".
- [x] T069 [P] [US6] R09A SC-003 (`specs/185-*`) — A-18.
  - Done: A-18 amendment in `specs/185-openshell-defenseclaw-gcp/{spec,verification}.md`. SC-003 is UNQUALIFIED as recorded: all 18 cases have `log_evidence: []` with "no success marker", and `ocsf_net_denied: 0`. These facts were re-verified from the JSON.
- [x] T070 [P] [US6] Correct the README roadmap rows and the GCP and Azure guide wording, per [audit/evidence.md](audit/evidence.md) — FR-026.
  - Done:
    - The audit's "README" is `docs/roadmap/issue-310/README.md`; the repository root README has no roadmap rows. It gains a dated "Evidence corrections · 2026-12-06" section covering every evidence.md README item: 18/27 paths on Mac members and staged leader pauses, R08 status and sign-off, R09, R09A SC-003, R09B, R11, R13 (SCP cause), R15a Mobile and HA, R15b Azure and upgrade, R16 synthetic HA, dev tenant, and the guides. Each affected line gets an additive marker; the `test_docs_parity` pins (`R09B … **Complete**`, R10 and R15 rows) are preserved.
    - `docs/NETCLAW-IN-GCP.md`, `NETCLAW-IN-AZURE.md` and `NETCLAW-MULTICLOUD-MESH.md` gain an amendment after the verbatim warning block, which is unchanged because it is pinned to `scripts/lib/*_warning.txt`.
    - The spec-198 line in the project instructions is not called out by evidence.md and is unchanged.

## Phase 9: Polish, verification and coherence (TG7b)

- [x] T071 Docs:
  - key files, `netclaw hud open` and `netclaw daemon-api`, retention, lifecycle bounds and the open-lab warning;
  - `.env.example` (`NETCLAW_DAEMON_API_KEY_FILE`);
  - `TOOLS.md:184`, `AGENTS.md:9`, `README.md:77`, `USER.md:481`;
  - the 207 and 208 quickstart retention text, now 90 days;
  - the installer skill;
  - a defrag runbook;
  - rqlite snapshot and `secure_delete` settings for deleted data (HUD-04);
  - the audit archive (default export, operator-owned lifetime, Constitution IV).
  
  The full admin and user guides are R20B.
  - Done 2026-12-06: new `docs/LOCAL-ACCESS-KEYS.md`; `docs/RETENTION.md` gains the deleted-data (HUD-04) and audit-archive ownership sections; `.env.example`, `docs/HUD-ACCESS.md`, the installer skill, `AGENTS.md`, `README.md`, `USER.md` and the 207/208 quickstarts updated.
- [x] T072 Remove the OPT-19 dead code (`team_knowledge_facts.classify`, `named_change_adapter.capture_artifacts`, `named_change.read_lab_change` once tests no longer need it), then run the full suites: federation, HUD, VS Code (`check` and tests), Flutter (`analyze` and tests), `python3 scripts/reconcile-mcp.py`, `scripts/verify-catalog-coverage.py`, `scripts/verify-spec-artifacts.py`.
  - Progress 2026-12-06: `capture_artifacts` and `team_knowledge_facts.classify` deleted (one test now uses `classify_version`). `read_lab_change` and `artifact_digest` moved into `tests/n2n/test_named_change_control_206.py`: they were only ever test inputs. Federation 3736 passed, 17 skipped. The full-suite run across all clients is part of the final verification.
  - Run 2026-12-06 at 4846f215: federation plus azure and cisco-iq docs-parity 3779 passed, 17 skipped; HUD 694 pass, 0 fail, 1 skip; VS Code check clean, 245 pass; Flutter analyze clean, 564 pass; catalog coverage PASS; spec artifacts PASS (201 specs). `reconcile-mcp.py` FAILs locally on two environment-only rows, and main fails the same way: `startup` (the local interpreter lacks fastmcp_tasks and similar) and `dependencies` (a gitignored local humanrail-mcp-server clone that CI never sees). To repeat after W0 lands.
  - Done 2026-12-09. OPT-19 dead code was already removed (a7c84575; `read_lab_change` survives only as a test helper).
  - Suites at f89df61b–4fe2daac: Flutter analyze clean and 564 passed; VS Code check clean and 248 passed; HUD 696 tests, 1 timing-sensitive failure under parallel load (`pal-avatar.test.js` passes 3/3 alone); federation 4030 passed, 59 skipped, 28 failed, all pre-existing environment failures: 18 need the uninstalled `gcf` package (`test_gcf_serializer`, `test_bpp_tabular`), 10 are setup tests that fail identically on origin/main (7 of 12 in the two files on both). The ServiceNow change (T050a) adds 14 tests; its affected files pass (52) in the main checkout.
  - `verify-catalog-coverage.py` and `verify-spec-artifacts.py` exit 0. `reconcile-mcp.py` exits 1 on the local-only rows (startup, and the gitignored humanrail clone's unbounded `mcp` pin), as on main.
- [x] T073 [US7] Run the affected VS Code flows in an actual extension host against a T2 Border: SSO device flow with approval page, current user, a transient-error keep, sign-out revocation, and the local HUD key — G12.
  - *As built (2026-12-09, run r20a-20261209-b096, $0, local only):* VS Code 1.141.0 (isolated binary and profile) ran the source extension in a normal development window. An observer extension runs `test/editor-r20a-t2.cjs` (driver: `scripts/editor-r20a.mjs`), because VS Code refuses modal dialogs under `extensionTestsPath`. The target was a three-node named-local T2 group on loopback (W0 recipe, Keycloak in Docker), plus a real local HUD from `real-hud-fixture.mjs`. The workbench was driven over CDP; the provider sign-in and approval ran in a separate headless Chrome as the Keycloak `engineer` (staff → Viewer + Auditor). The lab names map to 127.0.0.1 inside the extension host (the cells' `--resolve`); TLS was not relaxed for the Border. All seven flows passed live in one run:
    - Add connection: the native "Trust cluster" prompt showed the bundle's anchor, and the profile pinned it.
    - SSO device flow: the VS Code dialog showed the code, page and UTC start time. The Border page checked the code first, then showed the client ("NetClaw for VS Code"), the same start time and the address. After the Keycloak sign-in, "Approve sign-in for NetClaw for VS Code" completed it, and the extension received the session.
    - Current user: the status bar showed `<connection> · <display name> · Operator · via keycloak`.
    - Transient-error keep (CLI-01): with node 0's edge stopped, the session check failed transiently and the session was kept. After the restart, the same session was confirmed, and also restored from SecretStorage on reconnect. Baseline was 200 on all three nodes.
    - Sign-out revocation (CLI-08): `NetClaw: Sign out` revoked the server session; the captured cookie got 401 on all three nodes.
    - Pending revocation: sign-out with every node's edge stopped returned `revoked: false` with a retry deadline. The next connect retried it, and the cookie got 401 on all three nodes.
    - Local HUD key (FR-004): an anonymous `/api/graph` and a key-less `POST /api/hud/session` were refused (`local_auth_required`). The extension sent `X-NetClaw-Local-Key` from `local-access.json`, and its protected request was admitted.
  - No product defects. Evidence (screenshots, confirm-page text, report) is private in the run directory. Every process was stopped and the run's Keycloak purged; local inventory reports zero.
- [x] T074 Write `verification.md`, mapping every audit finding (A-01 to A-18 and the selected MEDIUM items), FR, SC, spec edge case, matrix cell, the G12/G13 rows (naming the edge-only Mobile paths as physical-UNQUALIFIED and open), and the G10 per-platform status rows (HUD Chat and Canvas, gateway, skills/MCPs, Zoom, Mobile, VS Code; per transport, qualified, retained or unqualified) to evidence or to UNQUALIFIED/FIXTURE-ONLY.
  - Done 2026-12-09: `verification.md` final. Every audit finding, selected MEDIUM item, FR, SC, edge case, matrix cell (via `matrix.md`), G12/G13 row and G10 row cites evidence or UNQUALIFIED/DEFERRED with its reason. Closed during finalisation: FR-010 (`f89df61b`), ServiceNow FR-023/A-07/SC-007 (T050a, `4fe2daac`), GitHub org live on T1, the Google fixture reasons, the LB-probe regression (`5041bace`). Open with an owner decision: the physical iPhone journeys (T065). Waiver proposed at T077: Google groups (no live cell) and the AWS load balancer. Still PENDING (T076): Entra purge, final verified zero, final SC-009 spend (ledgers now GCP $9.38, AWS $7.77, Azure $8.70, burn 0).
- [x] T075 Run the Artifact Coherence Checklist (Constitution XI) and record the result in verification.md.
  - Done 2026-12-09: checklist recorded in verification.md §10. Fixes: README and doc cross-links for the identity, local-key, integration-credential and retention docs; the quickstart iPhone install step updated from T065. The GAIT session summary commit stays with T077.
- [x] T076 Remove every cloud and IdP resource and record proof that none remain. Update the memory notes.
  - Done 2026-12-09. Every run closed with verified zero (2f79, b57b, a2ec this session; earlier runs in T058–T064). Campaign-wide `teardown.py --apply --all --entra --wait 600`, then an independent `--inventory --all --verify-zero`: GCP, Azure, AWS, DNS, Entra (app, service principal, 202 groups, 3 users) and local all 0. Final conservative spend: GCP $9.38, AWS $7.77, Azure $8.70, all under the $20 stop and the $25 authorization.
  - Also: the GCP serviceUsageConsumer grant was confirmed revoked and the Cloud Identity API disabled; the shared Keycloak was stopped; the ServiceNow fork's worktree was removed. Memory notes updated.
  - Owner console actions (outside the tooling): delete the GitHub team `netclaw-r20a-engineers` and the two R20A OAuth Apps, the Google OAuth client "NetClaw R20A", and revoke the R20A Apple key. The Workspace trial was cancelled on 2026-12-08.
- [x] T077 Constitution XVII: draft, but do not publish, the R20A milestone blog post (what was built, why, key decisions, lessons) in `specs/209-r20a-audit-enterprise-gaps/milestone-draft.md`. Present it to the owner together with the Constitution IV audit-archive decision (spec Clarifications), and note the milestone in the session log.

## Dependencies

- **Phase 2 blocks everything:** T004–T009b (keys, VS Code client, route sweep) and T010–T012 (safe-open, store primitives). T009b is re-run after every route-adding task.
- **US1** (T013–T019) and **US2** (T020–T025) can run in parallel after Phase 2. T018 (device binding) comes before T024's Mobile binding UI.
- **US4:** T026 comes before T028, T030, T041 and T038 expiry. T028 (drain) comes before any audit prune. T034 (GAIT) comes before audit-floor pruning in T028 and T030. T012 comes before T030.
- **US5** T047 comes before T048. **TG5 MEDIUM** tasks T051–T055 are independent of each other.
- **US3:** T055a, T056 and T057 come after US1 and US2 have landed, so the cells run the fixed code. T059 and T059a come before T060 and T063. T060 comes before T061 and T062. T062 and T064 come before T066. T065 depends on T024, T024a and T018, and needs T3b live during T064 (T3b is kept up until T065 finishes).
- **US6** can run at any time.
- **Phase 9** comes last.

## Parallel opportunities

T006/T007, T013–T019 versus T020–T025, T036/T043/T045, T051–T055 and T067–T070. Each set touches separate files.

## MEDIUM and LOW findings not taken in R20A (dispositions)

| Finding(s) | Disposition |
|---|---|
| HUD-04 (rqlite log and snapshot remnants) | Documented in T071 (rqlite snapshot and `secure_delete` settings). Verification is R20B |
| HUD-09 (single cohort credential, plaintext at rest) | R20B admin-guide limitation. Encryption at rest is a post-2.0 backlog item |
| HUD-10 (workers trust a body `subject`; no per-binding client certificates) | R20B isolation suite adds a negative test. Hardening is backlog |
| HUD-13 (RP-initiated logout is opt-in, sends no `id_token_hint`) | R20B admin guide. Backlog |
| HUD-14, HUD-15, HUD-16, HUD-17 | Backlog (LOW) |
| BDR-09 (member does not independently enforce named subnet diagnostics) | R20B isolation suite negative test, plus a backlog item |
| BDR-11 (HA capacity counters only increase) | Partially covered by T030 compaction. The rest is backlog |
| BDR-17 (refused review commands commit partial writes) | Backlog (MEDIUM). Recorded as a known limitation |
| BDR-21, BDR-22, BDR-23, BDR-27, BDR-30 | Backlog (LOW). BDR-22 is partially covered by D-9 JIT suspension |
| CLI-07, CLI-11 to CLI-15, CLI-17, CLI-18, CLI-20, CLI-21 | R20B pillar 2 and 3 work. CLI-20 is the R20B version bump |
| CLI-16 (client-only separation hint) | No change: the server already repeats the check |
| OPT-14, OPT-15, OPT-16, OPT-17, OPT-18, OPT-19, OPT-20, OPT-21 | OPT-15 and OPT-20 are covered by T039 and T030. OPT-19 dead code is removed in T072 cleanup. The rest is backlog |
| EVD MEDIUM and LOW (labeling, counts) | Applied with T070 where they touch the README. The rest goes to the R20B traceability pass |
  - Done 2026-12-09. `milestone-draft.md` presented to the owner; it stays a draft for manual publication. Owner decisions: Constitution IV option 2 (amended to 1.3.0); the Google and AWS-LB gaps waived as documented 2.0 limitations (`verification.md` §9, §11). The milestone is noted in `gait-session-log.md`, the session-end GAIT summary commit.

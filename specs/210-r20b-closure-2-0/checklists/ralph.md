# Spec 210 Ralph loops

Bounded loops (at most 5 iterations each).

## Fork H: T021–T024, T029–T032 (HUD identity, admin actions, legacy removal, live admin journey)

### Loop 1: Border admin actions and legacy removal (T024, T029, T030). Commit 7db7db38.

- **Iteration 1:** `admin_actions.py`, `LocalAccounts`/`GroupIdentity` `admin_gate`, `account_links`, `custodian_counts` and `admin_record`, plus `test_account_links_210.py`. Two HA tests failed. They were test-order mistakes, not product behaviour:
  - linking ends the reader's sessions;
  - a linked account cannot use its password (`sso_password_disabled`).
- **Iteration 2:** demoting a promoted administrator is self-service only (`credential_self_service_required`, by design). The audit-filter test now uses a disable/enable pair. 9/9 pass.
- **Iteration 3:** HUD `owner.admin` routing, the `ADMIN_ACTIONS` gate on `identityAdministration`, and the `NETCLAW_HUD_LEGACY_LOCAL` removal (`legacy_local_removed`). `protected-operations.test.js` 20/20 and the local-auth/route-inventory tests 11/11 pass.
- **Result:** pass in 3 iterations.

### Loop 2: HUD identity bar, badges, role visibility and admin screens (T021–T023, T031). Commit 98ff2aaa.

- **Iteration 1:** `identity-model.js`, `IdentityBar.jsx`, `AdminScreens.jsx`, `api.admin`, scope badges and `role-visibility.test.js` (6/6). Full `npm test`: 702/704. One flake in each run, and each failing file passes alone:
  - `personal-memory` (blob timing);
  - `route-inventory` (route dump read mid-write);
  - `team-embedding` (queue timing).
- **Iteration 2:** `route-inventory.test.js` now waits for a complete JSON dump; the load race is gone. `personal-memory` and `team-embedding` stay intermittent under full-suite load only. They are pre-existing and not touched by this work (UNQUALIFIED flake, see the final report).
- **Result:** pass in 2 iterations.

### Loop 3: T032 live admin journey (run r20a-20261209-55e6, W0, $0)

- **Iteration 1 (site `t1admin`):**
  - The owner bar was read before the capabilities arrived.
  - The Role selector matched two labels. The journey stopped before any policy write.
- **Iteration 2 (site `t1admin2`):** every check passed. Tooling and UI fixes followed:
  - The step logger let `status` overwrite the result.
  - The admin tabs used `<nav>`, which the global HUD stylesheet lays out as a side rail. They now use `role="toolbar"`.
- **Iteration 3 (site `t1admin3`, rebuilt HUD):** 17/17 pass. Torn down with `r20a-run-fini.sh`, verified zero (gcp/azure/aws/local).
- **Found:** no Border defect. The restored administrator shows "No resource role" until `resource-policy restore`. That is the R17 suspension working as designed.
- **Result:** pass in 3 iterations. Evidence: `evidence/hud-admin.md`.

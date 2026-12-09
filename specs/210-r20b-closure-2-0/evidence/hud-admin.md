# T032: HUD administrator journey, live on local W0

**Run:** `r20a-20261209-55e6` (W0, $0, local only). It was started with `scripts/r20a-run-init.sh W0 3` and finished with `scripts/r20a-run-fini.sh`: verified zero, ledgers closed, watchdog unloaded.

**Date:** 2026-12-09.

**Topology:** T1 standalone protected Border from `bundle.py standalone`, plus the protected HUD from this branch's `vite build` and the loopback TLS edge (`edge.mjs`, with a self-signed certificate pinned by SPKI in Chrome).

**Accounts:**
- `owner`, the identity administrator, bootstrapped by the bundle.
- `engineer`, an operator added with `protected-owner.py add`.

**Driver:** `labs/cloud/r20a/admin-journey.mjs` drives headless Chrome (playwright-core) through the real HUD UI. Host-CLI steps call `scripts/protected-owner.py`.

**Receipt:** the private copy is `<run>/t1admin3/node0/journey/steps.json`, sha256 `a5979e8c1292648182041662e0ffb6bbb3ca4459e91fd4db4a65ce695287d57f`. Screenshots are kept beside it. Neither holds an identifier, email or secret. Passwords were generated into 0600 files and were never written to logs or this repository.

## Result: 17/17 steps pass (site `t1admin3`)

| # | Step | Observed in the HUD |
|---|---|---|
| 1 | Owner identity bar | `Signed in as R20A owner · Identity administrator · Resource roles: Administrator · local account` |
| 2 | Administrator screens | Audit, Retention, Recovery |
| 3 | Grant a role | In Resource assignments, an Engineer `prepare` 24-hour grant for `engineer` was added and saved (revision 2 → 3) |
| 4 | Revoke the role | The bindings were restored and saved (revision 3 → 4); the grant is gone |
| 5 | Both in Audit | Audit (`resource_policy`) lists `resource_policy_replace` ×3 Completed (the bundle seed plus the grant and the revoke) and `resource_policy_seed` |
| 6 | Change retention | Retention: conversations 90 → 45 days, confirmed and saved; `retention.json` on disk matches |
| 7 | Retention in Audit | `retention_write`, Completed |
| 8 | Recovery status | Before: `0 enrolled, 0 with an unused factor`, window Closed. The only button is "Show recovery status". |
| 9 | CLI: add a custodian account and `enroll-custodian` | HUD: `1 enrolled, 1 with an unused factor` |
| 10 | CLI: `open-recovery --scope restore-admin` | HUD: window **Open**, `0 with an unused factor`, last grant time shown |
| 11 | CLI: `restore-admin --name owner` | The owner's sessions ended. Signing in again with the restored password shows the window **Closed** and the last administrator restore time. |
| 12 | Drill in Audit | `recovery_granted` and `administrator_restored`, both Completed |
| 13 | Operator identity bar | `Signed in as R20A engineer · Operator · No resource role · local account` |
| 14 | Operator screens | No Administration region |
| 15 | Operator's direct `recovery_status` call | HTTP 403, `administrator_required` |
| 16 | Refusal in Audit | The owner's Audit (`admin_refused`) shows it as **Refused** |

Seen and correct by design: after `restore-admin`, the restored owner's bar reads "No resource role". R17 suspends a restored administrator's policy management until `resource-policy restore` (`policy_management.suspend`). The HUD reports what the Border grants.

## Iterations (run r20a-20261209-55e6)

1. **Site `t1admin`:**
   - The owner bar was read before the session's capabilities arrived. The bar renders at once and adds the roles later, so the journey now waits for them.
   - A selector for the Role field matched two labels.
   - The site was stopped. Its policy edits were partial, so the run continued on a new site.
2. **Site `t1admin2`:** every check passed. Two fixes followed:
   - The step logger let a field named `status` overwrite the step result.
   - The admin screen tabs used a `<nav>`, which the global HUD stylesheet lays out as the side rail. They are now `role="toolbar"` with `protected-actions` styling.
3. **Site `t1admin3`** (rebuilt HUD): 17/17 pass. This is the receipt above.

## Teardown

- **Processes:** the edge, HUD and Border were stopped on all three sites.
- **`r20a-run-fini.sh r20a-20261209-55e6`:** `verified_zero: true`.
  - gcp, azure and aws: 0 of everything.
  - local: 0 processes and 0 containers.
  - The 2 watchdog plists counted belong to other runs; none belongs to this run.
- **AWS:** inventoried read-only with the `NetClaw` profile.

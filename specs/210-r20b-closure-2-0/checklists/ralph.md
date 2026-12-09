# Ralph loop log: R20B (spec 210)

Each task group runs at most 5 iterations. Each entry records the discrepancy, the fix, the checks rerun and the result.

## Main thread

### TG0: baselines (T002), 2026-12-09
- Federation: `pytest tests/n2n tests/test_*.py` gives 4044 passed, 59 skipped, 28 failed. All 28 are pre-existing environment failures identical to R20A: `test_gcf_serializer` 15, `test_bpp_tabular` 3, `test_setup_recovery` 6, and `test_setup_cli`/`test_setup_comms_zoom`/`test_setup_deploy`/`test_setup_secrets` 1 each (the `gcf` module is absent, and the setup tests fail the same way on main).
- HUD, extension and Flutter baselines are recorded by the forks that own those suites.

### TG1: isolation gate (US1)
- **Iteration 1.** Built the manifest (12 considerations, 72 refs) and the runner. First run with `--no-keycloak`: 10 PASS, 1 FAIL, 1 UNQUALIFIED.
  - The FAIL was `tests/unit/test_rag_ingest_guards.py`, which needs the rag-mcp venv (`rank_bm25`) and is not a cross-user test, so it was removed. The per-user attachment and terminal tests cover that consideration.
  - The UNQUALIFIED was `sso-session-lifecycle`, because Keycloak was not up.
- **Iteration 2.** Ran with the R20A Keycloak fixture (`kc.sh up`): **12/12 PASS**, 71 refs, about 90 s. `kc.sh` generates its own TLS, secrets and realm, so CI runs it as is and no separate CI realm file is needed (T010).
- **Iteration 3 (T011, seeded leaks).** Each mutation is a realistic leak in real code. Each was confirmed by hand, then reproduced by `--mutate` in a throwaway worktree:

  | Consideration | Leak | Verdict |
  |---|---|---|
  | endpoint-authz | daemon API accepts a request with no key | caught |
  | websocket-authz | local HUD WebSocket upgrade skips the owner binding | caught |
  | cross-user-retrieval | personal-memory collection ignores the subject | caught |
  | temp-files-terminals | terminal input ignores the terminal's owner, in both checks | caught |
  | credentials-tokens | daemon key file accepted when group- or world-readable | caught |
  | unauthorized-mcp | any unknown tool passes the protected tool contract | caught |
  | indirect-tool-access | untrusted reference text rendered raw (can close its element) | caught |
  | retention-deletion | workspace audit pruned without delivery cursor or export watermark | caught |
  | concurrency | concurrent dispatch retries each claim and run | caught |
  | delegation-authority | delegated grants stay active after the delegate loses administer | caught |
  | border-not-admin | any signed-in session reads the account directory | caught |
  | sso-session-lifecycle | provider back-channel logout leaves live sessions running | caught |

  **Finding:** the first temp-files leak (dropping the subject from the terminal-input lookup alone) was **not** caught. That was correct behaviour, not a gap: `create()` re-checks the parent's ownership, so user B was still refused (defense in depth). The canonical mutation therefore breaks both checks.
- **Iteration 4 (T008).** Added "a role revoked while a terminal and a Canvas are open refuses the next action and changes nothing" (HUD, `private-workspace.test.js`). Recorded why per-user WebSocket isolation holds by construction: a protected HUD accepts no WebSocket upgrade. Every consideration now has a cross-user assertion.
- **Iteration 5 (T012).** Three consecutive local runs: exit 0 each, with identical per-consideration status and pass counts (SC-002). Pushed; draft PR #398 (base: the R20A branch) runs `isolation-ci` in CI.

## Fork I: installer (T013–T020)

### Group A: guided setup (T013–T015). 3 iterations.

1. **Built and checked:** `enterprise-setup.py`, `setup-enterprise.sh`, the `setup.sh` menu and `--enterprise`, and the tests. The answers-mode tests passed. Running it end to end on a scratch Border failed: the HUD config read reported `bridge_unavailable`, because nothing could start the Border daemon. **Fix:** added `start-border` and `border_env()`.
2. **End to end in a scratch Border:** provision, provider, admin, hud-config, daemon, protected HUD and TLS front.
   - Two harness mistakes broke sign-in at first: the edge pointed at the wrong upstream port, and the request lacked the installation header (409 `installation_changed`). Both were fixed in the harness.
   - With those fixed, the admin signed in (200, owner).
3. **Driven in a pseudo-terminal for T020:** a private Keycloak issuer needed its CA. **Fix:** a CA prompt was added and the CA is copied into the Border home.
   - Results: guided run exit 0; admin and SSO sign-ins pass; the transcript contains no secret.
   - Tests: 14 (13 pass, 1 skipped without node_modules, which passed when node_modules was linked).
   - The 10 failures in `tests/test_setup*.py` are pre-existing: the same 10 fail on e2ed86a1.

### Group B: upgrade tool (T016–T017). 2 iterations.

1. **Built and checked:** status, plan, upgrade, resume, rollback, record, the journal and the snapshot manifest. 16 of 17 tests passed. The in-place test failed, because migrate needed protocol-mcp in the target tree. **Fix:** fall back to the tool's own tree.
2. **Result:** 17 of 17 pass.

### Group C: rehearsals (T018–T019). 2 iterations.

1. **Seeding errors (`rehearsal.py`):** the rag/n2n directories were missing, and `get_current_facts` needs an entity. **Fix:** corrected the scratch harness.
2. **Full run, `rehearse.sh`:**
   - v1.12.0: PASS.
   - fd4f42e7 (1.27.1): PASS.
   - In both runs every count was preserved through the upgrade and the rollback, and all three daemon starts had 0 errors.

### Group D: fresh install (T020). 1 iteration.

1. **Run:** the guided run used a separate Keycloak (its own container name and port). The admin signed in; the Keycloak `engineer` signed in over SSO; `visitor` was refused. Everything was torn down afterwards.
   - **UNQUALIFIED:** human time against SC-004. No person has timed it.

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

## Fork R (T033, T035–T037, T043–T045)

- Iteration 1, T033: the Hermes control-only Border is accepted by the role check and the HUD. A Hermes member outside the diagnostic profile is still refused. Under `NETCLAW_ISOLATION_RUNTIME=hermes`, the HUD remote-workspace test is pinned to openclaw, because a workspace runtime is per-member, not per-Border. Result: PASS.
- Iteration 2, T035: looked for Hermes member named-execution parity. It needs a qualified Hermes agent image and pinned adapters, which are not in the tree. Declared as a 2.0 limit. Result: LIMIT.
- Iteration 3, T035: re-checked `protected_docker.py` profiles (openclaw-only pins) and `ha/member.py` (diagnostic-only Hermes). No bounded change shows parity. The limit stands. Result: LIMIT.
- Iteration 4, T036/T037: wrote the raw-harness doc and ran `claude -p` with one skill and one stdio MCP tool. The first run of the doc test failed on the indented code fence; fixed the regex. Result: PASS.
- Iteration 5, T043: scope dedup with refcounts and legacy migration. HA parity through the review-store joins. 10/10 passed. Result: PASS.
- Iteration 6, T044: listen/advertise split, reusing the existing private HA `listen` override, with loopback for the node's own etcd and rqlite. Result: PASS.
- Iteration 7, T045: workspace workers, runtime bindings and team knowledge provisioned by the bundle. Validation was moved before the site directory is created, so a refused option leaves no partial bundle. Result: PASS.

## Fork C (T025–T028, clients)

Each loop was bounded at 5 iterations.

- **T025/T027 unit loop, 1 iteration:**
  - The first role-gating regex missed `accounts.ts`; fixed.
  - Result: flutter analyze clean, flutter test 568 pass, iOS simulator build pass, scope-labels 6/6.
- **T026 live loop on W0 `r20a-20261209-d6c6`, 5 of 5 iterations used:**
  1. The login origin refused ingress, so the suite now connects to node 0's origin.
  2. The `Code` launcher detached and the run exited 0 with no report (a false pass). Fixed in the driver.
  3. A message create failed silently. Added status and code capture.
  4. `workspace_capacity`: the earlier smoke messages were unreconciled. Reconciled them with reads.
  5. Capture and correction passed. The open memory picker then blocked the next step, and the bound was reached.
  - **Side loop on the API path:** the reviewer inbox was empty, then decide returned `knowledge_review_required`. Both came from a spec 209 `inspect_many` regression, now fixed in the Border with a regression test. Live approve and search then passed.
  - **Teardown:** verified zero; fini done.
- **T028:** decisions recorded in `evidence/g12-g13.md`.

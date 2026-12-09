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

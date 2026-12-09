# Spec 210 Ralph loop log

Each task group runs at most 5 iterations. An iteration is one cycle of build, check and fix.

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

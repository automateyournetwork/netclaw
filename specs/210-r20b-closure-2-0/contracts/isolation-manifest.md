# Contract: isolation manifest, runner and CI gate

- **Runner:** `python3 scripts/isolation-suite.py [--report DIR] [--only ID] [--no-keycloak] [--mutate ID]`
  - **Exit codes:** 0 when every consideration passes. 1 on any `fail`. 2 when the manifest is invalid: an unknown id, a missing consideration, or a test path that does not exist.
  - **`--no-keycloak`:** local only. It marks the Keycloak-dependent tests `UNQUALIFIED`, and the exit code is then 3, never 0. CI never passes it.
  - **`--mutate ID`:** applies `tests/isolation/mutations/<ID>.patch` to a temporary worktree and runs only that consideration. In this mode the run is expected to **fail**. It reports `caught` (gate red) or `missed`.
- **Report:** `isolation-report.json` and `isolation-report.md`. One row per consideration, with its test outcomes and linked R20A live receipts. Anything without a receipt is labelled FIXTURE-ONLY.
- **CI (`.github/workflows/isolation-ci.yml`):**
  - **Triggers:** `pull_request` (all paths) and `push` to main.
  - **Service:** Keycloak 26 in dev mode, with the R20A realm import (`labs/cloud/r20a/keycloak/`). `NETCLAW_KEYCLOAK_URL` is exported.
  - **Steps:** Python 3.12 with the n2n requirements, Node 24 (HUD and scripts/lib dependencies), then the runner, then the reports uploaded as an artifact.
  - **Merge gate:** the job is meant to be required. Setting it as required in branch protection is the owner's action.

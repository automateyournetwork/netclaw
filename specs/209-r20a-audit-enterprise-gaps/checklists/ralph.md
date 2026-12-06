# Ralph loop log: spec 209 (R20A)

Bounded loops: at most 5 iterations per task group (TG1 to TG7). Each iteration records what was tried, the verification run, the result and the next step. A group that is still failing after iteration 5 stops and is escalated to the owner.

## Baseline (audit.md, main at fd4f42e7)

| Suite | Result |
|---|---|
| Federation (`tests/n2n`, `labs/cloud/aws/spec199`) | 3212 passed, 14 skipped |
| HUD (`ui/netclaw-visual`, Node 24.19.0) | 613 passed, 1 skipped |
| VS Code (`extensions/netclaw-vscode`) | 238 passed, 3 skipped |
| Flutter (`mobile/netclaw-mobile`) | 550 passed, analyze clean |

Pre-existing failures outside these suites (identical on the base commit, not caused by R20A): `unit` 6 failed (dotenv onboarding, environment), `integration` collection error (`test_rag_mcp.py`, missing deps), `setup-installer` 1 failure + 12 errors.

## TG1: daemon API key (T004–T007)

### Iteration 1 (2026-12-06)

- **Tried:** `F/daemon_api_auth.py` gate in contract order, wired before any route in `handle_http`. Startup refuses an unsafe key file before `start_server`. Updated every caller in research-authz §1. The sweep found one caller missing from the list (`scripts/peering-setup.sh`), which was fixed by moving the shell helpers into `scripts/lib/daemon-api.sh`.
- **Found:** Node's `fetch` (undici) always sends `sec-fetch-mode: cors`, so refusing every `Sec-Fetch-*` header would have refused the HUD itself. The contract was narrowed to `Origin`, `Cookie`, `Sec-Fetch-Site`, `Sec-Fetch-Dest` and `Sec-Fetch-User`, which browsers always send and Node never does. An open-lab workspace backend's `installation.home` is the conversation home, so it resolves the key from its launch environment.
- **Verified:** `test_daemon_api_auth_209.py` (44), `test_daemon_api_callers_209.py` (21: real callers end to end against the real gate, plus a static sweep), HUD `daemon-key.test.js`, the VS Code real-daemon fixture (daemon creates its key and `federation-control.py status` authenticates).
- **Result:** pass. Group closed in 1 iteration.

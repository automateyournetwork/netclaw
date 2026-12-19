# Verification

## Offline
- `tests/reachability/test_reachability_mcp_262.py` (17 tests):
  - not configured;
  - BIG-IP without credentials;
  - plain and structured requests BLOCKED from a snapshot;
  - a missing port gives a question;
  - six invalid shapes;
  - compare;
  - sources never reveal values;
  - error type only;
  - the registered tools and env keys match the access contract;
  - BIG-IP naming in the server and the CLI;
  - host-key policy (RejectPolicy with `known_hosts`, AutoAddPolicy without).
- `reachability` suite (isolated env from `requirements.txt`): 103 passed. `enterprise-compat` suite: passed.
- `setup-installer`, `installer`, `contract` and `runner` suites pass. `unit`: the count updates pass. The remaining failures are environmental: `test_defenseclaw_enable` finds Python 3.9 on PATH, and `test_211…` reads the local, uncommitted `testbed/testbed.yaml`.
- HUD `test/mcp-configuration.mjs`: 6 passed (the new reachability settings card keeps the password secret and never renders its value).
- `scripts/reconcile-mcp.py`: catalog, dependencies, docs, meraki-ids, packages, portability and skill-limits pass. `startup` lists the same local-only missing-venv servers as on main. `check-server-startup.py --only reachability-mcp`: PASS. `check-catalog-metadata.py`: PASS (128 components, 254 skills).

## Live, read-only (2026-12-19), workshop VPN
An MCP stdio client launched `server.py` from the isolated suite environment. The workshop testbed and BIG-IP were set through `REACHABILITY_*`, and the credentials were loaded from the private env file into the server process only.
- `list_tools`: `reachability_analyze`, `reachability_sources`. `reachability_sources` reported counts and booleans only.
- **Pinned `known_hosts` (fresh cache):** "can 10.0.12.85 reach 10.0.13.212 on tcp 443" with `compare`:
  - BLOCKED, operationally supported;
  - root cause: BIG-IP self-IP port lockdown, with the device shown as `BIGIP_1`;
  - 1 reference and 1 divergence;
  - 2 devices, 17 commands, 13 s.
- **Empty `known_hosts` (fresh cache):** `collection_failed`, `SSHException`; the device was refused.
- **No port:** `clarification` on `port`.
- **Leak check:** the BIG-IP password and host appear in no output. The first run (before FR-4) did contain the host, through the device name; that is what led to FR-4. The F5 user name matches only as a generic account word in BIG-IP data.
- Evidence is under `~/.local/share/netclaw/spec262-20261219/` (0600).

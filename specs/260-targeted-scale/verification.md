# Verification

## Offline
- `tests/reachability/test_reachability_scale_260.py` (3 tests), with 300 synthetic IOS-XE identities collected through `collect.collect_iosxe` with a fake runner:
  - Only the 6 path devices are queried, in order; the budget is charged 6 devices and 18 commands; ALLOWED; under 5 s.
  - With a 3-device budget: D000 to D002 queried, INDETERMINATE, the result scoped and naming D003, and D002 as the last verified hop.
  - An unknown source queries nothing.
- `tests/reachability`: 86 passed.

## Live, read-only (2026-12-19)
- `analyze.py --testbed ~/workshop/testbed.yaml --inventory inventory.json --insecure` with 300 identities.
  - `targeting`: queried CSR1KV_01 then BIGIP_01, no failures, 2 rounds, stopped because no path leaves the evidence.
  - Budget: 2 devices, 17 commands, 13 s.
  - Verdict BLOCKED with the BIG-IP port lockdown root cause.
- The 298 synthetic hosts were not contacted. Evidence is under `~/.local/share/netclaw/issue481-scale-20261219/` (0600).

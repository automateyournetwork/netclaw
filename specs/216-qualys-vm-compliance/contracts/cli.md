# Contract: scripts/qualys-admin.sh (spec 216)

| Command | Network | Exit |
|---|---|---|
| `tools` | no | 0 |
| `policy-check` | no (starts the launcher in-process when the venv exists) | 0 ok, 1 finding |
| `diagnose [--profile P] [--keyring-selftest] [--live]` | only with `--live` (`qualys-cli doctor`) | 0 ok, 1 any FAIL |
| `report --inventory FILE (--from-dir DIR \| --live) [--policy-ids IDS] [--json] [--vm-stale-days N] [--pc-stale-days N]` | only with `--live` (fixed read argv) | 0 no failures, 1 failures or empty inventory |

- Secrets are never printed; the keyring check prints `present`/`absent`.
- `--live` strips `QUALYS_PASSWORD`/`QUALYS_TOKEN` from the child environment and stops calling a service after
  its first failure.
- `--from-dir` reads saved tool envelopes named `host_list*.json`, `scan_coverage*.json`, `detections*.json`,
  `kb*.json`, `posture_<policyid>*.json`.

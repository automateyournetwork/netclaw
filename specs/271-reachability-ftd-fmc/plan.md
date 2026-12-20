# Plan

1. `asa.py`: `advanced` access lists, rule-id names, `ifc`, `trust`, L7 entries as conditional (`acl.entry_matches` honors `conditional`).
2. `fmc.py`: allowlist, normalizers, configured evaluation.
3. Engine: `_fmc_load`, `_fmc_compare`, `policy_deployment`; collector `FmcApi`, `collect_fmc`; CLI and server wiring; configuration keys.
4. Tests, live regression, docs, release 2.1.48.

## Tasks
- [x] Deployed LINA policy
- [x] Configured FMC policy and evaluation
- [x] Comparison and wiring
- [x] Tests, docs, release

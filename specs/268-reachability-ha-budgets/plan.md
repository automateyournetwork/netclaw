# Plan

1. `ha.py`: FHRP config and state parsers, `groups`, BIG-IP failover parser.
2. Collector: conditional FHRP state commands; `cm/failover-status` in the BIG-IP allowlist.
3. Engine: `_ha_groups`, `_ha_first_hop`, `_ha_on_paths`, `_ha_failover`, BIG-IP standby handling; `ha` in the result.
4. `Budget`: tool, retry, concurrency, token and zero model budgets; thread safety; `fit_tokens`.
5. `collect.with_retries`, `collect.transient`, `collect.collect_all`; CLI and server wiring.
6. Tests, live run, docs and release 2.1.45.

## Tasks
- [x] HA parsers and groups
- [x] Collection
- [x] Engine HA
- [x] Budgets
- [x] Retries and concurrency
- [x] Tests, live, docs and release

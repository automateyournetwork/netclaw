# Verification

## Offline
`tests/reachability/test_reachability_isolation_277.py` has 8 tests:
- overlapping addresses get different memory entities;
- another tenant's VPN fact is ignored, and the same fact for the same tenant is used;
- the cache is reused for the same tenant and re-collected for another;
- other tenants' conclusions are not counted (a same-tenant change counts 1, checked separately);
- `redact_json` at depth;
- a sweep: six seeded secrets reach none of the collected payload, cache file, result, explanation, HTML, SVG, Mermaid, memory facts or conclusions;
- instruction-like text and terminal escapes are flagged, not echoed, and do not change the verdict;
- model-supplied memory with bad shapes is rejected.

Results: reachability, protected and setup tests, 286 passed. The venv without paramiko: 262 passed, 1 skipped.

## Live (2026-12-20), DevNet always-on IOS-XE
| Run | Result |
|---|---|
| With a cache | ALLOWED, 7 commands; `content_trust` clean |
| Again | 0 commands (cache reused) |
| `--tenant blue` | 7 commands: the cache was not reused across tenants |

Cache and conclusions are 0600. Evidence is in `~/.local/share/netclaw/spec277-20261220/`.

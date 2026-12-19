# Verification

## Offline
- `tests/reachability/test_reachability_memory_263.py` (10 tests):
  - results become facts (references, verdict, VPN keys);
  - a remembered reference is tried first, is usable and keeps the divergence;
  - a remembered reference that no longer works is not trusted, and a derived one is still found;
  - stale facts are not used, and junk items are rejected (4/4);
  - remembered VPN topology never becomes a root cause;
  - a VPN whose state changed since it was remembered is a contributing factor;
  - a destination behind a remembered VPN names the device to collect;
  - a verdict change since last time is reported;
  - the CLI `run()` round trip;
  - whole `memory_get_facts` responses are accepted.
- `tests/reachability`: 113 passed in the isolated suite environment.

## Live (2026-12-19), workshop VPN, read-only
Two real MCP servers over stdio:
- `reachability-mcp` (isolated environment, pinned `known_hosts`, workshop CSR and BIG-IP);
- `memory-mcp` (from the n2n test environment, with a scratch `MEMORY_DATA_DIR`, and run outside any GAIT repository, so its audit reported `unavailable` rather than writing to the real trail).

Sequence:
1. "can 10.0.12.85 reach 10.0.13.212 on tcp 443" with `compare`: BLOCKED. The derived reference worked. `memory_facts`: `reachability.reference` and `reachability.verdict` for `flow:10.0.12.85->10.0.13.212`.
2. Both facts were recorded with `memory_record_fact` and retrieved with `memory_get_facts`.
3. The same question with `remembered` set to the unchanged responses: BLOCKED. The first reference was `remembered` and still usable; 1 divergence. Collection was served from the fresh evidence cache (0 device queries).

The BIG-IP password and host appeared in no output and no memory fact. The workshop has no VPN, so VPN-topology reuse is qualified on the spec 259 fixtures. Evidence is under `~/.local/share/netclaw/spec263-20261219/` (0600).

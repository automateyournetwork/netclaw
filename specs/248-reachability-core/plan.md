# Plan

Package `mcp-servers/reachability-mcp/reachability/`: `model.py` (requests, evidence, verdicts, budget),
`iosxe.py` and `f5.py` (parsers and allowlists), `routing.py` (lookup, resolution, walk), `engine.py` (analysis),
`collect.py` (read-only collection with cache). CLI `analyze.py`. Tests in `tests/reachability/` with a redacted
fixture of the real workshop evidence plus synthetic topologies. Qualify live on the workshop CSR and BIG-IP.

## Tasks
- [x] Models, clarifications, redaction, budget
- [x] IOS-XE parsers (routes, interfaces, configuration, NAT translations, version)
- [x] Routing engine and multi-device walk
- [x] BIG-IP routing, virtual servers, pools, legs, port lockdown
- [x] Engine verdicts, conflicts, stale handling, return paths
- [x] Collector allowlists, cache reuse, budget
- [x] CLI
- [x] 42 tests including the live fixture
- [x] Live qualification on the workshop lab
- [x] Acceptance matrix `docs/REACHABILITY.md`

# Plan

1. `ise.py`: path allowlist, version, session and downloadable ACL parsers.
2. `collect.ise_getter` (GET only, no redirects) and `collect_ise`; `snapshot(..., ise=)`.
3. Engine: `_identity` (evidence and `result.identity`), `_identity_checks` (downloadable ACL at the access device, both directions), root cause placed at the access device.
4. CLI `--ise`; MCP server settings; component catalog, runtime registration, installer contract, `.env.example`.
5. Tests, live run against the DevNet ISE, docs and release 2.1.44.

## Tasks
- [x] ISE parsers and allowlist
- [x] Collector
- [x] Engine identity and downloadable ACL evaluation
- [x] CLI, server and configuration
- [x] Tests, live, docs and release

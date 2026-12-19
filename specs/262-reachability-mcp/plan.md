# Plan

1. `analyze.py`: extract `run(args, raw)` (shared by the CLI and the server). Targeted collection no longer builds a full snapshot first. Named BIG-IPs; `REACHABILITY_KNOWN_HOSTS`.
2. `reachability/collect.py`: `ssh_runner(known_hosts=…)`.
3. `server.py` and `requirements.txt`.
4. Skill `workspace/skills/reachability-analysis/SKILL.md`.
5. Integration surfaces per docs/ADDING-AN-MCP.md (FR-7), `build-catalog.py`, the baseline and effects.
6. Suites: `reachability` and `enterprise-compat` in `tests/contract-suites.json`; `tests/reachability/test_reachability_mcp_262.py`; counts in `tests/unit`; the HUD settings test.
7. Live: an MCP stdio client against the workshop CSR and BIG-IP, with pinned and unpinned host keys.
8. Docs and release 2.1.39.

## Tasks
- [x] Shared run()
- [x] Server, requirements, skill
- [x] Integration surfaces
- [x] Suites and tests
- [x] Live
- [x] Docs and release

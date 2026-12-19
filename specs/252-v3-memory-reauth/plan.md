# Plan

1. `protected_analysis.py`: `PERSONAL_TOOLS`, `MEMORY`, `validate_memory_call`, `network_tools`, `analysis_tools`; schema checks.
2. `protected_analysis_service.py`: additive columns and `analysis_step`; `_validate_scope`; `amend`; grant revision in the digest; `grant_changed` in liveness; step records; `memory`; `withhold_if_out_of_scope`; filtered catalog; prepare pre-checks; member memory channel.
3. `protected_service.py` / `service.py`: bridge method, handler, result view.
4. `protected_docker.py`: memory dispatch, native tools, prompt, bindings ignoring personal tools.
5. HUD: amend route, client, Analyses screen; `analyses-memory.js`.
6. Tests; live (`qualify_service.py --scenario memory|amend`); docs; release 2.1.29.

## Tasks
- [x] Memory tools, Border-run, explicit writes
- [x] Grant-filtered discovery
- [x] Grant amendment and `grant_changed`
- [x] Late results withheld
- [x] HUD
- [x] 8 Python tests, HUD tests
- [x] Live: memory across analyses and users; amendment mid-run
- [ ] memory-mcp migration, shared namespaces (later)

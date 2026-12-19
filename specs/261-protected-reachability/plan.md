# Plan

1. `protected_analysis.py`: `REACHABILITY`, `REACHABILITY_TOOLS`, `validate_reachability_call`, `resource_of`, analysis rules, `device_resources`, `child_tools`.
2. `protected_docker.py`: `analysis_reachability`, `reachability_engine_files`, `reachability_engine_digest`, runtime field, binding fold, approval re-check, `run_reachability`, native tool, prompt.
3. `protected_analysis_service.py`: sub-agent tools through `child_tools`.
4. Engine: `iosxe.routes_from_genie`, `interfaces_from_genie`, `version_from_genie`; `engine.build` picks the parser by type.
5. Tests: `tests/n2n/test_protected_reachability_261.py`; the fixed-tool-list assertion in `test_protected_negative_254.py`.
6. Live: `labs/foundry/qualify_service.py --scenario reachability` against the workshop CSR.
7. Docs and release 2.1.38.

## Tasks
- [x] Contract
- [x] Member runtime
- [x] Delegation
- [x] Engine adapters
- [x] Tests
- [x] Live
- [x] Docs and release

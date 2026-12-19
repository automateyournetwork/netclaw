# Plan

1. `reachability/memory.py`: `facts`, `parse` (single facts or whole responses), `reference_requests`, `apply`.
2. `reference.compare(remembered=…)`; `model.memory`.
3. `analyze.run`: parse, apply, remembered references; CLI `--remembered`, `--memory-facts`. Server `remembered` and `memory_facts`.
4. Skill: memory before the analysis, record after.
5. Tests: `tests/reachability/test_reachability_memory_263.py`.
6. Live: the reachability MCP and the memory MCP over stdio against the workshop.
7. Docs and release 2.1.40.

## Tasks
- [x] Memory module
- [x] Compare and model
- [x] CLI and server
- [x] Skill and docs
- [x] Tests
- [x] Live
- [x] Docs and release

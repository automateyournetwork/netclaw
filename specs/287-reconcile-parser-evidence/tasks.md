# Spec 287 tasks

## Setup and foundation

- [x] T001 Confirm the isolated pinned parser and document the short-path collapse, private evidence constraints and existing grants in `specs/287-reconcile-parser-evidence/research.md`. FR-001, FR-004.
- [x] T002 Add the initial failing one-read tests to `tests/reachability/test_route_evidence_287.py`. FR-001, FR-002.

## US1 · Retain each hop independently

- [x] T003 [US1] Implement the bounded invocation contract and strict route grammar in `mcp-servers/reachability-mcp/reachability/route_evidence.py`. FR-001, FR-002.
- [x] T004 [US1] Test complete, missing, conflicting and collapsed paths in `tests/reachability/test_route_evidence_287.py`. Implement explicit per-field recovery in `reachability/route_evidence.py`. FR-002, FR-003.

## US2 · Prevent incorrect evidence joins

- [x] T005 [P] [US2] Exercise context substitution, partial output, untrusted text, stale/future reads, parser errors and ceilings in `tests/reachability/test_route_evidence_287.py`. FR-003, FR-004.
- [x] T006 [P] [US2] Test one-call operation, rejections and cancellation in `tests/test_pyats_dynamic_runtime.py`. Add the managed mode to `scripts/pyats-managed.py` and `scripts/lib/pyats_route.py`. FR-001, FR-004.
- [x] T007 [US2] Reject a metric-only full-table item in `mcp-servers/reachability-mcp/reachability/iosxe.py` with a targeted regression. FR-002, FR-003.

## US3 · Consume limited observations

- [x] T008 [US3] Add scope and quality tests in `tests/reachability/test_lookup_analysis_287.py`. Integrate normalized citations into `reachability/engine.py`, `reachability/model.py` and `server.py` under `mcp-servers/reachability-mcp/`. FR-005.
- [x] T009 [US3] Prove managed tool to analysis replay using a single simulated command with real Genie in `tests/test_pyats_dynamic_runtime.py`. Exercise private captured output offline. FR-004, FR-005, FR-006.

## Cross-cutting checks

- [x] T010 [P] Document workflow, boundaries, extension and rollback in `docs/REACHABILITY.md`, both affected skills, `mcp-servers/reachability-mcp/README.md`, `README.md`, `SOUL.md` and `TOOLS.md`. Refresh generated metadata. FR-006.
- [x] T011 Run the project gates and map all 20 criteria to evidence in `specs/287-reconcile-parser-evidence/verification.md`. FR-001 through FR-006.

## Dependencies and strategy

T001 → T002 → T003 → T004 establish one independently replayable observation. T005 and T006 can follow together. T007 and T008 test distinct consumers before T009 connects them. T010 can proceed alongside native replay. T011 depends on all preceding checks. The independent test for each story is in the [specification](spec.md). Implementation starts with short single-path output and grows through missing, conflicting and multipath cases before accepting any snapshot.

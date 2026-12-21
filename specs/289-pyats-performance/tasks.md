# Spec 289 tasks

## Setup and foundations

- [x] T001 Record the current upstream pin, protected module set, fixtures and runtime evidence in research.md.
- [x] T002 Define deployment ownership, refusal and cleanup transitions in data-model.md and contracts/collection.md.

## Independent stories

- [ ] T003 [P] [US1] Exercise ordinary and diagnostic read counts and parser errors in upstream test_pyats_mcp_server.py.
- [ ] T004 [US1] Capture once in upstream pyats_mcp_server.py and verify real Genie replay.
- [ ] T005 [P] [US2] Add synthetic inventory, parity, stale source and timing checks in upstream tests and benchmark/.
- [ ] T006 [US2] Implement selective static validation in upstream pyats_testbed_builder.py and isolated generation locking in pyats_mcp_server.py.
- [ ] T007 [US3] Test blocked work, pending cancellation, deadline handling and exclusivity in upstream test_pyats_tasks.py.
- [ ] T008 [US3] Implement bounded worker leases in upstream pyats_tasks.py and bind read helpers in pyats_mcp_server.py.
- [ ] T009 [US4] Test pre-connection capacity, actual CLI, extra commands, fan-out and two delegated workers in the upstream tests.
- [ ] T010 [US4] Enforce trusted accounting at the read boundary in upstream pyats_tasks.py and pyats_mcp_server.py.
- [ ] T011 [US5] Exercise shutdown, expiry, error, simultaneous access and unconfirmed disconnect using controlled devices.
- [ ] T012 [US5] Add bounded reuse and teardown to the upstream worker and application lifetimes.
- [ ] T013 [P] [US6] Compare wire equivalence, error behavior, schema and byte counts using the real MCP SDK.
- [ ] T014 [US6] Connect explicit output choices in the upstream and managed tool registration paths.

## Integration and qualification

- [ ] T015 [US3] Prove overlapping authenticated HTTP requests, matched responses, notifications and expiry in tests/unit/test_pyats_http_bridge.py.
- [ ] T016 [US3] Integrate bounded relay scheduling, session checks and reader exclusion in scripts/pyats-stdio.py, scripts/pyats-managed.py and scripts/lib/pyats_session.py.
- [ ] T017 Verify package, three-file protected source, actual managed MCP, gateway compatibility and upstream CI.
- [ ] T018 Pin the reviewed upstream source in scripts/setup-pyats-runtime.py and deploy/itential-gateway/Dockerfile.
- [ ] T019 Update operator guidance, skill, setup and protocol documentation. Record measured outcomes and gaps in verification.md.
- [ ] T020 Check both suites, spec, inventory and release coherence, then review the tested PR head.

US1 and US2 tests use separate fixture sets. US6 wire measurements can proceed independently. US4 and US5 depend on US3 leases. Complete T017 before T018. Acceptance is scoped to reproducible evidence. Release and independent live acceptance stay separate.

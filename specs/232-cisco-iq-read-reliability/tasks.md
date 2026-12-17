# Tasks and dependencies

## Foundation

- [x] T001 Record the 192-test baseline, published document hashes and isolated runtime decisions in specs/232-cisco-iq-read-reliability/research.md and the verification record.
- [x] T002 Add reusable protocol captures and synthetic replies to tests/cisco-iq/mock_server.py and register regression suites in tests/cisco-iq/run-tests.sh.

## US1 · Correct requests (FR-001, FR-002, SC-001–002)

- [x] T003 [US1] Reproduce missing recursive selections, invalid requests and widened suggestions in tests/cisco-iq/test_query_workflows.py and test_tool_errors.py.
- [x] T004 [US1] Correct existing examples and add virtual inventory in workspace/skills/cisco-iq/references/query-workflows.md and the recursive lint checks in scripts/cisco_iq.py.
- [x] T005 [US1] Replace literal matching with full input, approval and allowance checks for suggestions, patches and alternatives in scripts/cisco_iq.py.

## US2 · Single account and session (FR-003, FR-004, SC-002)

- [x] T006 [US2] Test malformed configuration, incomplete identities, negotiated versions and response correlation in tests/cisco-iq/test_runtime_security.py and test_contract_validation.py.
- [x] T007 [US2] Preserve one layout and reject unsafe configuration in scripts/cisco_iq.py. Verify compatibility with scripts/netapi.py.
- [x] T008 [US2] Enforce session identity, complete catalog and one-account qualification in scripts/cisco_iq.py.

## US3 · Bounded execution (FR-004–006, SC-002–003)

- [x] T009 [US3] Add budget, delegation, retry, changed key and terminal cases to tests/cisco-iq/.
- [x] T010 [US3] Share an account-bound allowance and a terminal state across calls in scripts/cisco_iq.py and document the command in scripts/cisco-iq-enable.sh.
- [x] T011 [US3] Test large skill reads, capped discovery, invalidation and serial batch enforcement in tests/cisco-iq/ with the real OpenClaw Code Mode runtime.

## US4 · Evidence (FR-007, FR-008, SC-004)

- [x] T012 [P] [US4] Refresh tests/cisco-iq/fixtures/ through existing extractors, update assertions and regenerate workspace/skills/cisco-iq/references/api-coverage.md.
- [x] T013 [US4] Test ordinary, grouped, child and incomplete evidence in tests/cisco-iq/test_coverage_rules.py and the assessment and planner tests.
- [x] T014 [US4] Harden page and coverage interpretation in scripts/cisco_iq.py and update workspace/skills/cisco-iq/references/ for identity, authorization, null semantics and evidence.

## US5 · Activation and scale (FR-009, FR-010, SC-005)

- [x] T015 [P] [US5] Exercise selective deployment, restoration and agent visibility with scripts/deploy-skills.py and tests/cisco-iq/ in isolated workspaces.
- [x] T016 [US5] Benchmark 300 or more mixed-visibility assets, including failure cases, with tests/cisco-iq/reference_planner.py and the existing test harness.

## Integration

- [x] T017 Align docs/CISCO-IQ.md, workspace/skills/cisco-iq/SKILL.md, installer metadata, agent guidance and release notes. Verify catalog regeneration.
- [x] T018 Rerun contract, native, compatibility and repository checks. Record exact results and pending tenant checks in specs/232-cisco-iq-read-reliability/verification.md.

T002 precedes protocol fixtures. US1 and US2 precede the shared run. Metadata refresh and deployment tests are independent. US3 and US4 precede the scale run. All five stories precede final verification. Each story has a separate regression or runtime check.

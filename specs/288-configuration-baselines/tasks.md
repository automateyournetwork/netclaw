# Implementation tasks

## Setup and policy foundation

- [x] T001 Record authenticated, single-tenant and integration boundaries in `specs/288-configuration-baselines/research.md` and the control contract. FR-010, FR-012.
- [x] T002 Test then implement strict input, provenance, private storage and display limits under `tests/baselines/test_policy.py` and `mcp-servers/baseline-mcp/baselines/schema.py`. FR-001, FR-012.

## US1 · Standards and lifecycle

- [x] T003 [US1] Test document extraction, references, conflict and clarification in `tests/baselines/test_policy.py`. Implement reviewable drafts in `baselines/policy.py`. FR-001.
- [x] T004 [US1] Test hierarchy, applicability, no weakening and exact revision citations in `tests/baselines/test_policy.py`. Implement resolution in `baselines/policy.py`. FR-003.
- [x] T005 [US1] Test lifecycle, immutable diff and restore in `tests/baselines/test_workspace.py`. Implement in `baselines/workspace.py`. FR-002, FR-012.

## US2 · Assessment

- [x] T006 [US2] Test supported semantics, five states, evidence gaps, coverage and stale exceptions in `tests/baselines/test_assessment.py`. Implement `baselines/assessment.py`. FR-006, FR-008.
- [x] T007 [US2] Test drift, expiration, event filters, authorization, rate and concurrent run limits in `tests/baselines/test_history.py`. Implement history and due-check interfaces in `baselines/history.py`. FR-007.
- [x] T008 [US2] Test scoped exceptions and historical access in `tests/baselines/test_workspace.py`. Add reviewed exceptions in `baselines/workspace.py`. FR-008, FR-012.

## US3 · Adaptive preparation

- [x] T009 [P] [US3] Exercise naming, typed fields, conditional changes and ambiguity in `tests/baselines/test_service.py`. Implement `baselines/service.py`. FR-014.
- [x] T010 [US3] Test automated resolution, dependency and conflict detection, diff, rollback and validated VPN preparation in `tests/baselines/test_service.py`. Finish `baselines/service.py`. FR-004.
- [x] T011 [US3] Verify manual and discovered schemas, typed mapping and a checked-in Itential service in `tests/baselines/test_workflow.py` and `baselines/workflow.py`. FR-005, FR-015.

## US4 · Evidence and remediation

- [x] T012 [P] [US4] Add authorization, freshness, deduplication, cost, truncation and conflicting-provider tests in `tests/baselines/test_evidence.py`. Implement a bounded broker in `baselines/evidence.py`. FR-005.
- [x] T013 [US4] Exercise the managed route and configuration source adapters with scoped fixtures in `tests/baselines/test_evidence.py`. Preserve route limitations in `baselines/evidence.py`. FR-005, FR-006.
- [x] T014 [US4] Exercise working references and confirmed findings in `tests/baselines/test_assessment.py`. Implement advisory recommendations in `baselines/assessment.py`. FR-009.

## US5 · Discovery and Git

- [x] T015 [P] [US5] Test grouping, deviations, variables, coverage and alternatives in `tests/baselines/test_discovery.py`. Implement `baselines/discovery.py`. FR-017.
- [x] T016 [US5] Test pinned private import, export, invalid sync and review-only revisions in `tests/baselines/test_workspace.py`. Implement `baselines/sources.py`. FR-002, FR-017.

## US6 · Change and automation

- [x] T017 [US6] Exercise exact binding, revocation, separate permissions and drift in `tests/baselines/test_workflow.py`. Implement validation at handoff in `baselines/workflow.py`. FR-011, FR-016.
- [x] T018 [US6] Test lost replies, restart, distinct submitted, completed and verified results in `tests/baselines/test_workflow.py`. Persist spent markers and verification in `baselines/workflow.py`. FR-011, FR-016.

## US7 · Protected integration and UI

- [x] T019 [US7] Add real standalone Border authentication, independent attestations, audit, denial and tenant tests to `tests/n2n/test_named_baseline_288.py`. Connect `named_baseline.py` and `named_access.py` under `mcp-servers/protocol-mcp/bgp/federation/`. FR-010, FR-012.
- [x] T020 [US7] Implement and test a scoped standards and service workflow under `ui/netclaw-visual/src/dashboard/` and `src/shared/access-review.js`. Verify review, evidence, coverage, permission and session states. FR-004, FR-010, FR-014.
- [x] T021 [P] [US7] Exercise stdio lifecycle and refusals in `tests/baselines/test_server.py`. Register the offline tools in `mcp-servers/baseline-mcp/server.py`. FR-005, FR-010, FR-012.

## Coherence and qualification

- [x] T022 Wire the optional component, installer, capabilities and tests via `config/`, `scripts/`, `ui/netclaw-visual/` and `tests/contract-suites.json`. Add `workspace/skills/configuration-baseline/SKILL.md`. FR-004, FR-013.
- [x] T023 Update `README.md`, `SOUL.md`, `TOOLS.md`, `.env.example`, `docs/CONFIGURATION-BASELINES.md` and the server guide. Document the adapter matrix, constraints and rollback. FR-013.
- [x] T024 Execute the contract, authorization, UI, build and coherence checks. Record each of 124 criteria and open boundaries in `specs/288-configuration-baselines/verification.md`. FR-001 through FR-017.

## Qualification follow-ups

- [x] T025 [US1] Exercise jointly impossible obligations, type-sensitive equivalence, unsupported IOS text and source collisions. Tighten policy, service and evidence decisions in `baselines/` with regressions in `tests/baselines/`. FR-003, FR-006, FR-014.
- [x] T026 [US2] Preserve policy owner and service in event identity, page history, isolate organizational publication and verify both review identities in the named audit trail. Exercise changes in `tests/baselines/` and `tests/n2n/test_named_baseline_288.py`. FR-007, FR-010, FR-012.
- [x] T027 [US4] Test reuse of prior authorized managed observations and independent compliance review of real analyzer outputs in `tests/baselines/`. Complete the checks in `baselines/evidence.py` and `baselines/assessment.py`. FR-005, FR-009.
- [x] T028 [US6] Test scoped job status, durable verification, stale readback and renewal of authority in `tests/baselines/test_workflow.py`. Complete the host contract in `baselines/workflow.py`. FR-011, FR-016.
- [x] T029 [US6] Demonstrate a reviewed service request through a local integration and test consumption of policy by a trusted change boundary. Record which effects are simulated in `verification.md`. FR-011, FR-015, FR-016.

- [x] T030 [US3] Replay the exact generic customer request, multi-customer clarification and invalid existing description example. Exercise the HUD questionnaire and typed evidence in `tests/baselines/` and `ui/netclaw-visual/src/dashboard/`. FR-006, FR-014.
- [x] T031 [US4] Exercise the actual packaged Itential service over loopback with approved variables. Validate the public acceptance ledger against executable test and implementation paths. FR-005, FR-013, FR-015.

## Dependency order

T001–T004 establish the data contract. Then T005, T009, T012 and T015 can advance independently. T006–T008 require scoped evidence from T012. T010–T011 use T004, T006 and T009. T013–T016 require the policy core. T017–T018 follow T011. T019 integrates all local transactions. T020 uses T019 and T021 uses the read-only core. T022–T023 integrate the feature. T025–T031 address review findings before the final T024 evidence review. Module paths written as `baselines/` are relative to `mcp-servers/baseline-mcp/`. Each story has an independent test in [the specification](spec.md).

## Integration follow-up

- [x] T032 [US4] Add tests in `tests/baselines` for bounded resource projections, stale and conflicting evidence, existing memory, true SDK calls and VTI paths. Use the shared Spec 290 ledger and dispatcher in `baselines/providers.py`.
- [x] T033 [US4] Test two authorities in `tests/n2n`, integrate registered resource reads into `named_baseline.py` and the signed member path. Expose the opt-in on the existing HUD. Recheck disclosure after grant or source changes.
- [x] T034 [US1] Test and implement model proposal lineage, independent review, no raw model retention and more conservative secret refusal across `baselines/schema.py` and `workspace.py`.
- [x] T035 [US3] Exercise ordinary configuration intents, inventory-backed preparation and authenticated standards checks on real analyzer recommendations in the protected bridge.
- [x] T036 [US2] Qualify the fixed-scope assessment entry point, persistent event filtering, exact recipients and revocation. Exercise one window at a time and preserve uncertain claims.
- [x] T037 [US6] Exercise discovery, service and change requests, job execution and status over a registered transport. Preserve separate decisions, lost receipts and independent verification.
- [x] T038 [US7] Reproduce applicable scenarios in the authenticated HUD, re-evaluate all 124 criteria, run regressions and update the migration and qualification evidence.

T032 precedes T033 and the evidence-dependent checks in T035. T034, T036 and T037 use the existing lifecycle and handoff contracts. T038 follows all integration work.

- [x] T039 [US4] Verify fresh, independent collection of both consumer suites with no caller-provided Python path. Reproduce and correct the Spec 290 import failure reported on a clean runner.

- [x] T040 [US4] Reproduce #538 signed-read startup on isolated Linux. Test the contract runner's choice of a private interpreter where the shared Python is group writable or needs loader variables. Keep the runtime trust checks and all failure tests intact.

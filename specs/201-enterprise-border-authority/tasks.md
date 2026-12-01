# Spec201 tasks

All 14 engineering tasks passed for the owner-defined standalone R14 scope on 2026-11-29. See [verification and qualification limits](verification.md).

## Baseline and contracts

- [x] T001 Record the owner's placement, outage and login decisions in `specs/201-enterprise-border-authority/spec.md` and update the earlier identity briefs under `docs/roadmap/issue-310/briefs/`.
- [x] T002 Trace the selected HA member entry point, enrollment, effect admission and existing installer in `specs/201-enterprise-border-authority/research.md`. Record the existing test baseline in `verification.md`.
- [x] T003 Design placement, state transitions and outage acceptance in `contracts/availability.md`, `data-model.md` and `quickstart.md` under the feature directory.

## US1 · Supported Border placements

- [x] T004 [US1] Exercise normal on-prem Risk setup and enrollment in `tests/test_setup_risk.py` with cloud routes unavailable. Identify any setup/runtime cloud dependency and repair the ordinary entry point in `scripts/lib/setup_risk.py` when required. FR-001.
- [x] T005 [US1] Qualify actual cloud and on-prem Border owner flows, including on-prem cold start and restart with local dependencies. Record installation identities and local read receipts in `verification.md`. FR-001/002, SC-001.
- [x] T006 [US1] Extend `tests/test_setup_recovery.py` or a focused sibling with a disposable supported 1.x populated install. Verify owner history, grants, enrollment and prior signed operation references survive the upgrade through the supported path. FR-007, SC-005.

## US2 · Same-enterprise and external routing

- [x] T007 [US2] Exercise both directions of intra-organization hybrid routing using authenticated enrollment under `tests/n2n/`. Trace and correct any missing internal path in `mcp-servers/protocol-mcp/bgp/federation/ha/`. Verify attribution, local ceilings and out-of-scope refusals. FR-002/003.
- [x] T008 [US2] Verify explicitly exported external work and refusal after withdrawal separately from same-enterprise routes in `tests/n2n/`. Record actual cross-placement receipts and counters for both trust relationships in `verification.md`. FR-003, SC-002.

## US3 · Cold members and restoration

- [x] T009 [US3] Extend `tests/n2n/test_ha_attachments_179.py` or a focused sibling to exercise loss of one and all eligible attachments, continued member life, redial, independently authenticated return, and refusal after enrollment changes. FR-009/010.
- [x] T010 [US3] Expose bounded partial/cold/contact observations in the existing selected member status path in `mcp-servers/protocol-mcp/bgp-daemon-v2.py` using `bgp/federation/ha/internal.py`. Preserve existing field semantics, private-file handling and per-effect authority checks. FR-005/009/010.
- [x] T011 [US3] Under `tests/n2n/`, verify no admission through a returning quorumless peer. Interrupt separately before approval and after an effect starts. Prove reconciliation cannot repeat that effect. FR-002/004/009/010, SC-003.
- [x] T012 [US3] Execute the single-provider isolation/restoration rows in `contracts/availability.md` with local observations. Document the scheduler/transport bounds and observed timings, actual placement, fault injection method, refusal counts and separately approved post-recovery result in `verification.md`. FR-005/008/009/010, SC-004/006.

## Acceptance and review

- [x] T013 Qualify the actual HUD and VS Code recovery journeys and the affected Mobile paths or a grounded Mobile no-impact disposition. Record versions, user-visible state, original IDs and counters in `verification.md`. FR-006, SC-005.
- [x] T014 Re-run relevant contract suites, verify the isolated campaign teardown and preservation, and reconcile each FR/SC to dated evidence in `verification.md` and `checklists/ralph.md`. Report unresolved coverage and the owner review outcome.

T001–T003 establish the contracts. T009 precedes T010. T005 and T006 establish the deployment baseline for T007–T008 and T012–T013. T011 precedes the live interruption cases. T014 closes the feature after the preceding evidence is available.

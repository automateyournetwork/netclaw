# Spec 290 tasks

## Preparation

- [x] T001 Record original 82 criteria, A–H scenarios, vendor replays and the limits of earlier evidence in spec.md and research.md.
- [x] T002 Define profile, demand, observation, budget, member and assessment boundaries in plan.md, data-model.md and contracts/evidence.md.

## Targeted observations

- [x] T003 [P] [US2] Add regression cases to tests/reachability for the same capture, static tunnel return, contradictions and partial routes.
- [x] T004 [US2] Extend reachability/route_evidence.py for corroborated interface-only evidence. No fabricated next hop.
- [x] T005 [P] [US1] Test targeted ASA routes, access-group binding, local permit, paged NAT, malformed content and mismatch.
- [x] T006 [US1] Normalize scoped device and integration responses separately from full snapshots in reachability/evidence_adapters.py.

## Broker and analysis

- [x] T007 [US3] Test authority, accounting, stale reuse, duplicate work, missing grants, unknown operations and 300-device selection in tests/reachability.
- [x] T008 [US3] Implement the actor-bound evidence contract, demand validation and operation budget in reachability/evidence_broker.py.
- [x] T009 [US3] Bind approved tool sources and the private profile to the existing CLI and MCP. Test a real MCP client and service with a synthetic transport.
- [x] T010 [US1] [US2] Implement forward, return, ownership, NAT, selector, identity and service dependencies in reachability/adaptive.py. Check the two submitted oracles, hidden segments and verified block and success paths.
- [x] T011 [US4] Test independent references, unsuitable comparisons, translating paths and confirmed failures. Implement cited differences and review-only remediation under shared limits.

## Protected execution

- [x] T012 [US5] Prove signed proof boundaries, identity, expiry, grant revocation, member isolation, budget and replay refusal in tests/n2n.
- [x] T013 [US5] Add named access and member dispatch under bgp/federation with separately approved profiles, signed results and audit.
- [x] T014 [US5] Surface the action through existing authenticated HUD access. Test the application and browser with synthetic operators and no paid calls.

## Verification

- [x] T015 Reconcile all original criteria and A–H scenarios in a checked evidence record. Separate local, independent and missing acceptance.
- [x] T016 Update supported integrations, setup, skills, operator documentation, generated catalog, rollback and limitations.
- [x] T017 Run focused and full regressions, evidence replay, coherence, source preparation and audit. Review the tested PR.

T003 and T005 are independent. Implement T008 before connecting provider transports. T010 and T011 use that same ledger. T012–T014 require the bounded service. No live read is a prerequisite for synthetic acceptance. Independent deployment validation remains a separate decision.

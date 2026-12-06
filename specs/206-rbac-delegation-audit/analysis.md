# Spec Kit cross-artifact analysis · 2026-12-03

Scope reviewed against the roadmap brief and constitution 1.2.1 at `b0d24fc6`. The feature includes six user journeys, twelve functional requirements and seven measurable outcomes. The two milestones share one task ledger. The case below each requirement identifies the evidence still needed beyond the kickoff baseline.

| Requirement | Main implementation and verification tasks | Decisive observation |
| --- | --- | --- |
| FR01 named identity | T003–T006, T015 | Local and linked SSO identity resolve to the same user. Wrong registration or group fails. |
| FR02 scoped grants | T004–T006, T015 | All role/action pairs have positive or negative expectations at both boundaries. |
| FR03 request and effect gates | T006, T008, T010, T015 | A prohibited direct or child effect has zero starts even if UI and model request it. |
| FR04 delegated authority | T007–T009, T011, T015 | A member veto and a bilateral withdrawal both fence the original delegated effect. |
| FR05 freshness and revocation | T005–T010, T015 | A revocation between Border review and member claim changes the decision. |
| FR06 independent approvals | T008–T010, T013–T015 | A separate eligible actor approves precisely one frozen revision. |
| FR07 production and local control | T002, T010, T015 | Current scoped CR, baseline, execution and post-check agree. Local records apply only to designated endpoints. |
| FR08 audit | T011, T012, T015, T016 | Scoped search reconstructs the original effect. An independently witnessed head detects truncation. |
| FR09 clients | T009, T012–T014, T016 | A reviewer gets a separate reference on each client. Revocation wins over an open confirmation. |
| FR10 deployment boundaries | T002, T003, T006, T008, T015, T016 | Risk admits its enrolled machine path and exposes zero human entry points. |
| FR11 dependency and release | T001, T016 | R16 T008, both R17 milestone decisions and release authorization are recorded independently. |
| FR12 onboarding | T002, T003, T005, T012–T016 | Trusted initial setup, two administrators, ordinary local/SSO user, scoped grant and revocation. |

SC01 and SC02 gate R17a. SC03–SC05 gate R17b. SC06 and SC07 span both. T012–T014 can proceed in parallel once their common server contracts exist. T015 covers role/authority runtime acceptance separately from T016 native acceptance and release review.

## Review findings and disposition

1. The original roadmap table implied two spec numbers. The owner's direction is reflected in one feature directory, two milestones and one dependency on R16.
2. Both native clients bind existing review to the requester. The contracts now allocate a reviewer reference and require a separate, sanitized view. The requester keeps their original references for recovery.
3. An empty policy needs a trusted first policy writer. US0 and T003 explicitly separate trusted identity bootstrap from seeding policy management. Existing local and SSO login paths remain grounded in Spec202 and Spec205. The independent-review contract also addresses credentials still under the requester's control.
4. An issuer-signed assertion could remain valid after grant withdrawal. FR05 and T008 require current effect admission across the authority boundary. A possibly-sent operation can only be reconciled using its original identity.
5. At kickoff, policy-engine selection and runtime qualification were open. The owner subsequently authorized implementation using engineering judgment. The verification ledger records the resulting source and native witnesses, the remaining R16 evidence, and the release hold.

All requirements have a task and an observable acceptance case. The engineering decision is recorded in [research](research.md). The scope can be reviewed without provisioning infrastructure or modifying a member.

## Implementation review · December 3

All 12 functional requirements and seven success criteria map to the original 16 tasks. The two milestone rows in the [engineering verification](verification.md) record authorization and approvals separately. The [client evidence](client-verification.md) carries the G12/G13 decisions. Original receipt hashes, pending human qualification and R16 T008 are tracked independently of task completion. A closed feature flag remains part of both role contracts.

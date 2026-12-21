# Baseline records

All identifiers and field lists are bounded. Strings are data. Device or model text never supplies a grant or executable program. All time fields are integer UTC milliseconds. Only a trusted boundary chooses the clock.

| Record | Content and lifetime |
|---|---|
| Authority | Authenticated Border principal and person, installation generation, policy revision and expiry. A separate read-only snapshot binds the optional offline tool to a single scope. |
| Population | Trusted tenant, authorized resource identifiers and platform, role, service and inventory attributes. Scope comes from the resource record. A caller can narrow it. |
| Observation | Resource and tenant, source and integration, time, observation ID, completeness, covered fields and typed values. No raw configuration, credential or cross-tenant resource list enters the audit trail. |
| Definition | Logical name, applicability, declarative rules, optional naming and service templates, typed parameters, frozen schema and workflow mapping. |
| Proposal | Immutable content digest, origin references, unresolved questions, requester, exact review scope, state and independent reviewer. Modification creates a successor. |
| Version | Approved definition keyed by tenant, name and content digest. Activation changes a pointer. Reinstating an older version does not change a device. |
| Finding | Resource, version and rule, expected and observed value, evidence identity, time, status and applicable exception. A history entry preserves the original result. |
| Exception | Requester, approving person, reason, expiry, resource, rule and exact approved version. Expiry affects current decisions only. |
| Discovery | Comparable population, number surveyed, number covered, value counts and representative deviations. Suggestions have no authority. |
| Service proposal | Inputs and provenance, selected template and workflow, versioned rules, relevant evidence fingerprints, conflicts, validation, dependencies, diff, proposed checks and rollback. |
| Execution | Bound authorization and intent, action-specific identity, spent marker, external ID, completion, independent verification and unknown state. Recovery is read-only. |

Draft → reviewed approval → active version is a human-controlled sequence. A rejected or clarification-needed draft cannot activate. Review applies to one digest only. Active rules are cumulative across mandatory scopes. Exceptions expire independently. Missing evidence yields unknown, unsupported methods yield not assessed. Neither is compliant. Change submission, job submission, job completion and verification are separate transitions. An interrupted handoff remains spent and unknown.

## Runtime integration

A registered field set belongs to a resource, logical context, integration and evidence kind. A demand selects an approved subset. A receipt preserves original timestamps, completeness and the metered work. Local approved records, remembered hints and newly observed configuration have distinct provenance.

A recommendation review records the analyzer operation, device, rule versions, candidate fields, policy outcome and unresolved dependencies. A notification binds an assessment window, tenant, recipient, resource and event class. A workflow registration pins the provider, action, version, input contract and authorized endpoint. A durable receipt also preserves the external job identity and verification state.

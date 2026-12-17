# Cisco IQ read reliability for enterprise and MSP teams

Branch `232-cisco-iq-read-reliability` · 2026-12-16 · [Issue 465 and follow-up](https://github.com/automateyournetwork/netclaw/issues/465)

## User scenarios and testing

### User story 1 — Read the intended records (P1)

An investigator needs product, lifecycle and coverage evidence on approved assets. An invalid example wastes a call. A broad correction could change the answer and the authorized population.

1. Given an approved asset filter, when the specialist expands relationships at several depths, each relationship is selected by its parent. Names for description and query roots use the forms advertised for each operation. The approved predicate is preserved exactly.
2. Given an error, when a suggested replacement, patch or alternative affects any account, predicate, projection, grouping, ordering, cursor, limit or other approved input, the operator reviews it. A preauthorized repair can select an already requested relationship if the request is otherwise equivalent and a retry is available.
3. Given a refusal or exhausted allowance, even an otherwise valid repair makes no further call.

### User story 2 — Verify a single customer before work (P1)

An administrator needs evidence that one read-only credential actually sees the intended account.

1. Unsafe credentials, ambiguous registration, malformed replies, missing query capability or unexpected privileges stop qualification.
2. One complete page containing exactly one well-formed matching account qualifies. Missing, repeated, extra, malformed or partial identities do not. An unverifiable binding cannot authorize business reads.
3. Requests in a session have distinct identities. A response for another request cannot supply evidence. Subsequent requests use the negotiated protocol.

### User story 3 — Use a bounded specialist run (P1)

A Border delegates work to one specialist. An operator can specify a cumulative limit and a stop rule that survive individual model turns within the request.

1. Oversized skill and discovery results can be processed locally within their documented scope. A capped preview, ambiguous schema or expired reference reports incomplete evidence and never justifies absence or an implicit refetch.
2. Every business, account, discovery, description, retry and page call consumes the same allowance, including nested batches and delegated requests. A one-call limit or first terminal error stops even a different route. Unenforceable execution paths are excluded from strict mode.
3. Each strict run checks the current account, including after rotation. Refusal ends the run. A deliberately authorized, bounded recovery stays within the reviewed request.

### User story 4 — Interpret and reconcile evidence (P1)

A team needs to know whether a requested device was evaluated, unmatched or missing evidence.

1. Ordinary, grouped and parent-specific child pages use the correct cursor and count rules. Missing or invalid progress never reports completion.
2. The operator can separate documented, advertised, authorized, runtime-tested and unavailable capabilities. Historical API entries remain traceable. Product type and discriminator alone grant no query root.
3. Physical and virtual inventory, lifecycle, coverage, entitlements, findings, advisories and CVEs have representative examples. Empty, hidden, null and error-only responses make no unsupported claims.

### User story 5 — Upgrade a customized agent and measure scale (P2)

An administrator activates just the Cisco skill for one specialist and measures large reads without sending raw inventories to the model.

1. The upgrade preserves unrelated workspace contents, accounts and permissions. The active specialist can read the skill and the Border cannot.
2. A repeatable run on several hundred synthetic assets reports work, context costs, coverage and explicit reasons for gaps. Throttling, a cursor cycle and a depleted budget terminate deterministically.

### Edge cases

Handle contradictory replies, duplicate account rows, a different host or account, credential rotation, changed nested selections, null fields, repeated cursors, truncated data, unavailable results and concurrent attempts on the same allowance. A capability missing from a documentation snapshot may still exist.

## Requirements

### Functional requirements

- **FR-001** Validate all examples and nested selections, operators, limits and allowed members. Describe exact bare names and query verified entity identifiers.
- **FR-002** Compare the complete request and explicit approval before recommending a correction. Preserve the exact predicate, reject ambiguous changes and apply the same rule to all forms of suggested edits.
- **FR-003** Match replies to unique requests and carry the selected protocol across the whole session.
- **FR-004** Require a safe configuration, a read-only catalog and complete single-account evidence before a strict business read. A changed credential requires fresh qualification.
- **FR-005** Process large results locally. Keep reference ownership, lifetime, invalidation and visible gaps explicit. Distinguish local errors from transport and vendor errors.
- **FR-006** Enforce a shared backend-call allowance and terminal conditions for the supported strict execution path. Distinguish advisory behavior on ordinary agent paths. No bypass through a sibling agent, a different tool or a different transport.
- **FR-007** Respect per-query and per-parent pagination. Reconcile unique requested records into evaluated, unresolved identity and incomplete evidence. Retain provenance and freshness.
- **FR-008** Refresh the existing read matrix and field fixtures against published contracts, keep the historical comparison and document conflicting key authorization guidance.
- **FR-009** Demonstrate scoped activation on a customized installation, preserving unrelated configuration and the agent boundary.
- **FR-010** Measure synthetic read costs, bytes, timing, retries, coverage, model responses and available token metrics, distinguishing measured zeros from unavailable observations.

### Key entities

A binding identifies one installation, account, endpoint and credential. A request identifies the approved work and remaining allowance. A page belongs to one query and, for nested reads, one relationship on one parent. A result reference belongs to the originating reply. An evidence record carries provenance, retrieval time and a coverage state.

## Success criteria

- **SC-001** Every published example passes the current field and structural checks. Removing a required selection at any depth fails the regression.
- **SC-002** Zero widened or unapproved automatic corrections and zero business reads after unsafe qualification in the negative test matrix.
- **SC-003** A one-call run yields at most one backend invocation. A first-error run permits no subsequent request. A valid saved result loads in scope without another backend read.
- **SC-004** Every documented read is accounted for, including changes since the prior snapshot. All requested synthetic assets reconcile once, including incomplete cases.
- **SC-005** A real local specialist runtime sees the intended skill and recovers bounded evidence. No unrelated workspace or agent policy changes. A benchmark of at least 300 assets includes normal and stopped cases.

## Assumptions

The reporter's live observations are distinct from local evidence. Qualification uses public vendor contracts, isolated OpenClaw, loopback services and synthetic data. No authenticated tenant, write probe, paid model call or alternate REST route is assumed. Keep the existing integration, planner and harness. This scope concerns read reliability. Protected member version qualification belongs to issue 466.

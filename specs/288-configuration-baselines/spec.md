# Enterprise configuration baselines

**Branch** `288-configuration-baselines` · 2026-12-21 · [Issue #533](https://github.com/automateyournetwork/netclaw/issues/533) including [the discovery addendum](https://github.com/automateyournetwork/netclaw/issues/533#issuecomment-7913089659)

## User scenarios and testing

### US1 · Review an organizational standard (P1)

An administrator describes a requirement in plain language, imports a supported document or selects an approved reference. A reviewer can trace each candidate to its source, request clarification, revise or reject it, and approve a precise revision. A separate activation selects it for future work. An operator can compare versions and restore an older approval without contacting a device.

**Independent test.** Introduce contradictory management requirements, reject the unresolved draft, resolve them, and attempt self-approval. Have an independent reviewer approve the revised draft. Activate it, compare a later revision, and restore the first. All prior versions must remain readable in their original scope.

### US2 · Assess compliance with partial evidence (P1)

An operator selects a group. Each applicable rule is evaluated against authorized evidence. The report separates violations from incomplete collection, unsupported checks, approved exceptions and targets that could not be assessed. It identifies evidence, time and exact policy. A later report distinguishes changes to devices, policy and exceptions.

**Independent test.** Assess a mixed group with one compliant, one violating and one unobserved device. Introduce an exception, change an unrelated fact, expire the exception, then change only policy. Compare history, coverage and event types. Repeat with a different tenant using the same addresses.

### US3 · Prepare a service from a normal request (P1)

An engineer requests a VPN for a customer. The applicable approved service definition supplies defaults and resolves inventory, device and routing instance where unambiguous. The engineer answers only outstanding questions. Selecting BGP introduces an ASN requirement. Switching back to static removes obsolete inputs. The engineer reviews a validated name, proposed change, dependencies, evidence, rollback and mapped job parameters without receiving deployment privileges.

**Independent test.** Use two authorized routing instances, then one. Exercise static and BGP, wrong types, a resource collision, incomplete evidence and a correctly named, valid proposal. No submission follows preparation.

### US4 · Reuse integrations safely (P1)

A collector asks an already authorized integration for a specific missing fact. It checks permission and scope before using any cached result or issuing a targeted request. It records its budget and stops on ambiguity. A reviewer comparing a reachability remediation with a functioning reference can see an independent standards decision.

**Independent test.** Reuse a recent managed route observation twice. Refuse a stale, unauthorized or cross-tenant copy. Do not guess a firewall or infer an entire table. Keep an operational verdict intact when a working reference violates a rule.

### US5 · Discover candidates and exchange definitions (P2)

An administrator selects an authorized population or private configuration archive. Comparable groups reveal stable values, variable fields, exceptional cases, sample size and coverage. The reviewer can ask for more evidence before selecting an alternative. A subsequent discovery or Git revision creates a new proposal for review.

**Independent test.** Compare two roles with different conventions, a repeated misconfiguration, a variable description, one outlier and an unavailable member. Review, revise and re-import a pinned revision. Neither discovery, import nor a sync failure changes the active baseline.

### US6 · Govern a change and verify its outcome (P2)

An engineer prepares inputs for an approved existing workflow. A separate reviewer authorizes a precise request. Service submission, change submission and execution use separate grants. The system checks current policy, target, evidence, workflow and change authority before a permitted handoff. A submission receipt is distinct from job completion and subsequent operational verification.

**Independent test.** Simulate an approved automation with a constrained target. Change a binding, answer, device observation or rule after approval. Deny each stale request. Restart after an ambiguous response and confirm no second submission occurs. Show a separate postcheck that fails after an apparently successful job.

### US7 · Operate through the HUD (P2)

Named operators view their authorized standards, findings, evidence, proposals, service inputs, exceptions and approval history. A viewer can inspect the reasoning even when approval or execution controls are unavailable. Disallowed operations remain blocked if the browser is bypassed.

**Independent test.** Use two authenticated principals with different rights. Try direct requests outside each scope. Verify revocation, unavailable protected execution, safe error messages and explicit coverage limits.

### Edge cases

Handle contradictory mandatory rules, a narrower advisory weakening, invalid or revoked evidence, pagination, secret material, hostile documents, ambiguous group ownership, changes during approval, exhausted budgets, repeated calls, interrupted execution, expired exceptions and failed postchecks. Live access, deployment and messaging are separate operator decisions.

## Functional requirements

- **FR-001** Extract reviewable draft requirements from supported language, documents and approved references. Identify origin and ask about gaps or conflicts. Keep generated content unapproved. AC01–AC06.
- **FR-002** Keep approved versions immutable and individually attributable. Support explicit activation, comparison, restoration, structured export and review-only imports from an operator-approved private Git source. Surface synchronization failures. AC07–AC08, AC63–AC67.
- **FR-003** Declare applicability, enforcement, severity and evidence for each rule. Resolve organizational, tenant, platform, role and resource scopes deterministically. Expose conflicts, prevent silent weakening and identify precise rule versions. AC09–AC15.
- **FR-004** Resolve standards automatically during preparation, detect resource conflicts, show unresolved dependencies, produce a reviewable diff and carry verification and rollback. Never equate generation with approval. AC16–AC22.
- **FR-005** Reuse authorized scoped evidence with resource, provider, observation time, coverage and permission boundaries. Constrain collection, freshness and duplicate requests. Reuse approved automation with no additional credential store. AC23–AC29, AC80–AC82.
- **FR-006** Evaluate supported semantics deterministically, distinguish all five compliance states, record expected and observed facts, show per-resource findings and group coverage and withhold success when evidence is insufficient. AC30–AC37.
- **FR-007** Preserve history and distinguish device drift from policy change. Bound periodic checks by rate, concurrency, authorization and scope. Expose configurable change and expiration events. AC38–AC43.
- **FR-008** Separate exception proposal and review. Bind justification, reviewer, expiry and exact tenant, resource, rule and revision. Expire suppression without rewriting old reports. AC44–AC48.
- **FR-009** Recommend evidence-based corrections and evaluate reachability recommendations against approved rules while retaining the original operational finding. Require an independent change process. AC49–AC54.
- **FR-010** Provide authenticated HUD review and preparation. Check server-side grants for each operation, isolate tenant data, publish shared rules without their private source evidence and fail closed when a protected operation is unavailable. AC55–AC62, AC85.
- **FR-011** Enforce mandatory checks at the trusted handoff. Revalidate exact approvals after relevant changes. Preserve independent change authorization, operational verification and rollback. AC68–AC73.
- **FR-012** Reject secret material, arbitrary execution, data-driven authority and unauthorized disclosure. Audit attributable lifecycle, evidence, assessment and workflow decisions. Retrieve only relevant policy. AC74–AC79.
- **FR-013** Document coverage by capability and environment. Exercise success, failure and isolation cases, representative lifecycle and compliance scenarios. Report independent qualification separately. AC83–AC84, AC86–AC88.
- **FR-014** Define and validate ordered name components, lengths, character constraints, conditions and delimiters. Resolve only authorized customer, resource and workflow parameters. Preserve sources and recompute after answer changes. AC89–AC99.
- **FR-015** Associate approved service and automation versions, support discovered and reviewed manual schemas, map required typed inputs and prevent unsupported or incomplete submissions. AC100–AC105.
- **FR-016** Independently authorize preparation, service requests, change requests and execution. Restrict the workflow and target, invalidate changed approvals, track external identities and distinguish unknown, submitted, completed and verified results. Never replay an uncertain effect. AC106–AC114.
- **FR-017** Discover recurring patterns and variable inputs by comparable authorized group. Show evidence coverage, counts and deviations. Support alternatives, review outcomes, suggested service definitions and incremental versioned proposals. AC115–AC124.

## Key entities

A standard has a scope, an owner and immutable approved versions. Rules, naming conventions, service definitions and approved workflow bindings belong to a version. A scoped observation supports a finding. An exception qualifies a particular rule and resource. A proposal binds a set of answers, policy versions, relevant observations, target and diff. An approval authorizes a specific transition. An execution record preserves its outcome and subsequent checks. A discovery candidate records population and limits independently of review.

## Measurable outcomes

1. All 124 criteria have individual evidence and limitations. Every authorized scenario shows exact scope and version.
2. No tested cross-tenant access, unsupported operation, missing fact, stale authorization or contradictory mandatory requirement produces a successful protected action.
3. A natural-language VPN request reaches a reviewable proposal with no repeated resolved questions and zero device writes. An unknown action yields at most one external attempt across restart.
4. A review of one group identifies covered and missing resources, the precise exception lifetime and separate drift causes. Zero discovered rules activate without human review.
5. A representative authenticated workflow and a separate offline integration demonstrate which capabilities are usable. External deployment or independent acceptance requires its own evidence.

## Assumptions and clarifications

The issue permits incremental delivery, a small capability-oriented interface and explicit unsupported outcomes. Use a bounded set of supported languages, configuration facts and platform adapters. Prefer existing integrations over direct connections. A human reviews all imported requirements. A service template can prepare automation inputs without directly constructing device commands. The organization supplies policy and integration permissions. No production changes, external notifications, scheduled jobs, live provider charges or new protected permissions follow from this specification. Preserve previous uncertain actions.

## Acceptance follow-up after the first 124-row review

Fourteen rows initially identified an integration or safety question. This follow-up stays within the original stories and preserves all independent deployment prerequisites.

- **US4 · Authorized runtime evidence (AC23, AC26, AC80, AC93, AC116).** During assessment, discovery and service preparation, use the existing approved MCP path for missing facts. Verify the named subject on both sides, pay for every attempt, and reuse scoped observations ahead of a live read. A real test service must answer for one tenant. A second tenant, revoked user, altered provider, stale record, unknown response and exhausted limit must not produce a false pass.
- **US1 and US3 · Protected authoring and ordinary requests (AC06, AC16, AC75).** Accept a bounded model-originated proposal as a draft with explicit source lineage and independent review. Keep secrets, key material and unsupported content out of definitions, proposals, ordinary reports and audit. An ordinary configuration request must resolve the current applicable standards without a separate manual policy lookup.
- **US2 · Assessment windows and notifications (AC42, AC43).** Connect the existing bounded window claim to a callable assessment entry point. Persist only approved event categories for authorized recipients, including expiration. Prove scope, delivery, revocation, burn on unknown outcome, duplicate suppression, rate and concurrency limits. Do not install a recurring job or send an external notification during qualification.
- **US4 · Reachability proposals (AC51).** Apply current approved policy automatically to a named, confirmed reachability recommendation. Retain operational truth and show any standards violation, missing policy input and review requirement. Prevent client-injected simulated verdicts and unapproved fixes.
- **US6 · Registered automation (AC102, AC107, AC110).** Retrieve an external parameter definition, bind an approved version and enforce separate permissions for service submission, change submission and workflow execution. Preserve the original external identifier and state across restart. An uncertain result must remain fenced. Qualify with isolated servers. No customer workflow or deployment is authorized.

The engineering ledger must name the exact tested boundary for every row. A local result never substitutes for independent live deployment evidence.

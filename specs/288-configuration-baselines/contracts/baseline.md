# Trust and operation contract

## Read-only component

A registered stdio adapter exposes catalog, scoped resolution, candidate authoring, service preparation, assessment and discovery over an installation-selected private export. All output is advisory. A model cannot choose a source file, change the tenant, persist a rule, alter an exception, submit a job or turn a preview into approved evidence. Protected and unprotected installations use separate ingress. An unavailable protected path refuses the operation.

## Authenticated operator

The HUD sends `action=baseline`, a tenant selector, operation and bounded input through `POST /api/hud/operator/access`. Session, CSRF and operation authorization are mandatory. The operator preselects trusted source locations. Device and workflow identifiers are resolved against the local catalog and scoped again for every use. A named authorization must cover `integration=baseline:<tenant>` and the actual target and operation. Read, diagnose, prepare, approve, administer and execute are separate rights. Requesters and reviewers require independent attestations. Result data is restricted to the relevant tenant and resource. Audit events carry a digest and safe references only.

## Evidence

Trusted adapters authorize the exact subject, tenant, resource, tool and arguments before any cache use. Charge device, tool, cost and time ceilings before dispatch. Recheck scope before releasing a result. Cache by complete authority and task context. Stale, conflicting, truncated, partial and ambiguous results cannot establish compliance. Do not retry an uncertain read or start a broader configuration pull. The route task uses one managed targeted observation. No mechanism changes protected admission.

## Definition and change interfaces

Support structured versioned JSON, literal comparisons, set or prefix semantics, typed fields, fixed substitutions, simple equality conditions and a bounded name grammar. Approval applies to the reviewed immutable digest. A commit supplied by a trusted private Git mirror is a draft source. Record synchronization problems explicitly. All mandatory rules must be satisfied or covered by a valid exception. A validated proposal includes target, evidence, dependencies, rollback, verification and mapped parameters. A reviewed request, an approved change in its window, verified authority and fresh validation must still precede any enabled external effect. A durable spent marker precedes the first possible send. Unexpected replies stay unknown and cannot trigger automatic retry.

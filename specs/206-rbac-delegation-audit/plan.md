# Implementation plan · R17 enterprise authorization

**Branch** `206-rbac-delegation-audit` · **Base** `b0d24fc6` · **Date** 2026-12-03 · [Specification](spec.md)

## Summary

Carry the R15a named administrator and user model through R16 sign-in to explicit, revocable resource grants. The Border checks the requested work. The executing member rechecks each effect with the initiating subject, the exact approval, the effective peer grants and its local ceiling. R17a establishes permissions and effect admission. R17b adds independent decisions, audit and all three client journeys. Named protected execution stays disabled through joint qualification and human review.

## Technical context

**Language/Version**: Existing isolated Python 3.12 federation, supported HUD Node/React, TypeScript VS Code extension and Flutter/Dart Mobile.
**Primary Dependencies**: Existing NCFED, FastMCP, cryptography, SQLite, HA authority, NetBox inventory, ServiceNow and GAIT. The recommended evaluator adds no policy service.
**Storage**: Private standalone SQLite or signed group quorum state for policy, revisions, approvals and claims, plus private GAIT evidence and independent checkpoints.
**Project Type**: Existing Border and member runtime, HUD, VS Code and Mobile clients.
**Constraints**: One trusted identity namespace per installation or HA generation. Zero human member ingress. Preserve possibly-sent markers. Both OpenClaw and Hermes must reach the same effect guard. Clients never receive reusable delegation or upstream credentials.

## Delivery and review

| Stage | Implementation boundary | Demonstration |
| --- | --- | --- |
| 0 · Establish the baseline | Review R15a first administrator, authenticated user creation and last-admin safeguards. Verify R16 linked login, current legacy refusal and the role/CR/audit suites. Add a first-run handoff in the protected Border setup experience. The initial R17 policy authority is explicitly established from trusted Border management. | Operator discovers setup, creates another administrator and a user, then distinguishes sign-in from resource scope. An ordinary user and a Risk member both fail administrative access. |
| A1 · Policy and identity | Implement validated policy revision/assignments, complete entitlement projection, canonical inventory ownership and the shared decision function. Back both standalone and HA with a current revision check. Explicit management scopes govern changes to policy. | Run matrix at both enforcement sites, including empty policy, equal display names, nested site/tag selectors, conflicting grants and moves between sites. Narrowing any input never expands authority. |
| A2 · Admission and delegation | Add a new negotiated named-operation contract at protected ingress. Retain legacy protected owner handlers. Bind signed per-effect assertions to the original operation, peer, resources and evidence. Verify at the last broker/native admission point inside each runtime, including nested steps. | Paired Border/member traces, denial counts and instrumented zero starts for each refused case. Cover standalone, HA, iN2N, eN2N, upgrades, revocation mid-workflow and a client reconnect. |
| B1 · Independent approvals and change controls | Store a separate approver inbox and a single decision on a frozen revision. Verify requester, approver, current CR and baseline before durable effect claim. Carry existing sent/unknown fences through restart. | One production-shaped two-user change in an authorized environment, failed verification and reviewed rollback, denied missing/foreign CR, one winner for concurrent claims. Simulated ServiceNow and actual integration evidence labeled individually. |
| B2 · Audit and clients | Extend both authorities' redacted GAIT evidence, their witness checkpoints and scoped audit query. Implement capability, inbox, exact review and recovery in HUD, VS Code and Mobile. | Verify pre-/post-send audit loss, secret canaries, history truncation, peer privacy, native revocation while review is open and reviewer isolation. |
| Acceptance | Inspect all receipts and residual limits, R16 dependency, role inventory, upgrade behavior, cleanup, default gate and release status. | Reviewer records separate decisions for R17a, R17b, the R16 dependency and coordinated release. |

## Structure and design artifacts

Use the source touchpoints in [research](research.md), the identities and durable transitions in [data model](data-model.md), and the typed decision, delegation, onboarding and client boundaries in the [contract](contracts/authorization.md). The [qualification procedure](quickstart.md) defines evidence at each stage. [Tasks](tasks.md) map requirements to files and dependencies. The chosen engine may change at review without changing the expected decisions.

## Constitution check

| Principles | Application |
| --- | --- |
| I–IV, VIII · operational safety and GAIT | Observe before changes. Require a scoped baseline, rollback and current authorization, verify every change, audit both decisions and preserve unknown outcomes. Only the existing explicit Local/Lab contract qualifies for its exception. |
| V–VII, IX–X · integration, least privilege and observability | Extend existing authenticated brokers and controls. No new general shell interface. Keep policy evaluation deterministic and bound trusted lookup work. Expose scoped decision reasons and per-operation evidence. |
| XI–XV · coherence, documentation, secrets and compatibility | Reconcile setup/docs/client surfaces and installer coverage when adding capabilities. Existing registrations and counts require changes only where implementation adds components. Preserve private credentials and additive migration. External communications remain separately authorized. |
| XVI–XVII · spec and milestone review | Ratify the spec before implementing runtime policy. Record the human decision for the recommended engine. Review implementation and qualification separately, preserve the coordinated publication decision. |

Design review found no need for a new policy daemon, public Risk listener, cloud resources or customer data to start the spec. R16 T008 is open. Production change evidence requires its own approved CR and real target scope.

# Spec206 · R17 enterprise authorization and approvals

**Branch** `206-rbac-delegation-audit` · **Opened** 2026-12-03 · **Status** Engineering qualification complete for the documented scope. Enterprise human review pending.
**Parent** `b0d24fc650f443abede1842d7ad1299e8e831497` · [Roadmap brief](../../docs/roadmap/issue-310/briefs/R17-rbac-delegation-audit.md) · [R16 evidence](../205-enterprise-sso/verification.md)

A named engineer signs in at a Border. The organization decides which resources that engineer may use. The member that would perform the work makes its own decision immediately before each effect. This single feature contains the R17a permissions milestone and the R17b delegation, approvals and audit milestone. Both must pass enterprise review.

## User scenarios and testing

| Story | Independently observable acceptance |
| --- | --- |
| US0 · P1 · Set up the first Administrator and add a User | On a fresh standalone Border or one eligible HA group, the installer operator discovers the trusted setup step and creates one named identity administrator. That administrator adds a second administrator and ordinary users. A user signs in locally or with an explicitly linked, admitted SSO identity. Both sign-ins yield the intended account. The administrator assigns a site-scoped permission, observes the user's allowed and refused actions, then revokes it. A fresh public sign-in cannot claim administration. |
| US1 · P1 · A Viewer diagnoses site A | From HUD or a direct request, a Viewer with site A diagnostic and knowledge-read grants can inspect an authorized device and search permitted knowledge. Preparing a change, reading site B, or asking an agent to perform either action is refused. A mixed-site request yields zero effects. Removing the grant stops the next protected use. |
| US2 · P1 · A member enforces the engineer's authority | An internal member admits an in-scope operation. The same valid user request is refused when the member's own ceiling is narrower. An external organization sees a peer-specific pseudonym, checks both organizations' grants and can withdraw its export before use. Reusing the authority on another member, tool, target or workflow step is refused. |
| US3 · P1 · Two people authorize a change | An Engineer prepares the exact change, targets, baseline and rollback. A different authorized Approver or Administrator reviews the frozen change. A production effect requires a current, approved, in-scope ServiceNow CR in Implement and an executor with execute permission. A second session or sign-in method belonging to the requester cannot approve it. |
| US4 · P2 · An Auditor reconstructs an outcome | Search by authorized device and time window to correlate initiator, approver, executor, operation, sanitized actions, change record, evidence and terminal or unknown outcome across both sides. A scoped auditor cannot learn whether another tenant's record exists. A tampered or truncated history is signaled. |
| US5 · P1 · Native clients agree with the Border | In VS Code and Mobile, the requester sees permitted actions and original status. A second named user opens a separate scoped approval inbox, sees the same exact change and may approve or reject. Revocation while either review is open denies submission. The requester's chat, files, credentials and other pending work stay private. |

### Edge cases

An inventory move, partial group response, expired upstream proof, ambiguous action, missing local ceiling, lost quorum, unsupported peer version or unresolved target denies protected work. Refreshing the display or switching clients cannot refresh authority. Retries after a lost response resolve the original operation. A potentially sent effect remains unknown until its existing evidence settles it. A Risk member accepts authenticated machine traffic only. It exposes zero human login, HUD, approval, pairing or recovery paths.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR01 | Bind each decision to the immutable named account and its standalone installation or signed HA group generation. Map only verified issuer/registration-scoped groups or roles, plus explicit named local assignments, to customer policy. Distinct accounts with equal names stay distinct. Linked identities of one account count as one requester. |
| FR02 | Support Viewer, Engineer, Administrator, Approver and Auditor as scoped role templates. Express read, diagnose, prepare change, execute change, approve, administer and audit read. Bind device IDs, device groups, NetBox site/role/tag, Border, member, tool/MCP, API integration and workflow selectors. Every required dimension and target must match. Missing grants, explicit denies and unknown classifications refuse the request. |
| FR03 | Enforce admission at the Border for HTTP, WebSocket, CLI, direct and agent-mediated calls. Enforce again at every actual tool call, SSH operation, API dispatch and workflow child effect. Resolve targets and actions from trusted inventory and broker definitions. Model output, client controls and a previous permit carry no authority to expand them. |
| FR04 | Carry a signed, short-lived assertion over authenticated iN2N and eN2N, bound to initiator, origin, destination, generation, exact operation and constraints. Intersect current user grants, bilateral peer permission and executing member ceiling. External peers receive pairwise organization-scoped pseudonyms. Every relay may only narrow the delegated rights. |
| FR05 | Recheck account/session epoch, membership deadline, policy and inventory revisions, peer grants, approval and change controls before each effect. Group evidence expires within five minutes or earlier at its source deadline. A committed withdrawal fences the next admission within its authority. Missing fresh authority or quorum fails closed. |
| FR06 | Require a separate named, currently authorized reviewer for high-impact operations, including execute-change. Bind approval to the exact plan, change conditions, requester and allowed destination. Refusal, expiry, revision changes, retries and concurrent approvals have deterministic outcomes. An approval alone cannot grant execute authority. |
| FR07 | Keep production observe, baseline, approved ServiceNow CR in Implement, execute, verify and rollback/escalate controls. Require an approved CR covering all targets and the change window. Preserve the existing explicitly scoped Terminal Intent Local/Lab exception and its local record. Mixed scope requires production controls. Collector grants remain read-only. |
| FR08 | Produce attributable, tamper-evident, redacted GAIT evidence at decision and effect boundaries for permits, denials, approvals, revocations, execution, verification and unknown outcomes. Restrict audit reads by role, resource and authority. Correlate both sides without exporting provider subjects or private workspace content. |
| FR09 | Supply role-aware capabilities, exact approvals, denials, expiry, revocation and original-operation recovery in HUD, VS Code and Mobile. Mobile local biometric confirmation can unlock a submitted decision only with a current named Border session and fresh server checks. |
| FR10 | Keep Risk members machine-only, R15b workspace ownership intact and emergency recovery restricted to trusted Border management. Legacy owner operations retain their existing controls. Upgrades and flag-off deployments deny named protected execution by default. |
| FR11 | Preserve R16 T008 and its evidence as a separate dependency. R17 qualification requires dated engineering receipts for both milestones and human review. Enabling release defaults, integration and publication remain under the coordinated 2.0 release hold. |
| FR12 | Provide a discoverable first-admin handoff for a protected Border. Reuse the existing single trusted bootstrap and owner-preserving upgrade claim. Administrators can add or disable named users, designate another identity administrator and link permitted SSO accounts under the existing ownership checks. Protect the last active administrator. An administrator-managed deployment can require preprovisioning and linking. Optional customer-configured admission can create ordinary users only. Make account administration, resource policy administration and execution grants visibly distinct. |

## Key entities

A named account owns a workspace. A binding grants a role within a resource scope and time window. An operation identifies one immutable intended change. Its signed delegation identifies which member may consider that operation. An approval records one independent review of the frozen operation. Audit events join those decisions to the member's original outcome.

## Success criteria

| ID | Acceptance measure |
| --- | --- |
| SC01 | All named role/action combinations have explicit expected decisions for matching and mismatching scopes. Border and member agree on equivalent inputs. Every tested denial records zero downstream starts. |
| SC02 | One permitted direct, iN2N and eN2N path each has original evidence. A revoked grant, wrong audience, expanded target, stale membership, narrower local ceiling and lost quorum each deny a fresh effect. |
| SC03 | A two-person change has exactly one verified effect under its approved record. Each self-approval, stale review, substituted plan, concurrent duplicate, expired or withdrawn CR and uncertain-send case preserves its original operation count. |
| SC04 | An authorized auditor reconstructs one success, one refusal and one uncertain result from both sides. Unauthorized queries disclose zero protected fields. Secret-canary scans and independent history verification detect the designated disclosure and tamper fixtures. |
| SC05 | Real HUD browser, VS Code extension host and Mobile app each demonstrate requester/approver isolation, fresh review, revocation and original reference recovery. Evidence names OS, device or simulator, runtime and uncovered combinations. |
| SC06 | Standalone and signed HA records survive restart. Minority admission and foreign-group credentials are refused. Risk qualification inventories zero human entry points and confirms an authorized machine operation. Flag-off and legacy regression evidence precede human review. |
| SC07 | On fresh standalone and HA installations, exactly one trusted initial bootstrap succeeds under concurrent attempts. An upgrade preserves the original subject. Demonstrate two administrators, one ordinary user, local and linked SSO sign-in, last-admin protection, scoped grant and revocation. A Risk member, second bootstrap and unsolicited first SSO login each produce zero new administrators. |

## Clarifications and assumptions · 2026-12-03

- The owner requested a single spec covering the original R17 brief. R17a and R17b remain separately traceable acceptance milestones.
- The owner delegated the engineering choice and authorized implementation. Both enforcement points use the restricted NetClaw evaluator. The alternatives and rationale are recorded in [research](research.md). Enterprise acceptance and release each require their own evidence and decision.
- Local account grants and freshly verified provider-derived grants can coexist. A local password session cannot inherit upstream group evidence from a prior sign-in. Sign-in eligibility alone confers no resource permission.
- The [R16 task ledger](../205-enterprise-sso/tasks.md) has eight of nine complete. Entra interactive sign-in awaits directory approval, and managed directory and positive GitHub organization/team qualification remain open. R17 design can proceed from this checkpoint. Release acceptance keeps the R16 dependency.

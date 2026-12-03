# R17 planned authorization contract · version 1

## Request and effect

The authenticated Border supplies the named subject and authority. The broker classifies the actual MCP tool, SSH command, integration action or workflow step, resolves the resource IDs against trusted inventory and checks every target. Unknown or unclassifiable commands and dynamically expanded targets require a new authorized operation. Reading or opening a shell cannot grant an unrestricted writable terminal. Per-command/step checks also apply to long-lived WebSockets and background jobs. An unmediated effect path remains unavailable to named users.

A permit requires a complete matching user grant for each effect tuple plus all applicable conditions. Within one selector dimension an explicit set is a union. Different dimensions are conjunctive. An omitted dimension expands only when the policy explicitly permits the typed whole scope. Never assemble permission by taking the action from one binding and the scope from another. An applicable deny wins. Missing policy, freshness, inventory or required dimensions deny. The actor cannot grant themselves a capability outside a separate administrative delegation ceiling. A policy change that would allow a requester to control both sides of their own approval is refused.

| Role template | Maximum initial intent, always narrowed by assignments |
| --- | --- |
| Viewer | Read and diagnose designated resources and search permitted knowledge. |
| Engineer | Viewer capabilities plus prepare changes. Execution needs an explicit scoped execute grant and a matching reviewed approval for high impact. |
| Administrator | Manage authorized policy scopes. Approve or execute only with explicit grants. Same independent-review, CR and ceiling rules apply. |
| Approver | Inspect the minimal change review and decide within the assigned scope. |
| Auditor | Read and verify sanitized evidence for assigned resources and time range. |

The Border returns a decision and an opaque operation reference. At the member, effective permission is the intersection of the asserted scope, current origin user authorization, current route-specific import/export grants and the member's local ceiling. Recheck the exact effect, revocation, membership deadline and CR at effect admission. Use the existing authenticated online authority or a fresh challenge bound to this claim. An unexpired offline assertion alone cannot survive a committed withdrawal. For two organizations each decides its own policy. A partition or untrusted revision denies a new claim. Record the admission linearization point. Revocation blocks subsequent claims and cannot reverse effects already admitted. After a delay, recheck before the next send/step.

## Delegation and independent decisions

Require the exact trusted issuer, key, destination, channel, tenant/generation, operation, plan/revision, arguments, targets, effect ordinal and freshness. A nonce is usable for one effect at one member. Expiry is the earliest of session/group evidence, grant conditions, approval window, CR window and the short assertion deadline (proposed maximum 60 seconds). Clock skew cannot extend an underlying deadline. For multiple hops bind the parent digest and attenuate destination, scope and lifetime. An external organization receives an organization-bound pairwise pseudonym and the minimum needed resource references. Original provider subject, email, cookies, raw groups, prompts and credentials stay inside the originating organization.

The originating Border proves independence using immutable named identities in the same adjudicating authority. Where identity equivalence cannot be established, refuse the independent approval. Allow only a distinct eligible reviewer to read a sanitized frozen review. Recheck requester and approver grants and account status when admitting an effect. An approval cannot transfer the requester's workspace, execute grant or credentials to the reviewer.

## Client and audit interfaces

| Operation | Caller and required response |
| --- | --- |
| Read capabilities or submit intent | Authenticated Border session. Derive subject server-side. Return applicable actions, expiry and bounded reason codes. Reevaluate submission independently of any capability snapshot. |
| List assigned reviews or fetch one | Eligible approver only. Return opaque reviewer reference, precise target, redacted command/change, initiator display, CR, expiry and immutable digest/revision. Unauthorized or foreign references have the same outward response as missing records. |
| Decide | Require current scoped approver, digest, expected revision, one-time confirmation, fresh session and normal CSRF/device binding. An exact duplicate returns the original decision. Conflicting decision or changed plan is refused. |
| Read operation status | Authorize requester, reviewer or auditor through their own scoped views. Return original status, including unknown. Reconnect or retry cannot dispatch a replacement. |
| Query and verify audit | Authorize each record and target before pagination, counts or aggregation. Bounded time window and opaque cursor bound to filter, principal and authority. Use typed allowlisted projections, redacted command templates plus digests. Credential values, raw command arguments containing secrets, raw prompts and private content never enter GAIT, client notifications or logs. |

Production execution independently verifies approved ServiceNow state Implement, CI set, change type and window against the frozen review. An explicitly designated Terminal Intent Local/Lab request must satisfy its existing record, baseline, rollback, APPLY phase and endpoint controls. Both paths preserve required R17 scoped authorization and independent review. If verification fails, use the pre-reviewed rollback when its original controls still permit it, then verify and escalate. Uncertain outcomes retain the original fence. New corrective work needs new authority.

## Who creates the first policy administrator

Identity administration already has a root of trust. On a new protected installation the operator runs the existing trusted Border bootstrap once. An HA group admits one winner with quorum. An upgrade claims the existing owner with the current one-use ticket. The public sign-in page has no first-user election. Existing administrator self-link restrictions, concurrent last-admin checks, and custodian recovery continue to apply. In administrator-managed mode an unlinked SSO user is refused until an administrator provisions and links the account. Customer opt-in to R16 JIT can create ordinary users only.

R17 needs an explicit, audited first policy-authority setup from trusted Border management. Proposed seed: authorize one existing named identity administrator to manage the installation's policy assignments, using a single-use, generation-bound compare-and-set. Install no resource grants at this step. An identity administrator adding another identity administrator does not automatically grant policy administration, execution or audit authority. Scope subsequent grant changes to the policy administrator's assignable ceiling. Prevent deletion of the last usable policy-management path. Account recovery restores identity management only; re-establish policy control through trusted management, quorum and audit. A role editor must disclose the authority being granted.

Approval evidence must show control by two independent people. A second account created or reset with credentials still controlled by the requester cannot establish independence. Require an independently enrolled credential before treating that person as an approver (for example, verified enterprise sign-in or independently activated local credentials). Invalidate approvals on account reset, disable or relink until fresh proof and review. Test the two-account case separately from two sessions for one UUID.

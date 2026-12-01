# R15b · Private workspaces for named Border users

Roadmap item R15b follows [named Border accounts](../202-border-local-login/spec.md). The customer shares Border infrastructure and an agent configuration. Each engineer owns the work they create. This feature is staged behind the coordinated R17 release gate.

## User scenarios and testing

### Two engineers share one Border (P1)

Two named engineers with identical display names investigate different incidents at the same time. Each can create several conversations, attach files, use Canvas, monitor a background task and reconnect. Each sees only their own conversations, messages, files, terminals, jobs and results. One engineer reaching a limit leaves capacity available to the other. The same rule applies to an identity administrator.

### Resume private work through another client or Border (P1)

An engineer signs out of the HUD and signs in from VS Code or Mobile. They recover their own history and pending work. A second eligible Border in the same identity group presents the same history. Switching accounts or revoking a session ends the old user's access, including pending deliveries. A failed home connection preserves the original work and its outcome.

### Upgrade an existing installation (P2)

The verified original owner claims their attributable pre-upgrade conversations and artifacts. An operator with the same display name receives an empty workspace. Records with ambiguous ownership remain private pending review. A retry cannot duplicate history or change its owner. Customers can keep the established single-user experience with the feature off.

### Edge cases

A revoked session has a transfer or stream in flight. A worker finishes after a user signs out. Two Borders receive the same retried mutation. A home location loses connectivity. An attachment name repeats across accounts. An administrator manages identity while another account owns a terminal. A terminal, sandbox or provider cannot establish isolation before work starts.

## Requirements

| ID | Requirement |
| --- | --- |
| FR01 | Derive ownership from the current verified Border principal and its installation or HA group. User-entered account, region, subject or resource identifiers confer no authority. Risk members remain machine-only. |
| FR02 | Persist multiple conversations, messages, artifacts, uploads, Canvas, terminal sessions, jobs, results and their references under one immutable account. Check ownership on every operation, including enumeration, resume, cancel and result delivery. |
| FR03 | Isolate runtime working state, private input, provider sessions, tools, working files and process execution by principal. Shared configuration is read-only. |
| FR04 | Enforce fresh session authority on requests, streaming and upgrades, through final delivery and after revocation. The existing protected-execution approval gate applies. |
| FR05 | Use the customer's designated private data location. All authorized Borders serving a group return the same committed history for the same account. Content, raw credentials and user files stay out of the quorum identity ledger. |
| FR06 | Enforce durable per-account capacity and concurrency limits at admission. Concurrent requests and retries cannot double-charge or duplicate work. Preserve ambiguous outcomes. |
| FR07 | Support account switching and authenticated resume in HUD, VS Code and Mobile. Clear the previous user's private view, pending requests, cached state and attachment references. |
| FR08 | Link attributable legacy work to the verified original owner exactly once. Preserve source evidence, ownership and existing single-user behavior with isolation disabled. |
| FR09 | Record the principal, action, resource reference and outcome for authorized and refused actions in the audit trail. Keep credentials and private work content out of audit. |
| FR10 | Expose multi-user work only when the deployment can enforce its declared runtime, data placement and sandbox isolation. Preserve the release gate through R17. |

**Entities.** Identity authority, immutable subject, workspace home, conversation, resource, terminal, background attempt, budget reservation, migration receipt and audit event.

## Success criteria

1. Two concurrent named engineers complete separate investigations. No content, tool context or results cross users. Each can resume multiple conversations.
2. Direct server checks cover every resource family and delivery channel. Revoking one account ends its access while the other account continues.
3. A user resumes from two clients and two Borders in distinct cloud providers. Residency and home-outage behavior match customer policy. An on-prem-only installation works without a cloud identity provider.
4. A real supported single-user upgrade preserves the verified owner's attributable work. An equal display name gains no access. Repeating migration creates no duplicates.
5. A reviewer can trace each test action to its principal and outcome without recovering its content or credentials from the audit.

## Assumptions and clarification

Use R15a named identities and its quorum rules. Maintain independent identity boundaries across unrelated installations and HA generations. The owner requires qualification of both OpenClaw and Hermes. When a home fails, the service must resume committed history and admit new work within customer-approved locations wherever identity and content both have quorum. If no approved quorum survives, the workspace pauses. The owner authorized fresh cross-provider qualification resources as needed. R16 owns SSO, R17 owns resource-level permissions, and R18 owns personal memory lifecycle.

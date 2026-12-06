# R17 operator and qualification walkthrough

## Start with the existing administrator and user setup

1. From trusted management on a **protected Border**, use the selected installation's federation interpreter and `scripts/protected-owner.py --home <border-home> bootstrap-local --name alice --display-name Alice`. Enter the new password at the private prompt. Claim an existing installation with its current owner ticket. In HA perform this once for the signed group with quorum. The first person to reach the public login page cannot claim this role.
2. Sign in as Alice on the verified Border in HUD, VS Code or Mobile. Use the named-account management screen to create Bob and another administrator. The trusted CLI also supports `add --administrator alice --name bob --display-name Bob`. Leave the administrator option off for ordinary users. Demonstrate the last-administrator safeguard before handing over custody. [R15a operator steps](../202-border-local-login/quickstart.md) · [R15a evidence](../202-border-local-login/verification.md)
3. For administrator-managed SSO, configure the customer provider with prelinked admission, link Bob's verified external subject to Bob's named account, and sign in through that provider. Verify the same immutable account after local and SSO sign-in wherever both methods are enabled. A previously unknown person cannot join under the prelinked policy. Under explicitly enabled JIT, verify a permitted new subject receives only ordinary account status. Preserve administrator self-link and custodian restrictions. [R16 operator steps](../205-enterprise-sso/quickstart.md)
4. **Installer handoff.** On a clean install, have someone follow the normal installer and client flow without verbal assistance. They must find the trusted first-admin step, manage people, and distinguish account management from resource administration. Establish the initial policy administrator and give Bob only site A diagnostic permission. Bob should see a permitted diagnostic, a site B denial, a write denial and a denial after revocation. Retain the missing-discovery steps if the flow cannot be completed.

## Establish resource authority

Run the following subcommands with the selected installation's federation Python and `scripts/protected-owner.py --home <border-home>`. Passwords are entered at a private prompt. For automation, the CLI accepts an owner-only credential file in an owner-only directory.

1. Run `resource-policy seed --administrator alice --revision 0`. One trusted transaction establishes the first policy manager with zero resource grants. Use `resource-policy read --administrator alice` to read the current revision.
2. To add another policy manager, Alice nominates the second named identity administrator with `resource-policy nominate --administrator alice --target <subject-uuid> --revision 1`. The nominee signs in independently using `resource-policy accept --administrator bob --revision 2`. Use the current expected revision for each later change.
3. Use `resource-policy replace --administrator alice --revision <revision> --bindings-file <private-json-array>` or the protected client assignment view. Supply each binding's immutable subject, role, actions, allow/deny effect, half-open time interval in Unix milliseconds and explicit scope. A future deny can shorten an outstanding permit. Removing a binding fences the next admission.
4. A scoped delegate needs an active Administrator binding granting `administer` and the actions they can assign. Their editor shows only direct account allows contained within that scope and validity interval. A root policy manager manages denials, group assignments and further delegation. An enrolled identity alone has no resource rights.
5. For SSO assignments configure the provider's optional `resourceEntitlements` projection, with at most 32 configured immutable group/role identifiers. Use the exact issuer, registered client ID, claim kind and ID in policy. Unobserved GitHub memberships provide no negative evidence. Reauthenticate an existing session to obtain the new projection. A local sign-in uses the account's direct assignments.

A site-A diagnostics grant for a named account has this form. Replace the subject, canonical inventory site, and interval with the intended values.

```json
[{
  "subject": {"account": "00000000-0000-4000-8000-000000000206"},
  "role": "Viewer",
  "effect": "allow",
  "actions": ["diagnose"],
  "scope": {"site": ["warehouse/site-2"], "other": "*"},
  "from_ms": 1796256000000,
  "until_ms": 1796342400000
}]
```

**Managed changes.** Install `resource-netbox.json` in the selected Border's private federation state directory. It names the exact HTTPS `origin`, stable `instance`, absolute private `ca_file` and `token_file`, and a `groups` object mapping stable group IDs to numeric NetBox device IDs. Publish a template with `resource-catalog publish --administrator alice --revision 0 --plan-id <name> --template-file <private-json>`. Publication validates device IDs, tool, command template, parameter, baseline and rollback digests, CR identifiers and expiry. Withdraw it with `resource-catalog remove` and the current catalog revision. Each preparation uses fresh inventory. Moving a target or replacing the template fences the approved snapshot.

**Review and recovery.** Verify each independent person's organizational identity and current credential custody using trusted management and `attest-person`. Submit a plan ID and client nonce through the named Border, then open the approver's separate inbox. Refreshing status by the original plan ID and nonce performs a lookup. A signed unknown or missing original receipt retains its fence. Audit witnessing and the original receipts are described in [review verification](review-verification.md).

## Use a qualified feature installation

On this branch, the selected private role contract must include `NETCLAW_R17_NAMED_EXECUTION=1` in its `environment`. Each participating installation needs its own explicit contract and enrollment. The normal release contract omits this setting. A protected Border with account provisioning and current resource policy exposes **Resource Access** in the HUD, VS Code and Mobile.

- A Viewer can use a published collection’s metadata search or an explicitly assigned diagnostic. The Border resolves the actual resource and the enrolled member checks its local ceiling. Scope the standalone `named-device-reads.json` registries at both installations to the canonical NetBox device, origin, enrolled member and fixed tool digest. For SSH, compute the digest with `named_device.ssh_profile_digest(tool_call, named_device.ssh_adapter())` on the enrolled member. It includes the installed command broker. The member’s `named-device-policy.json` pins the full Border identity and direct-account bindings. A provider-group binding in this machine file makes the ceiling ineligible. The Border performs provider group resolution.
- A policy manager with narrower delegated administration sees and edits only assignable direct-account rules. Identity administration, policy management, grantable resource actions and independent approval are separate privileges. A newly added user starts with zero resource grants.
- For a managed change, the requester selects a published frozen template. A different person opens their own approval inbox, checks the actual before/after values, resource, revision, digest and CR, then approves or rejects. The executing requester must still have the resource permission. After a missing reply, use the original status reference. See the [adapter configuration](review-verification.md#conditional-interface-description-evidence) and [three client walkthroughs](client-verification.md).
- The enrolled member handles machine requests over authenticated attachments. Its service exposes no human account setup, sign-in, approval, pairing or recovery interface. The [delegation receipts](diagnostic-verification.md) and [workflow contract](workflow-verification.md) list the qualified operations.

Disabling the opt-in stops fresh named machine execution. Retain the private journals, claims and signatures. An authorized account can still look up its original reference against the same installation or signed group. Retrieval can publish an already staged signature or request the existing member result. An unavailable member or missing result leaves the original unknown. A status lookup never starts another operation.

## Qualify the R17 implementation

| Exercise | Required witness |
| --- | --- |
| Create the test environment | Fresh standalone Border, signed HA group and independent external organization. Use different named users and separately controlled credentials for requester, reviewer and auditor, two sites with immutable resource IDs, both OpenClaw and Hermes member paths. Record flag/versions, enrollments, route and authority generation. |
| Exercise the policy matrix | For every role/action test matching and mismatching scope, exact and mixed targets, time window and denied site. Compare Border and member decisions and count downstream starts. Use direct HTTP, WebSocket, CLI and agent-mediated requests for the same prohibited operation. |
| Delegate and revoke | Run one authenticated internal and external path, then narrow user, peer or member grants one at a time. Introduce a committed withdrawal after Border admission and before a fresh member claim. Test restart, partition, wrong audience, stale group evidence, changed inventory, and long-lived/queued work. |
| Review a change | Prepare baseline and rollback, freeze the plan, obtain a separate allowed reviewer and current approved change record. Verify the effect and audit. Exercise refusal, edit, duplicate decisions across clients, lost response and expired CR. Use an isolated fixture for production-shaped logic until an approved real CR and targets exist. Never repeat a possibly-sent operation to generate evidence. |
| Inspect native clients | In a browser, actual VS Code extension host and running Mobile app, exercise role-aware actions, separate reviewer inbox, exact digest, cancellation, stale review and reconnect to the original status. On Mobile exercise confirmation refusal and expired credentials even after biometric success. Label simulator/physical and OS precisely. |
| Verify risk and audit | Check actual Risk role and listeners, no human enrollment/login/approval/recovery, plus a successful enrolled machine call. Verify both signed audit chains against independently saved heads and check resource/time filters, redaction and unauthorized pagination. Preserve original evidence privately. |

Run Spec Kit with `bash .specify/scripts/bash/check-prerequisites.sh --json --require-tasks --include-tasks`. Use [tasks](tasks.md) and [verification](verification.md) to distinguish baseline fixtures, new implementation and live evidence. Keep the multi-user release flag off.

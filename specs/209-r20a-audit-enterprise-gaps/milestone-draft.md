# DRAFT: not for publication

> Constitution XVII milestone draft for R20A (spec 209). John reviews it before anything is published. It contains no tenant, client, subject or group IDs, no email addresses and no IP addresses. Numbers marked *(final at T074)* are filled in when the last runs (iPhone sitting, VS Code extension host, final suites) finish.

---

# Auditing our own platform before 2.0: R20A

Before NetClaw 2.0 can say "multi-user, SSO, role-based access, in any cloud", someone has to check that the claim is true. R20A did that work. It is the first of two R20 specs. R20A audits and closes the gaps; R20B finishes the pillars and prepares the release.

## Why an audit first

R01 to R19 built a lot quickly: named accounts, private workspaces, bring-your-own SSO, R17 role-based access with delegated approvals, personal memory and shared team knowledge. A different model wrote most of that code. So instead of trusting its summaries, we started R20A with an independent read of the code and the evidence. Five read-only reviewers each covered one area (the HUD server, the Border authority, the clients, growth and lifecycle, and the evidence itself). The coordinator then checked every serious finding against the code.

The audit found 2 CRITICAL and 16 HIGH findings. Three stood out:

- **An identity database that could lock everyone out.** Every sign-in read the whole standalone identity database, and nothing was ever pruned. Failed logins added rows without authentication, so an anonymous caller could hasten a total lockout.
- **Local surfaces with no real authentication.** The Border's local management API accepted requests from any web page open on the host. The local single-user HUD trusted anything on loopback that sent no Origin header.
- **Evidence that said more than was proven.** Some earlier verification documents called rows "REAL" or "proven" when the receipts were gone, fixture-only, or never existed.

The audit also confirmed what we suspected: SSO and RBAC had live evidence only on a standalone Border on one Mac. Nothing had run with SSO behind a cloud load balancer, in an HA group, across regions or across clouds.

## What R20A built

**Every protected surface needs an authorized identity.**
- Per-install keys now protect the daemon API and the local HUD. Browser-originated requests to the daemon are refused outright.
- In named mode, the legacy R14 approval path is refused, so R17 policy and approver separation always apply.
- Phones must be bound to a named account and act only with that account's permissions.
- A route-inventory sweep classifies every HTTP route, WebSocket and edge method. It fails the build if any route is unclassified or accepts a forged, cross-origin or keyless request.

**Identity changes end access within a stated bound.**
- An SSO-linked local password is suspended when the provider stops admitting the person.
- Group-based denies apply to password sessions too.
- Back-channel logout ends sessions on every Border in a group.
- VS Code, Mobile and the CLI revoke the server session on sign-out. If the Border is unreachable, they finish the revocation later.

**The platform stays bounded as data accumulates.**
- Default retention is 90 days for conversations, personal memory, audit and shared knowledge.
- The identity database, the HA audit ring, GAIT, the etcd snapshot and team knowledge were each reworked so that growth no longer ends in lockout or a read-only group.
- A growth harness simulates three years of 100 users and checks that sign-in stays within 1.2× its day-zero time.

**Integration credentials stay at the member.** NetBox and ISE reads for knowledge freshness and the resource catalog now run at the executing member, under the requesting user's authority. The Border refuses to start if those credentials are in its configuration.

**Evidence says exactly what was proven.** Dated amendments relabel the R08, R09 and R09A rows as FIXTURE-ONLY, UNQUALIFIED or DEFERRED, and the roadmap README was corrected to match. History was not rewritten.

**A live identity × topology × authorization matrix.** The matrix has 90 cells, crossing these axes:
- **Topologies:** standalone, a three-node HA group, single regions on GCP, Azure and AWS, three regions or availability zones on each cloud, and a three-cloud group.
- **Identity and authorization sources:** local accounts, Keycloak/OIDC groups, Entra groups, app roles and Graph overage, Google groups, GitHub org and team, and Apple.

At the time of writing, 30 cells ran live, 47 are fixture-backed with a cited test and reason, 9 are deferred (AWS cross-region), and 4 are unqualified with a reason *(final at T074)*. Revocation propagated across three Azure regions in 1.65 s and across Azure, GCP and AWS in 1.18 s (Keycloak back-channel logout). Every cloud window ended with a teardown verified to zero.

## Key decisions

- **Open-lab stays, but it can't be mistaken for an enterprise deployment.** The owner-approved R01 lab is a real demonstration. Removing it would have broken a promise. Open-lab is now mutually exclusive with named and SSO modes, runs only read-only tools after an explicit opt-in, and shows a persistent unauthenticated-deployment warning.
- **90-day retention, configurable.** This is the owner's 2.0 decision, replacing R18's 30-day memory default. Expiry also removes search indexes and embeddings. An erased memory's source text is no longer fed back to the model.
- **Audit is pruned only after a verified, sealed export.** GAIT now writes in sealed segments with a hash-chained checkpoint, and exports each segment as a verified bundle to a private archive. Only whole sealed segments past both the retention period and the export watermark are removed locally. No setting allows pruning without an export, and NetClaw never deletes an archive bundle. See the owner decision below.
- **AWS without load balancers.** The AWS account used for the campaign refuses to create load balancers. Rather than claim something we couldn't run, the AWS cells sign in to the instance directly through NetClaw's own TLS edge, and the matrix records them as `aws-instance-direct` with no load-balancer claim. GCP and Azure cells go through the provider's L4 passthrough load balancer, with TLS terminated in NetClaw.
- **Provider anti-automation is not circumvented.** Google refused the test account's sign-in in the automated browser, and GitHub refused a throwaway outsider account. We didn't work around either. Those cells read UNQUALIFIED with the reason, not as a pass.
- **Entra revocation by group removal, at the session cap.** Entra sends the Border no back-channel logout. Revocation on the Entra path therefore comes from the 5-minute provider re-check: remove the user from the mapped group, and the next renewal is refused. Live, that took about 298–301 s against a 330 s bound, on a local three-node group, three Azure regions and a three-cloud group. It works, and the margin is about 30 s. That margin is now documented rather than hidden.

## Lessons

- **Tests that measure growth find real bugs.** The three-year growth harness found a quadratic query in the HUD's expired-conversation check. A 100-user run took 264 s; after the fix it takes 22 s. A regression test now checks the query plan.
- **Check what the tooling did, not what it printed.** The budget command printed "created" without calling the cloud, so the first cloud window ran without budget alerts. The $20 projected-spend stop still held. The fix calls the cloud and converts the amount to the billing account's currency, which turned out to be CAD.
- **Clouds differ in the details.** Some Azure regions offered only newer VM sizes, and one had zero quota for the default family. Azure refuses a firewall rule that mixes the load-balancer service tag with address prefixes. Cross-region and cross-cloud groups need public addresses that aren't on the NIC. Each of these became a tested fix in the campaign tooling.
- **Real providers find what fakes miss.** An Entra token for a user with no app roles has no `roles` claim at all. The Border treated that as malformed until a live sign-in showed otherwise. It is now a tested case.
- **Teardown must see what you started.** Local test Borders started from a parallel agent's working copy were invisible to the teardown check, which reported zero while they ran. Teardown now finds a run's processes by their run directory and pid files.
- **Live sittings depend on boring things.** A VPN changed the owner's public address mid-sitting, and the Borders, which admit only that one address, refused the browser. An expired cloud login kept the watchdog from verifying one cloud. Both cost a rerun window.
- **Evidence labels are part of the product.** The most valuable part of the audit may be the least glamorous: every claim now points to a receipt, a test or a stated reason.

## What's next

R20B finishes the pillars: the setup TUI, VS Code, HUD, OpenClaw/Hermes/raw-harness modes, and the README, Admin and User guides. It also wires the per-PR and nightly isolation suites and prepares the 2.0 release, which still needs the owner's explicit approval. Open items carried from R20A are listed in `verification.md` §9.

---

## Owner decision: Constitution IV audit-archive

**For John. Not part of the post.**

**The tension.** Constitution IV says "GAIT logs MUST NOT be modified after creation." The owner's 2.0 decision is 90-day local retention for audit. The audit (A-11) showed that an ever-growing local GAIT history eventually fails audit writes, and those failures block named effects.

**What R20A implemented** (spec Clarifications, research-retention.md):
- GAIT writes in sealed segments. Each segment opens with the previous segment's hash-chained checkpoint, so continuity is provable after older segments are gone.
- The default `audit.export` is `"directory"`: each sealed segment is written as a verified `git bundle` to a private archive owned by the runtime user.
- A segment is removed locally only when it is sealed, past the retention period, and at or below the verified export watermark. No setting allows pruning without a verified export. With export off, nothing is pruned.
- NetClaw never deletes an exported bundle. How long the archive is kept is the operator's compliance decision (documented in `docs/RETENTION.md`).
- No record is ever edited. Segment 0's seal appends one commit and never rewrites history.

**Options**

1. **Keep the implementation as it is, with no amendment.** Treat "MUST NOT be modified" as satisfied: no record is changed, and every record survives in the sealed archive. *Pro:* no governance change. *Con:* the constitution's text says nothing about local removal, so a future reader may see pruning as a violation.
2. **Keep the implementation and add a clarifying amendment to Constitution IV.** For example: "A sealed GAIT segment MAY be removed from the local working store only after a verified export of that segment exists. Records are never modified, and exported archives are never deleted by NetClaw." *Pro:* the principle and the practice match exactly, and the mandatory watermark becomes a constitutional rule, not just an implementation choice. *Con:* it changes the constitution, which needs the owner's approval.
3. **Never prune GAIT locally.** Keep the full local history forever; apply 90 days only to the other stores. *Pro:* the strictest reading of IV. *Con:* it contradicts the owner's 90-day audit decision, and long-lived installs carry unbounded local history. Segmentation bounds the append cost, but not the disk use.

**Owner decision (2026-12-09): option 2, adopted as Constitution 1.3.0.**

**Recommendation: option 2.** The behavior is already built and tested, and it never loses or edits a record. A short amendment makes the guarantee explicit and future-proof: removal only after a verified export, and archives never deleted by NetClaw. It also stops the question from being reopened at every audit.

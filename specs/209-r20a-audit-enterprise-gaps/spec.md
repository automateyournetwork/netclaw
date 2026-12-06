# Feature Specification: R20A — audit remediation and enterprise identity gaps

**Roadmap**: R20A (first of two R20 specs; R20B covers the issue #310 closure and the 2.0 release)
**Feature Branch**: `209-r20a-audit-enterprise-gaps`
**Created**: 2026-12-06
**Status**: Draft
**Input**: The R20 driver brief (owner, 2026-12-06), the R20 brief `docs/roadmap/issue-310/briefs/R20-issue-310-closure.md`, issue #310 and byrn-baker's comment, and the Phase A audit in [audit.md](audit.md).

## Context

R01–R19 delivered a Border/member platform with named accounts, private workspaces, bring-your-own SSO, R17 RBAC with delegated approvals, personal memory and shared knowledge. That work was written by a different model and accepted by the owner on 2026-12-06. The independent audit ([audit.md](audit.md)) found 2 CRITICAL and 16 HIGH findings on main. It also confirmed that SSO and RBAC have live evidence only on a standalone local Border. No HA, cloud, multi-region or multi-cloud Border has run with SSO or R17 authorization, and SSO through a cloud load balancer has never been tested.

R20A closes those findings and gaps so that R20B can make honest 2.0 claims. R20A does not bump versions, publish clients or post to issue #310.

## Clarifications

### Session 2026-12-06 (owner decisions from the R20 driver, recorded and not re-asked)

- Q: What is the default retention for conversations, personal memory, audit and shared knowledge? → A: **90 days** each, configurable per deployment. This changes R18's 30-day memory default. Audit keeps 90 days locally by default. Longer compliance regimes use export or SIEM forwarding (DefenseClaw, Splunk HEC, OTLP).
- Q: Which isolation tests run on every PR, and which run nightly? → A: **Every PR** runs the deterministic suite: standalone and loopback HA, every provider through protocol fakes plus a containerized Keycloak, and every #310 §11 item. **Nightly** runs the live cloud mesh and live providers wherever credentials exist. Missing credentials read UNQUALIFIED, never pass. The suite itself is wired in R20B; R20A adds its regression tests.
- Q: Is the Entra evidence from the owner's dev tenant acceptable? → A: Yes. The Itential tenant is out of scope.
- Q: Are R16–R19 accepted? → A: Yes, by the owner on 2026-12-06. The 2.0 release needs a separate approval.
- Q: Is SCIM in scope? → A: **Out of scope for 2.0** (the driver's default, and the owner did not opt in). The revocation bound comes from refresh-time re-evaluation and the session TTL, and is documented.
- Q: What does "raw harness" mean? → A: Claude Code, Codex or a similar CLI running NetClaw skills and MCPs directly, with no gateway. It is single-user mode with no multi-user claims (R20B).

### Defaults chosen by the coordinator (recommended option; reason recorded)

- Q: How should open-lab be handled, given the owner-approved R01 lab (G9)? → A: Keep it. Make it mutually exclusive with named and SSO modes, allow read-only protected execution only after an explicit opt-in, and show a persistent warning. Reason: this preserves the approved lab demonstration and removes the risk of it being mistaken for an enterprise deployment.
- Q: How does the local HUD authenticate in single-user mode? → A: With a per-install secret in a file readable only by the owning OS user. The launcher passes it to the browser session, and non-browser callers present it as a header. Reason: this blocks other OS users and browser cross-origin forgery without adding a login to single-user installs (G8 backwards compatibility).
- Q: How is audit pruned without breaking Constitution IV (immutable audit)? → A: Seal audit in segments, each with a hash-chained checkpoint, export them, then prune only sealed segments past both retention and the export watermark. History is never rewritten. A retained checkpoint proves continuity. Reason: this meets both the immutability principle and the 90-day decision.
- Q: Can audit be pruned locally given Constitution IV ("GAIT logs MUST NOT be modified")? → A: Only after a verified, sealed export. The default is `audit.export: "directory"`, writing to a 0700 archive under the runtime home. The export watermark is mandatory: no setting allows an audit prune without a verified export. NetClaw never deletes an exported archive bundle. Retention removes only local working copies that already have a sealed archived copy, so no audit record is lost or modified. Archive lifetime is the operator's compliance decision (documented). Reason: this applies the owner's 90-day local default without an amendment to the constitution. Raised with the owner in the milestone report.
- Q: Which load balancer for cloud SSO? → A: The provider's L4 TCP passthrough load balancer (GCP passthrough NLB, Azure Standard Load Balancer, AWS NLB), with TLS terminated in NetClaw. Reason: G2 forbids provider TLS termination. L7 ingress is documented as unsupported.
- Q: How far does the matrix go live within the $25-per-cloud cap? → A: Keycloak runs live in every cell. Each public provider runs live on standalone and on at least one cloud cell. Entra additionally runs live on HA, multi-region and multi-cloud for revocation propagation. All other provider × topology cells are FIXTURE, with the reason "provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak". Reason: this keeps cost and owner sittings bounded while every axis has live coverage.
- Q: What happens to an SSO-provisioned account that the IdP stops admitting? → A: It is suspended, not deleted. Its data follows retention. An administrator can delete it. Reason: this preserves audit attribution.
- Q: How long are SSO sessions? → A: Keep a 5-minute provider re-check and an 8-hour absolute limit. Renewal stays a provider round trip, because it re-evaluates groups. Reason: this already meets the bound. The cost is about 12 provider calls per user per hour, which is acceptable.

### Items that need the owner (batched sittings, not blocking spec or plan)

- Provider console callback URLs for Google, GitHub and Apple, for the cloud cells (one sitting; exact list in quickstart.md).
- Live MFA sign-ins for Entra, Google, GitHub and Apple across the matrix (one or two sittings).
- Physical-iPhone session, tethered to the Mac (scheduled with the MFA sitting).

## User Scenarios & Testing *(mandatory)*

### User Story 1 — An administrator can trust that every protected surface requires an authorized identity (Priority: P1)

An administrator deploys a Border for a team. Every surface that can change configuration, run tools, approve work or read another person's data needs an authenticated principal with the right role. This includes the Border's local management API, the local single-user HUD, open-lab mode and enrolled phones. No browser tab, local process, other OS user or enrolled device can act as an administrator by accident or by forgery.

**Why this priority**: The audit found that the local management API, the local HUD and open-lab mode lack authorization (A-02, A-03, A-08), and that the legacy approval path and device keys bypass R17 (A-04, A-05). Authentication alone is not sufficient for multi-user security (#310 §11). Byrn-baker's comment adds that Border access must never imply administrator access.

**Independent Test**: A deterministic suite sends forged, cross-origin, no-origin and wrong-role requests to every protected route, WebSocket and management endpoint, and confirms that each one is refused and leaves no state change.

**Acceptance Scenarios**:

1. **Given** a Border host with a browser open on an attacker page, **When** that page sends a simple cross-origin request to the local management API, **Then** the request is refused and no grant, classification, member or enrollment token changes.
2. **Given** a named-local Border with R17 grants that deny an administrator a resource, **When** that administrator prepares and approves an operation on that resource through any approval path, **Then** the operation is refused before execution, and self-approval is refused on every path.
3. **Given** a phone enrolled before named mode was enabled, **When** named mode is enabled, **Then** the phone has no authority until it is bound to a named account, and from then on it acts with that account's R17 permissions only.
4. **Given** a single-user local install, **When** another local OS user or a process without the per-install secret calls a state-changing HUD route or opens a terminal, **Then** the call is refused.
5. **Given** open-lab mode, **When** an operator also enables named or SSO multi-user mode, **Then** the configuration is refused. Open-lab offers protected execution only for read-only tools after an explicit opt-in.

---

### User Story 2 — Identity changes at the provider end access within a stated bound (Priority: P1)

An administrator removes an engineer from the identity provider, or from the group that grants access. The engineer's NetClaw access ends within a documented bound on every path, including a linked local password, an enrolled phone, VS Code and the CLI. The administrator can read that bound in the admin documentation and see the result in audit.

**Why this priority**: Gap 3 and audit finding A-06. The SSO path already ends access within about 5 minutes, but a linked password keeps it indefinitely.

**Independent Test**: The test removes a user or group in a protocol fake and in a real Keycloak, advances or waits past the bound, and checks that every session type for that person is refused. A real public provider repeats this in the live matrix.

**Acceptance Scenarios**:

1. **Given** an engineer signed in through SSO in any client (HUD, VS Code device flow, CLI, Mobile SSO), **When** the provider removes the person or the granting group, **Then** NetClaw refuses that engineer's next request after the SSO session bound (at most 5 minutes plus 30 seconds clock tolerance). Audit records the reason.
2. **Given** an SSO-linked account, **When** someone signs in with its local password, **Then** this is refused unless an administrator has enabled an audited fallback for that account. A fallback, and the authority of a phone bound to an SSO-linked account, both last at most 8 hours after the account's last successful provider admission. An explicit provider refusal ends both immediately. Group-based denies also apply to password sessions.
3. **Given** a provider that supports back-channel logout, **When** it sends a logout for a subject, **Then** that subject's live sessions end on every Border in the group within the stated bound.
4. **Given** a person who signs out in a client while the Border is unreachable, **When** the Border becomes reachable, **Then** the client finishes server-side revocation, or tells the user that the server session remains until it expires.

---

### User Story 3 — SSO and R17 RBAC work in every supported topology, and each matrix cell shows its evidence (Priority: P1)

An operator chooses any supported deployment shape: standalone, HA group, a single cloud region on GCP, Azure or AWS, multi-region, or multi-cloud. It works with any supported identity source: local accounts, Microsoft Entra, Google, GitHub, Apple or customer-hosted OIDC. Sign-in and role-based authorization behave the same way everywhere. A reviewer can open the identity × topology × authorization matrix and see each cell's status (live, fixture or deferred) and its evidence or reason.

**Why this priority**: Gaps 1, 2 and 9. Enterprises run Borders behind cloud load balancers, and 2.0 cannot claim cloud SSO without live evidence.

**Independent Test**: Each cell has a scripted check that signs in, reads the current user, exercises an allowed and a denied R17 action, revokes access, and records a receipt. Keycloak cells run unattended. Public-provider cells run in batched owner sittings.

**Acceptance Scenarios**:

1. **Given** a cloud Border behind the provider's TCP load balancer, **When** a user signs in with a supported provider, **Then** the callback completes, the user sees their identity, and an R17-allowed action succeeds while a denied one is refused.
2. **Given** Google groups, GitHub org and team, Entra app roles, Entra groups with Graph overage, or OIDC groups as the role source, **When** an administrator maps that source to an R17 role, **Then** a member of the mapped source gets the role's permissions and a non-member does not.
3. **Given** a multi-region or multi-cloud Border group, **When** a user signs in at one Border and is revoked, **Then** every other Border in the group refuses that user within the stated bound.
4. **Given** a cell that cannot be run live (for example AWS cross-region), **When** the matrix is published, **Then** that cell is marked deferred with its reason and is never counted as a pass.

---

### User Story 4 — The platform stays available and bounded as it accumulates data (Priority: P2)

A team uses NetClaw every day for months. Sign-in, audit, knowledge search and HA backup keep working. Data is kept for the configured retention period (default 90 days for conversations, personal memory, audit and shared knowledge) and then removed from its indexes. Audit can be exported or forwarded for longer compliance retention.

**Why this priority**: Audit findings A-01 and A-09 to A-15 describe growth that ends in total lockout or a read-only group. The owner has decided on 90-day retention.

**Independent Test**: A growth test writes events far beyond the current failure points (identity database size, etcd key count, audit ring, GAIT history, knowledge entry count). It then checks that sign-in, audit, search and snapshot export still meet their time limits, and that retention removes expired data and its search indexes.

**Acceptance Scenarios**:

1. **Given** an identity store with years of simulated sign-ins and failed logins, **When** a user signs in, **Then** sign-in completes within its normal time and old events have been pruned according to retention.
2. **Given** a removed or broken audit destination, **When** users sign in, **Then** sign-in continues and the administrator sees an audit-delivery alarm. The identity plane never freezes.
3. **Given** default retention, **When** a conversation, memory, audit record or rejected knowledge entry passes 90 days, **Then** it is removed along with its search index. An erased memory's source conversation text is no longer offered to the model.
4. **Given** default retention (audit exported to the private archive) or a deployment that adds SIEM forwarding, **When** retention runs, **Then** each audit segment is verified as exported before its local copy is pruned. With export disabled, nothing is pruned.
5. **Given** 10,000 knowledge entries, **When** an engineer searches, **Then** results return within the request limit.

---

### User Story 5 — Integration credentials stay at the executing member (Priority: P2)

Freshness checks for team knowledge and the resource catalog need device or inventory reads, for example from ISE and NetBox. Those reads run at a member that holds the credential, under the requesting user's authority. The Border never holds the integration secret.

**Why this priority**: Audit finding A-07 breaks invariant G4 and byrn-baker's "keep integration credentials at the executing member".

**Independent Test**: The test starts a Border without any integration credential file and confirms that freshness verification and catalog refresh still work through a member, and that the Border's state directory contains no integration secret.

**Acceptance Scenarios**:

1. **Given** a Border with no ISE or NetBox credential, **When** an engineer verifies a team finding's freshness, **Then** the check runs at the member under the engineer's grants and returns the result.
2. **Given** a reader without the grant for that device, **When** they trigger verification, **Then** it is refused and rate-limited.

---

### User Story 6 — Evidence says exactly what was proven (Priority: P2)

A reviewer reads any R01–R19 verification document or the roadmap README and finds each claim labeled accurately as live, fixture, simulator, deferred or unqualified. They can open the receipt or the reason behind it.

**Why this priority**: Audit findings A-16 to A-18 (G7). R20B's traceability table links to these documents.

**Independent Test**: A reviewer checks every row named in A-16 to A-18 and every README statement the evidence audit flagged against its receipt.

**Acceptance Scenarios**:

1. **Given** R08, R09 and R09A rows whose receipts are missing or fixture-only, **When** the documents are corrected, **Then** those rows read FIXTURE-ONLY, UNQUALIFIED or DEFERRED with the reason, and downstream documents stop calling them proven.

---

### User Story 7 — Clients reflect the corrected identity behavior (Priority: P3)

VS Code and Mobile users see the corrected session behavior:
- A network blip does not sign them out.
- Sign-out revokes the server session.
- The device-code verification page shows who started the request and asks for confirmation.
- Mobile approvals record the actual confirmation method and gate every protected approval the same way.

**Why this priority**: G12/G13. These are affected client paths of US1 and US2. The full client journeys are verified in R20B. The affected flows here are qualified in R20A, including on the owner's physical iPhone, except the edge-only paths named in the G12/G13 assessment.

**Independent Test**: Run the extension tests and an actual extension host against a test Border. Run the Flutter tests and the affected journeys on the tethered physical iPhone.

**Acceptance Scenarios**:

1. **Given** a VS Code session, **When** a session check times out once, **Then** the session is kept and retried, and it is removed only when the Border explicitly refuses it.
2. **Given** the device-code flow, **When** a user opens the verification link, **Then** the page shows the requesting client and the time it started, and requires explicit approval.
3. **Given** a Mobile approval confirmed with the device passcode, **When** it reaches the Border, **Then** it is recorded as a passcode confirmation, not a biometric one.

### Edge Cases

- An IdP is unreachable during renewal: the session ends at its bound, and access is refused (not extended) until the provider answers.
- Clock skew between Borders or with the IdP exceeds tolerance: tokens are refused, and the reason is audited.
- A Border loses quorum mid-revocation: no new protected execution, and revocation applies on recovery before any new session is admitted.
- A retention purge runs while a user is reading the data: the purge does not corrupt the reader's view, and the reader gets "expired".
- The audit export destination is down while retention is due: local audit is not pruned past the export watermark, and an alarm is raised.
- An administrator removes the last owner-role account: refused, and break-glass recovery stays available.
- An enrolled phone is lost: an administrator can revoke it server-side, and it loses authority immediately.
- A cloud load balancer health check reaches the HUD: health requests disclose no identity data and need no session.

## Requirements *(mandatory)*

### Functional Requirements

**Authorization on every surface (audit A-02 to A-05, A-08)**

- **FR-001**: The Border's local management API MUST require a per-install secret that only the Border's owning OS user can read. It MUST refuse browser-originated requests: any Origin header, non-JSON content types and unexpected Host values.
- **FR-002**: Every approval path (legacy protected operations and R17 named reviews) MUST enforce R17 resource policy, and MUST enforce requester/approver separation where the R17 policy requires it.
- **FR-003**: In named or SSO mode, enrolled-device principals MUST act only as the named account they are bound to, with that account's R17 permissions. Unbound devices MUST have no authority.
- **FR-004**: The local single-user HUD MUST require a per-install secret for state-changing routes, terminals and agent use. It MUST refuse requests from other OS users and from processes that do not hold the secret. One dated exception applies: `NETCLAW_HUD_LEGACY_LOCAL=1` (off by default) accepts the pre-2.0 cookie flow with a logged deprecation warning, so that released VS Code 1.6.2 keeps working until the R20B release. It is removed in R20B before 2.0 ships, and SC-002 is measured with the flag off.
- **FR-005**: Open-lab mode MUST be mutually exclusive with named and SSO modes. It MUST allow protected execution only for tools classified read-only, and only when the operator explicitly opts in. It MUST display a persistent unauthenticated-deployment warning.

**Identity lifecycle (gap 3, audit A-06)**

- **FR-006**: Removing a person or the granting group at the provider MUST end that person's access within the documented bound for each session type:
  - SSO sessions in any client: at most 5 min + 30 s.
  - An explicit provider refusal at sign-in or renewal: immediately, for every session type including phones and fallback passwords.
  - An opt-in fallback password, or a bound phone's device-key authority, for an SSO-linked account: at most 8 h after the last successful provider admission.
  - Local-only accounts: immediately when an administrator disables them.
- **FR-007**: SSO-linked local passwords MUST be suspended when the provider no longer admits the person. Group-based denies MUST apply to password sessions.
- **FR-008**: Back-channel logout MUST end sessions on every Border in an HA group within the same bound.
- **FR-009**: Client sign-out MUST revoke the server session when the Border is reachable, and finish revocation later or tell the user when it is not.
- **FR-010**: SCIM provisioning is out of scope for 2.0. The admin documentation MUST state the refresh- and TTL-based revocation bound instead.

**Live identity × topology × authorization matrix (gaps 1, 2, 4, 9)**

- **FR-011**: The matrix MUST cover the following. Each cell is marked live, fixture or deferred, with evidence or a reason.
  - Topologies: standalone; HA group; GCP, Azure and AWS single region; multi-region (GCP and Azure three regions, AWS three availability zones); multi-cloud.
  - Identities: local accounts; Entra, Google, GitHub, Apple, and generic OIDC/Keycloak.
  - Authorization sources: Entra groups, Graph overage and app roles; Google groups; GitHub org and team; OIDC groups; Apple via prelinking only.
- **FR-012**: R17 role mapping MUST be live-qualified for Google groups, GitHub org and team, and Entra app roles in addition to the existing Keycloak and Entra groups evidence.
- **FR-013**: Every cloud cell MUST sign in through the provider's load balancer in front of the Border, with TLS terminated in NetClaw (G2).
- **FR-014**: AWS cross-region MUST remain explicitly deferred.
- **FR-015**: A cell MUST NOT be marked live without a receipt from a real run. Missing credentials MUST read UNQUALIFIED.

**Bounded growth and retention (audit A-01, A-09 to A-15)**

- **FR-016**: Identity, audit, review, receipt and knowledge stores MUST stay within their operating limits under sustained use. The limits are those listed in [research-retention.md](research-retention.md): no size-based refusal of the identity database; HA snapshot export at least 262,144 keys or 256 MiB; etcd under 80% of quota; GAIT append cost independent of history. They MUST prune by retention, and MUST NOT fail sign-in or session checks because of accumulated history.
- **FR-017**: Default retention MUST be 90 days for conversations, personal memory, audit and shared knowledge, configurable per deployment. Expiry MUST also remove search indexes and embeddings.
- **FR-018**: Audit MUST support export or forwarding (DefenseClaw, Splunk HEC, OTLP) for longer compliance retention. No local audit record MAY be pruned unless a verified sealed export of it exists (the watermark is mandatory). With export disabled, local audit is never pruned.
- **FR-019**: A failing or removed audit destination MUST raise an alarm and MUST NOT freeze the identity plane.
- **FR-020**: Team-knowledge list and search MUST complete within the request limit at 10,000 entries. Rejected and superseded entries MUST NOT consume permanent capacity, and authorized administrators MUST be able to delete entries.
- **FR-021**: Recovery reasons and other free text MUST be screened for live secrets on both the standalone and HA paths.
- **FR-022**: Erasing a personal memory MUST also stop its source conversation text from being fed back to the model.

**Credentials (audit A-07)**

- **FR-023**: Integration reads used for knowledge freshness and the resource catalog MUST run at an executing member under the requesting user's authority. The Border MUST hold no integration secret.
- **FR-024**: Freshness verification MUST be rate-limited per user.

**Evidence correction (audit A-16 to A-18)**

- **FR-025**: R08, R09 and R09A documents and downstream references MUST be corrected so that every claim matches its receipt. Missing or fixture-only receipts are labeled as such.
- **FR-026**: The README roadmap statements flagged by the evidence audit MUST be corrected.

**Selected MEDIUM findings (see audit.md)**

- **FR-027**: Login and SSO throttles MUST be per-source and per-account, so that one anonymous caller cannot lock everyone out.
- **FR-028**: The device-code verification page MUST show the requesting client and start time and require explicit approval.
- **FR-029**: Approved knowledge and recalled memory MUST reach the agent as clearly marked untrusted reference content, never as the user's own instruction.
- **FR-030**: Raw session cookies MUST NOT be stored in replicated stores.
- **FR-031**: A deny on a policy dimension the request does not fill in MUST refuse (fail closed). Grants made by a delegate MUST become inactive when the delegate loses the administering role. They stay inactive in a review queue until a root policy manager re-confirms or removes them. One manager MUST NOT be able to satisfy approval independence alone.
- **FR-032**: IdP directory lookups MUST share a deadline, back off on throttling, and report throttling distinctly.

**Clients (G12, G13)**

- **FR-033**: VS Code MUST keep a session through transient errors, show the signed-in user and role persistently, and clear the session secret on Remove connection.
- **FR-034**: Mobile MUST record the actual approval confirmation method, gate every protected approval the same way, confirm before acting on an inbound device deep link, and revoke server-side on Remove this device.

### Key Entities

- **Matrix cell**: topology × identity source × authorization source → status (live, fixture, deferred or unqualified), receipt reference, date, reason.
- **Retention policy**: per-deployment durations for conversations, memory, audit and knowledge; export watermark; last purge per store.
- **Session**: principal, issuer, authentication method (local, SSO or device), absolute expiry, provider re-check deadline, revocation state.
- **Device binding**: enrolled device key → named account, or unbound.
- **Daemon API key**: per-install secret that authorizes callers of the Border's local management API.
- **Local HUD key**: per-install secret that authorizes the local single-user HUD (browser through a one-time open link, other clients through a header).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero open CRITICAL or HIGH audit findings at R20A verification. Each code finding (A-01 to A-15) is closed with a regression test in the deterministic suite. The evidence findings (A-16 to A-18) close through corrected documents.
- **SC-002**: 100% of protected HTTP routes, WebSocket upgrades and management endpoints refuse forged, cross-origin and wrong-role requests in the deterministic suite.
- **SC-003**: After an IdP removal, SSO sessions in every client end within 5 min + 30 s, shown live with Keycloak and at least one public provider. An explicit provider refusal immediately ends phone and fallback-password authority, shown live with Keycloak. Without a refusal, fallback and phone authority end within 8 h of the last admission, shown in deterministic tests.
- **SC-004**: The matrix has a status for 100% of its cells. Every SSO provider has a live cell on at least one cloud topology behind a load balancer. Each of the three clouds has a live SSO cell. Multi-region and multi-cloud each have a live revocation-propagation cell.
- **SC-005**: Sign-in time stays within 1.2× its day-0 value (plus 10 ms measurement allowance) after simulating 3 years of activity for 100 users. HA snapshot export succeeds at that volume.
- **SC-006**: Expired data and its search indexes are gone within 24 hours of passing the retention period.
- **SC-007**: A Border state directory contains zero integration secrets.
- **SC-008**: Every R08, R09 and R09A row and every flagged README statement matches its receipt.
- **SC-009**: Cloud spend stays within $25 per provider. Every campaign ends with zero remaining resources, verified.
- **SC-010**: The affected Mobile journeys pass on the owner's physical iPhone: sign-in, current user, personal vs shared, approvals with biometrics, memory and knowledge, and reconnection. Android is declared unqualified.

## G12 / G13 assessment

- **VS Code (G12): affected.**
  - The sign-in lifecycle changes (FR-009, FR-028, FR-033).
  - The management secret changes how the local HUD is reached (FR-004).
  - Implementation and actual-extension-host verification are in this feature. The full 2.0 journey pass is R20B.
- **Mobile (G13): affected.**
  - Device-key authority changes (FR-003).
  - Approval confirmation labeling and gating change (FR-034).
  - Remove-device revocation changes (FR-009, FR-034).
  - Implementation and Flutter tests for every affected flow are in this feature. Physical-iPhone qualification covers the HTTPS named-session flows (gap 6). The edge-only paths stay physical-UNQUALIFIED and open, with the reason that protected named Borders issue no new edge enrollments: device binding, edge confirmation-method recording, and "Remove this device" edge revocation. Android stays UNQUALIFIED.

## Assumptions

- The owner's decisions of 2026-12-06 are binding (see clarify): 90-day retention, the isolation-suite split, Entra dev-tenant evidence accepted, R16–R19 accepted, and the 2.0 release held for separate approval.
- Cloud Borders use L4 (TCP passthrough) load balancers so that TLS terminates in NetClaw (G2). Provider-terminated L7 ingress is not supported and is documented as such.
- One smallest-size VM per region, up only for the test window, within the standing $25 per cloud authorization.
- Google, GitHub and Apple console changes, live MFA sign-ins and the physical-iPhone session happen in batched owner sittings.
- Keycloak runs in a container that the deterministic suite controls, and on cloud Borders for unattended live cells.

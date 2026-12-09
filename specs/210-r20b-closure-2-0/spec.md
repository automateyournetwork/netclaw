# Feature Specification: R20B — Issue #310 closure and NetClaw 2.0 release preparation

**Roadmap**: R20B (brief: `docs/roadmap/issue-310/briefs/R20-issue-310-closure.md`)
**Feature Branch**: `210-r20b-closure-2-0` (stacked on `209-r20a-audit-enterprise-gaps`, PR #396)
**Created**: 2026-12-09
**Status**: Draft
**Input**: User description: "Roadmap: R20B — Issue #310 closure and NetClaw 2.0 release preparation (follows R20A spec 209, PR #396). Cross-user isolation suite on every PR plus a recorded nightly live run; five 2.0 pillars with verified user journeys (installer, VS Code, HUD, runtimes including raw harness, docs); README traceability to evidence; a draft #310 closing comment; coordinated 2.0 release preparation up to the release gate; G12/G13 decisions; R20A carry-overs. R21, an owner-supplied security audit, comes before the actual 2.0 release."

## Context

R01–R19 built multi-user NetClaw: server-side identity, SSO, RBAC, personal memory, shared knowledge and federation. R20A (spec 209) audited that work, fixed every CRITICAL and HIGH finding and qualified the live identity × topology × authorization matrix. R20B finishes issue #310 from the user's side and gets 2.0 ready to ship:
- it proves cross-user isolation continuously, in CI, not once;
- it makes each product surface usable end to end;
- it writes the documentation an enterprise admin and a user need;
- it links every #310 requirement to evidence;
- it prepares the release artifacts.

It stops at the release gate. The order is R20B, then R21 (a security audit whose scope the owner supplies), then the 2.0 release, which needs the owner's explicit approval at that moment.

## Clarifications

### Session 2026-12-09

- Q: How should the nightly live cloud/provider run work in R20B? → A: Owner: drop it ("forget it"). There is no nightly job. The per-PR deterministic suite is the only isolation gate, and the live evidence is R20A's recorded matrix receipts (spec 209 `matrix.md`). This replaces the earlier PR-vs-nightly split.
- Default (recorded, not asked): supported 1.x upgrade sources are the 1.x installs that the spec-153 installer produced (installer source 1.12.x and later). Older installs are refused with a pointer to upgrade to 1.12 first. Reason: the spec-153 installer is the first with a machine-readable install record to migrate from.
- Default: the HUD admin screens reuse the existing server-side admin operations (accounts, links, grants, audit, retention, break-glass). No new authority path is added. Reason: R15–R20A authorization is already audited; screens are presentation.
- Default: the coordinated 2.0 version is 2.0.0 for the VS Code extension, HUD and Border/installer, and 2.0.0+<next build> for Mobile. Reason: one number tells users which clients match a 2.0 Border.
- Default: the raw-harness verification uses Claude Code with a representative stdio MCP (pyATS or a fixture MCP) and one skill. Codex is covered by documentation only. Reason: Claude Code is available here; the harness contract is the same.
- Q (owner, 2026-12-09): Should R17 named member execution be a per-installation opt-in or on by default in 2.0? → A: **On by default.** The protected launcher resolves `NETCLAW_R17_NAMED_EXECUTION` for each installation. An absent value means on, for members and for Borders whose profile allows named access. `0` is the per-installation off-switch, and an explicit `1` on an ineligible profile is still refused. This replaces the earlier agent default (opt-in).
- Q (owner, 2026-12-09): 1.x clients cannot sign in to a multi-user Border and show no upgrade hint. Add a check? → A: **Yes: check, with an option to upgrade.** The Border advertises `netclaw: {version, minimumClient}` in `/api/runtime`. 2.0 VS Code and Mobile clients older than `minimumClient` stop with an "update" message and an **Update NetClaw** action; the store links are fixed in the client, never Border-supplied. A 2.0 client on a 1.x Border connects with an upgrade notice. Released 1.x clients cannot be changed.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Cross-user isolation is proven on every change (Priority: P1)

A maintainer opens a pull request. Before the change can merge, an automated isolation suite shows that one user cannot see, use or affect another user's data, sessions, tools or authority. Every security consideration in issue #310 is covered. Live-provider and cloud evidence comes from R20A's recorded matrix, not from a scheduled job.

**Why this priority**: Isolation is the core promise of multi-user NetClaw and the issue's central security ask. Without continuous proof, every later change could silently break it.

**Independent Test**: Introduce a deliberate cross-user leak in a branch, for example a memory query that ignores the user. The PR suite must fail and name the consideration that was violated. Remove the leak and the suite passes.

**Acceptance Scenarios**:

1. **Given** a pull request, **When** CI runs, **Then** the deterministic isolation suite runs on a standalone Border and on a loopback HA group. It uses every supported provider through protocol fakes plus a containerized Keycloak, finishes without any cloud credential, and blocks merge on failure.
2. **Given** the suite, **When** its report is read, **Then** every #310 security consideration maps to at least one named test:
   - endpoint and WebSocket authorization;
   - cross-user memory and knowledge retrieval;
   - temporary files and terminals;
   - credentials and tokens;
   - unauthorized MCP execution;
   - indirect access through agent tools;
   - retention and deletion;
   - concurrent use;
   - delegation carrying user authority;
   - Border access never implying administrator;
   - SSO session lifecycle.
3. **Given** the suite's report, **When** a consideration also has live evidence, **Then** the report links the R20A matrix receipt for it.

---

### User Story 2 - An admin installs or upgrades NetClaw 2.0 with one guided tool (Priority: P1)

An administrator runs the setup tool. It guides them through the role (Border or member), turning on multi-user, adding an SSO provider (with that provider's registration steps, the exact callback address and where to put the secret or certificate), creating the first administrator, setting retention and enabling the security layer. An existing 1.x installation upgrades with its conversations, memory, knowledge and audit retained, and the upgrade can be rolled back.

**Why this priority**: Every enterprise deployment starts here. A multi-user feature that cannot be installed and upgraded safely is not shippable.

**Independent Test**: On a clean machine, run the fresh install path to a working signed-in administrator. On a machine running a supported 1.x install with history, run the upgrade, confirm the history is intact, then roll back and confirm 1.x works again.

**Acceptance Scenarios**:

1. **Given** a clean supported host, **When** the admin completes the guided setup, **Then** a Border runs with multi-user on, the first administrator can sign in, and the chosen SSO provider is configured with the callback address the tool displayed.
2. **Given** a supported 1.x install with conversations, memory and audit, **When** it is upgraded, **Then** that data is still present and readable after the upgrade, and the 90-day retention defaults apply going forward.
3. **Given** an upgraded host, **When** the admin runs the rollback, **Then** the 1.x install starts and its pre-upgrade data is intact.
4. **Given** each supported provider, **When** the admin picks it, **Then** the tool shows that provider's registration steps and callback address, and accepts the secret or certificate without echoing it.

---

### User Story 3 - Users see who they are and what is theirs in every client (Priority: P1)

A user signs in on the HUD, in VS Code or on Mobile, locally or through SSO. Every client shows who is signed in and with which role, labels personal and shared information clearly, and offers only the actions the user's role allows. Identity and session handling are the same across Chat, Canvas and terminals.

**Why this priority**: This is the issue's UX requirement. Without it, users can't tell personal from shared data, or see why an action is missing.

**Independent Test**: Sign in as a Viewer and as an Operator in each client. Compare the identity shown, the personal and shared labels, and the actions offered. The Viewer never sees an action they cannot perform.

**Acceptance Scenarios**:

1. **Given** a signed-in user in the HUD, **When** they move between Chat, Canvas and a terminal, **Then** the same user and role are shown, personal and shared items are labelled, and only permitted actions appear.
2. **Given** VS Code in an actual extension host, **When** the user signs in locally or through the SSO device flow, **Then** the current user, personal and shared views, role-aware actions, approvals, memory and knowledge all work.
3. **Given** Mobile, **When** its affected flows are assessed, **Then** each is qualified or explicitly declared with the device and platform limits (simulator vs physical, iOS vs Android).

---

### User Story 4 - An admin manages people, access and audit from the HUD (Priority: P2)

An administrator uses HUD admin screens to manage users, linked accounts, roles and grants, read the audit trail, set retention and use break-glass recovery, without editing files or using a command line.

**Why this priority**: Enterprise operations need day-2 administration without shell access. The CLI paths exist, but admins expect screens.

**Independent Test**: As an administrator, add a user, link an SSO identity, grant a role and revoke it, find each action in the audit view, change retention, and run a break-glass recovery drill. A non-administrator cannot reach any of these screens.

**Acceptance Scenarios**:

1. **Given** an administrator, **When** they grant and then revoke a role, **Then** both actions take effect and appear in the audit view with who, what and when.
2. **Given** a non-administrator, **When** they try to open an admin screen or call its operation, **Then** it is refused, and the refusal is audited.
3. **Given** a lost administrator credential, **When** break-glass recovery is run on the host under its documented controls, **Then** an administrator is restored, the recovery is audited, and the HUD recovery screen shows it.

---

### User Story 5 - NetClaw runs the same way on every supported runtime (Priority: P2)

An operator runs NetClaw with OpenClaw or Hermes as the Border or member runtime, with multi-user isolation and role enforcement on both. A single engineer can also run NetClaw skills and MCP servers directly from a coding-agent CLI with no gateway (the "raw harness"). That mode is documented as single-user and still works.

**Why this priority**: The project promises runtime neutrality and backwards compatibility. The raw harness is how many users start.

**Independent Test**: Run the isolation and role checks on an OpenClaw and on a Hermes Border and member. Separately, run a representative skill and MCP from a coding-agent CLI with no gateway.

**Acceptance Scenarios**:

1. **Given** OpenClaw and Hermes Borders, **When** the isolation and role checks run, **Then** both pass the same cases. Hermes members pass them or have a documented limit (FR-017).
2. **Given** the raw harness, **When** a user runs a NetClaw skill and an MCP server directly, **Then** they work, and the documentation states that this mode makes no multi-user claim.

---

### User Story 6 - Admins and users have a guide they can follow (Priority: P2)

A reader starts at the README, which explains what NetClaw 2.0 is, the deployment shapes and the enterprise features. From there:
- an **Admin guide** covers providers, roles, grants, approvals, audit, retention, break-glass, HA, upgrade, recovery and limits;
- a **User guide** covers signing in, conversations, memory, knowledge and approvals for each client;
- the Mobile notes state platform limits.

**Why this priority**: Enterprise adoption depends on documentation. The current docs are spread across specs.

**Independent Test**: A reader who has never seen NetClaw follows only the Admin guide to configure a provider and grant a role, and only the User guide to sign in and save a memory, without consulting specs.

**Acceptance Scenarios**:

1. **Given** the README, **When** read, **Then** it explains 2.0, links both guides, and contains the #310 traceability table with every row linked to verification evidence.
2. **Given** the Admin guide, **When** followed, **Then** each listed topic has steps or a reference that matches the shipped behaviour.

---

### User Story 7 - The owner can close #310 and release 2.0 with confidence (Priority: P3)

The owner receives:
- a draft closing comment for issue #310 that answers the five maintainer questions and links evidence;
- a coordinated 2.0 release kit: version bumps for the VS Code extension, HUD, Mobile and Border/installer, a changelog, release notes, migration notes, and a client re-verification checklist run against the built artifacts.

Work stops at the release gate.

**Why this priority**: It concludes the roadmap, but depends on everything above and on R21.

**Independent Test**: The owner reads the closing comment and the release kit and finds every claim backed by a link. The built artifacts carry the 2.0 versions. Nothing was tagged, published or announced.

**Acceptance Scenarios**:

1. **Given** the draft comment, **When** read, **Then** it answers each of the five maintainer questions and links evidence, and it is not posted by the agent.
2. **Given** the release kit, **When** the re-verification checklist runs against the built artifacts, **Then** every client passes or has a recorded reason. No tag, store upload or announcement happens without the owner's explicit approval.

### Edge Cases

- **Isolation test flakes under load:** the suite must be deterministic. A timing-dependent test is fixed or bounded, not retried until it passes.
- **Upgrade from an unsupported 1.x version:** the setup tool refuses with the supported range and a pointer to the intermediate upgrade, and changes nothing.
- **Upgrade interrupted mid-way:** a rerun resumes or rolls back safely; no data loss.
- **Provider secret pasted with whitespace or in the wrong field:** it is rejected without being echoed or logged.
- **A role is revoked while a user has a Canvas or terminal open:** the next action is refused, and the surface shows the change.
- **Break-glass used when no administrator exists:** it works under the documented controls and is audited; it is never available silently.
- **Raw harness used against a multi-user Border:** the docs say this is unsupported; the harness does not present itself as a multi-user client.
- **A client version older than 2.0 connects to a 2.0 Border:** it either works within the compatibility statement or gets a clear upgrade message, never silent breakage.

## Requirements *(mandatory)*

### Functional Requirements

**Isolation suite (US1)**
- **FR-001**: Every pull request MUST run a deterministic cross-user isolation suite that blocks merge on failure and needs no cloud or live-provider credential.
- **FR-002**: The PR suite MUST cover a standalone Border and a loopback HA group, every supported identity provider through protocol fakes, and a containerized Keycloak.
- **FR-003**: Every #310 security consideration (listed in US1 scenario 2) MUST map to at least one named test, and the suite's report MUST show that mapping.
- **FR-004**: The suite's report MUST link, for each consideration that has it, the R20A live matrix receipt. No scheduled live job is in scope (owner decision 2026-12-09).
- **FR-005**: (Removed by owner decision 2026-12-09: no nightly run.)
- **FR-006**: The SSO client and device-flow tests that currently run only locally MUST run in CI (R20A carry-over).

**Installer and upgrade (US2)**
- **FR-007**: The setup tool MUST guide a fresh install through: Border or member role, multi-user on, SSO provider setup per provider (registration steps, the exact callback address, secret or certificate entry without echo), first-administrator bootstrap, retention settings (90-day defaults) and the security layer.
- **FR-008**: The setup tool MUST upgrade a supported 1.x install with conversations, memory, knowledge and audit retained, and MUST refuse unsupported versions without changing anything.
- **FR-009**: Rollback from 2.0 to the prior 1.x install MUST be rehearsed and documented, with pre-upgrade data intact.
- **FR-010**: An interrupted install or upgrade MUST be resumable or safely reversible.

**Client experience (US3, US4)**
- **FR-011**: The HUD MUST show the signed-in user and role, label personal and shared items, and show only permitted actions, consistently across Chat, Canvas and terminals.
- **FR-012**: The HUD MUST provide administrator screens for users, linked accounts, roles and grants, audit and retention, plus a break-glass recovery screen showing recovery status and instructions. Recovery actions (opening recovery, restoring an administrator) stay on the host command line by design, because the browser may be the compromised factor. Every operation MUST be refused and audited for non-administrators.
- **FR-013**: The VS Code extension MUST provide local and SSO device-flow sign-in, current user, personal and shared views, role-aware actions, approvals, memory and knowledge, verified in an actual extension host (G12).
- **FR-014**: Mobile MUST have an explicit impact decision for each affected flow (G13): qualified on a device, qualified on a simulator, or declared, with the platform limits stated.
- **FR-015**: The legacy local-HUD switch kept in R20A for transition MUST be removed, with a migration note (R20A carry-over).
- **FR-016**: Mobile "Remove this device" MUST also delete the device identity key from the platform keystore (iOS Keychain/Secure Enclave, Android Keystore), completing R20A client-audit finding CLI-04.

**Runtimes (US5)**
- **FR-017**: OpenClaw and Hermes as a multi-user Border MUST pass the same isolation and role-enforcement cases. Hermes as a multi-user member MUST either pass the same cases or end with a documented 2.0 limit backed by evidence (the bounded attempt and the reason), stated in the Admin guide.
- **FR-018**: The raw harness (NetClaw skills and MCP servers used directly from a coding-agent CLI with no gateway) MUST keep working, and MUST be documented as single-user mode with no multi-user claim (G8).

**Documentation and traceability (US6)**
- **FR-019**: The README MUST be rewritten for 2.0: what NetClaw is, the deployment shapes, the enterprise features, links to the guides.
- **FR-020**: An Admin guide MUST cover providers, roles, grants, approvals, audit, retention, break-glass, HA, upgrade, recovery and limits.
- **FR-021**: A User guide MUST cover sign-in, conversations, memory, knowledge and approvals for each client.
- **FR-022**: The Mobile notes MUST state the platform limits: simulator vs physical device, iOS vs Android (Android declared UNQUALIFIED unless a device is offered).
- **FR-023**: Every row of the #310 traceability table MUST link to verification evidence.

**Closure and release (US7)**
- **FR-024**: A draft #310 closing comment MUST answer the five maintainer questions with evidence links. The owner posts it on the closed issue; the agent does not.
- **FR-025**: Release preparation MUST include coordinated 2.0 version bumps for the VS Code extension, HUD, Mobile and Border/installer, a changelog, release notes, migration notes, and a client re-verification checklist run against the built artifacts.
- **FR-026**: Work MUST stop at the release gate. No tag, marketplace or store upload, release push or announcement without the owner's explicit approval at that moment. R21 precedes the release.
- **FR-027**: A 2.0 blog post MUST be drafted and not published (Constitution XVII).

**R20A carry-overs (engineering hygiene)**
- **FR-028**: Team-knowledge scope storage MUST be deduplicated (R20A T038 "not done").
- **FR-029**: The cloud lab tooling MUST separate listen and advertise addresses, removing the need for address rewriting on NAT'd clouds.
- **FR-030**: The cloud lab bundle MUST provision a workspace runtime and, optionally, team knowledge, so the live user journeys can run without hand setup.

### Key Entities

- **Isolation case**: a named test bound to one or more #310 security considerations; result pass, fail or UNQUALIFIED with a reason.
- **Installation profile**: role, multi-user state, providers, retention policy, security layer, version, and an upgrade checkpoint for resume and rollback.
- **Release kit**: per-client version, changelog, release notes, migration notes, re-verification results.
- **Traceability row**: a #310 requirement, the brief that delivered it, and links to evidence.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the #310 security considerations map to at least one isolation test that runs on every pull request. A deliberately introduced cross-user leak is caught by the PR suite in each consideration's category.
- **SC-002**: The PR isolation suite completes without any cloud or provider credential, and gives the same result on three consecutive runs.
- **SC-003**: Every #310 consideration in the suite report shows either a linked R20A live receipt or an explicit FIXTURE-ONLY label; none is described as live without a receipt.
- **SC-004**: A fresh install reaches a signed-in administrator with an SSO provider configured in under 30 minutes, following only the setup tool and the Admin guide.
- **SC-005**: An upgrade from each supported 1.x version keeps 100% of conversations, memory, knowledge and audit records, and a rehearsed rollback restores a working 1.x install.
- **SC-006**: In each client, a Viewer is offered 0 actions they are not permitted to perform, and the current user and role are visible on every primary screen.
- **SC-007**: OpenClaw and Hermes deployments pass the identical isolation and role case list. The raw harness runs a representative skill and MCP server successfully.
- **SC-008**: 100% of the #310 traceability rows link to evidence. Every Admin and User guide topic listed in FR-020 and FR-021 exists.
- **SC-009**: The release kit's re-verification checklist passes against the built 2.0 artifacts for every client, or records a reason. Zero tags, uploads or announcements happen before owner approval.

## Assumptions

- **Owner decisions already made, carried as given:**
  - 90-day retention defaults;
  - every PR runs the deterministic suite (the nightly live run was dropped by the owner on 2026-12-09);
  - the Entra dev-tenant evidence is accepted;
  - the release needs separate explicit owner approval.
- **Supported 1.x upgrade range:** installs made by the spec-153 installer (source 1.12.x and later); older installs are refused with a pointer to 1.12 (see Clarifications).
- **No cloud spend is planned in R20B.** Live evidence is R20A's. Any new cloud run would need a new owner authorization.
- **Hermes** is the supported second runtime. No other runtime is in scope.
- **Android** stays declared UNQUALIFIED unless the owner offers a device.
- **Physical-device evidence** for Mobile carries over from R20A T065 where unchanged. A newly affected flow is qualified on a simulator, or declared.
- **R21's scope** is supplied by the owner later. R20B does not presume its findings, and the release follows R21.
- **The R20A PR (#396)** is reviewed and merged by the owner. R20B is stacked on it and is rebased or merged forward when it lands.

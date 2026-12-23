# Feature Specification: NetClaw Edge Border on a Catalyst 9300

**Feature Branch**: `9000-edge-border-c9300`
**Created**: 2026-12-23
**Status**: Draft
**Input**: User description: "Bring NetClaw right to the edge device. Run a NetClaw Border on a real Cisco Catalyst 9300 (C9300-48T, IOS-XE 26.02.01) using Application Hosting, with Guest Shell for on-box access. It must work in two directions: (1) always on and always listening to the device's syslog, key MIBs and telemetry; (2) an operator can browse to an exposed IP and port on the device to reach the NetClaw HUD, signing in with the device's own accounts (or TACACS+/RADIUS when configured), and perform create, read, update and delete activity on the real device from NetClaw. Later, federate with another NetClaw."

## Clarifications

### Session 2026-12-23

- Q: Which network path should the hosted Border use? → A: The management network (Gi0/0, management VRF) through the switch's application-hosting management attachment, with no data-plane changes and no AppGigabitEthernet use in the first release. The Border is reachable on its own address in the management network (the operator's "exposed IP and port"); switch-level port forwarding is used only if the platform is shown to support it on that interface (Cisco's guide documents it for neither). A dedicated VLAN with its own address is a possible later alternative.
- Q: Is TACACS+ or RADIUS configured on the lab switch? → A: No. A read-only check of the device shows `aaa authentication login default local` and `aaa authorization exec default local`, with no TACACS+ or RADIUS servers. Local accounts are therefore the only sign-in source verified in the first release; the server-backed path is specified but verified only if a server becomes available.
- Q: How do device privilege levels map to NetClaw permissions? → A: Privilege 15 may propose and approve changes (the approver may be the proposer); privilege 1–14 is read-only; privilege 0 is refused.
- Q: Who configures the switch to send events to the Border? → A: The installer applies the feeder settings (logging target, SNMP trap target, telemetry subscriptions) automatically as part of install. Because this is the operator's explicit choice, it replaces per-change approval for these settings only; the pre-change configuration snapshot, the install manifest and the removal procedure still apply.
- Q: How long are device events retained on the Border? → A: 24 hours. Older events are removed; if storage fills sooner, the oldest low-severity events go first and the operator is told.
- Q: How is the HUD's encrypted-connection certificate provided? → A: (Revised by the operator.) A real, publicly trusted certificate for the hostname `netclawoncatalyst.automateyournetwork.com`, obtained through NetClaw's existing automated certificate flow (DNS-based domain validation, so the switch needs no inbound internet access). A self-signed certificate is only a labelled fallback if issuance fails.
- Q: What does the first-release Border include? → A: A minimal Border: the federation-capable Border daemon, the listeners (syslog, SNMP traps, telemetry), device CRUD tools, the HUD and audit. No AI model runs on the switch; reasoning uses the hosted model `claude-sonnet-5-5`.
- Q: Does the HUD need to be reachable from the internet? → A: No. Reaching it over the lab VPN on the switch's private management address is sufficient.
- Q: Should the edge Border include a Risk with an on-box pyATS member for testing? → A: Yes. The Border forms a Risk (a Border plus Members) whose first Member is pyATS, used for on-box parsing, learning and testing of the host switch. It is started on demand and never allowed to starve the Border or the switch.
- Q: Which credentials does the Border use? → A: Whatever the operator places in the private environment file (`C9K_USERNAME`/`C9K_PASSWORD`). Credentials given in conversation are never written to the repository.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A Border lives on the switch and stays healthy (Priority: P1)

An operator installs a NetClaw Border onto the switch itself, using the switch's own application-hosting capability. After install it starts automatically, survives a switch reload, reports its own health, and stays inside the compute budget the switch grants to hosted applications.

**Why this priority**: Nothing else is possible until a Border runs on the device. This is the MVP: a NetClaw presence physically on the edge device, visibly alive.

**Independent Test**: Install the Border on the switch, confirm it reports running, reload the switch, and confirm the Border returns to running without operator action while staying within its CPU and memory allowance.

**Acceptance Scenarios**:

1. **Given** a switch with application hosting enabled and the packaged Border available, **When** the operator runs the install, **Then** the Border reaches the running state and reports a healthy status to the operator.
2. **Given** a running Border, **When** the switch reloads, **Then** the Border starts again on its own and resumes service without manual steps.
3. **Given** a running Border under sustained load, **When** resource use is measured on the switch, **Then** it stays within its granted CPU and memory limits and the switch's own control plane is not starved.
4. **Given** the package is rebuilt or upgraded, **When** the operator deploys the new version, **Then** the previous version is replaced cleanly and the device configuration outside the application is unchanged except for what the install documents.

---

### User Story 2 - Always-on listening to the device's own signals (Priority: P1)

The Border continuously receives the switch's syslog messages, SNMP traps and selected key MIB values, and streamed model-driven telemetry. NetClaw can answer "what has this switch been saying?" and can react to events (interface flaps, authentication failures, configuration changes) without anyone polling.

**Why this priority**: This is the first of the two directions the feature exists for. An edge agent that cannot hear its host adds little over a remote NetClaw.

**Independent Test**: Cause a harmless event on the switch (for example, a configuration-mode entry/exit and an interface description change) and confirm each appears in NetClaw's event view within seconds, with the correct severity and timestamp, while telemetry and trap feeds are also arriving.

**Acceptance Scenarios**:

1. **Given** the switch is pointed at the Border for logging, **When** a log message is generated on the switch, **Then** it is searchable in NetClaw within 10 seconds.
2. **Given** a telemetry subscription for interface counters and CPU/memory, **When** the subscription is active, **Then** NetClaw shows fresh values at the configured interval and flags a gap if samples stop.
3. **Given** the switch emits an SNMP trap for a link state change, **When** the trap arrives, **Then** NetClaw records it as an event linked to the affected interface.
4. **Given** the Border was restarted, **When** it comes back, **Then** listening resumes automatically and the operator can see how long the gap in events was.
5. **Given** a flood of messages beyond what the Border can process, **When** the limit is reached, **Then** the Border sheds low-severity messages first, never drops critical ones, and records that shedding occurred.

---

### User Story 3 - Reach the NetClaw HUD on the device and sign in with device accounts (Priority: P1)

An operator browses to the switch's own address on an exposed port and reaches the NetClaw HUD running on the switch. They sign in with the switch's local username and password; if the switch is configured for TACACS+ or RADIUS, those servers decide instead. No separate NetClaw user database is needed for this deployment.

**Why this priority**: This is the second direction the feature exists for, and the sign-in model is a security boundary that must be right from the first release.

**Independent Test**: From a workstation on the management network, open the exposed address, sign in with a valid device account, and confirm access; then try an invalid password and a disabled account and confirm both are refused and logged.

**Acceptance Scenarios**:

1. **Given** the HUD port is exposed, **When** an operator opens it in a browser, **Then** they are shown a secure sign-in page and no device data before authentication.
2. **Given** a valid device account, **When** the operator signs in, **Then** access is granted at a level matching that account's privilege on the device.
3. **Given** an invalid or locked account, **When** sign-in is attempted, **Then** access is refused with a generic message and the attempt is logged with source address.
4. **Given** the switch is configured to authenticate management logins through TACACS+ or RADIUS, **When** an operator signs in, **Then** the same server decides the outcome, and a server outage falls back only in the way the switch's own login policy allows.
5. **Given** repeated failed sign-ins from one source, **When** the threshold is exceeded, **Then** further attempts are temporarily blocked.
6. **Given** a signed-in session is idle, **When** the idle limit passes, **Then** the session ends and re-authentication is required.

---

### User Story 4 - Create, read, update and delete on the real device, safely (Priority: P2)

A signed-in operator uses NetClaw to inspect the switch's state and make real changes: read operational and configuration data, create or modify settings (for example an interface description or VLAN), and remove them. Every change is proposed first, approved by a person, recorded in the audit trail, and reversible by returning to the configuration saved before the change.

**Why this priority**: This is the payoff of putting NetClaw on the device, but it depends on Stories 1 and 3 and carries the most risk, so it follows them.

**Independent Test**: Propose a change (create a VLAN), approve it, confirm it is on the switch, then delete it and confirm it is gone, verifying the audit trail shows who approved each step and that the pre-change state is restorable.

**Acceptance Scenarios**:

1. **Given** a signed-in operator, **When** they ask for the current state of an interface or the running configuration, **Then** NetClaw returns accurate live data from the device.
2. **Given** a requested change, **When** it is proposed, **Then** NetClaw shows the exact intended difference and waits for explicit approval before touching the device.
3. **Given** an approved change, **When** it is applied, **Then** a pre-change configuration snapshot is saved, the change is applied, and the result is verified against the intent.
4. **Given** a change that fails verification or locks out management access, **When** the failure is detected, **Then** NetClaw automatically restores the pre-change snapshot.
5. **Given** any create, update or delete, **When** it completes or is refused, **Then** an audit record exists naming the operator, the authenticated identity, the change and the outcome.
6. **Given** an operator whose device privilege is read-only, **When** they request a change, **Then** it is refused.
7. **Given** a change to a protected setting (the Border's own management path, credentials, or application-hosting configuration), **When** it is requested, **Then** it is blocked unless a separate elevated approval is given.

---

### User Story 5 - On-box shell access for actions the network interface cannot do (Priority: P3)

For tasks that are easiest or only possible from inside the switch (running on-box commands, collecting files, local diagnostics), NetClaw can use the switch's Guest Shell environment under the same approval and audit rules.

**Why this priority**: Valuable but not required for the first working edge Border; the network-based path already covers most CRUD.

**Independent Test**: Request an on-box read-only command through NetClaw and confirm output is returned and audited; request a configuration command and confirm it requires approval.

**Acceptance Scenarios**:

1. **Given** Guest Shell is enabled, **When** NetClaw runs a read-only on-box command, **Then** the output is returned and the action is audited.
2. **Given** a configuration command via Guest Shell, **When** it is requested, **Then** it follows the same propose, approve, snapshot, verify, rollback sequence as Story 4.
3. **Given** Guest Shell is disabled or unavailable, **When** NetClaw needs it, **Then** it falls back to the network path or reports clearly that the action cannot be performed.

---

### User Story 6 - On-box testing with a pyATS Member in the Border's Risk (Priority: P3)

The edge Border forms a Risk whose first Member is pyATS. An operator asks NetClaw to learn, parse or test the host switch (for example, capture interface and routing state before and after a change, or run a health check) and the work runs on the switch itself, routed by the Border to the pyATS Member.

**Why this priority**: On-box testing makes Story 4's verify step stronger and proves the Risk pattern at the edge, but the Border is valuable without it.

**Independent Test**: Ask for a before-and-after state capture around a harmless change and confirm both snapshots are produced on the switch, compared, and audited, while the Border keeps listening and the switch's control plane stays healthy.

**Acceptance Scenarios**:

1. **Given** the Risk is formed, **When** the operator requests a state capture of the host switch, **Then** the Border routes it to the pyATS Member and returns structured results.
2. **Given** an approved change, **When** the change is verified, **Then** the pyATS Member's before and after captures are used as the evidence of success or failure.
3. **Given** the pyATS Member is idle, **When** resource use is measured, **Then** it consumes no CPU and only its minimum memory; it starts when work arrives and stops when finished.
4. **Given** a test run would exceed the Member's resource ceiling or time limit, **When** the limit is reached, **Then** the run is stopped, reported as stopped and the Border and listeners are unaffected.

---

### User Story 7 - Federate the edge Border with another NetClaw (Priority: P4, later phase)

The edge Border can be enrolled with another NetClaw so that the two can share events and delegate tasks under the existing federation trust, consent and audit rules.

**Why this priority**: Explicitly a later phase. The first release only has to avoid design choices that prevent it.

**Independent Test**: Enroll the edge Border with a second NetClaw and confirm a peer can see only the capabilities the operator granted.

**Acceptance Scenarios**:

1. **Given** a running edge Border, **When** an operator enrolls it with a peer, **Then** the trust relationship, granted capabilities and audit trail match existing federation behavior.
2. **Given** federation is not configured, **When** the Border runs, **Then** all other stories work unchanged.

---

### Edge Cases

- The application platform on the switch is disabled, not ready, or the storage or compute allowance is insufficient: install must stop with a clear reason and leave the device unchanged.
- The switch reloads, a stack member fails, or a supervisor/active switch changes during operation.
- Clock is wrong or unsynchronized: events must still be stored and flagged as having uncertain time.
- The management network or the TACACS+/RADIUS server is unreachable: sign-in behavior follows the device's configured policy and must never silently open access.
- A stack member fails or the active switch changes: out of scope for this release (single switch only).
- A change cuts off the path the Border itself uses to reach or be reached on the switch: automatic restoration must still work.
- Event volume spikes (a flapping link, a log storm) against a small compute allowance.
- Storage fills with events: oldest low-priority data is trimmed first and the operator is told.
- Device credentials are rotated: the Border must pick up the change without a redeploy and must never write credentials into logs, the audit trail, or version control.
- The switch is a shared or reserved lab device that gets reset: reinstall must be repeatable from scratch.
- Two operators try to change the device at the same time, or another operator or NetClaw session disables IOx, stops the application or edits the feeder settings while the Border is installed.
- The switch cannot reach the internet (no DNS or blocked egress): certificate renewal and model reasoning are unavailable, the current certificate stays in use until expiry, and the operator is warned well before it expires.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST run as an application hosted on the Catalyst 9300 using the switch's built-in application-hosting facility, with the install, upgrade, start, stop and removal steps scripted and repeatable.
- **FR-002**: The Border MUST start automatically after a switch reload and report its health and version to the operator.
- **FR-003**: The Border MUST operate within a declared resource budget (CPU, memory, storage) and MUST refuse to install if the switch cannot provide it.
- **FR-004**: The Border MUST receive and retain the switch's syslog messages for 24 hours and make them searchable by time, severity and text. Longer-term archival is out of scope (see Assumptions).
- **FR-005**: The Border MUST receive SNMP traps and poll or receive a documented set of key MIB values (at minimum interface state and counters, CPU, memory, temperature and power; the MIB values arrive through the telemetry subscriptions and the set is listed in the subscription file).
- **FR-006**: The Border MUST accept streamed model-driven telemetry for a documented default set of subscriptions and detect and report gaps in streams.
- **FR-007**: Incoming events MUST be normalized into one event record carrying source, time, severity, category and, where applicable, the affected interface or component.
- **FR-008**: Under overload the Border MUST shed lowest-severity events first, MUST NOT drop critical events while capacity remains, and MUST record that shedding occurred.
- **FR-009**: The NetClaw HUD MUST be reachable on an exposed address and port of the switch over an encrypted connection using a publicly trusted certificate for `netclawoncatalyst.automateyournetwork.com`, MUST show nothing about the device before authentication, MUST renew the certificate automatically through a scheduled job and MUST warn the operator well before expiry if renewal has not succeeded, and MAY fall back to a clearly labelled self-signed certificate (with its fingerprint shown) only if issuance fails.
- **FR-010**: Authentication MUST use the device's own accounts: local accounts by default, and TACACS+ or RADIUS when the switch is configured to use them. A separate NetClaw user store MUST NOT be required for this deployment.
- **FR-011**: A signed-in user's NetClaw permissions MUST be derived from their privilege on the device and MUST NOT exceed it: privilege 15 may propose and approve changes, privilege 1–14 is read-only, and privilege 0 is refused.
- **FR-012**: The system MUST rate-limit and log failed sign-ins and end idle sessions after a configurable period.
- **FR-013**: Operators MUST be able to read live operational and configuration state from the device through NetClaw.
- **FR-014**: Operators MUST be able to create, update and delete device configuration through NetClaw, each change shown as an exact difference and applied only after explicit human approval.
- **FR-015**: Before applying any change the system MUST save a restorable copy of the device configuration, verify the result afterwards, and automatically restore the copy if verification fails or management access is lost.
- **FR-016**: Every read of sensitive data and every change attempt, approved, refused or failed, MUST be written to the NetClaw audit trail with the authenticated identity, the approver, and the outcome.
- **FR-017**: Changes to protected settings (the Border's own application-hosting configuration, its management path, and authentication settings) MUST require a separate elevated approval.
- **FR-018**: NetClaw MUST be able to run on-box commands through the switch's Guest Shell under the same approval, audit and rollback rules, and MUST degrade gracefully when Guest Shell is unavailable.
- **FR-019**: Device credentials MUST come from the operator's private environment configuration, MUST NOT be committed to version control, and MUST NOT appear in logs, audit records, error messages or the packaged application.
- **FR-020**: The installer MUST automatically apply only the feeder settings the operator chose to automate (logging target, SNMP trap target, telemetry subscriptions) and MUST NOT make any other unrequested configuration change to the switch. Before applying, it MUST save a configuration snapshot; every change it makes MUST be listed in a manifest the operator can review, and a documented removal procedure MUST undo them.
- **FR-021**: The design MUST NOT prevent later enrollment of the edge Border with another NetClaw under the existing federation rules.
- **FR-022**: Concurrent change requests against the same device MUST be serialized so that only one change is in flight at a time.
- **FR-023**: The Border MUST NOT run an AI model on the switch; all model reasoning MUST use the hosted `claude-sonnet-5-5` model, with the API key supplied from the operator's private environment file and never packaged or logged. If the model is unreachable, listening, the HUD sign-in, event search and the direct device read tools MUST continue to work.
- **FR-024**: The Border MUST form a Risk with a pyATS Member that can capture and compare the host switch's state and run health checks on the switch; the Member MUST start only on demand, run one job at a time under a CPU, memory and time ceiling, and be stoppable without affecting the Border or the listeners.
- **FR-025**: Because the switch may be used by other operators or other NetClaw sessions, the Border MUST check the switch's state before acting (never assume IOx, the application or its configuration is as last left), MUST take an exclusive configuration lock while it applies a change, and MUST report, not override, a conflicting change made by someone else (for example IOx being disabled while the Border is installed or running).
- **FR-026**: The Border MUST run in an explicit mode, `lab` or `production`. Device writes are permitted only in `lab` mode; in `production` mode writes MUST fail closed until a change-request approval hook is configured, and every write MUST still be audited.
- **FR-027**: Every operator session and every installer run MUST end with an audit summary record committed to the audit trail (counts of reads, proposals, approvals, applies, rollbacks and refusals).
- **FR-028**: The Border MUST pick up rotated device credentials without redeployment, and MUST refuse to install when the preflight shows the switch cannot grant the declared resource budget.

### Key Entities

- **Edge Border**: the NetClaw instance running on the switch; has an identity, version, health state and resource budget.
- **Device Event**: a normalized record of a syslog message, trap, MIB sample or telemetry sample, with source, time, severity, category and affected component.
- **Listening Feed**: a configured source of events (log, trap, MIB set, telemetry subscription) with status and last-received time.
- **Operator Session**: an authenticated HUD session tied to a device account, its privilege level and its authentication source (local, TACACS+ or RADIUS).
- **Change Proposal**: a requested create, update or delete with its exact difference, its approval status and its outcome.
- **Configuration Snapshot**: the saved pre-change device configuration used for verification and restoration.
- **Audit Record**: the immutable entry describing who did what, with whose approval, and what happened.
- **Install Manifest**: the explicit list of device configuration the installation adds and the steps that remove it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator can go from a prepared switch to a running, healthy Border in under 30 minutes using the documented procedure, and can repeat it from scratch on a reset device.
- **SC-002**: After a switch reload, the Border is serving again with no manual steps within 10 minutes of the switch becoming reachable.
- **SC-003**: 95% of device log messages are searchable in NetClaw within 10 seconds of being generated, and 100% of critical-severity messages arrive while the Border is within its resource budget.
- **SC-004**: Telemetry and trap feeds show fresh data, and a stalled feed is flagged to the operator within two sampling intervals.
- **SC-005**: Under sustained load the Border stays within its resource allowance and the switch's own control-plane health indicators do not degrade because of it.
- **SC-006**: An operator can reach the HUD and sign in with a valid device account in under 1 minute, and 100% of invalid sign-in attempts are refused and logged.
- **SC-007**: A full create, verify, delete cycle on the real switch completes in under 5 minutes, with 100% of changes preceded by an explicit approval and followed by an audit record.
- **SC-008**: In deliberately induced failure tests (a bad change, a change that severs management access), the previous configuration is restored automatically in every case and management access is regained within 5 minutes.
- **SC-009**: A review of the repository, logs, audit trail and packaged application finds zero device credentials.
- **SC-010**: Removing the Border using the documented procedure returns the switch to its pre-install configuration, as shown by a configuration comparison that differs only in items the manifest lists as intentionally retained.

## Assumptions

- The target is the lab switch at 10.10.20.181 (C9300-48T, IOS-XE 26.02.01). It has a 120 GB SSD, about 9.4 GB free on internal flash, and application hosting already enabled by adding the `iox` configuration (the only change made to the device so far).
- Hosted applications are limited to about 25% CPU, and about 3.7 GB of memory was free at assessment time. The Border is therefore a deliberately lean subset of NetClaw, not the full workstation installation.
- The hostname `netclawoncatalyst.automateyournetwork.com` must resolve, for operators, to the switch management address (10.10.20.181 is private; operators reach the HUD over the lab VPN using that private address, and the public DNS name simply points at it). Creating that DNS record and issuing the certificate are external changes to the operator's DNS provider and are done only at implementation time with the operator's go-ahead.
- Whether the switch's management network can reach the hosted model service and certificate-issuance endpoints is **unverified**. A read-only check on 2026-12-23 found a default route in the management network but no DNS server configured and no replies to a test ping. If outbound access is blocked, the plan must provide an approved path (for example, a DNS server and an egress proxy or relay through the operator's own NetClaw); the listening, sign-in, search and direct device tools must work either way (FR-023).
- The device's local accounts are the default sign-in source. Whether TACACS+ or RADIUS is configured on this switch is not yet known; the local path is the first-release baseline and the server-backed path is verified wherever a server is available.
- Operators reach the switch over its management network; the exposed HUD address is a management address, not a user-facing one. The Border attaches to that same management network (see Clarifications) and makes no data-plane changes.
- The switch is a shared lab device that may be reset and that other NetClaw sessions also use (observed on 2026-12-23: another session on the same workstation stopped an existing hosted application, used and disabled Guest Shell, and removed the `iox` setting added earlier). Installation is idempotent and repeatable, always begins by reading the device's current state, and coordinates with other sessions before changing it. The pre-existing hosted application `opera_xe` belongs to the lab and is never touched by this feature.
- Existing NetClaw approval, audit (GAIT), rollback and federation capabilities are reused rather than redesigned.
- Credentials are supplied through the operator's private environment file and are rotated by the operator; this spec does not provide a vault.
- Out of scope for the first release: multi-device or stack-wide orchestration from a single Border, high-availability Borders, long-term event archival off the device, and the federation work in Story 7 beyond keeping the design compatible with it.
- The user's prior certainty about this device being real means live testing is expected, but every change to it is made only with the operator's approval and documented in the install manifest.

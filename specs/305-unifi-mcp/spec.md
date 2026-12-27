# Feature Specification: UniFi Network integration (rustunifimcp)

**Feature Branch**: `305-unifi-mcp`
**Created**: 2026-12-23
**Status**: Implemented. **Release**: 2.20.0 (prepared; tag after the owner merges).
**Input**: Issue #520, item 2 (the contribution plan: Proxmox first, then UniFi). Add the external, MIT-licensed `rustunifimcp` server as an optional integration that is off by default. It reuses the external-binary install pattern that spec 286 established for `rustproxmoxmcp`, and it closes the "UniFi controller" deferral in `specs/097-open-territory-triage/TRIAGE.md` ("unblocks when a UniFi controller with at least one adopted device is reachable") and in `docs/COVERAGE-ROADMAP.md` ("cheapest deferrals").

This spec is modelled on [spec 286](../286-proxmox-mcp/spec.md). Where a decision is carried over unchanged, this spec says so and does not re-argue it. Where the UniFi server's facts force a different answer, [research.md](research.md) records the change and the reason.

## Clarifications

### Session 2026-12-23 (Draft, carried from spec 286)

- Q: Which write scope belongs in this spec? → A: Reads plus governed writes (create, stage, validate and diff, apply), not read-only. (Draft, carried from spec 286)
- Q: How is the server installed? → A: From a pinned, signed release tarball through the shared helper `scripts/lib/external-binary.sh`, which needs one new pin entry and no helper change. Docker is not required. (Draft, carried from spec 286)
- Q: How is the server registered? → A: Always as a local streamable-HTTP service bound to `127.0.0.1`. NetClaw connects with an agent bearer. Whether NetClaw can write is decided by that token's tool scope, not by a second transport. (Draft, carried from spec 286)
- Q: What is the default write mode? → A: Lab mode, which waives the second approver and nothing else. In lab mode staging approves the change set as a recorded waiver (`approver: null`, `approval_waiver: "lab-mode"`), so there is no approve call. Two-person mode is an opt-in. (Draft, carried from spec 286; the owner agreed two-person defaults off for NetClaw.)
- Q: What does two-person mode require of the host? → A: OS-level separation: a system unit under a dedicated `unifimcp` user (one-time sudo), so the agent's account cannot read or edit the token store or change-set state, replace the binary, signal the service, or read the controller API key. The operator approves with a bundled helper using their own human credential, which NetClaw never holds. (Draft, carried from spec 286)
- Q: What happens to direct-commit tools? → A: They are off by default behind one switch, `UNIFI_ALLOW_DIRECT_COMMIT`, which maps to the server's `--allow-direct-commit` and adds `unifi_client_action` to the agent token; `locate` and backup are not behind it (see the 2026-12-23 decisions). (Draft, carried from spec 286, revised)
- Q: What does migration to the system (two-person) form carry over? → A: Only the audit log. The token store and change-set state of the user unit are agent-writable, so a planted human token could approve its own plans. The system form mints a fresh agent token, starts change-set state empty, and tells the operator to restart the gateway. (Draft, carried from spec 286 follow-up T056, PR #556)
- Q: Which hosts are supported? → A: Linux x86_64 only, WSL2 x86_64 included; the installer refuses anything else before downloading. (Draft, carried from spec 286)
- Q: Which runtimes? → A: OpenClaw and Hermes, through the existing `RUNTIME_HOME` resolution; the server's files live under `<runtime-home>/unifi/`. (Draft, carried from spec 286)
- Q: Which server version is pinned? → A: v0.9.1. v0.9.0 is the first release in which lab mode waives approval at stage time (mechubsec/rustunifimcp#219); v0.9.1 also runs the approval checks at staging, so a lab-mode waiver never covers a plan apply would refuse (#227). v0.9.1 is the version to pin and the minimum for writes; its tarball sha256 is recorded in research.md D1. (Draft; the pin differs from 286 only in value.)

### Session 2026-12-23 (user decisions)

- Q: Which catalog category and order does `unifi` use? → A: `Fabric & Orchestration`, `order` 130. Meraki (21), ACI, NSO and the SD-WAN controllers are there; `Device Automation` holds device-level managers and `Labs & Simulation` lab hosts; orders are unique and sequential, so 130 is next.
- Q: Should the shared helper's cosign check also pin the workflow repository and tag ref? → A: Yes, as upstream's guide does (`--certificate-github-workflow-repository <repo>`, `--certificate-github-workflow-ref refs/tags/v<version>`), but as a separate small follow-up to spec 286's helper and tests, not part of 305. Spec 305 still needs no helper change.
- Q: Do `locate` and backup go behind the direct-commit switch? → A: No. They change no configuration and are available to the agent token whenever the component is installed. The switch gates only the seven actions upstream gates: device `restart`, `adopt`, `upgrade`, `port_action`; client `block`, `unblock`, `reconnect`. Where a tool mixes gated and ungated actions the token grants the tool and the server refuses the gated actions unless `--allow-direct-commit` is on.
- Q: What is the default of `UNIFI_ALLOW_PRIVATE_API`? → A: Unset, which derives to false in read-only and true in lab and two-person; an explicit value always wins. Read-only without it loses most resource kinds, all statistics, parts of the workflows and `locate` and backup (research D11).
- Q: What is the approval window? → A: `UNIFI_APPROVAL_TIMEOUT_SECS` is configurable and defaults to 900 s in every mode, always passed as `--approval-timeout-secs`. In lab, where staging waives approval, the window is the stage-to-apply deadline and the maximum pre-image age; in two-person it covers review plus apply.
- Q: Factor the enable-script code now? → A: No. Copy spec 286's shape now and factor the shared code out when the third external server arrives.
- Q: What about the three live checks (audit log under a fresh HMAC key, user-unit sandbox directives, loopback HTTP without `--allow-insecure-bind`)? → A: Not decisions. They stay as LIVE verification tasks T041, T042 and T043.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See the controller and what is on the network (Priority: P1)

A network engineer asks NetClaw which devices and clients a UniFi site has, how the site is doing, what the topology is and what traffic flows look like. NetClaw answers from the live controller instead of guessing, and this closes the deferred "UniFi controller API" gap in the triage.

**Why this priority**: It is read-only, needs no change management and delivers value on its own.

**Independent Test**: Install the component on a clean host with one controller configured. Ask for status, sites, devices, clients, a site health report and the topology. Every answer comes from the server and no configuration write is possible.

**Acceptance Scenarios**:

1. **Given** the component is installed and one controller is configured, **When** the operator asks for site health and the device list, **Then** NetClaw reports what the server returns, with the controller named in every call.
2. **Given** several controllers are configured, **When** a request does not name one, **Then** NetClaw asks which controller instead of inferring it.
3. **Given** the API key is invalid, the controller is unreachable, or the controller is older than 10.5.67, **When** any UniFi question is asked, **Then** NetClaw halts and reports the failure instead of assuming state (Principle I).

---

### User Story 2 - Governed lab changes by a single operator (Priority: P2)

In a lab, the operator asks NetClaw to change a UniFi object (for example a network, a port-forward or a firewall policy). NetClaw reads the current state, records a baseline, creates and stages a change set, shows the server's diff and preview, validates, applies and verifies by re-reading. The sequence is recorded in GAIT. Lab mode is the default, so no second person is needed.

**Why this priority**: Lab changes are the most common write. It depends on Story 1.

**Independent Test**: With writes enabled in lab mode, change a harmless object on a lab controller and verify it. Confirm that an apply the controller refuses, or that ends `partial`, is reported as it is and not retried blindly.

**Acceptance Scenarios**:

1. **Given** lab mode and writes enabled, **When** NetClaw stages a change, **Then** the set comes back approved as a lab-mode waiver with no approver, and NetClaw applies it only after showing the preview.
2. **Given** UniFi has no candidate configuration and no commit, **When** NetClaw presents the preview, **Then** it states that apply writes live configuration, that a partial apply is possible and that rollback is best-effort.
3. **Given** the controller changed after the plan, **When** NetClaw applies, **Then** the server refuses the stale plan (`refused_stale`) and NetClaw re-observes instead of re-planning blindly.
4. **Given** an apply ends `partial`, `partial_rollback_failed` or `applied_unverified`, **When** verification runs, **Then** NetClaw reports the true state from a fresh read, records it in GAIT, and offers a planned rollback change set but never calls a direct tool to undo it.

---

### User Story 3 - Two-person production changes (Priority: P3)

For a production controller, the operator switches to two-person mode. NetClaw plans only after an approved ServiceNow change request. A human reviews the server's stored preview and approves it with the bundled helper and their own credential, within the approval window. NetClaw then applies and verifies.

**Why this priority**: Required for production use (Principle III); labs can adopt without it.

**Independent Test**: With a test approver credential, NetClaw stages a change, its own approval attempt is refused, the helper shows the preview and approves, and NetClaw applies and verifies.

**Acceptance Scenarios**:

1. **Given** two-person mode, **When** NetClaw stages a change, **Then** the set stays awaiting approval and NetClaw tells the operator the change set ID, the controller, the expiry and the approve command.
2. **Given** two-person mode, **When** NetClaw tries to approve, **Then** it cannot: its token holds no approve tool, and the server refuses the owner and any non-human caller.
3. **Given** a production controller with no approved change request, **When** a change is requested, **Then** NetClaw does not plan it and says which change request is needed.
4. **Given** the approver runs the helper, **When** they confirm, **Then** the helper prints the stored preview and plan digest first, approves with that digest so the approval binds to what was read, and NetClaw can then apply.
5. **Given** the approval window has passed, **When** the helper or NetClaw acts, **Then** the set is reported expired and NetClaw stages a new one.

---

### User Story 4 - Reuse the install pattern (Priority: P4)

The maintainer adding the next external binary server needs one pin entry and a short install function, not new download code. UniFi is the second user of the shared helper and proves it needs no change.

**Why this priority**: Proves spec 286's reuse claim ("UniFi and the Junos alternative use it later").

**Independent Test**: Install, upgrade and remove the UniFi component through the helper only. A tampered tarball or checksum aborts and leaves nothing behind. The helper's own tests pass unchanged.

**Acceptance Scenarios**:

1. **Given** a pinned version whose checksum and signature match, **When** the component is installed, **Then** the binary is installed and its version is recorded.
2. **Given** a mismatched checksum or signature, **When** install runs, **Then** it aborts and leaves no binary or registration.
3. **Given** the component is removed, **Then** the binary and service are removed and the operator's configuration, credentials and audit log are kept unless the operator asks for them to be deleted.

---

### User Story 5 - Opt-in direct-commit operations (Priority: P5)

An operator who wants NetClaw to restart, adopt, upgrade or power-cycle a port on a device, or block, unblock or reconnect a client, sets one flag. (Locating a device and triggering or listing backups change no configuration and need no flag.) NetClaw still observes first, still needs a change request in production, and records each call in GAIT.

**Why this priority**: Convenient, but these act on the controller immediately with no second-principal review, so they stay off unless asked for.

**Independent Test**: With the flag off the server refuses `restart` and `block`, while `locate` and a backup listing still work (with the private API on). With it on, NetClaw reconnects a disposable client and verifies it.

**Acceptance Scenarios**:

1. **Given** the flag is not set, **When** a gated action is requested, **Then** the server refuses it (`unifi_client_action` is not in the agent token at all; `unifi_device_action` is, for `locate`), and NetClaw names the flag.
2. **Given** the flag is set, **When** `unifi_device_action` or `unifi_client_action` runs, **Then** NetClaw names the target first, the server audits it with `direct_commit_allowed=true`, and NetClaw verifies the result.

### Edge Cases

- **No protected-object concept:** unlike Proxmox, UniFi has no `protected` tag, so there is nothing for lab mode to "not lift". Lab mode waives the second approver only; the limits NetClaw can apply are the token's controller scope, its site scope on the operational tools and the mode, and the docs say so plainly.
- **Several controllers:** every tool takes the controller name; NetClaw never infers it.
- **Controller TLS:** the server cannot skip certificate verification. A self-signed controller needs `UNIFI_CA_PATH` and a certificate whose names match the address used; there is no insecure option.
- **Private API off:** the default is derived from the mode: false in read-only, true in lab and two-person; an explicit `UNIFI_ALLOW_PRIVATE_API` wins. With it off the server uses only UniFi's supported Integration API: most resource kinds, all statistics, parts of the four workflows, `locate`, backups and every change set of a private-surface kind are unavailable. NetClaw reports which capability is unavailable and why instead of failing mysteriously.
- **Approval window:** a staged set expires after `UNIFI_APPROVAL_TIMEOUT_SECS` (NetClaw default 900 s, upstream's is 300 s), counted from staging; neither a lab waiver nor an approval restarts it, and an expired set cannot be applied.
- **Old server:** a binary older than 0.9.1 is refused for writes (its lab mode behaves differently); reads still work.
- **Old controller:** below UniFi Network 10.5.67 / UniFi OS Server 5.1.37, NetClaw refuses to enable writes and warns for reads.
- **Server restarts mid-apply:** NetClaw reads the change set and reports its recorded state before doing anything else.
- **Unsupported host:** the installer exits before any download and names Linux x86_64.
- **Credentials in tool output:** the server projects resources through an allowlist (WLAN passphrases, VPN secrets and RADIUS secrets never reach the model); NetClaw never echoes the controller key or any token.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST offer UniFi as one optional installer catalog component (`unifi`) that is off by default and in no curated profile unless the maintainer agrees.
- **FR-002**: The installer MUST install a pinned rustunifimcp release (>= 0.9.1) with the existing shared helper, verifying the pinned sha256, the published `.sha256` and the cosign signature, and MUST abort without partial state on any mismatch. This MUST need only a new entry in `config/external-binaries.json` and no change to `scripts/lib/external-binary.sh`.
- **FR-003**: NetClaw MUST expose the server's read tools (resources, stats, search, sites, controllers, status and the four workflows) with no configuration write path unless the operator enables writes; `locate` and backup `trigger` and `list` are always available because they change no configuration.
- **FR-004**: Governed writes MUST use only the server's change-set lifecycle. NetClaw MUST show the server's diff and stored preview, including the statement that apply is not atomic, before applying.
- **FR-005**: The default write mode MUST be lab mode. NetClaw MUST NOT pass `--allow-self-approval` when minting any token and MUST NOT grant the agent token `unifi_approve_change_set` or `unifi_add_controller` in any mode.
- **FR-006**: Two-person mode MUST be selectable. NetClaw then holds only an agent credential that can create, stage, diff, validate, apply, get and cancel but cannot approve. The approver's credential MUST NOT appear in NetClaw's environment, files or process arguments.
- **FR-007**: NetClaw MUST ship an approval helper that shows a change set's stored preview and plan digest, requires typed confirmation at a terminal, and approves with that digest as `expected_digest`.
- **FR-008**: Direct-commit tools MUST be refused unless the single flag `UNIFI_ALLOW_DIRECT_COMMIT` enables them. The flag adds `--allow-direct-commit` to the server and `unifi_client_action` to the agent token, and nothing else. It gates exactly the seven actions upstream gates (device `restart`, `adopt`, `upgrade`, `port_action`; client `block`, `unblock`, `reconnect`); `locate` and backup `trigger` and `list` are not behind it, and `unifi_device_action` and `unifi_backup_action` are in the agent token in every mode, with the server refusing the gated device actions while the flag is off.
- **FR-009**: Every UniFi write MUST follow observe, baseline, change, verify, with baseline, change set ID, preview, apply outcome and verification recorded in GAIT (Principles II, IV, VIII). A failed or partial result MUST be reported from a fresh read, and NetClaw MUST NOT undo it except through a planned rollback change set.
- **FR-010**: In two-person mode on a production controller, NetClaw MUST require an approved ServiceNow change request before staging. Lab mode follows the lab exception in Principle III and is still GAIT-logged.
- **FR-011**: All secrets (controller API key, agent bearer) MUST come from `.env` variables documented without values in `.env.example` (Principle XIII). The docs MUST describe a least-privilege controller API key and its scope.
- **FR-012**: NetClaw MUST refuse to enable writes against a server older than 0.9.1, and against a controller older than 10.5.67, and say why.
- **FR-013**: Migrating from the user unit to the system unit MUST carry over only the audit log, mint a fresh agent token in the system store, start change-set state empty, blank the controller key in `.env`, and tell the operator to restart the gateway and to mint approver tokens afterwards.
- **FR-014**: A `unifi-ops` skill MUST route UniFi questions and changes to this server, document tools by token tier, modes and variables, and state that UniFi change sets write live configuration with best-effort rollback.
- **FR-015**: All Principle XI artifacts MUST be updated in the same PR: README, SOUL.md, TOOLS.md, the skill, `.env.example`, MCP registration, catalog entry and install function, catalog coverage, the HUD node and tests. Any item that does not apply MUST be explained.
- **FR-016**: Closing the deferral: the implementation PR MUST update the UniFi row and the "unblocks when" text in `specs/097-open-territory-triage/TRIAGE.md` and the deferred counts and "cheapest deferrals" text in `docs/COVERAGE-ROADMAP.md`, recording that the controller API is now covered by this component and that it was verified live.
- **FR-017**: Docs MUST cover upgrade and removal, including copying the change-set state file before an upgrade.
- **FR-018**: The catalog entry MUST use category `Fabric & Orchestration` and `order` 130 (unique, next free).
- **FR-019**: `UNIFI_ALLOW_PRIVATE_API` MUST be unset by default and derived by `configure` (false in read-only, true in lab and two-person); an explicit value wins, an explicit false with writes enabled MUST produce a warning, and the docs MUST list what read-only loses without it.
- **FR-020**: NetClaw MUST pass `--approval-timeout-secs` in every mode, from `UNIFI_APPROVAL_TIMEOUT_SECS` with default 900, and the docs MUST state what the window means in lab and in two-person.

### Key Entities

- **Controller entry**: one UniFi Network controller by name: endpoint, default site, API key file, optional CA and the private-API flag.
- **Change set**: a planned write with an owner, a controller, a plan digest, a stored preview, an expiry and a state (draft, planned, approved or waived, applied, applied_unverified, failed, partial, partial_rollback_failed, refused_stale, cancelled).
- **Write mode**: read-only, lab or two-person, plus the separate direct-commit flag.
- **External server pin**: the existing helper's pin entry (repo, version, sha256, signature identity), reused.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a clean host an operator can go from "component selected" to a correct live answer about their controller in under 10 minutes, following only the documented steps.
- **SC-002**: 100% of tampered-tarball or checksum-mismatch install attempts abort and leave no binary or registration.
- **SC-003**: In the default configuration, 0 configuration-changing calls succeed without a change set and 0 of the seven direct-commit actions succeed; the agent token never holds `unifi_approve_change_set` or `unifi_add_controller`.
- **SC-004**: Every applied UniFi change in the verification run has a GAIT record with baseline, preview, outcome and verification.
- **SC-005**: In two-person mode the agent's own approval attempt is refused every time, and a change applies only after the helper's approval; after `migrate-system` the agent's account cannot read the token store or state.
- **SC-006**: The existing contract suites, `tests/proxmox/test_helper.py` and catalog coverage pass unchanged apart from this spec's additions.

## Assumptions

- rustunifimcp v0.9.1 is released (2026-12-23) with its tarball, `.sha256` and cosign bundle. Offline tests use synthetic tarballs.
- A separate small follow-up to spec 286's helper (pin the cosign workflow repository and tag ref) is planned. This spec neither needs nor waits for it.
- The server always runs as a local service bound to loopback; plain HTTP is allowed there and no TLS or allowed-origin flags are passed.
- Live acceptance runs on a disposable test VM with NetClaw on Hermes against a lab controller with at least one adopted device: read-only first, then a lab-mode change against a harmless object, then two-person mode. Results on other controllers are not claimed.
- rustunifimcp is MIT-licensed, community-maintained and not affiliated with Ubiquiti Inc.
- Examples in this spec set use reserved example values (`unifi.example.org`, `192.0.2.0/24`); no real hostnames, addresses, MACs, serials or site names belong in any artifact.

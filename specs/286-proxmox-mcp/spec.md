# Feature Specification: Proxmox VE integration (rustproxmoxmcp)

**Feature Branch**: `286-proxmox-mcp`
**Created**: 2026-12-20
**Status**: Draft
**Input**: Issue #520, item 1 (maintainer approval to start with Proxmox): "NetClaw has no Proxmox VE server. Lab and virtual-network work (vSRX, vMX and others running on PVE) can't see the hypervisor." Add the external, MIT-licensed `rustproxmoxmcp` server as an optional integration that is off by default. It establishes the reusable install pattern for externally maintained binary MCP servers that the maintainer asked for.

## Clarifications

### Session 2026-12-22 (during implementation)

- Q: Which server release is pinned? → A: 1.1.2. Live tests found two upstream defects, both fixed and released before the pin moved. 1.1.0 fingerprinted firewall and HA objects with Proxmox's per-request JSON key order, so every non-empty firewall or HA apply was refused (mechubsec/rustproxmoxmcp#271, 1.1.1). Up to 1.1.1 a SIGHUP did not apply new protection pins or tags (#275, 1.1.2). Writes still need ≥ 1.1.0 (FR-013), because on 1.1.0 these failures refuse a change and never apply a wrong one.
- Q: Does `configure` rely on SIGHUP when the protection settings change? → A: No. It restarts a running server whenever the `clusters.json` it renders changes, so a newly protected guest is enforced on any supported server version.
- Q: Which sandbox directives does the user unit carry? → A: Those a user manager enforces (seccomp and no-new-privileges), verified on the test VM. Mount-namespace and `IPAddress*` directives do nothing in a user manager where unprivileged user namespaces are restricted; the docs say so.
- Q: (Follow-up, 2026-12-23) What does `migrate-system` carry from the user unit? → A: Only the audit log. The token store and change-set state were writable by the agent's account in lab mode, so a token planted there with `--actor-type human` would approve the agent's own plans once two-person was on. The system form starts with a freshly minted agent token and no open change sets; approvers are minted afterwards, as section 4 of the docs already describes.
- Q: Which Proxmox privileges do writes need beyond the audit role? → A: `VM.Config.Network` on the guest for guest firewall changes, and `Sys.Modify` on `/` for cluster and node firewall and HA rules. Documented in `docs/PROXMOX.md`.

### Session 2026-12-21

- Q: Does guest protection block every direct-commit tool on a protected guest? → A: No. rust-proxmoxmcp 1.1.0 (`resolve.rs`, `tier.rs`) refuses destructive and *interrupting* operations on a protected guest; start, snapshot and backup are Low and not interrupting, so they stay available. Of the 16 direct tools, protection refuses `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources` and `create_backup` in `stop` or `suspend` mode; it allows `start_vm`, `start_container`, `create_snapshot`, `create_backup` (snapshot mode), `clone_vm`, `resize_disk` (grow; a shrink is refused outright), `create_vm`, `create_container` and `download_iso`. Guest selectors cannot express "not tagged protected", so NetClaw cannot block these per guest: operators who want them kept off production guests narrow `PROXMOX_AGENT_GUESTS`. No code change.
- Q: Does two-person separation hold if the agent's account has passwordless sudo? → A: No; `sudo` reads the approver's token and the Proxmox secret. Two-person `diagnose` fails (exit 5) when the agent's account is root, `sudo -k -n true` succeeds, or `sudo -k -n -l` lists any NOPASSWD grant (a command-scoped grant such as `cat` reads the secrets too); password-protected sudo is allowed. Lab mode is single-person and is not checked.
- Q: Which guests can lab mode write by default? → A: All of them, matching rustjunosmcp's device scope; the server's `protected` tag and protected VMIDs remain the guard and `--protectedtag` is never passed. `PROXMOX_AGENT_GUESTS` is optional and narrows the agent token; because a token has one guest selector, narrowing it also narrows guest-level reads (cluster, node and storage reads are unaffected).

### Session 2026-12-20

- Q: Which write scope belongs in this spec? → A: Reads plus governed writes (plan → approve → apply), not read-only.
- Q: How is the server installed? → A: From a pinned, signed release tarball. The installer verifies the checksum and signature before installing, and Docker is not required.
- Q: Should this spec build the reusable install pattern for external binary servers? → A: Yes, as one small shared installer helper. Proxmox uses it now, and UniFi and the Junos alternative use it later.
- Q: How is a governed write approved? → A: The default is single-operator **lab mode**, which turns off two-person approval and nothing else. Two-person mode is an opt-in. In two-person mode the operator approves with a bundled approval helper, using their own human credential, which NetClaw never holds.
- Q: What happens to direct-commit tools (start, stop, clone, create, resize, backup) that bypass change sets? → A: They are off by default. One environment flag opts in.
- Q: Which server version? → A: rustproxmoxmcp **1.1.0 or later**. In 1.0.0, lab mode overrides guest protection instead of turning off two-person approval (mechubsec/rustproxmoxmcp#267). 1.1.0 takes the family-wide lab-mode behaviour from mechubsec/mecmcp#699, and makes the protection override a separate flag that is off by default. NetClaw never enables that flag.
- Q: How is the server registered? → A: Always as a local HTTP service bound to loopback. NetClaw connects with an agent bearer credential. Whether NetClaw is read-only or can write is decided by that credential's tier scope, not by a second transport.
- Q: What does two-person mode require of the host? → A: OS-level separation. The server runs as a system service under a dedicated `proxmoxmcp` user (one-time sudo to set up), so the agent's account cannot read or edit the token store or state, replace the binary, signal the service, or read the Proxmox API secret. Read-only and lab modes run as a user service. The approval helper covers destroy/restore, firewall and HA change sets. `PROXMOX_ALLOW_DIRECT_COMMIT` is the single switch for direct-commit tools, including start and snapshot-create.
- Q: Which hosts are supported? → A: Linux x86_64 only, including WSL2 x86_64. The installer refuses other architectures and operating systems with a clear message. arm64 and macOS wait until upstream publishes those tarballs.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See the hypervisor under a virtual lab (Priority: P1)

A network engineer running vSRX, vMX or other virtual network functions on Proxmox VE asks NetClaw which guests are running, where, with what resources, snapshots and firewall rules, and whether the cluster is healthy. NetClaw answers from live Proxmox data instead of guessing.

**Why this priority**: This closes the gap stated in #520. It is read-only, needs no change management, and delivers value on its own.

**Independent Test**: Install the component on a clean host with one cluster configured. Ask for cluster status, the guest list, one guest's configuration and firewall rules, and storage. Every answer comes from the server, and no write is possible.

**Acceptance Scenarios**:

1. **Given** the Proxmox component is installed and one cluster is configured, **When** the operator asks for cluster health and the guest list, **Then** NetClaw reports quorum, nodes and guests with their node, status and tags as returned by the server.
2. **Given** a guest has migrated between nodes, **When** the operator asks about it by ID, **Then** NetClaw reports its current node without the operator naming one.
3. **Given** the configured API token is invalid or the cluster is unreachable, **When** any Proxmox question is asked, **Then** NetClaw halts and reports the failure instead of assuming state (Principle I).

---

### User Story 2 - Governed lab changes by a single operator (Priority: P2)

In a lab, the operator asks NetClaw to snapshot, roll back, restore or remove a disposable guest, or to change a guest firewall rule. NetClaw observes and records a baseline, plans the change, shows the server's preview, applies it and verifies the result. The whole sequence is recorded in GAIT. Lab mode is the default, so no second person is needed. Protected guests stay off-limits.

**Why this priority**: Lab rebuilds are the most common Proxmox write in NetClaw's audience. It depends on Story 1 and is the smallest useful write path.

**Independent Test**: Start from the default install with writes enabled. Plan and apply a snapshot rollback on a disposable guest, then verify it. Attempt the same on a guest tagged `protected` and confirm the attempt is refused.

**Acceptance Scenarios**:

1. **Given** the default lab mode and writes enabled, **When** NetClaw plans a destructive operation on an unprotected guest, **Then** the change set comes back approved as a lab-mode waiver with no approver recorded, and NetClaw can apply it after showing the preview.
2. **Given** a guest tagged `protected` (or listed as protected), **When** NetClaw plans any mutating operation on it in lab mode, **Then** the server refuses, and NetClaw reports the refusal without retrying or working around it.
3. **Given** a lab change was applied, **When** post-change verification runs, **Then** NetClaw compares the guest's observed state with the expected state and records baseline, change set ID, preview, result and verification in GAIT.
4. **Given** the guest changed between plan and apply, **When** NetClaw applies, **Then** the server refuses the stale plan, and NetClaw re-observes instead of re-planning blindly.

---

### User Story 3 - Two-person production changes (Priority: P3)

For a production cluster, the operator switches the integration to two-person mode. NetClaw plans the change only after a ServiceNow change request has been approved. A human approver reviews the server-generated preview and approves it with the bundled approval helper and their own credential. NetClaw then applies and verifies the change.

**Why this priority**: This is required for production use (Principle III), but labs can adopt the integration without it.

**Independent Test**: Start in two-person mode with a test approver credential. NetClaw plans a change. NetClaw's own attempt to approve is refused. The approval helper shows the preview and approves it. NetClaw applies and verifies.

**Acceptance Scenarios**:

1. **Given** two-person mode, **When** NetClaw plans a change, **Then** the change set stays awaiting approval, and NetClaw tells the operator the change set ID and how to approve it.
2. **Given** two-person mode, **When** NetClaw tries to approve its own change set, **Then** the server refuses it.
3. **Given** a production cluster with no approved change request, **When** the operator asks for a change, **Then** NetClaw does not plan it and explains which change request is needed.
4. **Given** the approver runs the approval helper with a change set ID, **When** they confirm, **Then** the helper displays the exact preview being approved before approving, and NetClaw can then apply it.

---

### User Story 4 - A reusable install pattern for external binary servers (Priority: P4)

A maintainer adding the next external, non-Python MCP server (UniFi or the Junos alternative) reuses one installer helper. The helper takes a pinned version and checksum, verifies the signature, installs, upgrades and removes. There is no per-server ad hoc download code.

**Why this priority**: The maintainer asked for this pattern in #520. Proxmox is its first user.

**Independent Test**: Install, upgrade to a different pinned version, and remove the Proxmox component using only the helper. Confirm that a tampered tarball or a checksum mismatch aborts the install, leaving no binary behind.

**Acceptance Scenarios**:

1. **Given** a pinned version whose checksum and signature match, **When** the component is installed, **Then** the binary is installed and its version is recorded.
2. **Given** a tarball whose checksum or signature does not match, **When** install runs, **Then** it aborts with a clear error, and no binary or registration is left behind.
3. **Given** the component is installed, **When** it is removed, **Then** the binary, service and registration are removed, and the operator's configuration and credentials are kept unless the operator asks for them to be deleted.

---

### User Story 5 - Opt-in direct-commit operations (Priority: P5)

An operator who wants NetClaw to start, stop, clone, create, resize or back up guests in one step sets a single flag to enable them. NetClaw still observes first, still requires a change request in production, and still records each call in GAIT.

**Why this priority**: These are convenient but bypass change sets, so they stay off unless the operator explicitly asks for them.

**Independent Test**: With the flag off, a stop request is refused by the server. With the flag on, NetClaw stops a disposable guest and verifies it is stopped.

**Acceptance Scenarios**:

1. **Given** the flag is not set, **When** a direct-commit operation is requested, **Then** the server refuses it, and NetClaw explains which flag enables it.
2. **Given** the flag is set and the guest is protected, **When** an interrupting direct-commit operation (`stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources`, or `create_backup` in `stop` or `suspend` mode) is requested, **Then** the server refuses it. The non-interrupting direct tools (`start_vm`, `start_container`, `create_snapshot`, `create_backup` in snapshot mode, `clone_vm`, `resize_disk` grow, `create_vm`, `create_container`, `download_iso`) are allowed on a protected guest by design (rust-proxmoxmcp 1.1.0); operators who want them kept off production guests narrow `PROXMOX_AGENT_GUESTS`.

### Edge Cases

- **Several clusters configured:** every guest-addressed request names its cluster, and NetClaw never infers a cluster from the guest ID alone.
- **Server not installed while the operator asks about Proxmox:** NetClaw says the component is not installed and names the installer component. It does not try another tool.
- **Server restarts mid-apply:** the server reconciles the in-flight change set at startup, and NetClaw reports the final state before doing anything else.
- **Private CA on the cluster:** the cluster's CA must be configured. There is no option to skip certificate verification.
- **Lab mode in production:** the write mode applies to the whole installation. A cluster is treated as production when the installation runs in two-person mode. The skill and docs state that lab mode is for lab clusters only, and NetClaw names the active mode before every planned change.
- **Unsupported host:** on any host that is not Linux x86_64, the installer exits before downloading anything and names the supported platform.
- **Older server version:** if a server older than 1.1.0 is installed, NetClaw refuses to enable writes and reports why (#267).
- **Credentials in tool output:** guest configuration reads redact credential-shaped text, and NetClaw never echoes the Proxmox or bearer tokens.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST offer Proxmox VE as one optional installer catalog component that is off by default and is not part of any existing profile unless the maintainer agrees.
- **FR-002**: The installer MUST install a pinned rustproxmoxmcp release (≥ 1.1.0) from its signed release tarball, verify both the published checksum and the signature before installing, and abort without leaving partial state on any mismatch.
- **FR-003**: The install, upgrade and remove logic MUST be one shared helper for external binary MCP servers, parameterised by name, version, checksum and signature identity. Proxmox MUST be its first user.
- **FR-004**: NetClaw MUST expose the server's read tools (cluster, node, guest, storage, task, snapshot and firewall reads) to the agent, with no write path enabled unless the operator enables writes.
- **FR-005**: Governed writes MUST use only the server's change-set lifecycle (plan → approve or lab-mode waiver → apply). NetClaw MUST show the server-generated preview before applying.
- **FR-006**: The default write mode MUST be lab mode (two-person approval off, no protection override). The protection-override flag (#267) MUST NOT be enabled by NetClaw.
- **FR-007**: Two-person mode MUST be selectable by configuration. In that mode NetClaw holds only an agent credential that can plan and apply but cannot approve. The approver's human credential MUST NOT be stored in NetClaw's environment or configuration.
- **FR-008**: NetClaw MUST ship an approval helper that shows a change set's stored preview and approves it with a credential supplied by the operator at run time.
- **FR-009**: Direct-commit operations MUST be refused unless one documented environment flag enables them.
- **FR-010**: Every Proxmox write MUST follow observe → baseline → change → verify, with the baseline, change set ID, preview, result and verification recorded in GAIT (Principles II, IV and VIII). A failed verification MUST be reported, and NetClaw MUST NOT roll back automatically without a planned rollback change set.
- **FR-011**: In two-person mode on a production cluster, NetClaw MUST require an approved ServiceNow change request before planning. Lab mode follows the lab exception in Principle III and is still GAIT-logged.
- **FR-012**: All secrets (Proxmox API token secret, agent bearer credential) MUST come from `.env` variables documented without values in `.env.example` (Principle XIII). NetClaw MUST document the least-privilege Proxmox role the server needs and MUST NOT recommend `root@pam`.
- **FR-013**: NetClaw MUST refuse to enable writes against a server older than 1.1.0 and say why.
- **FR-014**: A Proxmox skill MUST route Proxmox questions and changes to this server, document its tools, modes and environment variables, and state that lab mode does not lift guest protection. Docs and skill MUST state exactly which direct-commit tools protection refuses (the interrupting ones) and which it allows on a protected guest (start, snapshot, snapshot-mode backup and the other non-interrupting tools), and that narrowing `PROXMOX_AGENT_GUESTS` is how an operator keeps those off specific guests.
- **FR-015**: All Principle XI artifacts MUST be updated in the same PR: README, SOUL.md, TOOLS.md, the skill's SKILL.md, `.env.example`, the MCP registration, the catalog entry and install function, catalog coverage, the HUD node, and tests. Any item that does not apply MUST be explained.
- **FR-016**: Documentation MUST cover upgrade and removal, including taking a snapshot of the change-set state before upgrading.

### Key Entities

- **Cluster entry**: one Proxmox VE cluster: endpoint, API token identity, a reference to its secret, protected guest IDs and tags, and an optional CA.
- **Change set**: a planned write with an owner, target, preview, digest and state (planned, approved or waived, applied, failed).
- **Write mode**: one of read-only, lab or two-person, plus the separate direct-commit opt-in flag.
- **External server pin**: a component's name, version, checksum and signature identity, as used by the shared installer helper.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a clean host, an operator can go from "component selected" to a correct live answer about their cluster in under 10 minutes, following only the documented steps.
- **SC-002**: 100% of install attempts with a tampered tarball or a mismatched checksum abort, leaving no binary or registration behind.
- **SC-003**: In the default configuration, 0 mutating operations succeed against protected guests, and 0 direct-commit operations succeed. With direct-commit on, 0 interrupting or destructive operations succeed against protected guests; the non-interrupting direct tools remain allowed by the server's design.
- **SC-004**: Every applied Proxmox change in the verification run has a matching GAIT record with its baseline, preview, result and verification.
- **SC-005**: In two-person mode, the agent's own approval attempt is refused every time it is tried, and a change applies only after the helper's approval.
- **SC-006**: The existing contract test suites and catalog coverage pass unchanged, apart from the additions this spec makes.

## Assumptions

- rustproxmoxmcp 1.1.0 ships the fixes for #267 and mecmcp#699 before this spec is implemented. Implementation is blocked until it does. (Met; the pin later moved to 1.1.2, see Clarifications 2026-12-22.)
- The server always runs as a local service bound to loopback (see Clarifications). Read-only installs give NetClaw's credential the read tier only.
- The live acceptance target is the maintainer-independent test VM (a disposable NetClaw install on the contributor's own Proxmox cluster) against disposable guests only. Results on other clusters are not claimed.
- UniFi, the Junos alternative and the SRX skills are separate specs that reuse the helper from FR-003.
- rustproxmoxmcp is MIT-licensed and community-maintained by the contributor. It is not affiliated with Proxmox Server Solutions GmbH.

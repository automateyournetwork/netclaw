# Feature Specification: NetOps skills integration (network-snapshot, network-vuln-scan)

**Feature Branch**: `221-netops-skills`
**Created**: 2026-12-14
**Status**: Draft (proposed for maintainer scope review before plan and implementation)
**Input**: Contributor proposal (Garrett Masters, G Talks Tech). Make two read-only skills from the MIT-licensed `GTalksTech/netops-skills` Claude Code plugin (`plugins/network-ops`, version 0.4.1) available in NetClaw: **network-snapshot** (multi-vendor read-only state collection saved to git, with a plain-language "what changed" and a host table) and **network-vuln-scan** (CVE matching from those snapshots, with exposure checks and patch-first ranking). NetClaw has no skill that commits multi-vendor device state to git and explains the diff, and its advisory skills (cisco-psirt-advisories, nvd-cve) answer per-version lookups rather than scanning a fleet from collected evidence.

## Contract Provenance *(read first)*

Facts below come from `GTalksTech/netops-skills` at commit `b500632` (plugin `network-ops` 0.4.1, upstream PR #79). The contributor is the upstream author.

| Item | Value |
|---|---|
| Upstream | `https://github.com/GTalksTech/netops-skills`, MIT, Python |
| Layout | Each skill is a folder with `SKILL.md`, `scripts/`, `references/`; skills share `plugins/network-ops/lib/` (located at run time by `scripts/pluginlib.py`), so the plugin must be installed as a whole |
| network-snapshot | SSH with a read-only account (netmiko), fixed per-vendor show-command lists for 17 platform types (Cisco IOS/XE/XR/NX-OS/ASA/FTD/ISE, FortiGate, PAN-OS, Junos, EOS, AOS-CX, ArubaOS, EXOS, ProCurve, SonicOS, VRP, SR OS); drops self-changing lines (clocks, counters) so a quiet network diffs clean; hides every secret value in configs before commit (0.4.1, below); commits stable output to a git repo; keeps volatile state (ARP, MAC, DHCP) outside git; builds `hosts.csv`; GET-only REST reads for FMC and FortiGate where configured |
| network-vuln-scan | Reads snapshot files only (no device access); matches versions to CVE.org, NVD, CISA KEV, FIRST EPSS and vendor advisory feeds fetched at run time; checks whether the affected feature is configured and internet-facing; ranks findings; optional `NVD_API_KEY` and Cisco PSIRT keys from the operator's shell |
| Credentials | Per inventory: `NETOPS_SECRET_<NAME>` environment variable, an operator-supplied vault command, or the OS credential store; never written to the repo |
| Not in scope | `network-push` (writes to devices; NetClaw's ITSM-gated change workflows own writes), `network-health-check` and `network-diagram` (overlap with pyats-health-check and drawio-diagram; candidates for a later spec) |

## Clarifications

### Session 2026-12-14 (contributor proposals, pending maintainer review)

- Q: Is it safe to commit device configs to git? -> Yes, from upstream 0.4.1: secret values are redacted before commit (netops-skills #56, ADR 0005). This spec waited for that release.

- Q: Vendor the skills into `workspace/skills/`, or install from upstream? -> Proposed: an installer component `netops-skills` clones the upstream repository at a pinned release tag (the `clone_or_pull` pattern used for NetBox and Junos) into NetClaw's runtime home and installs its Python requirements in an isolated environment. `workspace/skills/` gets two thin NetClaw-format skills (`netops-network-snapshot`, `netops-vuln-scan`) whose metadata requires the installed path and which run the upstream scripts. Upstream releases reach NetClaw by moving the pin in a small follow-up PR; the skill logic is not duplicated.
- Q: Where does the device list come from? -> NetClaw's own pyATS testbed (`testbed/testbed.yaml` or the operator's dynamic testbed), so operators keep one device list. The wrapper translates each testbed device (`os`, `platform`, `connections.ssh.ip`/`port`) into the upstream inventory format at run time, maps pyATS `os` values to the upstream platform types, and reads credentials from the same `NETCLAW_*` environment variables the testbed's `%ENV{}` placeholders use. Devices whose `os` has no upstream platform are reported as unsupported. The generated inventory is never committed. (Garrett, 2026-12-14.)
- Q: How does this fit NetClaw's safety principles? -> Both skills are observation only: snapshot runs show commands and GET-only API reads; the vuln scan reads files and public advisory feeds. Neither changes device state, so no ServiceNow change record is needed. Runs are recorded through GAIT as NetClaw requires for sessions.
- Q: Names? -> Component `netops-skills`, skills `netops-network-snapshot` and `netops-vuln-scan` (prefixed so they never collide with NetClaw's own names).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Snapshot the network and see what changed (Priority: P1)

An engineer asks NetClaw "snapshot the network" before a maintenance window and again after it. NetClaw collects read-only state from every device in the inventory, commits it, and reports in plain words what changed: failures first, then reboots, then each real change by device. A second run on a quiet network reports no changes.

**Why this priority**: A before/after record of device state is the baseline NetClaw's own Read-Before-Write principle asks for, and NetClaw has no multi-vendor, git-backed version of it.

**Independent Test**: Against recorded show-output fixtures for at least two vendors, two consecutive runs with identical input commit once and report zero changes; a fixture with one changed interface description reports exactly that change.

**Acceptance Scenarios**:

1. **Given** an inventory of reachable devices, **When** the engineer asks for a snapshot, **Then** each device's stable output is committed and each unreachable device is reported by name, not skipped silently.
2. **Given** two runs with no real change, **Then** the second run reports no changes.
3. **Given** a device whose password is not configured, **Then** the run stops for that device with a setup hint and never prompts for the password in chat.

### User Story 2 - Where is this host plugged in? (Priority: P2)

An engineer asks "where is 10.1.20.55 connected?". NetClaw answers from the snapshot's host table: switch, port, VLAN and the tables that showed it, or "seen only on uplinks" when no access port is known.

**Why this priority**: Frequent day-to-day question, answered from data the snapshot already collects.

**Independent Test**: Against fixture ARP, MAC and LLDP tables, the host table names the access port for a host and marks an uplink-only host as such.

**Acceptance Scenarios**:

1. **Given** a host learned on an access port, **Then** NetClaw names the switch and port.
2. **Given** a host only seen on trunk ports, **Then** NetClaw says so rather than guessing a port.

### User Story 3 - What do I patch first? (Priority: P2)

A security engineer asks "scan the network for vulnerabilities". NetClaw runs the scan over the latest snapshot and returns findings ranked by known exploitation, exploit likelihood and exposure, each with the evidence line from the device's own config that shows the affected feature is on.

**Why this priority**: Turns NetClaw's per-CVE lookups into a fleet answer with evidence, which is what an engineer acts on.

**Independent Test**: Against fixture snapshots and recorded advisory replies, a device on an affected version with the feature configured is reported with its evidence; the same version with the feature off is reported as not exposed, not as clean.

**Acceptance Scenarios**:

1. **Given** a device on a version listed in CISA KEV with the affected feature enabled, **Then** it ranks above findings that are not known-exploited.
2. **Given** advisory sources are unreachable, **Then** the scan says the data is unavailable, never "no vulnerabilities".
3. **Given** no snapshot exists yet, **Then** NetClaw says to run the snapshot first.

### Edge Cases

- Upstream not installed or wrong version: the skills report the missing component and the install step instead of failing obscurely.
- Platform type not in the upstream list: the device is reported as unsupported, not skipped silently.
- A snapshot repository that has a remote: the skill never pushes unless the operator configured it to.
- Secrets in configs: since 0.4.1 the upstream hides every secret value before anything is committed, one-way hashes included (SNMP communities, passwords, pre-shared keys, routing/NTP/TACACS/RADIUS keys), keeping the line, keyword and type digit (`enable secret 9 <hidden>`). Running and startup configs are redacted; other show output is left as is. A snapshot repository that already holds older, unredacted commits gets a one-time warning; cleaning that history and rotating secrets is the operator's call (upstream README). NetClaw still adds no path that writes raw config text to GAIT or memory.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST offer a `netops-skills` installer component that installs the upstream plugin at a pinned release in an isolated Python environment, without changing other components' dependencies.
- **FR-002**: NetClaw MUST provide two skills, `netops-network-snapshot` and `netops-vuln-scan`, that run the installed upstream scripts and follow NetClaw's skill metadata conventions.
- **FR-003**: Both skills MUST be read-only toward devices: show commands and GET-only API reads only.
- **FR-004a**: The device list MUST come from NetClaw's pyATS testbed; testbed `os` values with no upstream platform type MUST be listed as unsupported in the run report.
- **FR-004**: Device credentials MUST come from the operator's environment, vault command or OS credential store; the skills MUST NOT request or accept passwords or API keys in chat.
- **FR-005**: An unreachable device, unsupported platform, missing credential or unavailable advisory source MUST be reported explicitly, never as a clean result.
- **FR-006**: Snapshot and scan runs MUST be recorded through GAIT per NetClaw's session rules, without secrets.
- **FR-007**: The integration MUST update every applicable surface in the constitution's artifact checklist (README, `SOUL.md`, `TOOLS.md` or skills docs, `.env.example`, installer catalog and install function, tests); non-applicable items are explained in plan.md.
- **FR-008**: Offline tests MUST cover the wrappers and the installed-version check using recorded fixtures and no network access.
- **FR-009**: Moving to a new upstream release MUST be a pin change plus any wrapper update, verified by the same tests.

### Key Entities

- **Inventory**: generated at run time from NetClaw's pyATS testbed: devices, platform types and credential names the snapshot reads.
- **Snapshot**: committed stable output per device plus volatile state and the host table, per run.
- **Change report**: the plain-language diff between two snapshots.
- **Finding**: device, CVE, exposure evidence, ranking inputs (KEV, EPSS, internet-facing), fix options.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator with a read-only device account goes from install to a first committed snapshot in under 20 minutes using the skill docs.
- **SC-002**: Two consecutive snapshots of an unchanged fixture network report zero changes, every time.
- **SC-003**: 100% of offline tests pass in CI with no credentials and no network access.
- **SC-004**: In fixture tests, zero cases report an unreachable device, missing credential or unavailable advisory source as clean.
- **SC-005**: Live verification against a lab with at least two vendors is recorded in verification.md, listing every platform type not exercised.

## Assumptions

- The upstream stays MIT-licensed and maintained by the contributor. NetClaw pins the reviewed commit `b500632` (0.4.1), as spec 219 pins SonicWall by commit, until upstream publishes release tags.
- Operators run NetClaw on a host that can reach their devices over SSH.
- Live verification uses the contributor's own lab; verification.md records results only, with no hostnames, addresses or other identifying data.
- `network-health-check` and `network-diagram` are out of scope here and may follow as separate specs.

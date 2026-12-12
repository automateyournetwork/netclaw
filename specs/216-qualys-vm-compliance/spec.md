# Feature Specification: Qualys VM and Policy Compliance for network devices

**Feature Branch**: `216-qualys-vm-compliance`
**Created**: 2026-12-11
**Status**: Implemented (mock-tested, not live-validated)
**Release**: NetClaw 2.0.5
**Input**: GitHub issue #394 — "Integrate Qualys for network device vulnerability and configuration compliance findings".

## Why

Network support engineers want to ask NetClaw, in ordinary chat, which known network devices have
vulnerabilities, which routers, switches and firewalls fail configuration policies and why, and which devices
lack a recent assessment — without supplying device IDs, Qualys module names or a tool budget. Qualys publishes
an official MCP server (`qualys-cli-mcp`), but it exposes a generic command tool that can launch scans and
change the subscription, so it cannot be registered as shipped.

## Clarifications

### Session 2026-12-11

- Q: Official package or community? → A: Official Qualys (research.md R1). MIT, 1.0.0 released 2026-12-09.
- Q: How is `qualys_cli` kept out of reach when the package cannot disable a tool? → A: A NetClaw launcher
  removes every non-allowlisted tool and refuses to start unless `tools/list` equals the allowlist (R5).
- Q: Is any adapter needed? → A: One fixed read-only tool, `netclaw_vm_scan_coverage`, because no curated
  tool returns the last VM scan time of a host with zero findings (R4). It runs through the package's own
  validated runner. A local `netclaw_qualys_scope` tool makes no API call.
- Q: How are PC policies chosen? → A: The administrator approves network-device policy IDs once in
  `QUALYS_PC_POLICY_IDS` (R6). Users never supply them.
- Q: Credentials? → A: OS keyring via `qualys-cli configure`, as the issue requires. Never in `.env` or the
  registration; the launcher strips env credentials (R7).
- Q: Live validation? → A: Not possible (no subscription). Everything is labelled "mock-tested, not live-validated".

## User Scenarios & Testing

### User Story 1 — Vulnerabilities on known network devices (P1)

"Which of our known network devices have vulnerabilities?"

**Acceptance**:
1. Given an approved inventory (NetBox, Nautobot or pyATS testbed) and Qualys detections, NetClaw lists each
   affected device with QID, CVE where present, severity, status and observation time, routers, switches and
   firewalls first.
2. A known detection (fixture QID 316160 / CVE-2023-20198) is attributed to the correct device (`rtr-core-01`,
   IP and hostname verified) and to no other.
3. A device whose last VM scan is inside the window and that has no detections is "assessed, no matching
   vulnerability findings"; outside the window it is "stale"; with no scan it is "not assessed".

### User Story 2 — Configuration policy failures (P1)

"Which routers, switches or firewalls fail our configuration policies, and why?"

**Acceptance**:
1. For each approved policy, NetClaw reports device, policy, failed control (ID, statement, criticality),
   evaluation status and last assessment time.
2. A known failed control (fixture control 1071 on policy 1001) is matched to the correct device.
3. "Control passed" is distinct from "not assessed against this policy", "stale" and "not accessible".
4. With no approved policy, PC is "not configured", never "passed".

### User Story 3 — Assessment coverage (P1)

"Which devices lack a recent vulnerability or compliance assessment?"

**Acceptance**: every inventory device is reported per assessment type as `assessed`, `stale`,
`not_assessed`, `unmatched` (no Qualys host, or IP/hostname conflict), `not_visible` (permission) or `unknown`
(service failure or truncated result). Qualys inventory presence alone is never "assessed".

### User Story 4 — Operate without AI (P2)

An administrator installs, configures the keyring, diagnoses after a restart and produces the same report from
the command line using docs/QUALYS.md and `scripts/qualys-admin.sh`.

### Edge cases

- Truncated results (WARNING `id_min`, MCP `_truncated`): marked incomplete with the resume point; devices that
  may be on a later page are `unknown`.
- Permission denial or outage: reported once per service with the number of affected devices.
- Empty response: never a pass.
- Hostname conflict for a matching IP: `unmatched` with the reason; no findings attributed.
- Device without an IP: `unmatched`.

## Requirements

- **FR-001** Use the official `qualys-cli-mcp` package, pinned (1.0.0 / qualys-cli 1.0.0), in a dedicated venv
  installed by the installer component `qualys`.
- **FR-002** Register it as `qualys-mcp` only through the NetClaw launcher; expose exactly the allowlisted tools
  in `config/qualys-policy.json`. `qualys_cli`, `qualys_cli_help`, scan/assessment launches, remediation and
  policy changes are never exposed.
- **FR-003** Force the package's write guard (`QUALYS_MCP_DENY_WRITE=1`) and module allowlist (`vm,pc,doctor`).
- **FR-004** Refuse to start on a version mismatch or when the tool surface differs from the allowlist.
- **FR-005** Credentials only from the OS keyring; strip `QUALYS_PASSWORD`/`QUALYS_TOKEN`; diagnose reports
  keyring presence without printing secrets.
- **FR-006** Skill `qualys-network-assessment` with the three workflows, using the approved inventory
  automatically and verified identifiers (IP plus hostname where Qualys has one; serial is not available from
  the allowlisted tools and is reported as such).
- **FR-007** Bounded reads (≤50 IPs per call, ≤200 hosts per detection call, ≤2,000 posture rows), visible
  truncation, explicit timeouts/permission failures, one failure report per service, empty ≠ pass.
- **FR-008** Deterministic assessment logic (`mcp-servers/qualys-mcp/qualys_assess.py`) shared by the admin CLI
  and the tests; the skill follows the same rules.
- **FR-009** docs/QUALYS.md: install, least-privilege account, keyring setup and troubleshooting (including after
  a restart), operation without AI, tested coverage by platform and assessment type.
- **FR-010** Offline contract suite `tests/qualys` with mocks of the package's tool responses covering
  pagination, unmatched devices, permission denial, service failure and stale assessments.
- **FR-011** Label every workflow "mock-tested, not live-validated" in the skill, verification and release notes.

## Success Criteria

- **SC-001** `tools/list` of the registered command equals the 8-tool allowlist (tested over stdio).
- **SC-002** Fixture finding and failed control map to the correct device; clean, stale, not-assessed,
  unmatched, not-visible and unknown are all produced from fixtures.
- **SC-003** `tests/qualys` passes offline; reconcile-mcp and spec-artifact gates exit 0.

## Out of scope

Patch Management, WAS, TotalCloud, Container Security, CSAM, ETM, Cloud Agent; launching scans; remediation;
policy or exception changes; live validation.

## Open decisions (owner)

1. Headless Linux after reboot: the keyring is locked until someone logs in. Keep keyring-only (current), or
   allow an opt-in env-password fallback through `~/.openclaw/.env`?
2. Ask Qualys to add `host_ids`/`status` filters to `pc_posture_list` and a scan-date field to `vm_host_list`,
   which would remove the adapter tool.
3. Live validation with a read-only Qualys account before the workflows are called validated.

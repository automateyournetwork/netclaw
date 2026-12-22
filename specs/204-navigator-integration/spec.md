# Feature Specification: NAVIGATOR change-control integration (out-of-band push-ok approval)

**Feature Branch**: `204-navigator-integration`
**Created**: 2026-11-26
**Status**: Draft
**Input**: Contribute an optional integration with NAVIGATOR (`navigator-mcp`, Apache-2.0,
<https://github.com/sriatom/navigator-mcp>), an MCP server that keeps the inventory and encrypted
credentials, runs allowlisted device reads, and applies a configuration change only after a person approves
the exact diff out of band (`/pushok CODE` in a separate approval channel).

## Why

NetClaw's write paths take an approval as data: `apply_config` in the multivendor CLI server accepts an
`approved_by` string, and `tools/change.py` checks only that it is non-empty; the Spec124 gate checks that a
ServiceNow change request is approved and in Implement. Neither binds a human approval to the exact lines,
diffs and baseline of the push, and in a lab without ServiceNow a model can fill `approved_by` itself.
NAVIGATOR adds an option where the agent has no way to approve at all: the code goes to another bot's
channel, only its hash is kept, it works once, and the push is refused if the device drifted after the
approval. This complements NetClaw's gate; it changes none of NetClaw's servers.

## Clarifications

### Session 2026-11-26

- Q: Does NetClaw install NAVIGATOR? -> A: No. NAVIGATOR has its own installer, setup interview, user
  services (credential store, scheduler) and data folders, so it is installed on the device host by its own
  `install.sh` at a pinned version. NetClaw's installer function only prints those steps (same pattern as
  Cisco IQ, spec 191). No software, download or credential access during NetClaw setup.
- Q: Is the registration pre-seeded in `config/openclaw.json`? -> A: No. The command path and settings file
  are per host and exist only after NAVIGATOR is installed. `scripts/navigator-enable.sh enable` writes a
  stdio entry `navigator` into the runtime `openclaw.json` (backup first, mode 0600). The catalog records it
  as an external integration.
- Q: Hermes? -> A: A Hermes profile is connected by NAVIGATOR's own `navigator-setup connect hermes
  --profile P --approvals A`, which also installs NAVIGATOR's Hermes plugins and the separate approval
  profile and keeps the profile's SOUL.md. `navigator-enable.sh hermes` calls it. NetClaw does not copy
  NAVIGATOR's plugins (one versioned source).
- Q: Spec153 claws with an isolated `HERMES_HOME`? -> A: Not covered by `navigator-setup connect hermes`
  (it expects `~/.hermes/profiles/<name>`). Out of scope. Resolved in
  the 0.4.1 follow-up with the safe default: NetClaw does not register NAVIGATOR in such a claw and does not touch
  its configuration; the guide says so.
- Q: How is "the agent cannot approve" checked? -> A: `diagnose --live` starts the registered server,
  lists its tools and fails on a missing core tool or any tool whose name looks like an approval;
  `diagnose --hermes-profile P --approvals A` fails if the chat profile enables `push-approve`, if the
  approval profile does not, if it has agent tools, or if both are the same profile.
- Q: Should NetClaw's own skills (pyats-config-mgmt, servicenow-change-workflow) mention NAVIGATOR? -> A:
  No. Resolved in the 0.4.1
  follow-up with the safe default: existing skills are not changed. The rule (a NAVIGATOR-managed device only through
  `navigator`) stays in the navigator skill and the guide.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Register NAVIGATOR with NetClaw (Priority: P1)

An administrator who has installed and set up NAVIGATOR on the device host registers it with NetClaw in
one command and sees what was written.

**Independent Test**: `enable --dry-run`, `enable`, `status`, `disable` against a fixture home.

**Acceptance Scenarios**:

1. **Given** NAVIGATOR installed, **When** `enable` runs, **Then** `mcpServers.navigator` holds exactly
   `{command: <abs navigator-mcp>, args: [], transport: stdio, env: {NAVIGATOR_BOOTSTRAP: <abs path>}}`,
   other entries are unchanged, a private backup exists, and no secret is written.
2. **Given** no `navigator-mcp` or no settings file, **When** `enable` runs, **Then** it refuses and
   changes nothing.
3. **Given** an invalid or symlinked `openclaw.json`, **When** `enable` runs, **Then** it refuses and
   changes nothing.
4. **Given** it is already enabled, **When** `enable` runs again, **Then** nothing is written.
5. **Given** it is enabled, **When** `disable` runs, **Then** only the `navigator` entry is removed.

### User Story 2 - Changes need a person's out-of-band approval (Priority: P1)

An engineer asks NetClaw for a change on a NAVIGATOR-managed device. The agent proposes it; a person
approves the exact diff in the approval channel; NAVIGATOR applies, verifies and reports.

**Independent Test**: `diagnose --live` (no tool can approve) and the Hermes pair checks; the end-to-end flow
on a lab device is in verification.md.

**Acceptance Scenarios**:

1. **Given** the skill, **When** the agent makes a change, **Then** it uses `change action=propose`, never
   asks for or relays a code, and never claims an approval.
2. **Given** a server that advertises an approval-like tool, **When** `diagnose --live` runs, **Then** it
   fails.
3. **Given** a chat profile with `push-approve` enabled, **When** `diagnose` runs, **Then** it fails.
4. **Given** no approval within the wait, **Then** the change expires and nothing changes (NAVIGATOR
   behaviour, documented).

### User Story 3 - Operate without the agent (Priority: P2)

`status`, `diagnose`, `disable` and the NAVIGATOR host commands (`navigator-setup test-approval`) are
documented in `docs/NAVIGATOR.md`, with a troubleshooting table.

### Edge Cases

- `openclaw.json` under `~/.openclaw/config/` (both locations detected, `OPENCLAW_CONFIG_PATH` honoured).
- A chat profile that still has a `plugins/push-approve` folder but does not enable it: warning.
- The same devices also reachable through NetClaw's own device servers: documented as a bypass to avoid.
- `wait_min` exists from navigator-mcp 0.3.4; the skill uses it only when the server advertises it.

## Requirements *(mandatory)*

- **FR-001**: Catalog component `navigator` (Device Automation), skill `navigator`, installer function
  `component_install_navigator` that prints steps only, effects entry, plan-steps route, HUD entry,
  baseline fixture, external-integration mapping, inventory counts.
- **FR-002**: `scripts/navigator-enable.sh` (logic in `scripts/navigator_enable.py`, stdlib only) with
  `enable [--dry-run]`, `hermes`, `status`, `diagnose [--live]`, `disable`.
- **FR-003**: The registration contains no secret; it never reads NAVIGATOR's credentials.
- **FR-004**: `diagnose --live` fails if `change`, `device` or `inventory` is missing or a tool name
  matches approve / pushok / consent.
- **FR-005**: Hermes checks: chat profile has `navigator` and does not enable `push-approve`; approval
  profile enables `push-approve`, has no `navigator` server, and is a different profile.
- **FR-006**: The skill states that only a person approves (no tool can approve), forbids asking for codes, and routes every read
  and change on NAVIGATOR-managed devices through `navigator`.
- **FR-007**: Offline contract suite `navigator` in `tests/contract-suites.json`; live check opt-in.
- **FR-008**: README, SOUL.md, TOOLS.md, `.env.example` (names only, no values), CLAUDE.md updated.

## Success Criteria

- **SC-001**: The offline suite passes with no network and no credentials.
- **SC-002**: NetClaw gates (spec artifacts, catalog coverage, inventory counts, setup tests) pass; any
  failure equals main's baseline.
- **SC-003**: On a lab device, one approved change applies and verifies, one unapproved change expires,
  and the agent never sees a code (verification.md).

## Out of scope

NAVIGATOR's own code and behaviour; packaging NAVIGATOR in NetClaw; changes to NetClaw's existing servers
or its Spec124 gate; isolated-`HERMES_HOME` claws (R4).

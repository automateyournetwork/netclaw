# Feature Specification: Holddown change firewall in front of the Junos MCP server

**Feature Branch**: `234-holddown-integration`
**Created**: 2026-12-17
**Status**: Implemented, in review
**Input**: Contribute an optional integration with [Holddown](https://github.com/Jitter00/holddown) (MIT, `holddown`
on PyPI), an MCP proxy that sits between the agent and an MCP server for network devices. Start with Junos: put it
in front of the `junos-mcp` server NetClaw already ships.

## Why

With `junos-mcp` registered directly, `load_and_commit_config` commits what the agent sends. The `junos-network` skill
asks for a baseline, a dry run and a ServiceNow change request, but those are instructions to a model; nothing in the
call path enforces them. Holddown enforces steps of that kind in code, on routers labelled production:

- the exact change is dry-run first, and the rules read the diff the router reports;
- a change beyond an allowlisted kind (an interface description by default) needs a person's signed approval;
- the commit is a `commit confirmed`, which the router undoes unless it is confirmed;
- the confirm is refused until the router was looked at and the BGP sessions are as the change means them to be;
- a change that could cut management access is refused, and only `show` commands run.

It keeps the server's tool names, so the `junos-network` skill keeps working. It complements the ServiceNow gate and
NAVIGATOR (spec 204), and changes neither. NAVIGATOR is a server of its own with its own inventory; Holddown wraps the
server and the device list NetClaw already has.

## Clarifications

### Session 2026-12-17

- Q: A new server entry, or the existing one? -> A: The existing `junos-mcp` entry is changed to start Holddown, which
  starts the Junos server itself. A second entry would leave the direct one open next to it.
- Q: Does NetClaw install Holddown? -> A: No. Installing it, its policy, its topology file and the approver's key are the
  administrator's. The installer function prints the steps (same pattern as specs 191 and 204).
- Q: What happens on a later installer run? -> A: `install-mcp-config.py` refuses to replace a launch command it did not
  write and names `junos-mcp`. That is kept: an installer that silently put the direct server back would remove the
  firewall. The guide says to `disable`, run the installer, then `enable`.
- Q: One machine or two? -> A: Both. On one machine the agent's shell can read the router logins and go round Holddown,
  so it is advisory there, and `diagnose` says so. With Holddown on a bastion the entry starts it over SSH.
- Q: Hermes? -> A: Out of scope. It has not been run there.
- Q: Other vendors? -> A: Out of scope. Holddown has adapters for other platforms, through MCP servers NetClaw does not
  ship, and a read-only one for pyATS.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Put Holddown in front of junos-mcp (Priority: P1)

An administrator with the Junos component and Holddown installed guards `junos-mcp` with one command, and can undo it.

**Independent Test**: `enable --dry-run`, `enable`, `status`, `disable` against a fixture home.

**Acceptance Scenarios**:

1. **Given** Holddown and a policy for the Junos adapter, **When** `enable` runs, **Then** only `command` and `args` of
   `junos-mcp` change (and `env.HOLDDOWN_POLICY` when `--policy` is given), other entries are unchanged, and a private
   backup and a private record of the original entry exist.
2. **Given** no policy, **When** `enable` runs, **Then** it refuses, changes nothing, and prints the `holddown init`
   command with the upstream taken from the registered entry.
3. **Given** a policy for another adapter, or one whose upstream is Holddown itself, **When** `enable` runs, **Then** it
   refuses and changes nothing.
4. **Given** no `junos-mcp` entry, or an invalid, symlinked or ambiguous `openclaw.json`, **When** `enable` runs,
   **Then** it refuses and changes nothing.
5. **Given** it is enabled, **When** `enable` runs again, **Then** nothing is written.
6. **Given** it is enabled, **When** `disable` runs, **Then** the entry is exactly what it was before `enable`.
7. **Given** the entry was edited since `enable`, **When** `disable` runs, **Then** it refuses rather than overwrite it.

### User Story 2 - Holddown on a bastion (Priority: P1)

The administrator has Holddown and the router logins on a bastion, and NetClaw's machine has a key that can only start
the proxy there.

**Acceptance Scenarios**:

1. **Given** the agent key, **When** `enable --bastion holddown@host --identity KEY` runs, **Then** the entry starts
   `ssh` in batch mode with that key only, and carries no environment of the local server.
2. **Given** a bastion value that could be read as an SSH option, or a missing key, **Then** it refuses.
3. **Given** the local Junos device list still holds devices, **When** `diagnose` runs, **Then** it warns.

### User Story 3 - Know that it is in the path (Priority: P1)

**Acceptance Scenarios**:

1. **Given** the entry, **When** `diagnose --live` runs, **Then** it starts what is registered, lists its tools, and
   fails if none is Holddown's (the Junos server answers directly) or if a tool could approve a change.
2. **Given** other NetClaw servers that can reach a router are registered, **When** `diagnose` runs, **Then** it names
   them.

### User Story 4 - The agent works with it (Priority: P2)

The `holddown` skill says what a refusal means and what to do next, and that the agent never approves, never runs
`holddown approve`, and never takes another way to a guarded router.

### Edge Cases

- Servers under `mcp.servers` (what the installer writes today) or the older `mcpServers`; `junos-mcp` in both is refused.
- `holddown_wait_for_approval` has "approval" in its name and only waits: it is the one exception in the check.
- A policy that hides the commit tools (a read-only first stage) is valid: `diagnose` does not require them.

## Requirements *(mandatory)*

- **FR-001**: `scripts/holddown-enable.sh` (logic in `scripts/holddown_enable.py`, stdlib only) with `enable`, `status`,
  `diagnose [--live]` and `disable`.
- **FR-002**: The script never installs software, reads device logins, writes a Holddown policy or approves a change.
- **FR-003**: Every write is atomic, mode 0600, with a backup first; `disable` restores the recorded original.
- **FR-004**: `diagnose --live` proves that the registered command answers with Holddown's own tools.
- **FR-005**: Messages never print an entry's environment values.
- **FR-006**: Catalog component `holddown` (Device Automation), skill `holddown`, installer function that prints steps
  only, effects entry, plan-steps route, HUD settings entry, baseline fixture, external-integration mapping, counts.
- **FR-007**: Offline contract suite `holddown` in `tests/contract-suites.json`; the live check is opt-in.
- **FR-008**: README, SOUL.md, TOOLS.md, CLAUDE.md and `docs/HOLDDOWN.md`.

## Success Criteria

- **SC-001**: The offline suite passes with no network and no credentials.
- **SC-002**: NetClaw's gates pass; any failure equals main's baseline on the same host.
- **SC-003**: `enable` followed by `disable` leaves `openclaw.json` with the same content.
- **SC-004**: `diagnose --live` passes against a real Holddown in front of a real junos-mcp-server, and fails against that
  server registered directly.

## Out of scope

Holddown's own behaviour and tests; changes to `junos-mcp`, the `junos-network` skill or the ServiceNow gate; Hermes;
multi-user Borders; platforms other than Junos.

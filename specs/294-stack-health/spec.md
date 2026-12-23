# Stack and StackPower health for Catalyst switches

**Feature branch** `294-stack-health` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Check whether a stack is healthy (P1)

An engineer asks whether a stack is healthy. NetClaw reports the members, roles, stack ports, ring and redundancy, and says what would happen if one more link or member failed.

1. **Given** a full ring, **when** the check runs, **then** NetClaw reports every member ready and the ring as redundant.
2. **Given** a stack port that is down, **when** the check runs, **then** NetClaw names the switch and port and reports a loss of ring redundancy, even if the port summary parses as empty.
3. **Given** a standalone switch, **when** the stack ports are down, **then** NetClaw says it is standalone and does not report a broken stack.
4. **Given** fewer members than the engineer or source of truth expects, **when** the check runs, **then** NetClaw reports the missing members.

### US2 · Check shared power (P2)

An engineer asks whether the power stack can survive losing a supply. NetClaw reports the mode, topology, budget, allocated, unused and consumed power, and compares them with the largest supply.

### US3 · Recognise StackWise Virtual (P3)

NetClaw tells physical stacking from StackWise Virtual, and says when neither is configured.

## Requirements

- **FR-001** Add a read-only `stack` bundle to the pyATS MCP `pyats_diagnostic_bundle` tool.
- **FR-002** Take port state from `show switch detail`. Do not treat an empty parsed port summary as evidence that no ports are down.
- **FR-003** Add a `pyats-stack-health` skill. It must separate a standalone switch from a degraded stack, and must not run a switchover, renumber, priority or reload command.
- **FR-004** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** The bundle runs through the NetClaw bridge on a live Catalyst 9300 with no failed command.
- **SC-002** On the live standalone switch, following the skill gives "standalone, no stack redundancy", not "broken stack" or "healthy stack".
- **SC-003** Offline tests cover a multi-member stack and a stack with a port down, using Genie sample output or output marked as made up.

## Out of scope

Live multi-member stacks and StackWise Virtual pairs (no hardware available), PoE, and every action that changes roles, numbers, priorities or power settings.

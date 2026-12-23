# Hardware forwarding on Catalyst 9000 switches

**Feature branch** `301-hardware-forwarding` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Find out whether the hardware agrees with the software (P1)

Traffic fails although routing and interfaces look right. NetClaw checks whether routes were installed in the switch hardware, whether updates are stuck, and whether a hardware table is full.

1. **Given** fewer routes in hardware than in the forwarding table, **when** the check runs, **then** NetClaw reports the shortfall.
2. **Given** pending, stale or error objects, **when** a second reading shows them still there, **then** NetClaw reports stuck programming.
3. **Given** a nearly full table, **when** the check runs, **then** NetClaw names the table and what uses it.

### US2 · Find traffic lost in the ASIC or on its way to the CPU (P2)

NetClaw compares two readings of ASIC and CPU queue drops, and reports only drops that are rising.

## Requirements

- **FR-001** Add a read-only `forwarding` bundle to the pyATS MCP.
- **FR-002** Add a `pyats-hardware-forwarding` skill. A single drop counter is never reported as a current fault.
- **FR-003** Say that readings cover the active switch only.
- **FR-004** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** The bundle runs through the NetClaw bridge on a live Catalyst 9300 with no failed command.
- **SC-002** On the live switch, following the skill finds all routes in hardware, no stuck objects and no table close to full.

## Out of scope

Changing table templates, clearing counters, debug commands, and packet capture (spec 300).

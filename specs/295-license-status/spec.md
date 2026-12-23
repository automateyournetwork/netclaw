# License status for Catalyst switches

**Feature branch** `295-license-status` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Check whether licensing is in order (P1)

An engineer asks whether a switch is licensed correctly. NetClaw reports which licenses are in use, whether each is perpetual or a subscription, whether it is enforced, and whether usage reporting is up to date.

1. **Given** licenses that read `IN USE` and an acknowledgement deadline in the past, **when** the check runs, **then** NetClaw reports that reporting is overdue and by how long. It does not call licensing healthy.
2. **Given** a deadline in the future, **when** the check runs, **then** NetClaw gives the date and the days left.
3. **Given** a device clock that is not synchronized, **when** a deadline is compared, **then** NetClaw says the comparison may be wrong.
4. **Given** a missing or unparsed value, **when** the check finishes, **then** it is an evidence gap, not a pass.

### US2 · Explain how reporting should happen (P2)

NetClaw explains the transport in use (CSLU, Smart Transport, Call Home or offline), whether it is configured, and what a person would need to do next.

## Requirements

- **FR-001** Add a read-only `licensing` bundle to the pyATS MCP `pyats_diagnostic_bundle` tool. It includes the device clock.
- **FR-002** Add a `pyats-license-status` skill that compares deadlines with the device clock and separates `IN USE` from compliant.
- **FR-003** Never change a license level, transport, account, token or policy, and never save or synchronise a usage report.
- **FR-004** Do not state contract entitlement, price or legal compliance. The switch does not know what was bought.
- **FR-005** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** The bundle runs through the NetClaw bridge on a live Catalyst 9300 with no failed command.
- **SC-002** On the live switch, following the skill reports the overdue acknowledgement deadline of 28 April 2026.

## Out of scope

License changes, Cisco Smart Account queries, usage report export, and non-IOS XE platforms.

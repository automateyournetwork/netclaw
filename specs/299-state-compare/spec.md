# Before and after checks

**Feature branch** `299-state-compare` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Prove what a change did (P1)

An engineer makes a change. NetClaw saves the device's learned state first, learns it again afterwards, and lists only real differences.

1. **Given** a saved snapshot and no change, **when** NetClaw compares, **then** it reports `unchanged`, although traffic counters moved.
2. **Given** a port that went down, **when** NetClaw compares, **then** that change is listed.
3. **Given** error counters that rose, **when** NetClaw compares, **then** they are always listed.
4. **Given** a feature that could not be read, **when** NetClaw compares, **then** it reports `unknown`, never `unchanged`.

### US2 · Compare after an interruption (P1)

NetClaw restarts, or runs each call in a new process. The earlier snapshot must still be there.

## Requirements

- **FR-001** Add `pyats_state_snapshot` and `pyats_state_compare` to the pyATS MCP. Snapshots are private files.
- **FR-002** Never overwrite a snapshot, and never accept a name that leaves the directory.
- **FR-003** Name the ignored fields in every result.
- **FR-004** Add a `pyats-state-compare` skill, and link to it from the change and upgrade skills.
- **FR-005** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** Through the NetClaw bridge on a live Catalyst 9300, a comparison with nothing changed reports `unchanged`.
- **SC-002** On the same switch, a changed port description is reported as the only change, and after undo the result is `unchanged` again.

## Out of scope

Rolling back, scheduling, comparing two devices, and configuration baselines (spec 288).

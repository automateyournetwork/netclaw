# Upgrade readiness for Catalyst switches

**Feature branch** `303-upgrade-readiness` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Decide whether a switch is ready for an upgrade (P1)

An engineer plans an upgrade. NetClaw checks boot mode, leftover install state, free space on every member, redundancy and ISSU support, and lists what blocks the upgrade, what is a risk and what a person must confirm.

1. **Given** an uncommitted package or a running auto-abort timer, **when** the check runs, **then** NetClaw reports a blocker.
2. **Given** a switch without a standby, **when** the check runs, **then** NetClaw says that the upgrade causes an outage.
3. **Given** no target release, **when** the check runs, **then** NetClaw does not claim that the switch is ready for it.
4. **Given** rollback points without names, **when** NetClaw reports, **then** it does not claim that the earlier release can be restored.

## Requirements

- **FR-001** Add a read-only `upgrade` bundle to the pyATS MCP.
- **FR-002** Add a `pyats-upgrade-readiness` skill that separates blockers, risks and questions for a person.
- **FR-003** Never copy an image, change boot settings, install, commit, clean up, save or reload.
- **FR-004** Take supported paths, image size and minimum versions from Cisco's release notes, not from memory.
- **FR-005** Update the catalog, counts, indexes and release files together. The pin comes with spec 301.

## Success criteria

- **SC-001** The bundle runs through the NetClaw bridge on a live Catalyst 9300 with no failed command.
- **SC-002** On the live switch, following the skill finds no blocker in the install state, and reports an outage because there is no standby.

## Out of scope

Performing an upgrade, choosing a release, vulnerability lookup (`cisco-psirt-advisories`), and bundle-mode conversion.

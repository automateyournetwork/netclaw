# Platform health for Catalyst switches

**Feature branch** `293-platform-health` · **Created** 2026-12-23 · **Status** Implemented

## User scenarios and testing

### US1 · Check whether the hardware is healthy (P1)

An engineer asks whether a switch's power, fans and temperature are healthy. NetClaw collects them over one connection and says what is wrong, what is only absent and what could not be read.

1. **Given** a healthy switch, **when** the check runs, **then** temperatures, fans, supplies, CPU and memory are reported with their readings and limits.
2. **Given** a power supply with no input, **when** the sources disagree, **then** NetClaw reports the problem supply and names the disagreement. It never reports power as healthy from one source.
3. **Given** an empty supply slot, **when** the fan output says `NOT PRESENT` but sensors say `FAULTY`, **then** NetClaw reports lost redundancy, not a failed part, and asks whether a second supply is expected.
4. **Given** a rejected or unparsed command, **when** the check finishes, **then** it is listed as an evidence gap.

### US2 · See the hardware's history (P2)

An engineer asks whether a switch has been restarting or overheating. NetClaw reads the onboard failure log: total uptime, number of resets, last reset reason and temperature history.

1. **Given** an onboard log, **when** the engineer asks why the switch restarted, **then** NetClaw reports the reset reason and time, and says that `PowerOn` does not explain why power was lost.

## Requirements

- **FR-001** Add a read-only `platform_health` bundle to the pyATS MCP `pyats_diagnostic_bundle` tool. Every command must have been accepted by a live Catalyst 9300 and parsed by the pinned Genie release.
- **FR-002** Keep existing bundle names, commands and result states unchanged.
- **FR-003** Add a `pyats-platform-health` skill that compares power across at least two sources and separates failed, absent and unread components.
- **FR-004** Pin the commit merged to upstream `main` in every managed runtime location.
- **FR-005** Update the catalog, counts, indexes, guidance and release files together.

## Success criteria

- **SC-001** The bundle runs through the MCP server on a live Catalyst 9300 with no failed command.
- **SC-002** On that switch, which has one supply without input power, following the skill reports the supply problem although Genie omits it from `show environment power all`.
- **SC-003** Offline suites pass on the new pin.

## Out of scope

PoE, stacking and StackPower (spec 294), licensing (295), optics, server BMC health (`hardware-health-check`) and any configuration change.

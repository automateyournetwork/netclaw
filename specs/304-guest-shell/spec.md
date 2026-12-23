# Run a script in Guest Shell

**Feature branch** `304-guest-shell` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · See whether Guest Shell can be used (P1)

An engineer asks whether a switch can run scripts itself. NetClaw reads the app hosting state, the free resources and the other apps, and says what is missing.

1. **Given** that another app holds the CPU or memory, **when** NetClaw checks, **then** it names the app and does not stop it.
2. **Given** that IOx is off, **when** NetClaw checks, **then** it says so and changes nothing.

### US2 · Run a reviewed script on the device (P1)

After approval of the exact script, NetClaw runs a short Python script in Guest Shell and returns its output and exit status.

1. **Given** an approved script, **when** it runs, **then** the output, errors and exit status come back separately.
2. **Given** a script that runs too long, **when** the time limit passes, **then** it is stopped and reported as stopped.
3. **Given** any outcome, **when** the call ends, **then** the script file is removed.

## Requirements

- **FR-001** Never enable IOx or Guest Shell, or stop another app, as a side effect of running a script.
- **FR-002** Show the exact script before it runs. A script can use the device's CLI, so it needs the same approval as a configuration change.
- **FR-003** Limit script size, run time and output size.
- **FR-004** Add a `pyats-guest-shell` skill, and link to it from `pyats-eem`.
- **FR-005** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** Through the NetClaw bridge on a live Catalyst 9300, the check names the apps and free resources correctly.
- **SC-002** On the same switch, a script returns its output and exit status, a too-long script is stopped, and no file is left.
- **SC-003** Afterwards the switch's app states and running configuration are as before.

## Out of scope

Installing packages, scripts that keep running, scheduled scripts (spec 296), other container apps.

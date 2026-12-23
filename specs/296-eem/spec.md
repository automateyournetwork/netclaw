# Embedded Event Manager on Catalyst switches

**Feature branch** `296-eem` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · See what EEM is doing (P1)

An engineer asks which event policies a switch has and whether they work. NetClaw lists them, separates system policies from user ones, and reports runs, failures and stuck jobs.

### US2 · Catch an intermittent fault (P2)

An engineer has a problem that is gone by the time anyone logs in. NetClaw drafts an applet that reacts to the event and records evidence. After approval, it adds the applet, proves that it fires, and gives the exact command to remove it.

1. **Given** an approved applet, **when** it is added, **then** NetClaw shows the configuration difference and the registered policy.
2. **Given** an applet that has never fired, **when** NetClaw reports, **then** it says "registered, not proven".
3. **Given** a finished investigation, **when** the applet is removed, **then** NetClaw confirms that it is gone and nothing else changed.

### US3 · Undo a configuration change (P2)

An engineer needs to undo a change made with a rollback point. The rollback removes added lines too, and reports success only when the configuration matches the earlier one.

## Requirements

- **FR-001** Add a read-only `eem` bundle to the pyATS MCP `pyats_diagnostic_bundle` tool.
- **FR-002** Add a `pyats-eem` skill. It uses existing configuration tools and adds no write tool.
- **FR-003** Applets only collect evidence. The skill must not create applets that change configuration, reload, or delete files.
- **FR-004** Every applet has a run-time limit, and a rate limit when its event can repeat. It has a name starting with `NETCLAW-`, an owner and a removal plan.
- **FR-005** `pyats_rollback_config` must verify its result on IOS and IOS XE. It must not claim a verified rollback on other platforms.
- **FR-006** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** On a live Catalyst 9300, an applet is added, fires on a real event, is seen in the run history and is removed, with no configuration left behind.
- **SC-002** On the same switch, a rollback undoes an added, a changed and a removed line, and the configuration matches.

## Out of scope

Tcl and Python policies, applets that fix problems automatically, and platforms other than IOS XE.

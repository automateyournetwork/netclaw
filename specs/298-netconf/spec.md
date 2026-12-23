# NETCONF changes that undo themselves

**Feature branch** `298-netconf` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Preview a change on the device (P1)

An engineer wants to know exactly what a change would do. The device validates it and NetClaw shows each value that would be added or removed. Nothing is applied.

### US2 · Apply a risky change safely (P1)

An engineer approves a change that could cut off access. NetClaw applies it with a time limit, checks the network and then keeps it. If NetClaw loses contact, the device restores the earlier configuration by itself.

1. **Given** a pending change, **when** it is kept in time, **then** it stays after the limit has passed.
2. **Given** a pending change, **when** it is undone or nobody acts, **then** the earlier configuration returns.
3. **Given** someone else's uncommitted edits on the device, **when** a change is requested, **then** NetClaw refuses and leaves those edits alone.
4. **Given** an invalid change, **when** it is submitted, **then** the device's reason is shown and nothing is applied.

### US3 · Read selected YANG data (P2)

NetClaw reads chosen fields over NETCONF where RESTCONF is not enabled.

## Requirements

- **FR-001** Add `pyats_netconf_get`, `pyats_netconf_change` and `pyats_netconf_finish` to the pyATS MCP.
- **FR-002** Preview is the default. Every applied change is a confirmed commit with an ID, limited to between 30 seconds and one hour.
- **FR-003** The change can be kept or undone from another process, because each bridge call starts a new one.
- **FR-004** Refuse replace operations and the removal of whole sections. Never discard another person's candidate edits.
- **FR-005** Add a `pyats-netconf` skill that requires approval between preview and apply, and a check before keeping.
- **FR-006** Pin the commit merged to upstream `main`, and update the tool count, catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** On a live Catalyst 9300, through the NetClaw bridge: preview, apply and keep, with the change still present after the limit.
- **SC-002** On the same switch: an undone change and an expired change both restore the earlier configuration.

## Out of scope

Enabling the candidate datastore on devices, NETCONF notifications (spec 302), and other vendors, which have their own skills.

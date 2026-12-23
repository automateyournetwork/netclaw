# Live telemetry from IOS XE over gNMI

**Feature branch** `302-live-telemetry` · **Created** 2026-12-23 · **Status** In progress

## User scenarios and testing

### US1 · Watch a value change on a Catalyst switch (P1)

An engineer wants to see CPU load, counters or port state while a problem happens. NetClaw subscribes over gNMI, reports values with their paths and times, and then cancels the subscription.

1. **Given** an IOS XE target, **when** NetClaw subscribes, **then** every update has the YANG path and a value, not raw text.
2. **Given** a cancelled subscription, **when** NetClaw checks the switch, **then** the subscription is gone.

### US2 · Read exactly the data that was asked for (P1)

1. **Given** a request for state data only, **when** NetClaw reads, **then** the device receives that filter.
2. **Given** a response over the size limit, **when** NetClaw reads, **then** it says so and returns no broken data.

## Requirements

- **FR-001** Add `cisco-iosxe` to the gNMI server, with port 9339, JSON_IETF and the origin that native paths need.
- **FR-002** Send `data_type` to the device, and refuse unknown values.
- **FR-003** Parse subscription updates into paths and values for every vendor.
- **FR-004** Return a valid result when a response is too large.
- **FR-005** Test the server against a real local TLS gNMI server in CI.
- **FR-006** Update the existing `gnmi-telemetry` skill. Do not add a second telemetry skill.

## Success criteria

- **SC-001** The new tests fail on the previous code and pass on the new code.
- **SC-002** On a live Catalyst 9300, NetClaw reads one value, receives at least three samples of it, cancels, and the switch no longer lists the subscription.

## Out of scope

Configured (dial-out) telemetry, gNMI Set, storing samples, and configuring gNMI on the device.

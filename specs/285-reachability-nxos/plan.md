# Implementation plan

Use a fixed NX-OS command set and filter interface configuration before persistence. Preserve operational VRF, address family and forwarding selections. Normalize attached, local, discard, recursive and equal-cost next hops. Join interface bindings to family-specific ordered ACLs. Feed VLAN, aggregate and redundancy facts into topology. Use the existing tenant, transport, time and result limits in full and targeted modes.

## Constitution check

The engine stays deterministic and standard-library only. Read-only collection uses operator-owned testbed credentials and existing host verification. No new active commands or protected contract changes. No public lab data.

## Tasks

Complete the [task ledger](tasks.md) in order. Record executed gates and remaining live dependencies in [verification](verification.md).

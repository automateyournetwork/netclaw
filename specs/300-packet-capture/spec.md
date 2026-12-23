# Packet capture on a switch port

**Feature branch** `300-packet-capture` · **Created** 2026-12-23 · **Status** Complete

## User scenarios and testing

### US1 · See whether packets arrive (P1)

An engineer asks whether traffic reaches a port or the CPU. After approval, NetClaw takes a small capture and summarizes it.

1. **Given** traffic on a port, **when** NetClaw captures, **then** it returns one line per packet and a pcap that standard tools can open.
2. **Given** no matching packet, **when** the time runs out, **then** NetClaw says that this proves nothing by itself.
3. **Given** any outcome, **when** the call ends, **then** no capture is left on the device.

### US2 · Look deeper (P2)

An engineer opens the pcap with the existing `packet-analysis` skill.

## Requirements

- **FR-001** Add `pyats_packet_capture` to the pyATS MCP, for one physical port or the control plane, with limits on time, packets and bytes.
- **FR-002** Use no file server and no device flash. Keep the pcap in a private file.
- **FR-003** Remove the capture from the device after success and after failure.
- **FR-004** Add a `pyats-packet-capture` skill that asks for approval first, and link it with `packet-analysis` and the lab capture skills.
- **FR-005** Pin the commit merged to upstream `main`, and update the catalog, counts, indexes and release files together.

## Success criteria

- **SC-001** Through the NetClaw bridge on a live Catalyst 9300, a port capture and a filtered capture finish, and the device has no capture left.
- **SC-002** A standard tool opens the pcap and shows the same number of packets.

## Out of scope

Long or continuous captures, SPAN, IPv6 filters, platforms other than IOS XE.

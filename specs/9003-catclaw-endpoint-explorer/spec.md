# Spec 9003: CatClaw endpoint explorer

Status: card, routes and local Ask/Evidence shipped in NetClaw 2.3 (source 2.2.9). Parts remain open (see tasks.md).
Origin: owner request of 2026-12-30, recorded in [HANDOFF.md](HANDOFF.md). Evidence: [EVIDENCE.md](EVIDENCE.md).

## Problem

An operator who asks "where is this device?" has to join the MAC address table, the ARP table and the IPv6 neighbour table by hand, and may not notice that a missing row, a different VRF or a failed read changes the answer.

## Requirements

- FR-1 Read the dynamic MAC, ARP and IPv6 neighbour tables from the switch CatClaw runs on, with search, filters, sort, pagination and total, matched and shown counts.
- FR-2 Join them into one view that carries the VRF and VLAN through every join. Classify rows as host, gateway, unresolved, static, ARP-only, multicast, invalid or routed. Only learned hosts are shown as hosts.
- FR-3 Trace from an IP, MAC, port or VLAN to the port, trunk or bundle, and the neighbour. An ambiguous result keeps every candidate. A gateway is never shown as an endpoint.
- FR-4 Report a move only when the same MAC in the same VLAN is seen on a different port. A disappearing row, a failed read or one sample is not a move. Report duplicate-IP evidence. Label retained history.
- FR-5 Distinguish successful-empty, stale, partial, unsupported and failed reads.
- FR-6 Provide local Ask and Evidence actions for five fixed questions.
- FR-7 Read-only: every command passes the existing show-command policy. No generic CLI, no device write, no scanning.
- FR-8 Privacy: client rows are served only on session-guarded, no-store routes. The shared card route and the posture cache carry counts only. No raw identifiers go to a model, to federation, or to logs.
- FR-9 Federation freshness (added 2026-12-30): the Border re-advertises its inventory to federated peers every 90 seconds (`NETCLAW_ADVERTISE_REFRESH_S`, 0 disables) and skips peers a Nexus parent publisher already covers.

## Out of scope for this release

VLAN/SVI view, VLAN-to-port membership, per-VRF longest-prefix routes, interface errors and spanning-tree state in the trace, the visualisation chain, chat-window routing, DHCP snooping, device tracking and 802.1X correlation, EVPN capability check, phone layout check, packaged kit and redacted screenshots. Tracked in tasks.md.

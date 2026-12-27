---
name: edge-packet
description: "Capture and analyse packets on the Edge Border's Catalyst 9300 (Embedded Packet Capture + Packet Buddy). Use when asked to capture traffic, find why a flow fails, check retransmissions, resets, DNS or TLS errors, or DSCP marking on the switch."
version: 1.0.0
license: Apache-2.0
tags: [packets, pcap, epc, catalyst-edge, troubleshooting]
---

# Edge packet capture

A Border function (not a member). The Border proposes, a human approves, the Border captures on the switch, pulls the file into its private data directory and removes it from the switch.

## Steps
1. `capture_propose(interface, src and/or dst, protocol, duration)`: a filter is mandatory (any/any is refused). Caps: 60 s, 10000 packets, 20 MB buffer, 3 stored pcaps, 50 MB total. The Border's own AppGig/management interface is refused. Nothing happens on the switch yet.
2. Tell the operator the proposal id; a signed-in approver approves and applies it on /edge. You can never approve or apply. Follow it with `change_status`.
3. A capture is refused if the switch CPU is above 70%.
4. `capture_status` lists stored pcaps; `capture_analyze(name)` returns a bounded summary: protocol hierarchy, top conversations, TCP retransmissions/resets/zero-window, DNS failures, TLS alerts, DSCP marks.

## Rules
- Pcaps are private to this Border; never offer to send one to a peer. Share only the summary, and only if a grant allows it.
- Summaries contain no payload bytes; do not try to extract payloads.
- For ad-hoc pcaps from elsewhere use the `packet-analysis` skill (Packet Buddy MCP).
- Status: fixture-tested; the exact `match ipv4` syntax and SFTP from `flash:` are unverified on the real switch.

---
name: edge-diag
description: "Network diagnostics from the Edge Border's Catalyst 9300: ping, traceroute, route/CEF/ARP/MAC lookup, transceiver optics (DOM), port error counters and the approval-gated TDR cable test. Use when asked whether a host is reachable, where packets are lost, why a link has errors or flaps, or whether a cable or optic is bad."
version: 1.0.0
license: Apache-2.0
tags: [ping, traceroute, tdr, optics, errors, catalyst-edge, troubleshooting]
---

# Edge diagnostics

Probes run FROM THE SWITCH (not from the Border). Everything is read-only except the TDR, which is only ever a proposal a human approves.

## Tools
| Tool | What it answers |
|---|---|
| `diag_ping(target, vrf?, repeat?, size?)` | Reachability, loss %, min/avg/max ms. repeat 1-20, size 36-1500. |
| `diag_trace(target, vrf?, max_ttl?)` | Hop list and where replies stop (`silent_from`). max_ttl 1-30. |
| `diag_lookup(target, vrf?)` | Route (prefix, protocol, next hops), CEF entry, ARP/neighbour and the MAC-table port for one literal IP. |
| `diag_optics(interface?)` | DOM: temperature, Tx/Rx dBm, the device's own thresholds; `low_light` when Rx is low. |
| `diag_errors(interface?)` | Ports ranked by FCS/CRC, alignment, runts, Rcv/Xmit errors, late collisions. |
| `tdr_propose(interface, reason)` / `tdr_status(id)` | Propose a cable test and read the parsed result once applied. |

## Method (read-only first)
1. `edge_posture` / the Diagnostics card first: it already shows TDR faults, low light, rising errors and gateway loss.
2. **Ping the gateway before blaming the WAN.** Loss to the gateway is a local problem (port, cable, optic); loss only beyond it is upstream.
3. **Trace to find where loss starts.** `silent_from` is the first hop after which nothing answers. One silent hop in the middle that is followed by answers is just a router that does not reply to probes.
4. `diag_lookup` when a host is "unreachable": no route, a route to the wrong next hop, no CEF entry, no ARP or a MAC on an unexpected port each point to a different layer.
5. `diag_errors` twice a minute apart: rising FCS/alignment points at cable, duplex or optics; run `diag_optics` on fibre ports and look at `low_light`.
6. `tdr_propose` ONLY on a **copper** port that shows errors or flaps. Tell the operator plainly: **the test can drop the link for up to ~10 seconds** (and the port may be a trunk or uplink). Give the proposal id; a signed-in approver approves and applies it on /edge. You can never approve or apply. Then poll `tdr_status`.

## Rules and limits
- Targets are an IP address or a plain hostname; the management VRF and the switch's own management interface are refused. No extended ping.
- Rate limit: one probe per 3 seconds, 20 per minute across everyone. If told to retry, wait; do not loop.
- TDR is refused on AppGigabitEthernet, Vlan, Loopback, Port-channel and the management port. Fibre ports report "not supported".
- TDR statuses: Normal, Open, Short, Impedance mismatch, N/A. Open or Short with a length means the fault is about that many metres from the switch (with the stated tolerance). A TDR changes no configuration, so there is nothing to roll back.
- If `parsed` is null, read `raw` and say that the output was not recognised.
- Status: fixture-tested only. IOS XE syntax for IPv6/VRF ping and traceroute options and the TDR output layout are unverified on the real switch.

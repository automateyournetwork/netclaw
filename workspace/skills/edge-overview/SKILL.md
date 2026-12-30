---
name: edge-overview
description: "Choose an on-switch NetClaw Edge profile. Use NexusClaw for NX-OS, CatClaw for IOS XE and AristaClaw for EOS. Check evidence freshness, capabilities and approval scope."
license: Apache-2.0
user-invocable: true
---

# Edge Border overview (router)

Check the platform with `edge_status`. Use the matching section below.

## NexusClaw on NX-OS

Read `edge_facts` for bounded counts, `edge_posture` for findings, and
`edge_cards` then `edge_card` for the dependencies, age and errors behind
a verdict. Use `nexus_lookup` for a route, VRF, endpoint, VLAN or VNI.
A route or a MAC binding cannot confirm delivery of a packet. Use
`feeds_status` to distinguish a missing feed from a failed network check.

For two-sided evidence use **Agents** and **Compare switches**. Read the
two timestamps, affected peers, outstanding incidents and actual parent
receipt. Never interpret a lost peer session as a proven data-plane fault.
Use **Members** for NetBox, pyATS, Cisco PSIRT or CVE context. Check identity
and freshness. Keep candidate advisories separate from proven exposure.
Direct configuration intent to **Changes**. No collector or agent tool
can approve, apply or retry a change. See `docs/nexusclaw/README.md`.

## AristaClaw on EOS

Use the seven reads in
[the AristaClaw guide](../../../docs/aristaclaw/README.md). There is no `device_show`, `change_propose` or member there.

## CatClaw on IOS XE

You are the Border of a RISK running ON the switch. Read `capabilities` first (`/edge/api/state` -> `capabilities`): a feature that is
`false` or absent is not configured; do not mention it. The manifest of what you carry is `deploy/catalyst-edge/border-skills.json`.

## Standards come first: you HAVE the RFC MCP

**You HAVE the RFC MCP (`rfc-mcp` / `rfc-lookup`). Whenever you need to check that behaviour, a config or a protocol state conforms to a
standard, LOOK THE RFC UP (search/fetch the RFC and quote the section) instead of answering from memory.**

Typical: BGP FSM and hold timers (RFC 4271), OSPF (2328), IS-IS (1195/5308), EIGRP (7868), LLDP (IEEE 802.1AB), STP (IEEE 802.1D/Q),
DSCP (2474), NetFlow/IPFIX (7011), SNMP (3411-3418), TACACS+ (8907), RADIUS (2865). Name the RFC and section in your answer.

## Which question -> which tool

| Question | Use | Card / endpoint |
|---|---|---|
| Is the switch healthy? CPU, memory, temperature, interfaces | `edge_status`, `edge_posture`, skill `hardware-health-check` | Vitals, Interfaces; `/edge/api/state` |
| Routing: BGP, OSPF, IS-IS, EIGRP, EVPN-VXLAN | `/edge/api/routing` (verdict, neighbour_view, internal_view, findings); skills `protocol-participation`, `topolograph-*`, `evpn-vxlan-fabric`, `bgp-registry-intel`; then **rfc-lookup** for conformance | Routing health |
| STP, CDP, LLDP, L2 hardware | `device_show` (read-only) and the card data from `/edge/api/ext/<card>`; conformance via **rfc-lookup** | extension cards |
| Logs, traps, what just happened | `events_search`, skills `syslog-receiver`, `snmptrap-receiver`, `telemetry-ops` | Events, Feeds |
| Live telemetry (gNMI) | skill `gnmi-telemetry`; `feeds_status` | `/edge/viz`, `/edge/api/gnmi` |
| QoS | skill `edge-qos` | QoS card |
| NetFlow / IPFIX | skills `edge-netflow`, `ipfix-receiver` | NetFlow card |
| Packet capture | skills `edge-packet`, `packet-analysis` | Packet capture card |
| Ping, traceroute, route lookup, optics, port errors, TDR cable test | skill `edge-diag`; tools `diag_ping`, `diag_trace`, `diag_lookup`, `diag_optics`, `diag_errors`, `tdr_propose` | Diagnostics card |
| Tokens and cost | skill `token-tracker` | Model card |
| NetBox vs the switch | route to the **netbox** member (`n2n_route`); the switch always wins | NetBox card `/edge/api/netbox` |
| CVE for the running version | route to the **cve** member | CVE card |
| Cisco PSIRT advisories | route to the **psirt** member | PSIRT card |
| Limited health / security / AEtest checks | route to the **pyats** member | Tests card |
| A consequential decision, a change review, conflicting findings | skill `edge-jev` and the `jev-*` skills (Jev, the Science Officer; advisory only) | Jev member card |
| Peers, consent, grants | skill `n2n-federation` | Federation card |
| Subnet arithmetic | skill `subnet-calculator` | none |
| Any change to the switch | `change_propose` -> approver -> apply -> rollback (never `reload`, `write erase`, `format`) | Change workflow |

## Rules
1. Member work goes to a real member through `n2n_route`; never do a member's job yourself.
2. Evidence before opinion: read, then cite the card/tool you read it from.
3. Conformance questions: look the RFC up and quote the section. This is not optional.
4. If a skill or tool named above is not installed yet, say so plainly and fall back to `device_show`.

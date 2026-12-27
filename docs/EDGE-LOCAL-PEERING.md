# Local peering for the Catalyst Edge Border (BGP, OSPFv2, IS-IS, EIGRP)

One env block configures every NetClaw speaker in `protocol-mcp` for the private link of a
Catalyst Edge Border. All four speakers are **read-only neighbours**: they form adjacencies,
learn state and expose it over MCP. They never install routes in the host FIB and never
redistribute learned routes. The OSPFv2, IS-IS and EIGRP speakers originate only a loopback.

## Link plan

| Node | Address | Role |
|---|---|---|
| Catalyst switch | `172.31.254.1` | the switch's side of the private link |
| Border (NetClaw speaker) | `172.31.254.2` on `eth1` | all NetClaw speakers bind here |
| FRR lab router | `172.31.254.3` | lab peer for the same link |

## Env block

Each protocol keeps its own variable (the existing convention). Values here are one consistent
set for this link. Put them in the Border's protocol-mcp environment (for example the
supervisord program environment); do not put secrets in this block.

```bash
# --- shared identity ---------------------------------------------------------
NETCLAW_ROUTER_ID=10.255.254.2          # BGP identifier; also used as OSPFv2/EIGRP router id below
NETCLAW_LOCAL_AS=65010                  # NetClaw Border AS; also its federation identity as65010-<router-id> (the switch is AS 65020)
NETCLAW_LAB_MODE=false                  # keep false: no route injection

# --- BGP (existing speaker; passive collector) -------------------------------
# peer "as" values are placeholders: use the real ASNs of the switch and FRR router
NETCLAW_BGP_PEERS='[{"ip":"172.31.254.1","as":65101,"passive":true},{"ip":"172.31.254.3","as":65103,"passive":true}]'

# --- OSPFv2, area 0 (spec: docs/ospf-speaker.md) ------------------------------
NETCLAW_OSPFV2='{"router_id":"10.255.254.2","area":"0.0.0.0","loopbacks":["10.255.254.2"],"interfaces":[{"name":"eth1","network_type":"broadcast","cost":10,"hello_interval":10,"dead_interval":40,"passive":false}]}'

# --- IS-IS, level 2 (spec: docs/isis-speaker.md) ------------------------------
NETCLAW_ISIS='{"interface":"eth1","system_id":"0000.0000.0002","area":"49.0001","network_type":"broadcast","loopback":"10.255.254.2/32","hostname":"netclaw-border"}'

# --- EIGRP AS 100 (spec: docs/eigrp-speaker.md) -------------------------------
NETCLAW_EIGRP='{"asn":100,"interface":"eth1","address":"172.31.254.2","router_id":"10.255.254.2","originate":["10.255.254.2/32"]}'
```

Notes:

- **BGP passive/collector.** `"passive": true` makes NetClaw wait for the neighbour to connect
  instead of dialling out; the neighbour must have `neighbor 172.31.254.2 remote-as <NETCLAW_LOCAL_AS>`.
  NetClaw only receives and reports (`bgp_get_peers`, `bgp_get_rib`). Do not call
  `bgp_inject_route`, `bgp_withdraw_route` or `bgp_adjust_local_pref` on this link. The
  existing speaker has no separate "advertise nothing" switch, so collector behaviour is a
  convention enforced by passive mode plus not calling the write tools.
- **Router id** is a loopback-style address (`10.255.254.2`), not the link address, so it is stable.
  The OSPFv2 loopback, IS-IS loopback and EIGRP origination all use that same `/32`; the three
  IGPs therefore advertise one prefix. Use distinct loopbacks if the peers must tell them apart.
- **IS-IS** `network_type` is `broadcast` for an Ethernet link to the switch. Use
  `point-to-point` only if the switch interface is configured with `isis network point-to-point`.
  System ID `0000.0000.0002` and area `49.0001` must not collide with the peers.
- **Switch-side requirements** (configure on the peer, not by NetClaw): OSPF area 0 with
  matching hello/dead timers on the link; `router isis` with `is-type level-2-only` and a
  matching area; `router eigrp` classic AS 100 with default K-values and no authentication.
  OSPFv2 and EIGRP authentication are not supported by the speakers (null auth only).
- **Privileges.** OSPFv2 (raw IP 89), IS-IS (`AF_PACKET`) and EIGRP (raw IP 88) need root or
  `CAP_NET_RAW` and Linux. If the socket cannot be opened the tools return the init error and
  the rest of protocol-mcp keeps running. IS-IS and EIGRP start lazily on the first tool call
  (`protocol_summary` triggers them); OSPFv2 starts on first init as well.
- **Verify.** `protocol_summary` reports `bgp`, `ospfv2`, `isis`, `eigrp`. Then
  `ospfv2_get_neighbors`, `isis_get_adjacencies`, `eigrp_get_neighbors`, `bgp_get_peers`.
- **Scope.** This document is configuration only. Nothing here was applied to a device; whether
  the switch accepts these adjacencies is not verified by this change.

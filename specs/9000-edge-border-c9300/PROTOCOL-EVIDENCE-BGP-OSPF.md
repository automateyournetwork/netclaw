# Evidence: BGP overlay and OSPF underlay between the Catalyst 9300 and frr_lab

Date: 2026-12-24. LAB MODE, not PROD MODE. Applied by direct CLI (owner instruction), saved with `write memory`, no reload.
Routers: `cat9300` (IOS-XE, AS 65020, router-id 10.255.10.1) and `frr-lab` (FRR 10.2.1 in IOx, AS 65100, router-id 10.255.100.1).
Link: VLAN 3999, `172.31.254.0/29` (switch .1, FRR .3, NetClaw Border .2, not yet speaking).
Raw captures were kept in the session scratchpad (switch: 253 lines, FRR: 198 lines); the lines below are quoted from them.

## Verdict

| Protocol | Healthy? | Proof |
|---|---|---|
| BGP overlay (65020 to 65100) | Yes | Both ends `Established`, up 5-6 min, 0 resets since first establishment, hold 180 / keepalive 60, 1 prefix each way |
| OSPF underlay (area 0) | Yes | Switch: neighbour 10.255.100.1 `FULL`, DR is 172.31.254.3, BDR is .1. FRR: neighbour 10.255.10.1 `Full/Backup`. 3 LSAs in both databases (2 router, 1 network); SPF ran 4 times on each |
| Data plane | Yes | Loopback to loopback ping 100 percent, 1 ms; traceroute 1 hop |

## Control plane, switch side

- `show ip bgp neighbors 172.31.254.3`: `BGP state = Established, up for 00:05:35`; `Last reset never`; prefixes current 1 / total 1.
- `show ip bgp`: `10.255.10.1/32` local (weight 32768); `10.255.100.0/24` via 172.31.254.3, path `65100 i`.
- `show ip route bgp`: `B 10.255.100.0/24 [20/0] via 172.31.254.3`.
- `show ip ospf`: process 1, ID 10.255.10.1, Area 0, 3 LSAs, SPF 50/200/5000 ms throttles.
- `show ip ospf neighbor detail`: `State is FULL`, DR 172.31.254.3, BDR 172.31.254.1.
- `show ip route 10.255.100.1`: known via `ospf 1`, distance 110, metric 1.
- `ping 10.255.100.1 source Loopback100 repeat 5`: 5/5, 1/1/1 ms. `ping ... source Vlan3999`: 3/3.
- `traceroute 10.255.100.1 source Loopback100`: 1 hop, `[AS 65100]`.

## Control plane, FRR side

- `show bgp neighbors 172.31.254.1`: `BGP state = Established, up for 00:06:39`.
- `show ip bgp`: `10.255.10.1/32` via 172.31.254.1 path `65020 i`; `10.255.100.0/24` local.
- `show ip ospf`: router-id 10.255.100.1, 1 fully adjacent neighbour, 3 LSAs.
- `show ip ospf neighbor detail`: `Full/Backup`.
- `ping -c 4 -I 10.255.100.1 10.255.10.1`: 0 percent loss, 0.5/1.7/5.2 ms.

## Observations worth knowing

1. FRR already shows the effect of sharing prefixes between protocols: `10.255.10.1/32` is in the RIB as OSPF `[110]` and BGP `[20]`, and the BGP entry is selected (`B>*`). The same holds for `10.255.100.1/32` (connected beats OSPF 110 and EIGRP 90). With no redistribution this is plain administrative distance, but it means the RIB cannot show each protocol "owning" a route. The next step gives every protocol its own loopback prefix.
2. FRR's `eigrpd` also lists `172.31.254.0/29` as `E [90]` with no peer, because the switch has no EIGRP process yet.
3. The NetClaw Border is still `Active` on the switch and `Connect` on FRR: it has no speaker running with this peering config, and needs a restart with new Border env (owner said a Border restart is safe now).

## Reproduce (read-only)

Switch: `show ip bgp summary`, `show ip ospf neighbor`, `show ip route`, `ping 10.255.100.1 source Loopback100`.
FRR (`app-hosting connect appid frr_lab session /bin/sh`): `vtysh -c "show bgp summary"`, `vtysh -c "show ip ospf neighbor"`, `vtysh -c "show ip route"`.

## Rollback

Switch: `no router bgp 65020`, `no router ospf 1`, `no interface Loopback100`, then `write memory`.

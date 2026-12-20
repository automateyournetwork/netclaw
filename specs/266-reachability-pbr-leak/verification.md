# Verification

## Offline
`tests/reachability/test_reachability_pbr_leak_266.py` (12 tests):
- route-map parsing: sequence order, AND/OR matching, VRF next hop, unsupported clauses, IPv4 and IPv6 interface policies;
- a matching policy overrides the table (R1 → R3 → R2 instead of R1 → R2) and cites the route map; asymmetric return is reported;
- non-matching packets, deny entries and unusable next hops follow the table (the first usable next hop wins);
- AND across statements and OR within one;
- an unsupported clause (`verify-availability`) or an undefined match list makes the hop unknown (INDETERMINATE);
- `set ip default next-hop` applies only without an explicit route;
- router-originated traffic is not policy-routed;
- route parser: `via N (VRF)` next hops, same-VRF annotations ignored, static `global`, `tag`/`name` values;
- leaking by next-hop VRF, by egress interface, and to the global table, each reported with how;
- without the leak the VRFs stay separate (BLOCKED, no route in VRF A);
- `set vrf` selects another table; IPv6 PBR is named, not assumed.

`tests/reachability`: 145 passed in the contract environment. With the protected reachability tests (spec 261), 164 passed. The v1 pyATS adapter is unchanged.

## Live (2026-12-20), DevNet always-on IOS-XE, read-only
"10.8.8.9 → 10.10.20.50 tcp/22": 7 commands, ALLOWED, delivered on GigabitEthernet1. The real route table and configuration parsed under the new route and route-map parsers (0 route maps, 0 leaked next hops, so `routing_policy` is empty). The device has no PBR or extra VRFs, and devices are never configured, so policy routing and leaking are qualified on fixtures. Evidence is in `~/.local/share/netclaw/spec266-20261220/` (0600).

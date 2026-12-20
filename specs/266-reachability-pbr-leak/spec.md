# Spec 266: Policy-based routing and route leaking (issue #481 milestone 14; AC19) — 2.1.43

#481 stays open.

- **FR-1 (PBR parsing):** `route-map NAME permit|deny SEQ` entries are read in sequence order, along with `match ip address`, `set ip next-hop`, `set ip default next-hop`, `set ip vrf V next-hop`, `set vrf V` and `set interface`. The parser also reads `ip policy route-map` and `ipv6 policy route-map` on interfaces. Every other match or set clause is recorded as unsupported, not dropped.
- **FR-2 (PBR evaluation):** a packet entering a policed interface is evaluated before the routing table:
  - `match ip address` lists are ORed within one statement, and separate statements are ANDed. An entry with no match clause matches everything.
  - The first matching entry decides. A deny entry, or no matching entry, means normal routing.
  - A route map that is applied but not defined also means normal routing, and this is reported.
  - `set ip next-hop` uses the first listed next hop on an attached, up network. If none is usable, normal routing applies.
  - `set ip default next-hop` applies only when the table has no explicit route; a default route does not count as explicit.
  - `set ip vrf V next-hop` resolves the next hop in VRF V.
  - `set vrf V` looks the destination up in VRF V.
  - `set interface` uses the first listed interface that is up.
- **FR-3 (honesty):** the hop ends `unknown` in any of these cases: the matching entry uses an unsupported clause; a match list is undefined or undecidable; IPv6 PBR is applied. The verdict is then INDETERMINATE. Policy routing that cannot be evaluated is never treated as absent.
- **FR-4 (scope):** interface policy routing applies only to packets that enter the interface. Router-originated traffic (`ip local policy`) and packets addressed to the router are not policy-routed. Return paths are evaluated with the same rules.
- **FR-5 (route leaking):** in VRF A's table, a next hop shown as `via N (B)` resolves in VRF B. A static route with `global` resolves in the global table. A route in VRF A whose egress interface is in VRF B moves the packet into VRF B. Every change of VRF is reported with how it happened.
- **FR-6 (output):** `routing_policy` in the result lists policy-routing decisions and VRF changes, with path, hop and evidence. Hop details name the route map and sequence. The explanation states both.

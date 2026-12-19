# Spec 265: IPv6 analysis (issue #481 milestone 13; AC02) — 2.1.42

#481 stays open.

- **FR-1 (collection):** an IPv6 question collects `show ipv6 route`, `show ipv6 interface brief`, and `show ipv6 route vrf <name>` for each VRF the device's configuration declares. An IPv4 question collects none of these. A cached IPv4-only collection is refreshed for an IPv6 question. Per-VRF commands must match `^show ipv6 route vrf [A-Za-z0-9_.:-]{1,32}$`. The invalid `show ipv6 route vrf *` is removed from the allowlist.
- **FR-2 (parsing):**
  - the IOS-XE IPv6 route format (header per table, code and prefix with `[ad/metric]`, `via` lines);
  - next hops normalized, and link-local next hops keep their interface;
  - unknown codes and lines are refused, not skipped;
  - `show ipv6 interface brief` addresses, link-local included;
  - `ipv6 address` and `ipv6 traffic-filter` in the configuration.
- **FR-3 (model):** IPv6 routes join the same per-VRF tables as IPv4, with lookups by address family. Interface IPv6 address lengths come from the configuration, else the connected route. An unreadable IPv6 table is a per-device IPv6 limitation; the device's IPv4 evidence stays.
- **FR-4 (link-local):** a link-local next hop resolves to the managed device that shares a global network on that link. If that is ambiguous, the path ends `unknown` at the last verified hop.
- **FR-5 (policy):** IPv4 access lists never filter IPv6. An applied IPv6 traffic filter becomes an `unknown` check (CONDITIONAL, with a hypothesis) until IPv6 lists are evaluated.
- **FR-6 (BIG-IP):** IPv6 self IPs, and `default-inet6` as `::/0`.
- **FR-7:** routing recommendations (spec 264) pick next hops in the destination's address family and ignore link-local networks.

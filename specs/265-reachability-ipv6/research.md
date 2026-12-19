# Research

- **`show ipv6 route vrf *` does not exist on IOS-XE.** The live probe returned `% IPv6 routing table * does not exist`. NAPALM's EOS driver notes the same for EOS. Per-VRF tables are therefore read one VRF at a time, for names the device's own configuration declares, under a strict name pattern.
- **Cost.** Two or more extra commands per device would be spent on every IPv4 question. Collecting IPv6 evidence only when the question is IPv6 keeps the IPv4 budget unchanged.
- **Link-local next hops.** IOS commonly installs IGP and static IPv6 routes via `FE80::x, <interface>`. A link-local address is unique only on its link, so ownership is resolved by sharing a global network on that link. Two candidates means stopping, never picking one.
- **IPv4 lists and IPv6 packets.** Evaluating an IPv4 `deny ip any any` against an IPv6 packet would wrongly block it. IOS applies `ip access-group` to IPv4 only. IPv6 `traffic-filter` lists use a different syntax (implicit permits for neighbor discovery), so they are named but left unevaluated rather than approximated.

# Verification

## Offline
`tests/reachability/test_reachability_ipv6_265.py` (10 tests):
- the route parser (connected, local, static via link-local, Null0, VRF OSPFv3, refusals);
- the interface parser;
- a two-router IPv6 flow across a link-local next hop and back;
- a missing IPv6 route that is BLOCKED, with an IPv6 recommendation;
- IPv4 lists that don't filter IPv6, and an IPv6 filter that makes the result CONDITIONAL;
- link-local disambiguation by shared link, and stopping when it is ambiguous;
- an unreadable IPv6 table that keeps IPv4;
- IPv6 collection only for IPv6 questions, with the VRF command pattern;
- a cache refresh for IPv6;
- BIG-IP `default-inet6`.

`tests/reachability`: 133 passed. Protected reachability (spec 261): 19 passed.

## Live (2026-12-19), DevNet always-on IOS-XE, read-only
- Probe: `show ipv6 route` and `show ipv6 interface brief` parsed exactly as the parsers expect. `show ipv6 route vrf *` was rejected by the device, which confirmed the allowlist fix.
- "can 2001:db8:88::9 reach 2001:db8:77::1 on icmp": 9 commands (7 IPv4 plus 2 IPv6). Parsed without error. INDETERMINATE, because the device has no IPv6 addressing, so the source is not in the evidence.
- The IPv4 question that followed reused the same cache (0 commands).

The lab devices have no IPv6 addressing (and devices are never configured), so IPv6 forwarding is qualified on fixtures. Evidence is in `~/.local/share/netclaw/spec265-20261219/` (0600).

# Research

- **IOS IPv6 access lists** end with implicit `permit icmp any any nd-na`, `permit icmp any any nd-ns` and `deny ipv6 any any`, so neighbor discovery survives a deny-all list. `show ipv6 access-list` prints entries as `permit tcp ... (N matches) sequence S`. An applied filter whose list is not defined passes traffic.
- **ASA 9.x access lists are unified:** `any` matches IPv4 and IPv6, `any4` and `any6` match one family each, and IPv6 addresses appear as `host X:Y::Z` or `X:Y::/len`. Network objects may hold IPv6 `host` or `subnet` values.
- **AON sandbox (2026-12-20):** no IPv6 traffic filter is applied, so the collector rightly does not read IPv6 lists there. The engine is qualified offline.

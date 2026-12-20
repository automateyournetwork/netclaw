# Verification

## Offline
`tests/reachability/test_reachability_ipv6_acl_273.py` has 8 tests:
- the parser (sequences, matches, names, ranges, unsupported options, IPv4 lists excluded);
- a permit named with its hit count;
- the implicit deny and an explicit deny;
- an undecidable entry gives CONDITIONAL;
- an undefined list permits and a remark-only list denies;
- prefix mismatch, ICMPv6 types and IPv4 identities;
- collection only when a filter is applied;
- ASA unified lists (objects inside groups, IPv6 prefixes, `any4` and `any6`, IPv4-only groups, time ranges, the implicit deny);
- ASA security levels.

The spec 265 test that names an unevaluated filter still holds when the list is not collected.

Results: reachability, protected and setup tests, 249 passed. The venv without paramiko: 225 passed, 1 skipped.

## Live (2026-12-20), DevNet always-on IOS-XE, read-only
- IPv4 regression: ALLOWED, 7 commands (unchanged).
- An IPv6 question: IPv6 routes and interfaces read (9 commands). `show ipv6 access-list` was not read because no traffic filter is applied, as designed.

Evidence is in `~/.local/share/netclaw/spec273-20261220/` (0600).

# Verification

## Offline
- `tests/reachability/test_reachability_acl_256.py`: 16 tests.
  - Parsing: configuration and show output, remarks, unsupported entries, standard `wildcard bits` form, non-IPv4 lists ignored.
  - Ordered evaluation and the implicit deny.
  - Matching: wildcards (non-contiguous), every port operator, port ranges partly covered, nested network and service groups, undefined groups.
  - Unknown fields: the client port, unsupported entries, `established`.
  - Engine: an outbound deny with root cause and advisory remediation; an inbound implicit deny on the next device; a first-hop ingress list.
  - Return traffic, both allowed through `established` and blocked.
  - Conditional cases: an unknown source port, a NAT interface.
  - Router-originated traffic exempt from outbound lists; operational lists preferred, with hit counts and a conflict.
  - Protocols matched exactly; an empty list permits (real output).
- `tests/reachability`: 58 passed, including the milestone 1 suite (an undefined applied list now permits and is reported; collection runs one more command).

## Live, read-only (2026-12-19)
- **DevNet always-on IOS XE sandbox (17.15.4c):** six allowlisted commands collected into a private 0600 cache at `~/.local/share/netclaw/issue481-acl-20261219/`.
  - `show ip access-lists` parsed: 2 lists, 0 entries.
  - Two analyses, an inbound tcp/22 to Loopback88 and a router-originated tcp/443 out of Gi1, both ALLOWED, with no list on the path. Results are kept in the same directory.
- **No live deny yet:** no available device has an applied list, and the sandbox and workshop devices are read-only. This is stated in `docs/REACHABILITY.md`.

# Plan

1. `acl6.py`: parser, packet identity, ordered evaluation with IOS implicit entries, ASA object resolution.
2. IOS: collect `show ipv6 access-list` when a traffic filter is applied; evaluate in `_acl_checks`.
3. ASA: IPv6 objects in `parse_config`; `decide6`; the engine uses it for IPv6 flows.
4. Tests, live regression, docs, release 2.1.50.

## Tasks
- [x] Parser and evaluator
- [x] IOS wiring
- [x] ASA wiring
- [x] Tests, live, docs, release

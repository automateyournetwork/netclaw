# Verification

## Offline
`tests/reachability/test_reachability_remediation_264.py` (10 tests):
- no route: prefix, VRF, next hop, static and dependencies;
- a missing return route as a dependency;
- the return direction;
- a shared OSPF as the mechanism;
- a discard route;
- a down interface;
- a loop that excludes devices inside it;
- an unknown prefix that is asked for, not invented;
- route leaking from another VRF;
- stale evidence and access-list causes, which get nothing.

`tests/reachability`: 123 passed. `tests/n2n/test_protected_reachability_261.py`: 19 passed (the engine digest is computed, not pinned).

## Live (2026-12-19), DevNet always-on IOS-XE, read-only SSH
- 10.8.8.9 to 198.51.100.77 icmp: INDETERMINATE through the default route to an unmanaged next hop. No root cause, so no routing recommendation.
- 10.8.8.9 to 10.10.20.50 tcp/22: ALLOWED. No recommendation.

The device has only a default VRF with a default route, so it has no confirmable routing fault. Positive cases are fixture-qualified (see research). Evidence is in `~/.local/share/netclaw/spec264-20261219/` (0600).

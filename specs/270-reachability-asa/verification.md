# Verification

## Offline
`tests/reachability/test_reachability_asa_270.py` has 19 tests:
- parsers: route, failover, context, configuration and VPN;
- the command allowlist and packet-tracer validation;
- access-list rewriting, including object-group ports and time ranges;
- the security-level default with PAT and a stateful reply;
- lower to higher denied, with advice;
- a static-NAT server: the access list sees the real address, and object-group ports are matched;
- undecidable entries giving CONDITIONAL;
- the interface list then the global list;
- `inspect icmp`;
- identity twice NAT as the VPN exemption, and NAT rule order;
- a standby unit;
- contexts, with transparent excluded;
- packet-tracer: agrees, disagrees, not collected;
- collection: allowlist and budget;
- an IOS router in front of the ASA (ordered checks);
- DHCP outside addresses;
- a missing VPN exemption;
- working and failing reference comparison.

Results: `tests/reachability` plus protected reachability, 218 passed. The venv without paramiko: 196 passed, 1 skipped.

## Live (2026-12-20)
- No ASA is available, so ASA behavior is fixture-qualified from documented ASA 9.x output formats and platform behavior.
- Regression: the DevNet always-on IOS-XE gave ALLOWED with 7 commands, as before, and no device simulations. Evidence is in `~/.local/share/netclaw/spec270-20261220/` (0600).

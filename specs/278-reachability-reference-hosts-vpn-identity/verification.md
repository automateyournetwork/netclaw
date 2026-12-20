# Verification

## Offline
`tests/reachability/test_reachability_reference_hosts_278.py` has 8 tests:
- candidates from host entries on the same port (near hosts only, other ports excluded, source side too);
- a failing flow explained by a working neighbour (the security divergence names the denying entry; advice does not copy);
- other tenants' hosts excluded;
- pool members as references for each other;
- VPN diffs (reference only, different tunnel and state, none);
- identity diffs by role and attribute, and session versus no session;
- end-to-end: a guest compared with a working employee, with the dACL and security-group differences named;
- overlapping customer VPNs: VRF clarification, own tunnel only, independent failure, no cross-customer VPN in result or memory facts.

Results: reachability, protected and setup tests, 294 passed. The venv without paramiko: 270 passed, 1 skipped.

## Live (2026-12-20), DevNet always-on IOS-XE
- Regression: ALLOWED, 7 commands.
- `--compare` on an unroutable destination: INDETERMINATE, no candidates (none in the evidence), no error.

Evidence is in `~/.local/share/netclaw/spec278-20261220/` (0600).

# Verification

## Offline
`tests/reachability/test_reachability_ise_267.py` (10 tests):
- session, no-session, error and version parsers; downloadable ACL parsing; both name encodings;
- the path allowlist (CoA, disconnect, traversal, other ERS resources and injected names refused);
- a session as evidence with a permitting downloadable ACL (ALLOWED, check at the access device, `ise-mnt`/`ise-ers` evidence, security group limitation, no session for the destination);
- a denying downloadable ACL: BLOCKED, root cause at the access device with the user, advisory remediation, no routing recommendation;
- an unreadable downloadable ACL (ERS 302): CONDITIONAL with a hypothesis, never permit;
- the destination's downloadable ACL denying established replies blocks the return path;
- no session, failed authentication and an unreadable session;
- the collector's call order, ERS lookup and budget charge; `snapshot(ise=)`;
- the collector refusing a non-allowlisted path;
- the server reporting ISE settings without values and refusing to run without credentials.

With the protected reachability tests (spec 261): 174 passed. Setup component tests unchanged from main.

## Live (2026-12-20), DevNet ISE 3.2.0.542 sandbox over the DevNet VPN, read-only
- Probe: MnT Version 200 (XML); ActiveCount 0; a session query for an address without a session returned 500 "Session data is not available", now parsed as no session. ERS and OpenAPI answer 302 to the login page (disabled); the collector does not follow it and reports HTTP 302.
- CLI: "10.8.8.9 → 10.10.20.50 tcp/22" with `--testbed` (DevNet always-on IOS-XE) and `--ise`: ALLOWED, 10 commands (7 device + 3 ISE). `identity` reports no active session for either endpoint, citing `ise-mnt` evidence.
- MCP server function `analyze_flow` with `REACHABILITY_ISE*` settings: same result; `sources()` shows only booleans.
- The ISE password does not appear in the result, the MCP output or either cache file.

The sandbox has no active sessions and ERS is off; nothing is configured to create them (ISE and devices are never changed). Sessions with users, security groups and downloadable ACL evaluation are therefore qualified on fixtures built from the documented MnT and ERS formats. Evidence is in `~/.local/share/netclaw/spec267-20261220/` (0600).

# Verification

## Offline
`tests/reachability/test_reachability_netscaler_274.py` has 13 tests:
- the NITRO model (virtual servers, members, addresses, types);
- two legs with the SNIP source;
- the virtual server chosen by port, and an unserved port dropped;
- member DOWN, OUT OF SERVICE and UNKNOWN;
- a disabled virtual server;
- USIP, MAC mode and net profile;
- content switching;
- an applied ACL deny, with advice;
- configured but not applied ACLs as a conflict;
- SNIP and NSIP management access;
- a Secondary HA node;
- traffic domains;
- collection allowlist, budget and a refused resource.

The BIG-IP disabled-virtual-server test now also asserts BLOCKED.

Results: reachability, protected and setup tests, 262 passed. The venv without paramiko: 238 passed, 1 skipped.

## Live
No NetScaler was available. The DevNet always-on IOS-XE regression is unchanged (ALLOWED, 7 commands). Evidence is in `~/.local/share/netclaw/spec274-20261220/` (0600).

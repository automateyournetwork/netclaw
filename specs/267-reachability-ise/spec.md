# Spec 267: Cisco ISE identity and authorization evidence (issue #481 milestone 15; AC30) — 2.1.44

#481 stays open.

- **FR-1 (collection):** with `--ise host[:port]` (CLI) or `REACHABILITY_ISE` plus `REACHABILITY_ISE_USER`/`REACHABILITY_ISE_PASSWORD` (MCP server), the collector reads:
  - the ISE version;
  - the active session of each host endpoint of the question (MnT `Session/EndPointIPAddress/<ip>`);
  - the downloadable ACL a session received, if any (ERS search by name, then by id).

  Only allowlisted GET paths are accepted; change-of-authorization, disconnect and every other path is refused. Redirects are not followed, because ISE redirects a disabled API to its login page. Sessions are cached like device evidence and charged to the budget.
- **FR-2 (parsing):** the parser reads session fields (user, endpoint MAC, access device name and IP, port, authorization profiles, security group, posture, endpoint profile, method, passed and failed). It finds the downloadable ACL name in `#ACSACL#-IP-<name>-<hash>`. MnT's "Session data is not available" is a real "no session" answer. Any other error is an unreadable session (a limitation: identity unknown, not absent).
- **FR-3 (evaluation):** the access device applies the session's downloadable ACL to traffic the endpoint sends. The source's ACL is evaluated as the first check of forward paths; the destination's ACL is the first check of return paths, where TCP replies count as established. A deny blocks the path, and the root cause is placed at the access device with the user and endpoint. Unreadable contents (ERS off or ambiguous) give an `unknown` check: CONDITIONAL, with a hypothesis. An IPv4 ACL does not filter IPv6.
- **FR-4 (reporting):** `identity` lists each endpoint's session or the absence of one, with evidence (`ise-mnt` operational, `ise-ers` configuration). A failed authentication is a contributing factor. A security group is a limitation: SGACL is not evaluated.
- **FR-5 (configuration):** the new settings are added to the component catalog, `config/openclaw.json`, `config/installer-access.json` and `.env.example`. `sources()` reports only whether ISE and its credentials are set, never their values.

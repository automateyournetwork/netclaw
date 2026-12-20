# Spec 274: NetScaler (Citrix ADC) application delivery evidence (issue #481 milestone 22; AC34) — 2.1.51

#481 stays open. Read-only: NITRO GETs of allowlisted configuration resources (`netscaler.RESOURCES`). Credentials travel in the NITRO request headers; no session is created and nothing is configured.

- **FR-1 (collection):** one GET per resource, charged to the budget and cached. A refused resource is recorded with its HTTP status and reported as a limitation. Settings: CLI `--netscaler name=host` (NS_USER/NS_PASS); server `REACHABILITY_NETSCALER`, `REACHABILITY_NS_USER`, `REACHABILITY_NS_PASSWORD`.
- **FR-2 (routing):** NSIP, SNIP and MIP addresses (connected networks) and VIPs are owned addresses. Static routes are read from `route` and `route6`. Traffic domain n is routing context `td<n>`.
- **FR-3 (virtual servers):**
  - Load-balancing virtual servers with an address, and content-switching virtual servers with their default load-balancing target, are matched by protocol (from the service type) and port, an exact port before `*`.
  - A packet to a VIP address that no virtual server accepts is dropped with a root cause.
  - A disabled (OUT OF SERVICE) virtual server blocks the verdict. This also fixes the BIG-IP case, which named the root cause but left the verdict ALLOWED.
- **FR-4 (members):** bound services and service-group members with their state: UP is up, DOWN is down, OUT OF SERVICE or a disabled member is disabled, and anything else is unchecked (CONDITIONAL).
  - The source becomes the SNIP in the backend subnet, or the net profile's address, unless USIP is on (per service, or globally when the service does not say). With USIP, return routing through the NetScaler is a hypothesis.
  - MAC redirection mode keeps the destination.
- **FR-5 (ACLs):** extended ACLs are evaluated on every packet the NetScaler receives, by priority, on applied entries only (`kernelstate APPLIED`). An unmatched packet is allowed.
  - A deny is a root cause with advice.
  - Fields not evaluated (MAC, VLAN, interface, TTL, ICMP type, state) make the entry undecided.
  - Configured (enabled) entries that would decide differently are a `netscaler_acl_not_applied` conflict, with advice to `apply ns acls`.
- **FR-6 (management access):** traffic to an NSIP, or to a SNIP or MIP with management access enabled, is answered for SSH, telnet, GUI and SNMP when that protocol is enabled. Otherwise it is dropped. Other ports on those addresses are undecided.
- **FR-7 (HA):** the local `hanode` (id 0) Primary is active and Secondary is standby. A standby node gives the existing failover limitation and CONDITIONAL.
- **Not evaluated:** content-switching, responder and rewrite policies; persistence; GSLB; cluster mode; IPv6 extended ACLs (nsacl6); RNAT for server-initiated flows.

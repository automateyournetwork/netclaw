# Spec 248: Communication analysis core (issue #481, milestone 1) — 2.1.24

Issue #481 asks for one workflow that answers "can this source reach this destination on this port", finds the
blocking element with evidence and recommends a fix, across routing, firewalls, NAT, VPN and load balancers. The
issue suggests ten milestones and stays open until all 82 mandatory criteria are met. This spec is milestone 1
(shared request, evidence and result models) plus the IOS-XE and F5 parts of milestones 3 (routing) and 7
(application delivery), qualified on real lab devices.

## Requirements
- FR-1 Request normalization (section 4, AC01-AC03): plain language and JSON; IPv4/IPv6; protocol and port ranges;
  tenant, VRF and security context. Ambiguity raises a targeted question: no port is never "every port"; a name with
  several addresses, several VRFs, several tenants or several possible gateways are never chosen silently.
  Plain-language requests must preserve the entire source and destination hostname, including names
  beginning with hexadecimal characters. Resolution and clarification must use the same name as structured
  input. A colon may separate the destination from a recognized protocol or service with or
  without whitespace. Ignore a sentence-ending period after a CIDR prefix. Preserve IPv6
  separators and never accept a partial prefix.
  A single port or range must be valid in full. Plain-language `tcp 443 - 445` and `tcp 443-445`
  must select the same range. Ask for the port when a number or range is malformed, reversed
  or outside 0–65535, including `tcp 123456`. Never analyze a numeric prefix instead.
  Preserve complete VRF, tenant and customer labels, including `443(in vrf BLUE)` and
  `53[for tenant "ACME"]`. Matching straight quotes, smart quotes or backtick runs may
  surround requests, protocol expressions, range bounds or scope labels. Preserve
  separate and nested pairs. Validate a quoted number as one value, even inside
  nested quotes. Preserve a protocol after an explicit port, including `port 443/"tcp"`.
  A suffix must never hide an incomplete or invalid range. Malformed port expressions
  must prompt for clarification, including for ICMP.
  Apply the same bounds to JSON numbers and strings for source and destination ports.
  Booleans are invalid. Port lists and new shorthand are outside this correction.
- FR-2 Evidence and result model (sections 37-38, AC09, AC10): seven evidence classes, observation and collection
  times, freshness; verdict ALLOWED/BLOCKED/CONDITIONAL/INDETERMINATE with an explicit scope; root causes,
  contributing factors and hypotheses kept separate; credential lines removed from all stored evidence.
- FR-3 Routing (section 12-14, AC17-AC23): IOS/IOS-XE `show ip route vrf *` and BIG-IP `net/self`, `net/route`;
  longest-prefix match, recursive next hops, ECMP, Null0 discard, loops, down egress interfaces, VRFs, forward and
  return paths, asymmetric routing, configured-but-not-installed routes, unmanaged next hops with the last verified hop.
- FR-4 Application delivery (section 27, AC32-AC33): BIG-IP virtual servers matched by address, protocol and port;
  client-to-VIP and VIP-to-backend legs per pool member with health, address/port translation and SNAT; failed
  backends are never hidden by a working frontend; self-IP port lockdown is evaluated as a destination policy.
- FR-5 Not-yet-evaluated dimensions (ACLs and NAT rules on the path) are reported and make ALLOWED conditional.
- FR-6 Safety and budgets (sections 42-43, AC37-AC44, AC49-AC50): show-command and REST GET allowlists; device,
  command and time budgets charged per real command; private 0600 cache reused while fresh; no credential stored.
- FR-7 Acceptance matrix for all 82 criteria in `docs/REACHABILITY.md` (section 51.14).

## Out of scope here
Firewalls (ASA, FTD/FMC), ACI, ISE, NAT and VPN analysis, reference-flow comparison, NetScaler, HUD and protected
execution, memory reuse and the 300-device scale test are later milestones.

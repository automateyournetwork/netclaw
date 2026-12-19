# Spec 264: routing remediation recommendations (issue #481 milestone 12; AC59, AC60) — 2.1.41

#481 stays open.

- **FR-1:** only a *confirmed* routing root cause gets a recommendation: no route, a discard (Null0) route, a down egress interface, an unresolved recursive next hop, or a forwarding loop, in either direction. Stale evidence (no confirmed causes) and non-routing causes (access lists, port lockdown, NAT, VPN) get none.
- **FR-2 (prefix):** the connected network holding the destination on a managed device; otherwise the most specific non-default managed route covering it, with its source. Otherwise `prefix: null` and a `needs` entry.
- **FR-3 (VRF):** the failing device's VRF. If the prefix exists only in another VRF, the recommendation is route leaking (`route_leak: {from_vrf, to_vrf}`).
- **FR-4 (next hop):** a managed neighbor on an up, attached link that delivers or forwards the destination, and not straight back. Neighbors that deliver come first; up to three alternatives are listed. In a loop, devices inside the loop are excluded. For a down interface, the route's own next hop is used. If no neighbor qualifies: `next_hop: null` and a `needs` entry.
- **FR-5 (mechanism):** `interface` (down interface), `more-specific route` (discard), `route leaking`, a dynamic protocol both the device and the next hop already run, otherwise `static`.
- **FR-6 (dependencies):**
  - the egress interface up and the next hop resolvable;
  - the next hop forwarding onward;
  - the protocol adjacency and the advertisement of the prefix;
  - the leak in both directions;
  - a return route from the destination side ("none exists today" when absent);
  - for a discard route, keeping the summary;
  - always, re-analysis of policy, translation and VPN on the new path.
- **FR-7:** each recommendation is advisory (`kind: advisory`, "This analysis changes nothing"). It appears in `remediation` with `category: routing` and in the text explanation.

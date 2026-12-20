# Spec 269: Zones, logical contexts, topology provenance and stored conclusions (issue #481 milestone 17; AC09, AC12, AC13, AC16) — 2.1.46

#481 stays open.

- **FR-1 (zone evidence):** read `zone-member security` from interfaces. Collect `show running-config | section ^zone|^class-map type inspect|^policy-map type inspect|^parameter-map type inspect` only from devices with zone members; the main configuration command is never confused with it. Parse zones, zone-pairs, inspect class maps (match-any/all: access-group, protocol, nested class map) and inspect policy maps (inspect, pass, drop).
- **FR-2 (zone decisions):** at each hop, from the ingress interface's zone (or `self` for router-originated traffic) to the egress interface's zone (or `self` for traffic to the router), the IOS rules apply:
  - unzoned to unzoned: no decision;
  - zoned to unzoned: drop;
  - same zone without an intrazone pair: pass;
  - no zone-pair: drop;
  - `self` without a zone-pair: allow;
  - otherwise the first class that matches decides, and `class-default` drops by default.
- **FR-3 (state):** the replies of an inspected session pass the return path. `pass` is one-way, so a reply needs its own zone-pair. Undecidable classes, an unknown ingress interface or an uncollected policy section give `unknown`, which means CONDITIONAL. A zone denial is a root cause with zone wording and advisory remediation.
- **FR-4 (topology):** `topology` lists the nodes on the analyzed paths: device, interface, subnet, VRF, BIG-IP route domain, zone and HA group. Its edges are has_interface, in_routing_context, member_of_zone, attached_to, link and ha_member. Each edge carries evidence, a classification, and observation and collection times. Links between managed devices are inferred, with their own inferred evidence.
- **FR-5 (evidence classes):** inferred links and inferred HA active routers are `inferred` evidence; failover what-ifs are `simulation` evidence. Derived evidence takes the age of its sources, so it is never fresher than they are.
- **FR-6 (stored conclusions):**
  - The engine computes per-device evidence fingerprints (`evidence_fingerprints`).
  - `Store.apply` checks earlier conclusions for the flow (valid, superseded, expired or invalidated, each with a reason), invalidates conclusions for other flows whose devices' evidence changed, and stores the new conclusion.
  - The file is 0600, holds at most 500 entries, and contains no device output.
  - The CLI's `--conclusions`, or the cache directory by default (CLI and MCP server), selects the store.

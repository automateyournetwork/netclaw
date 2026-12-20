# Spec 270: Cisco ASA (issue #481 milestone 18; AC24-AC27, AC31, AC62-AC69, AC71) — 2.1.47

#481 stays open. Fixture-qualified: no ASA is available in the lab, and no device is ever configured.

- **FR-1 (evidence):**
  - Read `show version`, `show route`, `show interface ip brief`, `show running-config` and `show failover`. On a multi-context unit, also read `show context` from the system and the evidence of each context.
  - Only `asa.allowed()` commands are sent. `packet-tracer` commands are validated against a strict pattern.
- **FR-2 (model):**
  - Interfaces are named by `nameif`, with security levels and standby addresses. A DHCP address is taken from the interface brief.
  - Routes come from `show route`, including VPN routes.
  - Each routed security context is its own device (`UNIT/context`). Transparent mode is reported and excluded.
- **FR-3 (access decisions, AC24/AC25/AC31):**
  - The ingress interface's access-group, then `access-group global`, then the implicit deny. An outbound access-group is checked after a permit.
  - Without access lists the security-level default applies: higher to lower is allowed, lower to higher denied, and equal levels need `same-security-traffic permit inter-interface` (`intra-interface` for hairpin traffic).
  - Evaluation uses real addresses: the destination after un-NAT, the source before translation.
  - Replies of permitted connections are allowed. ICMP replies are allowed only with `inspect icmp`.
  - Undecidable entries (a `time-range` that could match, an unsupported address) give CONDITIONAL.
  - Traffic to the ASA itself is reported as management access that is not evaluated.
- **FR-4 (NAT, AC62-AC67):**
  - Rule order: section 1 twice NAT, then section 2 object NAT (static before dynamic, then longer prefixes), then section 3 `after-auto`.
  - Static un-NAT happens before the route lookup. Source translation happens at egress, including PAT to the interface, pools and twice NAT destinations.
  - Identity rules are exemptions. Replies are reverse-translated.
  - Service translation is named as not evaluated.
- **FR-5 (VPN, AC64/AC65/AC68/AC69/AC71):** ASA crypto maps (one line per setting) and VTIs enter the VPN inventory and selector checks. A missing exemption gets ASA-specific advice.
- **FR-6 (failover, AC26):** a STANDBY unit makes a path through it CONDITIONAL and is recorded in `ha`. Active/active (failover groups) is reported as unknown.
- **FR-7 (packet-tracer, AC27):**
  - Each ASA hop records its packet-tracer command in `device_simulations`. When the source port is not fixed, 1025 is assumed and reported.
  - The CLI's `--asa-trace` runs the named commands and analyzes again.
  - The output is SIMULATION evidence. It is reported as `agrees` or `disagrees` (a conflict that makes the result CONDITIONAL), or as `analysis_undecided`, `not_collected` or `unreadable`.

# Research

- **Access rules:**
  - Since ASA 8.3, access lists match real IP addresses.
  - Interface access rules are evaluated before global rules; the implicit deny applies after the global rules.
  - Without an access list, the security level decides: higher to lower is allowed. Equal levels need `same-security-traffic`.
- **NAT order (ASA 8.3 and later):**
  - section 1 is twice NAT, in configuration order;
  - section 2 is object NAT: static rules first, then dynamic, then by longest prefix;
  - section 3 is twice NAT with `after-auto`.
  - Un-NAT of a static destination happens before the route lookup. Identity twice NAT (`source static X X destination static Y Y`) is the documented VPN exemption.
- **Inspection:** the default `inspection_default` class does not include ICMP. Without `inspect icmp`, echo replies need an access rule.
- **Contexts:** each security context has its own interfaces, routing, policy and NAT. Transparent contexts bridge at layer 2.
- **Failover:** a standby unit does not pass traffic. Active/active assigns contexts to failover groups.
- **packet-tracer:** the device simulates a packet through its own configuration and reports phases and an action (allow or drop). It is a simulation: it does not test the network beyond the unit.
- **Output formats:** `show route` prints address and mask with the nameif, `connected by VPN` routes, and legend lines indented under `Codes:`. `show interface ip brief` has the IOS layout.

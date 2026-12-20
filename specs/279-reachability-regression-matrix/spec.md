# Spec 279: regression matrix (issue #481 milestone 27; AC80) — 2.1.56

#481 stays open. Read-only; tests and one advisory fix.

- **FR-1:** one regression matrix runs every evidence family through each scenario kind:
  - **Families:** routing, BIG-IP, IOS access lists, IPv6 access lists, zone firewall, ASA, FTD/FMC, ACI, NetScaler, ISE (permit and deny), VPN, and overlapping customer VPNs.
  - **Successful:** ALLOWED with paths and evidence, and no root cause.
  - **Failing:** BLOCKED with a root cause that carries evidence, and remediation that is advisory only.
  - **Partially observable, stale:** with stale evidence, every family is INDETERMINATE with no root cause.
  - **Partially observable, undecidable:** undecidable policy (IOS, IPv6, ASA, FMC, ISE) is CONDITIONAL with a hypothesis.
  - **Partially observable, leaves evidence:** a path that leaves the evidence, or goes beyond a VPN peer, is not confirmed.
  - **Ambiguous:** an ambiguous VRF raises a clarification; an incomplete or invalid request is refused.
- **FR-2 (found by FR-1):** a confirmed ADC drop carries advisory remediation (category `adc`):
  - BIG-IP self-IP port lockdown;
  - a NetScaler address with no virtual server on the port;
  - a NetScaler management service refused.

  NetScaler ACL advice is now marked `kind: advisory` too.

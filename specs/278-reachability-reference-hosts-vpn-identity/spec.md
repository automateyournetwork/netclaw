# Spec 278: other-host references, VPN and identity comparison, overlapping customer VPNs (issue #481 milestone 26; AC56, AC57, AC74) — 2.1.55

#481 stays open. Read-only.

- **FR-1 (AC56):** `other_host_candidates(request, snapshot)` draws on authorized evidence of the request's tenant:
  - access-list permit entries for the request's protocol whose destination ports cover its port and that name a host (`host X` or a zero wildcard) on the destination or source side, where the other side may match the request's other end;
  - the other members of a BIG-IP or NetScaler pool the destination belongs to, on the same port.

  Hosts are kept if they share at least the /24 (IPv4) or /64 (IPv6) of the address they replace, nearest first, at most 3 per side. Each candidate differs in one address. They are tried after remembered and other-port candidates (origin `derived-other-host`), within the reference budget, and used only if they work on the current evidence.
- **FR-2 (AC57, VPN):** `_vpn_diffs` compares forward-path VPN relations per device. A VPN that protects only one of the flows, or a different VPN, state or selector, is a `vpn` divergence.
- **FR-3 (AC57, identity):** `_identity_diffs` compares ISE identity per role: a session in one flow and not the other, then authorization profiles, security group, downloadable ACL and posture. Each difference is an `identity` divergence, ordered after the path differences.
- **FR-4 (AC74):** `_vpn_scope` removes from `result.vpn` any VPN that sits in a VRF the flow did not use, on a device the flow crossed. The VPNs of devices off the path are unchanged. Only a count is reported, so memory facts and visuals never carry another customer's VPN. Overlapping customers are qualified by tests:
  - the same address in two VRFs needs a VRF choice;
  - each VRF follows its own tunnel;
  - one tunnel going down does not change the other customer's answer.

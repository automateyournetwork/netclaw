# NX-OS forwarding and policy evidence

Spec 285

## User scenarios and testing

A network engineer following issue #481 needs the routed portion of a Nexus path, including its reply and security policy, without issuing IOS-specific reads or inferring connectivity from incomplete tables. Exercise an attached SVI, a VRF leak, an aggregate uplink and an access list that denies only the reply.

## Requirements

- FR-001. Dispatch named NX-OS sources in whole-testbed and targeted mode with strict SSH and a bounded read list. Filter configuration before caching.
- FR-002. Normalize IPv4 and IPv6 per-VRF RIBs, installed next hops, attached interfaces and operational state. Surface missing or incomplete evidence.
- FR-003. Model SVIs, VLANs, port-channel members, vPC health and observed HSRP ownership.
- FR-004. Evaluate applied routed IPv4 and IPv6 ACLs on both paths. Unreadable or unsupported evidence cannot imply a permit.
- FR-005. Exercise the new pathways, rejected inputs and adjacent platforms with original fixtures.

## Success criteria

The same VRF-scoped flow through a Nexus hop and its reply cites the observed family and policy decisions. Incomplete data remains visible. New cases and the existing reachability regression suite pass.

## Clarifications and scope

Standalone passive analysis only. Hardware and real cross-platform acceptance remain with an independently authorized operator. Layer 2 bridging, overlays and uncollected policy are outside the demonstrated scope.

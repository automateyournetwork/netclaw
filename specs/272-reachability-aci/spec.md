# Spec 272: Cisco ACI tenant, EPG, L3Out and contract relationships (issue #481 milestone 20; AC29) — 2.1.49

#481 stays open. Read-only: one APIC login, then GET class queries only.

- **FR-1 (evidence):** `ApicApi` makes one POST `aaaLogin` and then GETs `class/<class>.json` for each class in `aci.CLASSES`; anything else is refused. A refused class is recorded as missing and reported. Settings: CLI `--apic` (APIC_USER/APIC_PASS); server `REACHABILITY_APIC`, `REACHABILITY_APIC_USER`, `REACHABILITY_APIC_PASSWORD`. The evidence is cached like device evidence.
- **FR-2 (model):** VRFs with enforcement; bridge domains with their VRF and subnets; EPGs with their bridge domain, VRF, isolation, preferred-group membership and consumed, provided, intra-EPG and taboo relations; L3Out external EPGs with their VRF and `import-security` subnets; vzAny relations and preferred group; contracts with scope, subjects (reverse filter ports, per-direction terms), filter attachments (permit or deny) and entries; taboos; learned endpoints with their fabric paths.
- **FR-3 (classification):** an address is classified, in order, by learned endpoint, bridge-domain subnet (all EPGs on the bridge domain are candidates) or longest external EPG subnet. The bridge-domain and external steps search only the other endpoint's VRF.
- **FR-4 (decision):** in order:
  - the same EPG (isolation and intra-EPG contracts);
  - an unenforced VRF;
  - the preferred group;
  - taboos;
  - contracts in both directions: consumer to provider with the filter as written, provider to consumer with the reversed filter. Deny actions win, and an undecided entry makes the result unknown;
  - the implicit deny.

  Contract names resolve in the EPG's tenant, then `common`. Scope is context, tenant, application-profile or global. An unknown client port is taken to be in the 32768-65535 range, and this is recorded in `client_port_assumed`.
- **FR-5 (reply):** a permitted flow's reply is decided too, so a missing reverse filter port is a root cause with advice.
- **FR-6 (result):** `fabric` records the endpoints (how each was classified, candidate EPGs, fabric path), each EPG pair's decision, basis, contract, subject, filter, entry and reply, and the contracts considered.
  - A fabric-only question gets a `fabric-1` path from leaf to leaf, with fabric root causes and advice.
  - With device evidence as well, a fabric deny is a root cause and an unknown makes the result CONDITIONAL.
  - Candidates with different outcomes, or an ALLOWED that rests on a subnet-inferred EPG, give CONDITIONAL.
- **Not evaluated:** ESGs (reported), per-direction subject terms (undecided), contract interfaces, service graphs, and fabric forwarding itself (stated as a limitation).

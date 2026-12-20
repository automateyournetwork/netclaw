# Research

- **Default behavior:** traffic between EPGs needs a contract, while traffic within an EPG is allowed unless intra-EPG isolation is enforced (EPG `pcEnfPref=enforced`). A VRF with `pcEnfPref=unenforced` applies no contracts. Preferred-group members (EPG `prefGrMemb=include`, with vzAny `prefGrMemb=enabled`) talk freely.
- **Contracts:**
  - The consumer opens connections to the provider.
  - With "apply both directions" and "reverse filter ports" (`revFltPorts=yes`), the reverse rule swaps ports, so replies from the provider's service port are permitted.
  - Without reverse filter ports, the reverse rule keeps the destination port, so replies to an ephemeral client port do not match.
  - Deny actions and taboo contracts override permits.
  - Contract scope (context, tenant, application-profile, global) bounds which EPG pairs a contract relates.
  - Names resolve in the EPG's tenant, then `common`.
- **L3Out:** external EPGs classify outside addresses by `l3extSubnet` with the `import-security` scope, longest prefix match within the VRF.
- **Live APIC (DevNet always-on, 6.1(4h), 2026-12-20):** 23 tenants, 34 EPGs, 17 contracts, 7 L3Outs and 12 learned endpoints. Contracts in `common` are consumed by other tenants, one VRF uses vzAny, and EPGs in one bridge domain share subnets. This confirmed the class shapes the fixture uses.

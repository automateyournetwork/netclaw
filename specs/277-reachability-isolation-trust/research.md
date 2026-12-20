# Research

- **Shared surfaces:** overlapping customer address space (10.0.0.0/8 in every tenant) makes an address-only memory key a cross-tenant channel. The same is true of a cache keyed only by device name when one collector serves several tenants.
- **REST payloads:** they can carry credential fields (SNMP communities, monitor passwords, API tokens). Redacting by field name keeps names and addresses, which the analysis needs, while removing values that are never needed.
- **Untrusted text:** interface descriptions, banners, object names and rule remarks are written by whoever configures the device and can address a model directly. The engine never interprets them. Reporting their presence without echoing them lets the agent warn without being steered. Terminal escapes are stripped so a report cannot be disguised.

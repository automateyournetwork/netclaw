# NetClaw member: netbox (NetBox)

Answers questions about the NetBox source of truth (a public demo instance): devices, sites, racks, prefixes, IP addresses, VLANs, interfaces and cables. Reached only through the Border's delegate tool on cluster `NetClaw`,
with `member` set to `netbox`.

## Read capabilities (use these)

| Capability | What the member does with it |
|---|---|
| `netbox-reconcile` | Reconcile NetBox source of truth against live network state - detect IP drift, missing interfaces, undocumented links, cable mismatches, VLAN mismatches, and ticket discrepancies in ServiceNow. |

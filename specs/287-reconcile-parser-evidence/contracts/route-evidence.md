# Managed route evidence contract

Extend `pyats_run_show_command` with optional `output_mode`. Inline remains the default. In `route_evidence` mode require one attempt, timeout 1–120 seconds and exactly `show ip route [vrf NAME] A.B.C.D`. Unsupported arguments fail before execution. Derive tenant only from trusted static inventory metadata. A missing tenant means isolated unscoped evidence and never a wildcard. Do not accept a tenant, arbitrary raw text, parser, path or integration from the caller.

Only the collector binds a capture to its invocation. Accept up to 64 KiB in 512 lines and up to 32 paths. Quality represents the targeted task and can be complete, recovered, incomplete, conflicting, stale, truncated, unsupported or rejected. No raw text or unrestricted parsed map leaves the adapter. Evidence is data only.

The optional operator snapshot key `route_lookups` carries a bounded list of validated normalized results. Require exact tenant, VRF and queried host, and exact source device when selected. Discard out-of-scope entries without disclosing their existence. Report relevant quality gaps without trusting arbitrary strings. A lookup cannot add a router, a routing table, a network permission, a conclusive path or an execution grant. Existing protected call schemas and budgets remain unchanged.

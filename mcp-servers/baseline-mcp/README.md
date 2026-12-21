# Configuration baseline MCP

`baseline-mcp` offers seven advisory, read-only stdio tools. Select the optional `baseline` installer component. Its only private input is the operator's `NETCLAW_BASELINE_SNAPSHOT`, an absolute path to a regular user-owned JSON file with mode `0600` in a user-owned `0700` directory. Each request rereads and validates that export. No CLI session, device credential, database write or model call is needed.

| Tool | Input | Result |
| --- | --- | --- |
| `baseline_catalog` | None | Resource IDs and immutable version IDs |
| `baseline_draft` | `name`, `request`, optional `suggestions` | Candidate rules, sources and questions |
| `baseline_resolve` | `resource`, optional `service` | Applicable rules, services and conflicts |
| `baseline_prepare` | `request`, `targets`, typed `answers`, optional `service` | Service or management proposal with unresolved requirements |
| `baseline_validate` | `resource`, proposed `changes`, optional `service` | Checks with proposed fields marked simulated |
| `baseline_assess` | `targets`, optional `service` | Coverage, findings, evidence and recommendations |
| `baseline_discover` | `name`, `targets`, optional `threshold` percentage | Comparable groups and unapproved candidate definitions |

An `outcome` of `ok` means the request was processed. Inspect the result, its coverage, conflicts and validation status. Each response is labelled `offline_preview`. An export is a trusted operator input. Matching content hashes alone cannot establish approval. Do not point an unrestricted server at private multi-user evidence. Set a different snapshot and use a separate process for each authorized scope.

With `N2N_PROTECTED_OPERATIONS=1` the offline path refuses every preview. The standalone named Border uses the same decision library inside the authorized operator transaction. Its private sources, reviewed records, exceptions, history and independent decisions stay on the Border. No protected MCP grant follows from installing this component.

Authorized named deployments can add [bounded source reads, private windows and workflow adapters](../../docs/BASELINE-INTEGRATIONS.md). No such operation is exposed by this offline MCP server.

See the [operator guide](../../docs/CONFIGURATION-BASELINES.md) for the data format, supported checks, troubleshooting, boundaries and rollback. [VPN example](examples/vpn.json) is a synthetic definition for review only. It contains no job credentials or deployment instructions.

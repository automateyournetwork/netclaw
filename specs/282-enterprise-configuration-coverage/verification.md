# Verification and limits

## Configuration coverage

On December 20, 2026 the bundled template produced 139 distinct MCP IDs and 254 skill IDs. The explicit template and the default matrix matched. These are repository definitions, with 391 unqualified component IDs overall. No claim is made that a given operator uses or has authorized this set. All 21 registry entries have a test and a qualification record. Native Code Mode remains disabled.

The `enterprise-compat` contract suite passed 76 tests. Twenty new cases cover the empty profile, multiple transports and scopes, custom providers, same-named skills, missing manifests, external workspaces, explicit assertions, runtime metadata, withheld values, duplicate keys, malformed or oversized input, symlinks, FIFO refusal and signed preview and matrix behavior. The existing adoption tests still pass.

## Installer regression

The unit job on PR 525 failed because fourteen optional reachability references had no corresponding installer defaults. The existing generated-registration test reproduced the failure. Empty references now materialize safe defaults. Supplied values remain unexpanded native references. All 109 isolated unit files passed with 1,132 tests passing and three skips. The local run also identified two fixture dependencies on the host. The DefenseClaw fixture now uses the suite interpreter, and the file-permissions refusal test explicitly creates its intended nonprivate mode under a restrictive umask. Production checks were unchanged.

## Operational boundary

Read [the coverage guide](../../docs/ENTERPRISE-COMPATIBILITY.md) before using `--inventory`. Configuration and supplied usage observations cannot establish a grant, operation success or customer deployment qualification. Inventory calls did not contact services, open referenced credentials or modify the installation. Customers who enforce signatures must independently review the new registry before signing. Reverting to the preceding tool and matching registry preserves all existing runtime state. The independent acceptance of issues #472 and #481 remains open.

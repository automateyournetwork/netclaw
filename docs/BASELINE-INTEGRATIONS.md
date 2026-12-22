# Connect a baseline workspace

Start with the [named Border setup](CONFIGURATION-BASELINES.md#named-border). The default workspace can assess an authorized private export without a live read. Each connection below is optional. No procedure here grants access, starts a scheduler, triggers a workflow or contacts a device.

## Selective signed reads

1. Identify the exact named subject, tenant, devices, VRF, contexts, fields and approved integration. Check the adapter's actual downstream behavior. The data source must enforce its own access controls and collection limits.
2. Prepare a resource profile and review the [shared evidence transport](AUTHORIZED-EVIDENCE.md). Keep identical reviewed `<profile>.json` files under `baseline-evidence/` in the standalone Border and appropriate member state directories. Use private directories and files. Only the member holds its own `<profile>.clients.json` and receives its existing credential references. No client file belongs on the Border.
3. Fill both digests, actual installation identities and an expiry in epoch milliseconds. This intentionally incomplete example shows one read. Limits apply to the investigation. The member also enforces its own policy.

```json
{
  "schema": 1, "id": "team", "tenant": "blue",
  "subject": "<account UUID>", "vrf": "BLUE", "entry": "edge", "mode": "adaptive",
  "engine_sha256": "<reviewed reachability digest>",
  "baseline_sha256": "<reviewed baseline digest>", "expires_ms": 0,
  "operations": ["assess", "prepare"],
  "limits": {"devices": 1, "commands": 1, "tools": 1, "seconds": 20, "tokens": 12000, "age_ms": 60000},
  "resources": {"edge": {"platform": "iosxe", "context": "router"}},
  "bindings": [{
    "capability": "baseline.configuration", "resource": "edge", "adapter": "fact",
    "fields": ["ssh.version"], "integration": "trusted", "tool": "read_fields",
    "member": "<owning member UUID>", "commands": 1, "tools": 1
  }],
  "archive": []
}
```

```sh
python3 scripts/reachability-profile.py --engine-sha256
python3 scripts/reachability-profile.py --baseline-sha256
python3 scripts/reachability-profile.py --baseline --check /private/border/baseline-evidence/team.json --role border
python3 scripts/reachability-profile.py --baseline --check /private/member/baseline-evidence/team.json --role member --member "$MEMBER"
```

The checks run offline. Validate the two installations separately. Recheck digests after updating either package. Give the named actor the explicit baseline permissions for the requested operation and devices. In addition, grant `diagnose` for `tool=configuration-baseline`, `integration=baseline:blue`, the Border, workflow `team`, device `edge` and `tag=vrf:BLUE`. Each binding needs `read` on that Border with the precise device, workflow, integration, tag, MCP ID, tool and member. Enroll the matching member read policy independently. The [signed integration test](../tests/n2n/test_baseline_providers_288.py) includes grant examples and denials.

Under **Configuration baselines**, select the resource and enter `team` in **Read profile**. Run an assessment. Check the receipt, missing fields, sources and actual command and tool counts. Leave the field empty to work from the private export. A budget refusal, changed entitlement, partial response or unknown owner cannot initiate a wider collection. A duplicate operation cannot restart a signed read. Inspect the private journal after an uncertain outcome.

### Adapter contract

A `fact` tool receives `query`, `max_commands` and `max_tools`. The query contains the authorized tenant, VRF, resource, context, capability, `flow=null`, `direction=resource` and `selectors` with an operation and sorted fields. The tool returns `item`, `commands` and `tools`. The item echoes the exact query, integration and tool plus capture ID, original observation time (`observed_ms`), classification, quality and `fact`. A complete fact partitions all requested fields between `values` and `absent`. A partial result cannot assert absence. An unrelated field, secret marker, mismatched identity, stale observation or conflicting inventory cannot replace trusted data. See the [synthetic responder](../tests/baselines/fixtures/field_service.py) and [validator](../mcp-servers/baseline-mcp/baselines/providers.py).

| Capability | Use |
|---|---|
| `baseline.inventory`, `baseline.discovery` | Resolve missing inventory attributes within the approved resource list |
| `baseline.configuration`, `baseline.backup` | Check current projected configuration or a sufficiently fresh authorized backup |
| `baseline.operational` | Evaluate current operational facts |
| `baseline.memory` | Consult the scoped `memory_get_facts` integration for historical hints only |

The host checks the private export and exact archive projections first. Use `adapter=archive` with zero commands and no member for archived observations. Only a `memory` binding can call the memory tool. Historical hints alone never satisfy a rule. The operation list accepts `assess`, `prepare`, `discover` and `propose_discovery`. To stage a candidate from a live population allow both discovery operations. The second read rechecks every selected device, source, value, state, applicable scope and coverage. Fresh equivalent observations can have different capture IDs and timestamps. The pending draft retains the latest sample statistics. Approval and activation are still separate decisions.

## Check reachability advice

A named user needs the applicable flow grant plus explicit baseline `read`, `diagnose` and `prepare` for the same tenant and source resource. Use the same platform and explicit `attributes.vrf` and `attributes.context` in the private roster. For a specific route also set `attributes.route_prefix` to the intended prefix. Supply fresh before-state observations or explicit coverage of absent fields. Define approved rules for `route.prefix`, `route.protocol`, `route.interface`, `route.next_hop` and `route.dependency`.

Only a complete, cited `route.intent` for that prefix becomes a simulated proposal. The HUD separates conflicts, missing coverage, missing before-state and review requirements from the operational verdict. A policy match cannot prove a fix. Other recommendation types still require concrete proposed facts. If the join lacks authority, source data or response space, the operator sees no privileged review. Never interpret an absent review as clearance.

## Assess one scheduled window

A trusted owner can prepare `baselines/blue.daily.window.json` next to `blue.json`. Replace the placeholders, set a start and expiry, and select the smallest useful group. Durations and timestamps are milliseconds.

```json
{
  "schema": 1, "runner": "<named account UUID>", "recipients": ["<reader UUID>"],
  "expires_ms": 0, "runtime_ms": 5000, "max_age_ms": 120000, "max_rules": 128,
  "severity": ["critical", "high", "medium"], "retention_ms": 604800000,
  "plan": {
    "id": "daily", "tenant": "blue", "targets": ["edge"], "interval_ms": 86400000,
    "start_ms": 0, "rate_per_minute": 1, "concurrency": 1,
    "notify": ["new", "changed", "expired", "resolved"]
  }
}
```

Optional `service` belongs next to `plan`. The existing scheduler must authenticate as the enrolled runner and use the normal protected operator bridge with a current session and CSRF protection. Its request is `{"action":"baseline","tenant":"blue","operation":"assess_due","input":{"window":"daily"}}`. The same action is available under **Compliance → Assessment windows**. It checks one due interval using the current private evidence export. It never triggers a live query. The named runner must retain read and diagnose permission. Scope, time, limits, actors and filters come from the private file. The caller cannot override them.

**Read notifications** uses `operation=inbox` and the same window ID. Only listed recipients with current read access to all targets can open it. Notifications contain rule, version, resource, severity, event, time and states. There are no raw observation values. Filtering, comparison and the first noncompliant event apply per plan. A changed plan separates its inbox. Notification visibility expires independently from assessment history. Unexpired metadata is retained on the next successful window. Keep private audit records under the installation retention policy. If an active or uncertain claim remains after an interruption, reconcile it with the original result and audit before operator intervention. No email or webhook is installed.

## Enroll a workflow adapter

Use the [Gateway host API](../mcp-servers/baseline-mcp/baselines/gateway.py) only inside an existing trusted change boundary. A private registration contains `host`, `port`, `tenant`, `resource`, `provider`, `id`, `version`, `action`, `timeout_ms` and `certificate_sha256`. Enroll a DNS name or IPv4 address with a verified TLS chain, a reviewed leaf certificate digest and a dedicated credential resolver. The registration fingerprint binds the approval to one destination. A host or certificate change needs renewed enrollment and approval.

- The host provides a private SQLite connection, current principal, a trusted clock, a separate authorization decision for each operation, a call reservation function and approved proposal and change resolvers. Neither the model nor the browser supplies these functions. No bearer value belongs in a registration, report or journal.
- `discover()` requests a versioned, closed object schema. Review the normalized fields and mapping before activation. An unsupported schema needs an independently reviewed manual definition.
- `dispatch()` invokes exactly one approved `service_request`, `change_request` or `execute`. Even a request creator needs independent approval and a current sponsoring change in this adapter. Classify actual downstream effects and enforce all production change controls at both ends. The host must confirm a valid Implement window and fresh prerequisites. Store the registration fingerprint in `Admission.gateway`. A validated preview grants no dispatch right.
- `refresh(operation)` uses the recorded external ID. A submitted job may progress to running and a terminal state. A successful job still needs `verify` with independent operational evidence and the exact fresh configuration readback. The receiver must independently check permission and deduplicate the operation. Never automatically resend after ambiguity.

This is a normalized HTTPS adapter contract. It requires a compatible receiver. It makes no claim that a stock ServiceNow, Jenkins, Ansible or Itential server implements these routes. Each POST goes to `/v1/baseline-workflows/` followed by `discover`, the approved action or `status`. JSON carries the identity, tenant, resource, provider, workflow ID and version, action, registration digest and purpose. A submission adds operation, binding, change, proposal digest and inputs. Status requests include operation, binding and external ID. Return a length-delimited JSON object under 64 KiB with `request` equal to the SHA-256 of the canonical request and `result` equal to the schema response or a job ID and state. See [the executable contract](../tests/baselines/test_gateway.py) for the exact fields and negative cases.

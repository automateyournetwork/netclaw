# Data Model: spec 216

No new datastore. These are the in-memory shapes `qualys_assess.py` produces.

## Tool envelope (from qualys-cli-mcp)

`{ok: bool, data: <Qualys XML as JSON> | null, exit_code: int, error: str|null, error_type?: str, command: str, _truncated?: {...}}`

## Classification

| status | when | device state |
|---|---|---|
| `ok` | `ok: true` | per-device logic |
| `ok` + `incomplete` | `WARNING.URL` with `id_min`, or `_truncated` | devices possibly on a later page → `unknown` |
| `permission_denied` | `error_type auth_error`, exit 3, 401/403 text | `not_visible` |
| `blocked_by_policy` | package guard refused (module/write) | `not_visible` |
| `service_failure` | exit 5/6/7/-1, timeout, malformed | `unknown` |

## Inventory device

`{name, ip, serial, platform, role, source}` from a JSON list, a NetBox/Nautobot `/dcim/devices/` export
(`primary_ip`/`primary_ip4`, `role`/`device_role`, `platform`), or a pyATS testbed (`connections.*.ip`, `type`, `os`).
`priority` = role contains router, switch or firewall.

## Identity

`verified` (IP + DNS/NetBIOS short name), `ip_only` (Qualys has no name), `conflict` (names differ → `unmatched`),
`none`. Serial is carried from inventory but Qualys VM/PC records do not return one.

## Device report

```
{name, ip, role, platform, serial, priority, qualys_host_id, identity,
 vm: {state, last_assessed, result, failure, findings: [{qid, severity, type, status, first_found, last_found,
      last_test, observed, cves[], title}]},
 pc: {state, policies: [{policy_id, policy, state, last_assessed, failed_controls: [{control_id, statement,
      criticality, status, evaluated}], passed, errors, failure, result}]}}
```

States: `assessed` | `stale` | `not_assessed` | `unmatched` | `not_visible` | `unknown` | `not_configured` (PC).
Roll-up precedence (worst first): not_visible, unknown, not_configured, unmatched, not_assessed, stale, assessed.

## Report

`{generated_at, validation: "mock-tested, not live-validated", windows, policy_ids, failures: [{id, service, status,
kind, reason, command, affected_devices}], incomplete: {vm_scan_coverage, vm_host_list, vm_detections, pc_posture},
summary: {vm: {state: n}, pc: {state: n}}, devices: [...], qualys_hosts_not_in_inventory}`

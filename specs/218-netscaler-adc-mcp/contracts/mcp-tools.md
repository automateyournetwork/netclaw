# Contract: netscaler-mcp tools (stdio)

Every response is a JSON object with `outcome`, `tool`, `source`; reads add `ha`, and appliance data
adds `untrusted_content`. Every call writes one GAIT record.

| Tool | Arguments | Upstream calls (via `execute_tool` unless noted) |
|---|---|---|
| `netscaler_status` | none | `tools/list`; `hanode_get`; `nsversion_get` |
| `netscaler_discover` | `query` (1-300 chars), `top_k` (1-25, default 10), `category` ('', config, stat, binding) | `discover_tool`; each result labelled `netclaw_access` read/write/denied |
| `netscaler_get` | `tool_name` (read class only), `name`, `attrs`, `filter_expr`, `args`, `limit` (1..NETSCALER_MAX_RECORDS), `offset` | `hanode_get` (cached) + the named `_get`/`_stat_get` |
| `netscaler_ha_status` | none | `hanode_get`, `hanode_stat_get` |
| `netscaler_vserver_diagnose` | `name`, `kind` (lb, cs, gslb, vpn) | `<kind>vserver_get`; lb: `lbvserver_service_binding_get`, `lbvserver_servicegroup_binding_get`, `servicegroup_servicegroupmember_binding_get`, `servicegroup_lbmonitor_binding_get`, SSL: `sslvserver_sslcertkey_binding_get`; cs: `csvserver_lbvserver_binding_get`, `csvserver_cspolicy_binding_get`, `lbvserver_get`; gslb: `gslbvserver_gslbservice_binding_get` |
| `netscaler_ssl_expiry` | `within_days` (0-3650, default 30) | `sslcertkey_get` |
| `netscaler_system_health` | none | `system_stat_get`, `protocolhttp_stat_get`, `protocoltcp_stat_get` |
| `netscaler_gateway_overview` | none | `vpnvserver_get`, `aaa_stat_get` (no per-user session listing) |
| `netscaler_change` | `tool_name` (write class), `arguments` (flat object, <=64 keys), `approved_by`, `change_request` (CHG...) | `hanode_get` (fresh), `<resource>_get` baseline, the write, `<resource>_get` read-back |

## Refusal order for `netscaler_change`

1. read class -> `refused_invalid`; denied class -> `refused_denied`
2. `NETSCALER_ALLOW_WRITES` not true -> `refused_read_only`
3. no `approved_by` -> `refused_no_approval`
4. ServiceNow CR not verified approved (state implement/-1, approval approved) or ServiceNow unconfigured/unreachable -> `refused_no_change_record`
5. HA role secondary -> `refused_ha_secondary`; unknown -> `refused_ha_unknown`
6. baseline read fails (other than not found) -> `refused_no_baseline`
7. write error -> `write_failed`; read-back differs -> `verify_mismatch`

## Classification (ns_policy.py)

- read: `<resource>_get`, `<resource>_stat_get`, `ns_get_features`, `ns_get_modes`, except the sensitive set
- write: `<resource>_add|update|delete`, `ns_save_config`, `ns_enable/disable_features`, `ns_enable/disable_modes`
- denied: `ns_reboot`, `ns_clear_config`, `ns_force_ha_failover`, `ns_force_ha_sync`, `ns_stat_get` (upstream defect), any other `ns_*`; reads of raw files, running/saved configs, key material, credentials, `nstrace`, `ping`, `traceroute`; any `system*` except `system`, `systemcpu`, `systemmemory`, `systembw` statistics; writes to `system*`, `audit*`, `nspartition*`, `nsfeature`, `nsmode`, `snmp*`, `ntp*`, `nsip*`, `route*`, `vlan*`, `interface*`, `hanode*`, `hasync*`, `hafailover*`, `nsconfig*`; anything unparseable

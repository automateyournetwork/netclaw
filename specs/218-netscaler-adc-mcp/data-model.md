# Data model: spec 218

No datastore. In-memory and on-disk shapes only.

| Entity | Fields | Notes |
|---|---|---|
| Access | `kind` (read, write, denied), `resource`, `action` (get, add, update, delete, service), `endpoint` (config, stat, service), `reason` | `ns_policy.classify`; deny-by-default |
| HA role | `role` (primary, secondary, standalone, unknown), `verified`, `pair`, `local` {id, name, ipaddress, state, hastatus, hasync}, `peers`[], `source`, `reason` | From `hanode_get` node id 0; 30 s cache for reads; fresh for writes |
| Tool response | `outcome`, `tool`, `source`, `ha`, `data`, `pagination` {list: total, offset, returned, next_offset, cut_by_character_budget}, `truncated`, `findings`[] {status: likely_cause, attention, incomplete, not_assessed, info, no_findings; detail}, `untrusted_content`, `empty`, `error` | Outcomes: ok, not_found, nitro_error, appliance_denied, upstream_error, upstream_unreachable, upstream_out_of_contract, invalid_response, unknown_tool, configuration_error, refused_invalid, refused_denied, refused_write_via_read, refused_read_only, refused_no_approval, refused_no_change_record, refused_ha_secondary, refused_ha_unknown, refused_no_baseline, write_failed, verify_mismatch |
| Change | `upstream_tool`, `arguments`, `approved_by`, `change_request`, `baseline` {outcome, data}, `after`, `verification` {status: passed, mismatch, not_applicable; detail} | Only with `NETSCALER_ALLOW_WRITES=true` |
| GAIT record | `ts`, `server`, `tool`, `outcome`, `upstream_tool`, `arguments` (redacted), `ha_role`, `truncated`, `approved_by`, `change_request`, `baseline_sha256`, `verification` | JSONL, 0600, secrets redacted by key name |
| Launcher settings | `NETSCALER_NSIP`, `NETSCALER_NITRO_{USER,PASSWORD,PROTOCOL,PORT,CA_BUNDLE}`, `NETSCALER_MCP_{IMAGE,PORT,TLS_DIR,MEMORY,OAUTH_ISSUER,JWKS_URI}` | Password in `~/.openclaw/.env` (0600) and, while running, `~/.openclaw/netscaler/nitro-password` (0600) |

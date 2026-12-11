# Contract: qualys-mcp tool surface (spec 216)

`tools/list` of the registered command MUST equal exactly these 8 names (launcher refuses to start otherwise).

| Tool | Origin | Backing qualys-cli argv (fixed shape) | Notes |
|---|---|---|---|
| `qualys_status()` | upstream | `doctor` | read-only preflight |
| `vm_host_list(ips, limit)` | upstream | `vm host list --ips --limit` | presence only (no scan dates at Basic) |
| `vm_host_detection(ips, qids, severities, limit, status, detection_updated_since, include_results)` | upstream | `vm host detection ...` | at least one of ips/qids/severities |
| `vm_kb_by_qid(qids)` | upstream | `vm kb list --ids` | CVE_LIST join |
| `vm_kb_by_cve(cve, limit)` | upstream | `vm kb list --cve` | |
| `pc_posture_list(policy_id, limit)` | upstream | `pc posture list --policy-id --limit` | approved IDs only (skill rule) |
| `netclaw_vm_scan_coverage(ips, limit)` | NetClaw | `vm host detection --ips <ips> --qids 45038 --show-igs --no-show-results --status New,Active,Re-Opened,Fixed --limit <≤200>` | ≤50 IPs; validated `[0-9.,/-]` |
| `netclaw_qualys_scope()` | NetClaw | none (local) | policy IDs, windows, allowlist, version |

Every upstream and NetClaw tool runs through the package's `_run_qualys_cli`, so the package's validation,
`QUALYS_MCP_DENY_WRITE=1`, module allowlist `vm,pc,doctor`, redaction, response cap, retries and audit log apply.

**Never exposed**: `qualys_cli`, `qualys_cli_help`, and all of `vm_scan_list`, `vm_detection_stats`, `vm_kev_qids`,
`pm_*`, `was_*`, `tc_*`, `cs_*`, `csam_*`, `ca_agent_list`, `etm_*` (reasons in `config/qualys-policy.json`).

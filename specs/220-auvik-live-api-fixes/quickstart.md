# Quickstart: verify spec 220 against a live Auvik tenant

Needs `AUVIK_USERNAME`, `AUVIK_API_KEY` and, outside US-1, `AUVIK_BASE_URL`, with a read-only API user.
Record results in `verification.md` as pass/fail and counts only: no tenant, device, site or IP names.

1. **Credentials**: `auvik_verify_credentials` returns success.
2. **End time (US1)**: `auvik_get_device_statistics` with `stat_id=cpuUtilization`, `from_time=-1h`,
   `interval=minute`, a known device, and no `thru_time`. Expect rows, not an HTTP 400. Each row has
   `requested_stat: cpuUtilization`, `stat_type: deviceCpuUtilization` and a non-empty `series`.
3. Repeat step 2 with `auvik_get_interface_statistics` (`stat_id=utilization`) and with
   `availability=true`, `stat_id=uptime`.
4. **Unprobed endpoints**: run `auvik_get_service_statistics` and `auvik_get_component_statistics` once
   each and note whether they answer (they also always send an end time now).
5. **Lifecycle (US2)**: `auvik_list_device_lifecycle` with `software_maintenance_status=expired`. Compare
   with the unfiltered list: every row whose value is `Expired` in any casing is returned, and
   `has_problem` is true on each.
6. **Alert triage (US3)**: `auvik_alert_summary` with `hours=24`. Check that groups have counts, that any
   collector event appears with `entity_type: none`, and that `alert_count` matches
   `auvik_list_alerts` for the same window with `dismissed=false`.
7. **Config changes (US4)**: `auvik_config_changes` with default settings. Spot-check one listed device in
   the Auvik dashboard: its configuration history shows a version in the window.
8. **Tools not exercised**: list any in `verification.md` (SC-006).

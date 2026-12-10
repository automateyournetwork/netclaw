# Contract: retention configuration and behavior (FR-016 to FR-022)

- **File:** `<home>/netclaw-federation/retention.json` (mode 0600). `audit.export` is `directory` (default) or `none`. `none` is valid and only turns off audit pruning. Invalid means a schema or bounds failure, or an unsafe export directory. A missing file means every store defaults to 90 days. An invalid file means no prune, the `retention_config_invalid` alarm is raised, and sign-in is unaffected.
- **Stores and their clocks:**

| Store | Clock |
|---|---|
| Conversations | Last activity in the tree. Trees with work in flight are skipped |
| Personal memory | Capture time, set at capture (D-5) |
| Audit | Event time, but only once delivered, at or below the verified export watermark, and never the highest sequence |
| Knowledge | Per D-4 |

- **Purge cadence:** every 15 minutes, in bounded batches. Expired data and its search indexes are gone within 24 h (SC-006).
- **Audit:** GAIT segments are sealed, exported, then pruned. The default export goes to a 0700 archive directory with the watermark mandatory. NetClaw never deletes archive bundles, and with `export:none` local audit is never pruned (Constitution IV). Checkpoints are kept forever. HEC, OTLP and mTLS JSON forwarders advance the watermark. When a forwarder is down, nothing is pruned past the watermark and the `audit_export_stalled` alarm is raised.
- **Admin RPC:** `owner.retention_status` returns `{policy, stores:{<store>:{last_ms, removed, alarm}}, watermark, alarms}`.

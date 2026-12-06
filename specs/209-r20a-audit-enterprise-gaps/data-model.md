# R20A data model

All changes are additive. Each standalone table is created with `CREATE TABLE IF NOT EXISTS` inside the existing schema setup (`OwnerAuthority`/`LocalAccounts`). HA records live under `identity/*` in the group's etcd and are written with the existing CAS transactions.

## Files (new)

| File | Location | Mode | Content |
|---|---|---|---|
| Daemon API key | `<runtime.home>/netclaw-federation/daemon-api.env` | 0600 in 0700 dir | `NETCLAW_DAEMON_API_KEY=<≥43 url-safe chars>` |
| Local HUD key | `<home>/netclaw-hud/local-access.json` | 0600 | `{schemaVersion:1, installationId, key:<64 hex>}` |
| Retention config | `<home>/netclaw-federation/retention.json` | 0600 | `{schemaVersion:1, days:{conversations,memory,audit,knowledge}, audit:{export,directory}}` (integers 1–3650; audit minimum 7; default 90; `audit.export` is `directory` (default, to `<home>/netclaw-federation/audit-archive`) or `none`; the export watermark is mandatory for every audit prune. HEC and OTLP forwarders are sinks in `identity-notifications.json`, and their cursors also feed the watermark) |
| Audit export state | `<state>/audit-export-state.json` | 0600 | Watermark: `{gait_segment, identity_seq, named_seq, workspace_rowid, at}` |
| GAIT segments | `<gait>/segments/<NNNNNN>/` (git repo), `checkpoints.jsonl`, `index.sqlite`, `ACTIVE` | 0700/0600 | See research-retention.md §5 |

## Standalone tables (`protected-owner.sqlite`)

| Table | Columns | Purpose |
|---|---|---|
| `identity_refusal` | `subject PK, window_ms, count` | Coalesce refused logins (A-01) |
| `retention_state` | `store PK, last_ms, removed, alarm` | Last purge per store |
| `identity_sso_link_state` | `binding PK, issuer, client, last_admitted_ms, refused_ms` | Lifecycle of linked passwords (FR-007) |
| `local_password_fallback` | `subject PK, granted_by, granted_ms` | Opt-in fallback (D-9) |
| `device_binding` | `member_id PK, key_fingerprint, enrollment_generation, subject, bound_ms, bound_session_hash, revoked_ms` | Phone-to-account binding (FR-003) |
| `device_bind_ticket` | `ticket_hash PK, subject, session_hash, expires_ms, used` | Single-use 60 s ticket |
| `knowledge_verify_rate` | `subject, entry, window_ms, count` (PK subject+entry+window) | FR-024 |

## HA etcd keys (new)

| Key | Value |
|---|---|
| `identity/retention/policy` | Effective policy digest, published by the leader |
| `identity/retention/watermark` | Export watermark |
| `identity/retention/status` | Last purge per store and alarms |
| `identity/audit/overflow/<n>` (≤ 8) | Reserved pages for security-reducing events |
| `identity/reviews/audit-floor` | `{sequence, previous, checkpoint}` |
| `identity/device-bindings/<sha256(member_id)>` | `{account, subject, key_fingerprint, enrollment_generation, account_epoch, bound_ms}` |
| `identity/rate/verify/<hash(subject)[:2]>` | Bucketed verify counters |
| Team knowledge `ROOT+'directory/<n>'`, `ROOT+'scopes/<sha256>'`, `ROOT+'purged/<n>'` | Sharded index (about 250 per shard), scope dedup, 7-day purge feed |

Changed HA records:
- The SSO link record gains `issuer, client, last_admitted_ms, refused_ms`.
- Accounts gain `password_fallback` and `sso_links`.
- The audit head gains `alarm` and flags whether a sink is required or optional.

## HUD rqlite cohort

| Table | Change |
|---|---|
| `nc_workspace_item` | Index `(ns, created)` |
| `nc_workspace_audit` | Index `(ns, at)`; cursor table `nc_workspace_audit_cursor(destination PK, rowid)` |
| `nc_workspace_redaction` (new) | `ns, subject, item, at` (FR-022) |
| `nc_retention_state` (new) | `ns, store, days` (D-5 reconciliation) |
| SSO grant store | Stores `oldSessionHash`, not the cookie (FR-030); device grants gain `startedAt, kind, sourceAddress, state:awaiting_approval` (FR-028) |

## Matrix cell (receipt)

```json
{"cell":"T3a/google/google-groups","topology":"T3a","identity":"google","authz":"google-groups",
 "status":"live|fixture|deferred|unqualified","run_id":"r20a-…","at":"ISO-8601",
 "observations":[{"case":"signin|current_user|allowed|denied|revocation","at":"…","status":"pass|fail","elapsed_ms":0}],
 "border":"native protected Border; sandboxed stack qualified separately",
 "ingress":"gcp-passthrough-nlb|azure-standard-lb|aws-nlb|loopback",
 "reason":"(fixture/deferred only)","private_archive":"~/.local/share/netclaw/r20a-<run>/…","sha256":"…"}
```

Receipts never contain tenant, client, subject or group identifiers, or email addresses. Those are replaced with placeholders such as `<dev-tenant-id>`.

## State transitions

- **SSO-linked account:**
  - `active`
  - → `refused` when the provider refuses (`refused_ms` set, sessions and devices revoked; JIT accounts also become `disabled`)
  - → `active` again only on an admin `enable`
- **Device:**
  - `enrolled (pre-named)`
  - → `unbound` when named mode is enabled
  - → `bound` through ticket plus phone channel
  - → `revoked` on account offboarding, admin revoke or self-remove
- **Team knowledge entry:** `pending` → `approved | rejected`; `approved` → `superseded`. Every state → `expired` (D-4) or `deleted` (admin), and is then removed and added to the purged feed.
- **GAIT segment:** `active` → `sealed` → `exported` → `pruned` (directory removed; checkpoint kept).

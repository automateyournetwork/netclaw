# Retention and bounded growth

NetClaw 2.0 keeps conversations, personal memory, audit and team knowledge for **90 days by default**. Every protected Border and its HUD read one policy file. This page covers the policy, what happens to each store, and the maintenance an HA cluster needs (spec 209, FR-016 to FR-022).

## The policy file

`<home>/netclaw-federation/retention.json`. It must be owned by the service user, mode `0600`, and must not be a symlink.

```json
{
  "schemaVersion": 1,
  "days": {"conversations": 90, "memory": 90, "audit": 90, "knowledge": 90},
  "audit": {"export": "directory", "directory": "/home/netclaw/.openclaw/netclaw-federation/audit-archive"}
}
```

- **Values:** each is a whole number of days, from 1 to 3650. Audit must be at least 7.
- **No file:** every store keeps data for 90 days, and audit is exported to `netclaw-federation/audit-archive` before it is pruned.
- **Invalid file** (schema, bounds, an unsafe file or an unsafe export directory): nothing is pruned at all and `retention_config_invalid` is raised. Sign-in is never affected.
- **`"audit": {"export": "none"}`:** valid. Audit is never pruned locally. The other stores are still pruned.
- **The export directory:** must be a private `0700` directory owned by the service user. If it does not exist, it is created at the first export. NetClaw never deletes archive bundles.

Write or show the policy with the same validation the Border uses:

```bash
python3 scripts/retention-config.py show
python3 scripts/retention-config.py write --days 90 --audit 365
python3 scripts/retention-config.py write --audit-export none
```

**Upgrading from `memoryRetentionDays`:** the old HUD setting still works as a deprecated alias. Without a policy file it sets memory retention. When it disagrees with the file, the shorter value applies and `retention_conflict` is raised. Remove the alias once the file is in place.

**Keeping audit longer:** export it or [forward it to your SIEM](#forwarding-audit-to-a-siem). The local copy follows `days.audit`.

## How pruning works

A sweep runs every 15 minutes in bounded batches. In an HA cluster, only the elected leader sweeps. Administrators can read the result with `owner.retention_status`: the effective policy, the last purge per store, the export watermark and any alarms.

| Store | Removed when |
|---|---|
| Sessions, tickets, recovery grants | 24 hours after they end (revoked, expired, idle or used). This does not depend on the policy. |
| Identity audit (standalone) | Delivered to the GAIT trail, older than `days.audit`, at or below the verified export watermark, confirmed by the notification sink, and never the newest event. Event numbers are never reused. |
| Named-review items (HA) | Terminal or expired, and older than `days.audit`. The named audit chain is pruned only below its checkpointed floor. |
| Inactive SSO links (HA) | The linked account no longer exists or is disabled. |

Every identity event is delivered to the GAIT trail. Until a verified export exists (the watermark in `netclaw-federation/audit-export-state.json`), no audit row is pruned.

### The GAIT trail

The trail (`<home>/n2n/gait`) is split into segments so that old audit can actually free disk space:

- A segment is sealed after 1 day, 8 MiB or 50,000 events. The existing repository becomes segment 0, receives one extra commit at its first seal, and is never rewritten or pruned. Later segments are separate repositories under `segments/`.
- Each seal appends a record to `checkpoints.jsonl`: the segment's hash, its time range and the named-audit heads, chained to the previous record. Checkpoints are kept forever, so the named audit chain stays verifiable across pruned segments. A witness checkpoint older than the pruned range reports `named_audit_checkpoint_pruned`.
- The sweep exports each sealed segment as a `git bundle` into the archive directory (`gait-segment-NNNNNN.bundle` plus a `.json` checkpoint), verifies it, and only then advances the watermark. Restore a segment with `git clone <bundle>`.
- Segments past `days.audit` and at or below the watermark are removed whole.
- Named-review audit pages and receipts in the identity store are pruned a page at a time below `identity/reviews/audit-floor`, once delivered to GAIT, older than `days.audit`, and not needed by an open approved or claimed review.

In an HA cluster, the leader also publishes `identity/retention/status` (the policy digest, alarms and watermark), so every node can see the policy in force.

**Disk space (standalone):** freed pages are returned incrementally. Databases created by 2.0 already use `auto_vacuum=INCREMENTAL`. Databases from earlier releases need a one-time switch during a maintenance window, with the Border stopped:

```bash
sqlite3 ~/.openclaw/netclaw-federation/protected-owner.sqlite 'PRAGMA auto_vacuum=INCREMENTAL; VACUUM;'
```

## Forwarding audit to a SIEM

To keep audit longer than `days.audit`, forward it. Identity and named-review events go to every sink listed in the notification sink file: `netclaw-federation/identity-notifications.json` (standalone) or `group-identity-notifications.json` in the Border state directory (HA). The file must be `0600` and owned by the service user. An R16 file with one mTLS sink still works.

```json
{
  "schemaVersion": 1,
  "installation_id": "<installation id>",
  "sinks": [
    {"kind": "splunk-hec", "endpoint": "https://splunk.example.net:8088",
     "token_file": "/home/netclaw/.openclaw/netclaw-federation/hec.token",
     "channel": "<a UUID for indexer acknowledgement>", "ca_file": "/etc/ssl/certs/corp-ca.pem"},
    {"kind": "otlp-http", "endpoint": "https://otel.example.net:4318",
     "header_name": "X-Api-Key", "header_file": "/home/netclaw/.openclaw/netclaw-federation/otlp.key"},
    {"kind": "mtls-json", "endpoint": "https://audit.example.net/events",
     "ca_file": "...", "certificate_file": "...", "key_file": "..."}
  ]
}
```

In HA, use `cluster_id` and `generation` instead of `installation_id`.

- **Kinds:** `splunk-hec` posts to `/services/collector/event` with `Authorization: Splunk <token>`. If indexer acknowledgement is on, an event counts only once acknowledged. `otlp-http` posts OTLP/HTTP JSON log records to `<endpoint>/v1/logs`; a partial-success rejection counts as a failure. `mtls-json` is the R16 receiver, which must answer `{"accepted": <event_id>}`.
- **Secrets:** tokens and header values are never in this file. `token_file` and `header_file` are absolute paths to private (`0600`) files. Every endpoint must be `https`. `ca_file`, and for OTLP an optional `certificate_file` and `key_file` pair (mTLS), are also absolute paths.
- **Limits:** up to 4 sinks, each with a different endpoint.
- **Cursors:** each sink keeps its own cursor, keyed by its endpoint, so rotating a token or certificate never re-sends history. Removing a sink drops its cursor. Local audit is never pruned past the lowest cursor.
- **Stalls:** `audit_export_stalled` is raised when a sink has held an event for over an hour, when a sealed GAIT segment has waited over a day for export, or when an export fails. It shows in `owner.retention_status`.

DefenseClaw forwards its own security events separately; see [DefenseClaw: SIEM integration](DEFENSECLAW.md#siem-integration).

## Deleted data and storage residue (HUD-04)

Pruning removes rows from the serving data. Copies can linger in storage layers below it until they are compacted:

- **SQLite free pages.** The HUD's SSO grant store runs with `PRAGMA secure_delete=ON`, so deleted grants are overwritten. The Border's identity database returns freed pages with `auto_vacuum=INCREMENTAL` (see above). For other local SQLite files, run `VACUUM` in a maintenance window after a large prune.
- **rqlite Raft log and snapshots (workspace and team-knowledge cohorts).** A deleted row stays in the Raft log until rqlite takes a snapshot and truncates the log. Snapshots hold only current data. To shorten that window, start every voter with a lower snapshot threshold. rqlite 10 defaults to `-raft-snap 8192` (outstanding log entries), `-raft-snap-int 5s` (check interval) and `-raft-snap-wal-size 4194304`. For cohorts holding personal memory, `-raft-snap 1024` is a reasonable setting. Use the same values on every voter.
- **Backups** keep whatever existed when they were taken. Their lifetime is your backup policy, not NetClaw's.

Erasure is therefore immediate in the serving data and bounded, but not instant, in storage below it. Per-subject envelope encryption with crypto-shredding is the planned complete fix, tracked for R20B.

## The audit archive and who owns it

By default audit is exported before it is pruned: segment bundles go to `netclaw-federation/audit-archive`. NetClaw writes and verifies the bundles, but it **never deletes them**. Their lifetime belongs to the operator, who keeps, moves, ships to cold storage or deletes them under their own compliance policy. This is how audit stays complete under the constitution's Principle IV (Immutable Audit Trail) while the live trail stays bounded. To keep no local archive, set `"export": "none"`: then local audit is never pruned. You can also [forward to a SIEM](#forwarding-audit-to-a-siem) and manage retention there.

## HA cluster maintenance (etcd)

- **Compaction:** etcd keeps 10 minutes of history (`--auto-compaction-retention 10m`), so a paged snapshot export can finish at one revision. If etcd compacts that revision mid-export, the export restarts once and then fails with `snapshot_compacted`.
- **Snapshots:** exports are paged at a pinned revision, up to 262,144 keys and 256 MiB (schema 2). Older schema 1 snapshots still restore.
- **Session checks:** each one writes to the quorum at most once a minute, so the idle timeout is 30 minutes ± 60 seconds.
- **Quota:** the backend quota is 128 MiB (`--quota-backend-bytes`). `EtcdStore.status()` reports `etcd_quota_warning` at 50% and `etcd_quota_critical` at 80%.

### Defragmenting etcd

Compaction frees revisions but not file space. When the quota alarm is raised, or after a large prune, defragment one voter at a time:

1. Check health and size on every voter:
   `etcdctl --endpoints=<voter> endpoint status -w table`
2. Defragment **one** voter and wait for it to report healthy again:
   `etcdctl --endpoints=<voter> defrag`
3. Repeat for the next voter. Never defragment every voter at once: a voter blocks while it defragments.
4. If etcd raised `NOSPACE`, clear the alarm after the defrag:
   `etcdctl alarm disarm`

Use the same client certificate and credentials as the cluster's admin configuration. Run this during a quiet window. Sessions and approvals continue on the remaining voters.

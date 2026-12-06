# R20A design: retention, bounded growth and audit lifecycle (US4, FR-016 to FR-022, FR-032, SC-005, SC-006)

`F/` = `mcp-servers/protocol-mcp/bgp/federation/`, `H/` = `ui/netclaw-visual/src/hud-server/`. This is the design input for the tasks in groups TG3 and TG4 of [tasks.md](tasks.md). Decisions marked **D-n** are recorded in [research.md](research.md).

## Problems the audit missed (these change the design)

1. **Sequence reuse.** `identity_event.seq` is an `INTEGER PRIMARY KEY` without AUTOINCREMENT. If a prune deletes the newest row, SQLite reuses its number, and the external `event_id` (`<installation>.<seq>`) then collides at SIEM and GAIT receivers that deduplicate on it. The same applies to the rowid of rqlite `nc_workspace_audit`. **Rule: every prune keeps the highest-sequence row.**
2. **Most standalone events are never marked delivered.** Only `named_*` events reach GAIT automatically (`local_audit_delivery.drain_named`), so a "prune only delivered rows" rule would never fire. An automatic drain of all events (OPT-13) must come first, and `gait.emit_protected` must accept non-named `standalone-identity-audit` rows.
3. **Deleting a file in git frees no disk space.** Old blobs stay in history. Each sealed segment therefore has to be its own repository, deleted whole after export.
4. **The knowledge index won't fit 10,000 entries.** `INDEX.entries` is a single etcd value capped at 64 KB, and 10,000 ids is about 400 KB. The index must be split into shards.
5. **The etcd store can't delete.** `EtcdStore.txn` supports only `request_put`, and there is no prefix listing. Delete support and a paged key listing are prerequisites for every HA prune.
6. **Exports can outlive their revision.** etcd runs with `--auto-compaction-retention 1m`, so a paged snapshot pinned to revision R must finish within the compaction window or restart.
7. **Standalone also writes on every request.** `_active(refresh=True)` updates `last_seen_ms` on each call with `synchronous=FULL`. It should get the same 60 s coarsening as HA.

## 0. Shared retention config (do this first)

The file is `<home>/netclaw-federation/retention.json`, mode 0600, owned by the service user, never a symlink. Python finds it under `runtime.state`; the HUD finds it at `path.join(config.home,'netclaw-federation/retention.json')`.

```json
{"schemaVersion":1,
 "days":{"conversations":90,"memory":90,"audit":90,"knowledge":90},
 "audit":{"export":"directory","directory":"<home>/netclaw-federation/audit-archive"}}
```

**Defaults:** `audit.export` defaults to `directory` (0700 archive under the runtime home) (D-3, Constitution IV). There is no setting that allows an audit prune without a verified export. `export:none` is valid: it turns off audit pruning only, and conversations, memory and knowledge are still pruned. A config is `retention_config_invalid` only when it fails schema or bounds checks, or names an export directory that is not a private 0700 directory owned by the service user. An invalid config stops every prune and raises an alarm. HEC and OTLP forwarders are separate sinks in `identity-notifications.json` (§6), and their cursors also feed the watermark.

**Parsing rules:**
- Each value is an integer from 1 to 3650 days. Audit has a 7-day floor.
- A missing file means every value defaults to 90.
- An invalid file means no prune at all and a `retention_config_invalid` alarm. Sign-in is never affected.

**Watermark state** is separate from the config. Standalone keeps it in `<state>/audit-export-state.json`, HA in the etcd key `identity/retention/watermark`.

**HA:** the leader publishes the policy digest at `identity/retention/policy`. A node whose file differs raises `retention_config_mismatch`. Only the leader sweeps.

**New modules:**
- `F/retention.py`:
  - Functions: `load`, `cutoffs`, `standalone_sweep` and `group_sweep`.
  - Runs bounded batches of about 2,000 rows per lock hold.
  - Status lives in the `retention_state` table (standalone) or `identity/retention/status` (HA).
  - Scheduled every 15 minutes beside `identity_forwarder` (`protected_service.start()`, `ha/border.py start()`).
- **Admin-only RPC** `owner.retention_status`.
- `H/retention-config.js`:
  - `readRetention(home)`.
  - `memoryRetentionDays` stays as a deprecated alias. If the alias and the file disagree, raise `retention_conflict`.
  - A single `purgeRetention` timer.
- **Installer, docs and labs:** the installer writer in `installer/assistant-skills/netclaw-install/SKILL.md`, plus the docs and labs listed in [audit/optimality.md §5](audit/optimality.md).
- **Tests:** `tests/n2n/test_retention_config_209.py` and `H/retention-config.test.js`.

## 1. A-13 / FR-021: one secret screen for both paths

`F/identity_policy.py` provides `screen_free_text(text, *, known=())`. It rejects:
- any known secret as a substring;
- a run of 43 or more `[A-Za-z0-9_-]` characters (the `token_urlsafe(32)` shape);
- `-----BEGIN `;
- `Bearer \S+`;
- `(password|token|api key|secret)\s*[:=]`.

`recovery_reason(reason, factor)` combines the existing regex with this screen.

**Call sites:**
- Standalone `F/local_accounts.py:553`: on refusal, `record_invalid_recovery` writes `detail='invalid_input'`.
- HA `F/ha/identity.py:728`.
- Display names in `administer`.

**JS:** `H/secret-screen.js` uses the same patterns, applied to memory capture and team-knowledge text. Both languages read the shared fixtures in `tests/fixtures/secret-screen-209.json`.

**Existing data:** a read-only admin `audit-secrets` report points to `rotate-custodian`. Audit rows are never rewritten.

**Tests:** `tests/n2n/test_recovery_screening_209.py`.

## 2. A-01, OPT-10: standalone identity database

**Safe open.** `private_database(path)` replaces the full-file read at `F/protected_owner.py:92`:
- open with `O_RDONLY|O_NOFOLLOW|O_CLOEXEC`;
- `fstat` checks: regular file, owned by our uid, `mode & 0o077 == 0`, `st_nlink == 1`;
- the same `lstat` checks on any `-journal` or `-wal` sidecar;
- connect with `sqlite3.connect('file:...?mode=rw', uri=True)`;
- verify that `(st_dev, st_ino)` still matches.

It reads no content and has no size cap. A 512 MiB size alarm warns but never refuses.

**Coarse session touch:** write `last_seen_ms` at most once every 60 s.

**scrypt outside the lock:**
- `authenticate`: read the salt (a dummy salt for an unknown account), compute the hash without the lock, then lock, re-read and require the same salt.
- Password changes and inserts precompute their hashes before taking the lock.

**Coalesced refusals:** `identity_refusal(subject, window_ms, count)` records at most one `login_refused` row per subject per minute.

**Automatic drain** (`local_audit_delivery.drain_all`):
- runs in the `forward_pending` loop;
- the principal is the event's actor;
- the forward cursor is keyed by `sha256(endpoint)`;
- cursors for sinks that are no longer configured are deleted.

**Sweep (in batches):**

| Rows | Removed when |
|---|---|
| `owner_session`, plus `local_session`, `identity_sso_session`, `identity_sso_provider`, `resource_entitlement` and `recovery_session` joined on `session_hash` | Revoked, expired or idle, and more than 24 h old |
| `named_approval` | Its session is gone |
| `owner_ticket`, `recovery_grant` | Used or expired, and more than 24 h old |
| `restored_login` | Expired |
| `identity_event` | Delivered, `at_ms < now − auditDays`, at or below the sink cursor and the verified export watermark, and `seq < max(seq)` |
| `named_review_data` | Terminal items older than `auditDays`. Receipts and pages only below the audit floor (§5) |

After a sweep, run `PRAGMA incremental_vacuum(2048)`. Enabling `auto_vacuum=INCREMENTAL` takes a one-time `VACUUM` in a maintenance window.

**Tests:** `tests/n2n/test_identity_retention_209.py`:
- zero content bytes read by `locked()`;
- sign-in works on a 100 MiB database;
- symlinked, hard-linked, mode-0644 and foreign-owned files are refused;
- per-table pruning;
- no sequence reuse;
- undelivered rows survive;
- 10,000 refusals produce at most one row per minute;
- scrypt runs outside the lock;
- no write within 60 s.

## 3. A-09: HA etcd growth, snapshot paging and per-request writes

**`F/ha/store.py`:** add a `DELETE` sentinel in `txn`, mapped to `request_delete_range`. Add `range_keys(prefix, after, limit, revision=None)`. Mirror both in `MemoryStore` (`tests/n2n/test_ha_authority_179.py`). `GroupIdentity._run` and `GroupView` gain `tx.delete`.

**Session touch** (`F/ha/identity.py:441,552`): touch only when `now - record['seen'] >= 60_000`. The idle timeout becomes 30 min ± 60 s.

**`group_sweep` (leader only):**
- Pages through `identity/reviews/items/`, `/receipts/`, `/audit/` and the team-knowledge keys.
- Deletes at most 15 keys per transaction, each guarded by a mod_revision compare plus the control and leader checks.
- Prunes inactive `identity/sso-links/*` whose account is suspended or deleted.
- `team_knowledge_exported` becomes a daily counter.

**Snapshot paging** (`F/ha/recovery.py:72-88`):
- The first read takes revision R, every later page uses R, and the page limit adapts from 256, halving on `etcd_response_capacity`.
- `MAX_SNAPSHOT_KEYS` rises to 262,144 and `MAX_SNAPSHOT_BYTES` to 256 MiB.
- On compaction during an export, retry once, then fail with `snapshot_compacted`.
- The schema version moves to 2, and validation accepts 1 and 2.
- Update `scripts/lib/ha_cluster.py:172` and `scripts/ha-cluster.py:88`.

**Operations:**
- Raise etcd auto-compaction to 10 minutes in `scripts/ha-r09-vm-net-etcd.sh:43` and `scripts/ha-r09a-vm-bootstrap.sh:170`.
- `EtcdStore.status()` alarms at 50% and 80% of quota.
- Write a defrag runbook.

**Tests:** `tests/n2n/test_ha_retention_209.py`:
- terminal items are removed while pending ones are kept;
- export succeeds at 40,000 keys and 20 MiB;
- a compaction during export triggers one retry;
- 100 sessions within 60 s cause zero transactions.

## 4. A-10, FR-019: HA audit ring raises an alarm instead of freezing

Changes in `F/ha/identity.py` (lines 82-87, 242, 419-421 and 817) and `F/ha/identity_delivery.py:54`:
- **Sinks:** the only required sink is `group-gait`; HTTPS SIEM sinks are optional.
- **Capacity:** `_audit_available` considers required sinks only.
- **Optional sink eviction:** a sink is evicted when it lags more than 75% of the ring or hasn't moved for 24 h. Eviction records `audit_sink_lagged` with the gap range and raises an alarm. `forward_pending` deregisters stale `https-*` cursors.
- **Session checks** never consult audit capacity.
- **Overflow pages:** `logout`, `disable`, `revoke` and back-channel logout use reserved overflow pages (`identity/audit/overflow/<n>`, at most 8).
- **Logins:** ordinary logins are refused only at the hard limit while a required sink is stalled. Refusals are coalesced.
- **Alarms:** raised at 50% fill and exposed through `owner.features` and `owner.retention_status`.

**Tests:** `tests/n2n/test_ha_audit_ring_209.py`.

## 5. A-11: GAIT segments, indexed lookups, export, then prune

**Layout:**
- The legacy root repository becomes **segment 0**. It gets one final appended commit (a checkpoint plus a `.gitignore`) and is never rebased or amended.
- New segments are `segments/<NNNNNN>/` repositories. Each one's first commit carries the previous segment's checkpoint.
- `checkpoints.jsonl` is append-only, one record per seal:
  `{segment, first_at, last_at, count, sha256, git HEAD, named_heads, prev_checkpoint_sha256, sealed_at}`.
- `index.sqlite` holds `gait_index(key PK, segment, commit, at)` and `exports`.
- `ACTIVE` names the current segment.

**`F/gait.py`:**
- **Append:** one `git commit -- file`, plus the index row written under `_audit_lock`.
- **Rotation:** at 1 day, 8 MiB or 50,000 events.
- **Reconcile:** when the index lags the active segment's HEAD, rebuild from that segment only.
- **Reads:** `lookup(key)`; `recent()` is O(limit); `iter_records(from_segment)`.
- **`named_head`:** starts at the earliest retained checkpoint. Below the floor it returns `named_audit_checkpoint_pruned` with the floor; `F/audit.py:185-218` passes that through.
- **`export_sealed`:** writes a git bundle plus its checkpoint and sha256, and advances the watermark.
- **`prune_sealed`:** removes whole segment directories that are sealed, past `auditDays` and below the verified export watermark. Checkpoints are never deleted.

**`scripts/workspace-audit.py:32`:** use `gait.lookup` instead of `git log --grep`, and whitelist `retention_purge`, `memory_source_redacted`, `knowledge_delete`, `knowledge_expire` and `memory_retention_changed`.

**Named-review audit floor:**
- The key `identity/reviews/audit-floor = {sequence, previous, checkpoint}` is written before pruning pages that are fully older than `auditDays`, fully receipted, and below the watermark.
- The backward walk stops at the floor.
- Lookups below the floor return `named_audit_pruned`.
- `labs/ha/real_runtime.py:701-713` switches to `gait.iter_records`.

**Tests:** `tests/n2n/test_gait_segments_209.py`:
- append cost at event 1 and event 50,000 is within 20%;
- the checkpoint chain verifies;
- `named_head` works after a prune;
- prune refuses unsealed, retained and above-watermark segments;
- segment 0's `git rev-list` is unchanged;
- `workspace-audit` makes no `git log` call;
- the default config writes bundles to the 0700 archive;
- `export:none` never prunes audit, but other stores still prune;
- archive bundles are never deleted;
- an unsafe export directory gives `retention_config_invalid`.

Extend `test_protected_audit_171.py` and `test_named_reviews_206.py`.

## 6. FR-018: audit export and forwarding

**What exists today:**
- DefenseClaw's own SIEM settings (`docs/DEFENSECLAW.md:683-720`) cover DefenseClaw's database only.
- NetClaw has an mTLS JSON notification sink (`identity-notifications.json`, `group-identity-notifications.json`).
- The repo has no Splunk HEC or OTLP code.

**Minimal hook:**
- The sink config gains `kind: mtls-json | splunk-hec | otlp-http`.
- `F/audit_forwarders.py` adds `send_hec` (POST `/services/collector/event`, token read from a file, ack required) and `send_otlp` (OTLP/HTTP JSON at `/v1/logs`).
- Each sink's cursor feeds the watermark.
- A down sink means no prune past the watermark, plus an `audit_export_stalled` alarm.

**Tests:** `tests/n2n/test_audit_forwarding_209.py`, against fake HEC and OTLP servers.

## 7. A-12, A-14, HUD-06: team knowledge at scale

**Authority (`F/team_knowledge.py`):**
- **Sharded index.** `INDEX = {revision, placement, audience, shards, counts}`. Each `ROOT+'directory/<n>'` shard holds about 250 summaries. Scopes are stored once per distinct value under `ROOT+'scopes/<sha256>'`.
- **Listing:** read `INDEX` plus the shards (at most 32 keys per `read_many`). Evaluate `grant()` once per distinct scope, and classify once per profile (cached by inventory revision).
- **Capacity:** only pending and approved entries count. The global active limit is 10,000. Each author may have at most 16 pending and 500 active entries.
- **Expiry (D-4):**
  - Rejected and superseded entries expire `knowledgeDays` after review.
  - Pending entries expire `knowledgeDays` after creation.
  - Approved entries expire `knowledgeDays` after the later of the last review and the last successful verify.
- **Expiry and delete action:** removes the item, its inspection and its shard row, appends a digest-only audit event, and adds the digest to a 7-day purged feed (`owner.team_knowledge_purged {after}`).
- **`delete {id, digest}`** requires `grant(..., 'administer', scope)`.

**HUD (`H/team-knowledge.js`):**
- **Authority first.** `knowledge_confirm` calls `rpc('confirm')` before writing the cohort row. A retried confirm is idempotent. `hydrate` skips missing content and returns an `unavailable` count.
- **Search.** A per-process vector cache (about 15 MB at 10,000 entries) and documents fetched only for the top 32 results. One `directory()` call per request, and a batched `inspect_many` of at most 32.
- **Delete.** `knowledge_delete` is admin-only. The HUD cap rises to 10,000. A purge loop consumes the feed.

**Cohort (`H/workspace-cohort.js`):** a keep-alive `https.Agent` that checks the SPKI pin on each new socket, and a 1 s leader cache.

**Embedding:** `scripts/team-knowledge-embed.py --serve` (NDJSON). Node keeps one persistent child with a queue of up to 16 requests, a 15 s timeout per request, restart on crash, and a 429 when the queue is full.

**Tests:** `tests/n2n/test_team_knowledge_scale_209.py`, `H/team-knowledge.test.js` (10,000 rows answered in under 30 s with one embed call), `H/team-embedding.test.js` and `H/workspace-cohort.test.js`.

## 8. A-15, FR-017, FR-022: HUD purges and memory

**`H/private-workspace.js`:**
- The default rises from 30 to 90 days for **new** captures.
- Add indexes `nc_workspace_item(ns,created)` and `nc_workspace_audit(ns,at)`.
- **`purgeRetention`:**
  - Conversation trees whose last activity is older than `conversationDays` are deleted, using a recursive CTE across every item kind. Trees with work in flight are skipped. The related command, revision, knowledge-use and import rows go with them.
  - Audit rows are deleted once delivered, at or below the verified export watermark, and not the highest rowid.
  - Batches of 500, at most 128 statements each, and one `retention_purge` audit row per batch.
- **Delivery cursor:** `flushAudit` uses a cursor table instead of an anti-join.
- **Readers during a purge** get "expired", never a partial tree.

**`H/personal-memory.js` (D-5):** memories that already exist keep the expiry they were captured with. The reconciliation only applies a **shorter** configured retention to existing rows (privacy direction). A longer one applies to new captures only. Changes write a `memory_retention_changed` audit row. Purges use a single batched DELETE.

**FR-022 (D-6):** `memory_erase` adds `nc_workspace_redaction(ns, subject, item, at)` in the same transaction. `history()` excludes redacted messages and the results that reply to them. The user still sees their own text, marked "erased from memory".

**Tests:**
- Update `H/private-workspace.test.js:355`.
- New `H/retention.test.js`.
- Update `labs/ha/personal_memory/borders.mjs:35` and `qualify.py:543`.

## 9. FR-032 / OPT-11: IdP directory lookups (`H/sso-providers.js`)

- **One login deadline:** `AbortSignal.timeout(20_000)` combined with each call's 8 s limit.
- **One membership resolution:** resolve the union of `allow.groups` and the mapping groups once, and use it for both admission and entitlements.
- **Concurrency:** at most 4 lookups in flight. Admission stops at the first match; entitlements need complete evidence.
- **Throttling:**
  - A 429 or 503 is retried once if `Retry-After` is under 2 s and fits the deadline. Otherwise the code is `sso_upstream_throttled`, which routes to a 503 with `Retry-After`.
  - A GitHub 403 with `x-ratelimit-remaining: 0` counts as throttled.
- **Tests:** `H/sso-providers.test.js` and `H/sso-routes.test.js`.

## 10. SC-005 growth harness (deterministic)

**Python** (`tests/n2n/growth_209.py`):
- Fixed clock from 2027-01-01, `random.Random(209)`, and `NETCLAW_GROWTH_PROFILE=pr|nightly`.
- **Standalone:** 100 accounts over 1,095 days, with 12 (pr) or 96 (nightly) refresh events per user per day plus 1,000 refused logins per day. Run a sweep, then assert:
  - row and file-size limits;
  - a constant SQL statement count per sign-in;
  - zero content bytes read;
  - median sign-in time at most 1.2 × day 0 + 10 ms.
- **HA:** `MemoryStore` with an etcd-paging fake, weekly reviews and receipts, and 12,000 knowledge submissions (30% rejected). Assert that export succeeds, keys stay bounded, the ring never freezes and sessions make zero writes.

Register a `growth` marker: the pr profile runs every PR, the nightly profile in R20B's nightly job.

**HUD:** `H/retention-growth.test.js` with 100 subjects × 3 years.

## Order of work

1. §0 retention config.
2. §1 secret screen.
3. §2 standalone, with the drain landing before any prune.
4. §3 store primitives, then the session touch, then compaction and paging.
5. §4 audit ring.
6. §5 GAIT and the audit floor.
7. §6 forwarders.
8. §7 knowledge, authority first and then the HUD.
9. §8 HUD purges and FR-022.
10. §9 SSO lookups.
11. §10 growth harness, docs and installer.

## Risks

- **Old witness checkpoints.** A witness checkpoint older than the floor can't be verified locally, so witnesses must re-checkpoint within each retention period.
- **rqlite.** Deleted text stays in raft logs, snapshots and free SQLite pages until rqlite snapshots and compacts. Document the snapshot settings and `secure_delete`.
- **etcd.** Exports must finish inside the compaction window. Defrag stays an operator task.
- **Idle timeout.** It drifts by ± 60 s.
- **Sequence reuse.** The keep-max rule is mandatory and has its own test.

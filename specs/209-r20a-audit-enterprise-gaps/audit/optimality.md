# R20A optimality and data-lifecycle audit: NetClaw enterprise features

Scope: `mcp-servers/protocol-mcp/bgp/federation/**` (standalone and `ha/`), `ui/netclaw-visual/src/hud-server/**`, and the supporting `scripts/*.py` files, at origin/main `fd4f42e7`. Feature commits reviewed: 56058ee4 (R14–R15b), b95d22af (R16), 431eb790 (R17), e2bc0f54 (R18) and fd4f42e7 (R19). I read the code only and ran nothing. No repo files were edited.

Severity counts: **CRITICAL 1 · HIGH 7 · MEDIUM 7 · LOW 6** (21 findings)

---

## Findings

### OPT-01 · CRITICAL: The standalone identity database has a hard 64 MiB limit, is read in full on every call, and nothing prunes it
- **Where:** `protected_owner.py:92` calls `private_file(self.db_path, 64*1024*1024)` inside `locked()`. `private_file` (`protected_owner.py:33-40`) runs `stream.read()` on the **whole SQLite file**, and raises `unsafe_private_file` 503 once the file is larger than 64 MiB. Every identity call goes through `locked()`: every HUD request (`owner.session`), login, review and resource decision.
- **Tables that only grow (all in `protected-owner.sqlite`):**
  - `identity_event`: insert at `local_accounts.py:111`. No pruning; `delivered=1` is only a flag (`local_audit_delivery.py:53`). Every SSO refresh adds a row (`local_accounts.py:340`), and an SSO session lasts at most 5 minutes, so an active SSO user adds about 12 rows/hour. Each refused login adds a row with no authentication needed (`local_accounts.py:197`).
  - `owner_session` and `local_session`: inserts at `protected_owner.py:155,158`. Expired or revoked rows are deleted **only for SSO-joined sessions**, and only during `sso_admit` (`local_accounts.py:321-328`). Password-login sessions are never deleted.
  - `named_review_data`: holds review items (`named_reviews.py:228`), hash-chained audit pages (`named_reviews.py:166`), GAIT receipts (`local_audit_delivery.py:51-52`) and team-knowledge items (`team_knowledge.py:289`). No deletion path.
  - `named_approval` (`protected_owner.py:227`), `recovery_grant` (`local_accounts.py:567`), `recovery_session` (`local_accounts.py:190`), and consumed `owner_ticket` rows (deleted only on bootstrap, `local_accounts.py:162`).
- **Impact:** Each request reads O(DB size) from disk: a 50 MB database means 50 MB read per HUD poll. When the file reaches 64 MiB, **every login and every session check fails with 503, with no recovery short of manual SQLite surgery**. At roughly 1–2 MB/day from 50 active SSO users, plus refused-login rows that need no authentication, that point arrives within weeks. An attacker who can only reach the login form can speed it up.
- **Fix:** Replace the read with an `fstat`-only owner/mode/size check (or drop the size limit for this file). Add a retention sweep, run under the same lock, for expired/revoked `owner_session`/`local_session`/`named_approval` rows, delivered `identity_event` rows older than N days, used/expired `recovery_grant` rows, consumed tickets and stale `recovery_session` rows. Rate-limit or coalesce `login_refused` audit rows.

### OPT-02 · HIGH: Durable HA keys in etcd grow without bound and will break DR snapshot export, then etcd itself
- **Where:**
  - Keys that only grow: `identity/reviews/items/<id>` (`named_reviews.py:228`), `identity/reviews/audit/<page>` (`named_reviews.py:166`), `identity/reviews/receipts/<seq>` (`named_review_store.py:429-438`), `identity/reviews/team-knowledge/items/<id>` and `/seen` (`team_knowledge.py:289,488,528`), and `identity/sso-links/*`.
  - Every HA identity read also writes: `session()` calls `_session(touch=True)` (`ha/identity.py:552`, write at `:441-443`), so each HUD request is an etcd CAS of the whole session bucket plus a witness key (`ha/identity.py:134-155`).
  - etcd runs with `--quota-backend-bytes 134217728` (128 MiB), `--auto-compaction-retention 1m`, and no defrag anywhere (`scripts/ha-r09-vm-net-etcd.sh:43`, `scripts/ha-r09a-vm-bootstrap.sh:170`).
  - DR export is one range read limited to `MAX_SNAPSHOT_KEYS=16384` and a 4 MiB response (`ha/recovery.py:18,72-88`, `ha/store.py:19,103-104`).
- **Impact:** `export_snapshot` fails closed with `snapshot_capacity` / `etcd_response_capacity` once the prefix is larger than about 3 MiB of base64 (around 1,000 reviews at 2–4 KB each, or 1,024 team entries at up to 8 KB, `team_knowledge.py:284`). That disables HA restore long before anyone notices. Later, the NOSPACE alarm turns the whole group read-only, which takes down identity, operations and reviews.
- **Fix:** Add retention for terminal review items, receipts and audit pages, keeping checkpoints (`gait.named_head` already supports `anchor`). Page `export_snapshot`, or export from an etcd snapshot. Move the session `seen` update to a coarse interval (write only when `now - seen > 60s`). Add a periodic defrag runbook and quota alarms.

### OPT-03 · HIGH: The HA identity audit ring can freeze the whole identity plane
- **Where:**
  - The ring holds `PAGE_SIZE*PAGES = 32*128 = 4096` events (`ha/identity.py:27-28,47-48`).
  - `_audit_available` (`:82-86`) requires the **minimum of all sink cursors** to have advanced. A sink is registered on its first read (`:817`) and is **never deregistered**. Up to 16 sinks are allowed. `forward_batch` registers a new sink per endpoint hash (`ha/identity_delivery.py:54`).
  - `_active` checks capacity on every session check (`:419-421`).
  - Refused logins add events with no authentication needed (`:242`).
- **Impact:** Several situations stop the ring: an HTTPS sink that is removed or renamed, a GAIT drain that fails (see OPT-04), or a flood of failed logins faster than the drain loop (32 events per iteration, then a 1 s or 30 s sleep, `identity_delivery.py:64-73`). After 4,096 undelivered events, every `_active` returns `identity_audit_capacity` 503. That means no sessions, no logins, no logout, and no admin action can repair it. The standalone Border has no equivalent limit (OPT-01), so the two variants also diverge here.
- **Fix:** Add explicit sink deregistration and cursor expiry. Separate the denial-of-service-prone `login_refused` events (count them or rate-limit them) from security-critical revocation events. Alert at 50% fill. Allow `logout` and `disable` to proceed while audit capacity is degraded.

### OPT-04 · HIGH: Each GAIT append costs O(N), and lookups scan the full history
- **Where:**
  - `gait._emit_unlocked` appends to **one** growing `federation-events.jsonl` file, then runs `git add` and `git commit` for every event (`gait.py:32,119-133`). Each commit writes a new zlib blob of the whole file, so total loose-object bytes grow as O(N²) between auto-gc runs.
  - `scripts/workspace-audit.py:32` runs `git log --grep` over the whole history for every projected event (16 per batch, every 5 s, `protected-server.js:212-216`).
  - `gait.named_head` replays the whole committed stream (`gait.py:241-281`) and `recent()` reads the whole file (`gait.py:218-238`).
  - `_git` times out after 15 s (`gait.py:55`).
- **Impact:** Audit latency grows linearly per event until `_git` times out. Then `emit_protected` raises `audit_unavailable`. That stalls the HA drain (feeding OPT-03), stops `drain_named` (`local_audit_delivery.py:14-16`), which gates machine-effect permits, and stops workspace audit delivery. The per-event git process spawns are also costly at idle.
- **Fix:** Rotate trail segments by day and size, so each commit adds a small file. Keep an `event_id → commit` index in SQLite instead of `git log --grep`. Verify chains from checkpoints. The design note "unbounded, never rewritten" (`gait.py:16`) conflicts with the 90-day audit decision (see Retention below).

### OPT-05 · HIGH: Team-knowledge listing and search make N+1 calls and will exceed the 30 s request limit at scale
- **Where:**
  - Python listing (`team_knowledge.py:354-425`): two named transactions per 8 entries, plus **one transaction per inbox entry**, plus a NetBox/ISE classification per profile. In HA, each transaction is a linearizable etcd snapshot plus an audited CAS.
  - Node search (`team-knowledge.js:204-230`) calls `directory()` 2–3 times, hydrates up to 1,024 entries in batches of 32 (`:105-133`), and makes one `rpc('inspect')` **per inbox row** (`:218`).
  - Every cohort query starts with `select()`: a `/nodes` roster GET, a linearizable marker query, then the real query, each over a **new TLSv1.3 connection** (`agent:false`) (`workspace-cohort.js:81,126-170`).
  - Every embedding spawns Python and **loads the MiniLM model from scratch**, with a 15 s timeout and at most 4 concurrent (`team-embedding.js:11-38`).
- **Impact:** At a few hundred entries in a multi-region group, one search issues hundreds of etcd transactions and cohort HTTPS handshakes. It passes the 30 s request destroy timer (`protected-server.js:230`) and returns 429 `knowledge_encoder_busy` under light concurrency.
- **Fix:** Run the listing as one transaction over a bounded key set. Cache the cohort leader for about 1 s and use a keep-alive agent. Batch the inspects. Run a persistent encoder worker. Cache classification by inventory revision.

### OPT-06 · HIGH (security-relevant divergence): The standalone recovery path can write a live custodian factor into the audit log
- **Where:** HA `open_recovery` rejects a reason that contains the factor (`ha/identity.py:728`: `not (factor in reason)`). Standalone `open_recovery` does not (`local_accounts.py:553`) and stores `reason` in `identity_event.detail` on refusal (`local_accounts.py:568`). That row is forwarded to the mTLS SIEM sink and to GAIT (`local_audit_delivery.py:89-116`, `:9-56`).
- **Impact:** If a custodian pastes the factor into the reason field and something else into the factor field, the request is refused, but the **still-valid** 43-character factor is now in plaintext in durable audit and SIEM. Anyone who can read the SIEM can open a restore-admin grant (`local_accounts.py:550-603`).
- **Fix:** Port the HA check, and refuse without echoing the reason, as HA's `_invalid_recovery` does. Move shared recovery validation into one module used by both paths.

### OPT-07 · HIGH: Team knowledge has a hard capacity of 1,024 entries and no way to delete
- **Where:** `team_knowledge.py:270`: `require(len(catalog['entries']) < 1024, 'team_knowledge_capacity', 503)`. Rejected and superseded entries stay in `entries` permanently. No operation removes an item, its `seen` key, or the cohort row (`team-knowledge.js:299`, `nc_team_knowledge`).
- **Impact:** After 1,024 submissions (including rejected ones), R19 refuses all new knowledge permanently. The 1,024 rows of up to 8 KB also feed OPT-02.
- **Fix:** Exclude rejected and superseded entries from the count. Add retention for terminal entries (see Retention below). Add an administrative archive.

### OPT-08 · HIGH: Retention is mostly missing, and deletion does not reach audit, GAIT or backups
Conversations, audit and shared knowledge have **no retention and no delete path**. Only personal memory expires. The full list is in the Retention section. Without the changes listed there, the owner's 2.0 decision of 90 days for all four cannot be met.

### OPT-09 · MEDIUM: Removing a user at the IdP does not end access through a linked local password or a provisioned account
- **Where:** `sso_link` can bind an SSO identity to an existing **password** account (`local_accounts.py:248-273`, `ha/identity.py:264-294`). Password login stays valid independently (`local_accounts.py:169-199`). JIT accounts (`local_accounts.py:308-312`, `ha/identity.py:376-385`) and their workspace, memory and placement are never deprovisioned.
- **Impact:** Removing a user from the IdP ends SSO sessions within 5 minutes. A linked password account keeps logging in indefinitely (8 h sessions). Workspace data of departed users is kept forever.
- **Fix:** Add a per-provider option such as `localPasswordWhenLinked: false`, or disable the password when an account is linked. Add a deprovision job: accounts with no SSO admission for N days get disabled, and their content is purged according to retention.

### OPT-10 · MEDIUM: Password hashing runs under the global identity lock (and inside HA retries)
- **Where:**
  - Standalone `authenticate` computes scrypt (N=2^15, maxmem 64 MiB, `local_accounts.py:43`) inside `authority.locked()` plus `BEGIN IMMEDIATE` (`local_accounts.py:173-179`). `_change` does the same at `:479`. The lock is shared by every session check.
  - HA computes scrypt inside the `_run` work function (`ha/identity.py:232`), which can retry up to 12 times (`:138`).
- **Impact:** Failed logins arriving in parallel serialize all HUD traffic behind roughly 100 ms of hashing each. This is a cheap way for an unauthenticated user to deny service.
- **Fix:** Read the salt, hash outside the lock, then verify and update inside it. In HA, hash once outside `_run`. Add per-IP and per-account rate limits on the local login route.

### OPT-11 · MEDIUM: Each login repeats IdP directory calls sequentially, with no backoff or overall deadline
- **Where:**
  - `admitGroups` and `resourceMembership` each call the same APIs: Google `checkTransitiveMembership` once per group, Entra `/me/checkMemberGroups` in chunks of 20, and up to 20 GitHub pages × 2 fields (`sso-providers.js:153-164,168-195,199-254`).
  - Calls run one after another, each with an 8 s timeout (`:78`). A 429 or 5xx becomes `UpstreamUnavailable` → 503, with no Retry-After handling (`:82-83`).
  - The grant has already moved to `redeeming` before the exchange (`sso-routes.js:174`), so a timeout spends it.
- **Per-request or per-login?** Per login and per renew only. Nothing calls the IdP per HUD request. Discovery and JWKS are cached for 5 minutes (`:13,104-114,329-354`), with a forced JWKS refresh at most once per second (`:355-364`). There is no cross-login membership cache, which is correct for revocation.
- **Impact:** With 5-minute SSO sessions, these calls run for every active user about 12 times an hour. Large Google group lists or GitHub organizations can pass the 30 s request limit (`protected-server.js:230`), and the user must start over.
- **Fix:** Resolve membership once and derive both the admission decision and the entitlements from it. Run calls in parallel with a bound and a total deadline of 20 s or less. Honour Retry-After and fail with a specific "retry" code.

### OPT-12 · MEDIUM: SSO sessions last 5 minutes and renewal is a full redirect, with no refresh-token re-check
- **Where:** `expires = min(absolute, fresh_until_ms)`, where `fresh_until_ms ≤ now+5 min` (`sso_identity.py:6,28`, `local_accounts.py:331`, `ha/identity.py:399`). Renewal is a manual full authorization-code round trip (`sso-routes.js:107-109`, `OwnerSessionGate.jsx:54-56`). Refresh tokens are not requested or used.
- **Impact:** Users bounce through the IdP every few minutes. The security bound is strong but costly in IdP load and user experience, and it drives OPT-01 and OPT-11.
- **Fix:** Optionally use `offline_access` or refresh tokens, or a silent `prompt=none` renewal that re-runs membership checks, keeping a configurable bound (5–15 minutes).

### OPT-13 · MEDIUM: Audit delivery differs between standalone and HA
- **Where:**
  - Standalone sends only `named_*` events to GAIT automatically (`drain_named`, `local_audit_delivery.py:14-24`). Logins, disables and SSO events reach GAIT **only when an administrator runs `flush` manually** (`:9-11,28`). The record's principal is set to the **flushing admin**, not the event's actor (`:33`).
  - HA drains everything automatically with the row's actor (`ha/identity_delivery.py:18-35,64-73`).
  - The standalone HTTPS sink cursor is keyed by a hash of the sink config (`local_audit_delivery.py:95-104`), so any config edit replays the entire history.
- **Fix:** Use one delivery loop for both, with identical principal mapping. Make the sink cursor survive config edits.

### OPT-14 · MEDIUM: Workspace audit and memory purge scans cost O(table) every few seconds
- **Where:**
  - `flushAudit` runs every 5 s: `LEFT JOIN nc_workspace_audit_delivery ... WHERE d.event IS NULL ORDER BY a.rowid LIMIT 16` (`private-workspace.js:831-840`). It scans all delivered rows each time. There is no `ns`/`at` index, and `nc_workspace_audit`, `nc_workspace_audit_delivery` and `nc_workspace_command` are never pruned (`private-workspace.js:39-48,243,255`).
  - Memory purge runs every 60 s (`protected-server.js:199-210`) and issues one `SELECT ... LIMIT 1` per collection (`personal-memory.js:152-171`). Each costs three cohort round trips (OPT-15).
- **Fix:** Keep a delivered-high-water cursor by rowid instead of the anti-join. Prune delivered audit rows and old commands according to retention. Purge with one statement per batch.

### OPT-15 · MEDIUM: Every cohort (rqlite) query costs about three requests plus a TLS handshake
- **Where:** `query()` and `execute()` call `select()`, which calls `inspect()`: a `/nodes` roster GET plus a linearizable `MARKER` query, before the real request. Each call uses a new TLS connection (`agent:false`) (`workspace-cohort.js:81,126-175`).
- **Impact:** This affects the private workspace, personal memory, team knowledge and the HA SSO grant store (`sso-store.js:114`). Across regions, each logical query costs about 4–6 RTT.
- **Fix:** Cache the verified leader for a short TTL (re-inspect on error or every N seconds). Reuse a keep-alive agent with the SPKI pin.

### OPT-16 · LOW: Clock-skew margins are inconsistent
- Python accepts a logout token's `iat` from `now-5m` to `now+60s`, with no skew allowance on the low side (`sso_identity.py:60`). Login proofs get `now-6m` (`:80`). Node accepts `now-5m` (`sso-providers.js:375`), so a token at the edge is accepted by Node and then refused by the Border.
- HA evaluates session expiry, idle time and logout markers on **each node's local clock** (`ha/identity.py:423-429`) and ignores the manifest's `clock_uncertainty_ms`. The logout marker outlives the longest possible session by only about 61 s (`sso_identity.py:66`), so node skew above about 60 s re-opens a window.
- The 5-minute Entra backdate is hard-coded (`sso-providers.js:22,462`). The `jose` tolerances are 30 s for ID tokens and 60 s for logout tokens (`:456,371`).
- **Fix:** Use one shared skew constant, include `clock_uncertainty_ms` in HA comparisons, and set the marker lifetime from `FRESH_MS + 2×skew`.

### OPT-17 · LOW: Lease renewal uses a fixed sleep and swallows errors
- **Where:** `start_renewal` sleeps a fixed `renewal_s` after each attempt and ignores `HAError` (`ha/authority.py:190-204`). A renewal is a snapshot plus a keepalive, each with an etcd timeout of up to 2 s plus authentication (`ha/store.py:28,45`).
- **Impact:** The shipped settings (15 s lease, 5 s renewal, `labs/ha/r09_prepare.py:43`) leave a reasonable margin. The allowed minimum (6 s lease, 2 s renewal, `ha/config.py:123-124`) can lose the lease under one slow etcd round trip.
- **Fix:** Schedule renewals from a monotonic deadline, raise the minimum lease to 10 s or more, and log failed renewals.

### OPT-18 · LOW: Constants and logic are duplicated between standalone and HA
- The 8 h and 30 min session values appear in `protected_owner.py:154,180` (literals), `sso_identity.py:7`, `ha/identity.py:24-25` and `OwnerSessionGate.jsx:42`.
- The lockout counter has no cap in standalone (`local_accounts.py:194`) but is capped at 5 in HA (`ha/identity.py:239`). Behaviour is the same today.
- Logout-marker capacity is 16,384 total standalone (`local_accounts.py:231`) versus 128 per bucket in HA (`ha/identity.py:322`).
- The membership resolution code in `sso-providers.js` is duplicated across `admitGroups` and `resourceMembership` (OPT-11).
- **Fix:** Use a single `identity_policy` module that both authorities import.

### OPT-19 · LOW: Dead code introduced by these commits
- `team_knowledge_facts.classify` (`team_knowledge_facts.py:125`) has no callers; only `classify_version` is used.
- `named_change_adapter.capture_artifacts` (`named_change_adapter.py:202`) has no references anywhere, including tests.
- `named_change.read_lab_change` (`named_change.py:22`) is referenced only by `tests/n2n/test_named_change_control_206.py`.
- I found no unused JS exports in `sso-*`, `personal-memory`, `team-knowledge`, `team-embedding` or `private-workspace` that lack a non-test importer.

### OPT-20 · LOW: Read-only team-knowledge actions write to the durable audit chain
- **Where:** `export` appends a `team_knowledge_exported` hash-chain event (`team_knowledge.py:470-471`). `inspect` writes the `seen` key (`:488`). Both add to OPT-01 and OPT-02.
- **Fix:** Send export events to a rotating access log, or count them per day.

### OPT-21 · LOW: The back-channel logout endpoint has no rate limit
- **Where:** `POST /auth/sso/backchannel/:provider` is outside `limit()` (`sso-routes.js:67-71,211-219`). A token with an unknown `kid` forces a JWKS fetch at most once per second (`sso-providers.js:355-364`).
- **Fix:** Apply the same per-minute limiter.

---

## Item 3 summary: external identity calls

| Provider call | When | Cached? | Timeout | Rate-limit handling |
|---|---|---|---|---|
| OIDC discovery / JWKS | First use, then every 5 min; forced JWKS refresh at most 1/s on unknown kid | Yes, 5 min (`sso-providers.js:104-114`) | 8 s | 429/5xx → `sso_upstream_unavailable` 503, no backoff |
| Microsoft Graph `/me/checkMemberGroups` (group overage) | Per login/renew, only when `hasgroups` or `_claim_names.groups`; **twice** if both `allow.groups` and `resourceEntitlements.groups` are set; chunks of 20 | No | 8 s each, sequential | Same; no Retry-After |
| Google Cloud Identity `checkTransitiveMembership` | Per login/renew, **one call per configured group**, in both admission and entitlements | No | 8 s each, sequential | Same |
| GitHub `/user`, `/user/memberships/orgs`, `/user/teams` | Per login/renew; up to 20 pages per field, in both `githubIdentity` and `resourceMembership` | No | 8 s each | Same; 403 rate limit becomes deny (`sso_invalid_response`) |
| Per HUD request | **None.** HUD revalidates against the Border only (`protected-operations.js:105-118`) | – | – | – |

## Item 6: session bounds after an IdP removes a user or group

| Session | Absolute TTL | Idle | Re-check of the IdP | Bound on access after the IdP removes a user or group | Code |
|---|---|---|---|---|---|
| HUD cookie (all modes) | `Max-Age` = Border `expires_ms` | SPA timer min(30 min, expiry) | Every API call calls `owner.session` (no Node cache) | Same as the Border session below | `protected-operations.js:105-121`, `OwnerSessionGate.jsx:42` |
| Standalone, local password | 8 h from login | 30 min | None (no IdP); account changes take effect immediately (principal is re-read from `local_account` on each call and `invalidate()` revokes) | Not tied to the IdP. If an SSO identity is linked to this password account, IdP removal **never** ends password access (OPT-09) | `protected_owner.py:154,180`; `local_accounts.py:118-124,344-348` |
| Standalone, SSO | min(8 h absolute from first login, `fresh_until` ≤ 5 min after the provider exchange) | 30 min | Only through a full re-authorization (`renew`), which re-runs group checks; absolute expiry carries over | **≤ 5 min** (plus ≤ 30 s ID-token tolerance). Back-channel logout revokes immediately (`issued_ms ≤ cutoff`) | `sso_identity.py:6-9,25-29`; `local_accounts.py:222-239,297-305,331`; `sso-providers.js:443-474` |
| HA, local password | 8 h | 30 min | None; account epoch bump revokes | Not tied to the IdP (same gap as standalone) | `ha/identity.py:24-25,246-247,416-432` |
| HA, SSO | min(8 h absolute, `fresh_until` ≤ 5 min) | 30 min | Full re-authorization only | **≤ 5 min**. Back-channel logout marker checked on **every** `_active` for about 6 min 1 s (`until = iat + 5 min + 61 s`) | `ha/identity.py:369-399,429`; `sso_identity.py:55-66` |
| Derived authority | Reviews ≤ 24 h (`named_reviews.py:214`); query lifetime clipped to session expiry (`named_review_store.py:9-11`); team-knowledge inspection receipts ≤ 5 min (`team_knowledge.py:486`) | – | Re-checked against the live session at use | Ends with the session | – |

---

## Item 5: retention defaults today and where deletion reaches

| Data | Current default | Where configured | Deletion reaches |
|---|---|---|---|
| Conversations and workspace items (`nc_workspace_item`, `_command`, `_revision`, `_import`, `_knowledge_use`) | **None, kept forever.** Only per-subject limits: 256 items / 2 MiB (`private-workspace.js:9`) | Nowhere | No delete operation exists |
| Personal memory | **30 days from capture** | `private-workspace.js:112` default `retentionDays = 30`; HUD JSON `memoryRetentionDays` (1–3650) at `protected-server.js:76-77` (no installer writes it) | Text and sparse vector share a row, so erase/expire also removes the "index" (`personal-memory.js:83-88,138,163`). Replicated by cohort raft; raft log and snapshots keep it until rqlite compaction. Approved team-knowledge projections derived from a memory survive its expiry by design. GAIT records memory IDs only, not content |
| Audit | **Kept forever** standalone (`identity_event`, `named_review_data` audit pages, `nc_workspace_audit`, GAIT). HA identity ring overwrites after 4,096 events, but only after delivery | Nowhere. `gait.py:16` makes "unbounded, never rewritten" a design rule | Never. Hash chain (`named_reviews.py:150-168`) and git history prevent deletion |
| Shared knowledge (named pointers + `nc_team_knowledge` document and embedding) | **Kept forever** (capacity 1,024) | Nowhere | No delete path; content and embedding share a row, so a future delete would reach both |
| SSO sessions | ≤ 8 h absolute, ≤ 5 min freshness; grants 5 min (`sso-store.js:12`, purged every 60 s, `protected-server.js:218-227`) | Code constants | Standalone `identity_sso_*` rows are pruned only during `sso_admit`; password `owner_session` rows are never pruned (OPT-01) |
| Backups / DR | HA `export_snapshot` files; no rqlite backup in the repo | Operator | Not reached by any deletion |

### Changes needed for the 2.0 default of 90 days for all four, configurable per deployment

**Code**
1. `ui/netclaw-visual/src/hud-server/private-workspace.js:112`: change the default `retentionDays = 30` to 90. Add a `conversationDays` purge for `nc_workspace_item`, `nc_workspace_command`, `nc_workspace_revision`, `nc_workspace_knowledge_use` and `nc_workspace_import`, and audit-day pruning of `nc_workspace_audit` and `nc_workspace_audit_delivery` (`:39-48`, `:831-855`).
2. `ui/netclaw-visual/src/hud-server/personal-memory.js:68-88`: `expires` is fixed at capture. A one-time migration (`UPDATE ... SET expires = created + 90d WHERE expires > now`) is needed if existing memories should get the new default.
3. `ui/netclaw-visual/src/hud-server/protected-server.js:43,76-77,199-210`: replace or extend `memoryRetentionDays` with a `retention` block (`conversationDays`, `memoryDays`, `auditDays`, `knowledgeDays`). Add it to the exact-key list and schedule the new purges.
4. `ui/netclaw-visual/src/hud-server/team-knowledge.js:79-82,299`: add expiry for `nc_team_knowledge` rows (document and embedding together).
5. `mcp-servers/protocol-mcp/bgp/federation/team_knowledge.py:270,289,528`: retention for item, `seen` and `INDEX.entries`, plus an expire event. Decide how expiry interacts with supersede and lineage (`access_scope`, `:100-106`).
6. `mcp-servers/protocol-mcp/bgp/federation/local_accounts.py` (schema `:14-29`, `event` `:110-112`): prune delivered `identity_event` rows past `auditDays`. Also prune sessions, approvals, grants and tickets in `protected_owner.py` (OPT-01).
7. `mcp-servers/protocol-mcp/bgp/federation/named_reviews.py:150-168` and `named_review_store.py:429-438`: audit-page and receipt pruning that preserves checkpoints (requires verify-from-anchor; `gait.named_head` takes `anchor`, `gait.py:241,276-279`).
8. `mcp-servers/protocol-mcp/bgp/federation/ha/identity.py:27-28,82-87,172-187`: time-based ring retention (currently count-based, 4,096).
9. `mcp-servers/protocol-mcp/bgp/federation/gait.py:13-17,101-140`: segment rotation so whole segments older than 90 days can be removed. This changes the FR-012a "never rewritten" invariant and needs explicit owner sign-off.
10. A Border-side retention config file (none exists today; for example `netclaw-federation/retention.json`), read by items 5–9, so standalone and HA share one setting. Optionally, a HA `export_snapshot` and backup aging policy (`ha/recovery.py`).

**Config and installers:** nothing in `installer/` or `scripts/` writes `memoryRetentionDays` today. The HUD server JSON writer and the assistant install skill (`installer/assistant-skills/netclaw-install/SKILL.md`) need the new `retention` block.

**Docs:** `TOOLS.md:184`, `AGENTS.md:9`, `README.md:77`, `USER.md:481` (owner decision record), `specs/207-personal-memory/spec.md:19` (FR05), `specs/207-personal-memory/quickstart.md:9`, `specs/207-personal-memory/checklists/requirements.md:4`, `specs/207-personal-memory/verification.md`, `specs/207-personal-memory/replica-verification.md:14`, `specs/208-shared-knowledge/verification.md:10` and `specs/208-shared-knowledge/quickstart.md`, `docs/roadmap/issue-310/README.md`, and the `gait.py` module docstring.

**Tests and labs:** `ui/netclaw-visual/src/hud-server/private-workspace.test.js:355` (asserts `30 * 86400000`), `labs/ha/personal_memory/borders.mjs:35` (`retentionDays: 30`), `labs/ha/personal_memory/qualify.py:543` (`retention_days: 30`). Add new tests for the conversation, audit and knowledge purges, the audit-chain checkpoint after pruning, and the GAIT segment expiry.

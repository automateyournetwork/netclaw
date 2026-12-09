# Ralph loop log: spec 209 (R20A)

Bounded loops: at most 5 iterations per task group (TG1 to TG7). Each iteration records what was tried, the verification run, the result and the next step. A group that is still failing after iteration 5 stops and is escalated to the owner.

## Baseline (audit.md, main at fd4f42e7)

| Suite | Result |
|---|---|
| Federation (`tests/n2n`, `labs/cloud/aws/spec199`) | 3212 passed, 14 skipped |
| HUD (`ui/netclaw-visual`, Node 24.19.0) | 613 passed, 1 skipped |
| VS Code (`extensions/netclaw-vscode`) | 238 passed, 3 skipped |
| Flutter (`mobile/netclaw-mobile`) | 550 passed, analyze clean |

Pre-existing failures outside these suites (identical on the base commit, not caused by R20A): `unit` 6 failed (dotenv onboarding, environment), `integration` collection error (`test_rag_mcp.py`, missing deps), `setup-installer` 1 failure + 12 errors.

## TG1: daemon API key (T004–T007)

### Iteration 1 (2026-12-06)

- **Tried:** `F/daemon_api_auth.py` gate in contract order, wired before any route in `handle_http`. Startup refuses an unsafe key file before `start_server`. Updated every caller in research-authz §1. The sweep found one caller missing from the list (`scripts/peering-setup.sh`), which was fixed by moving the shell helpers into `scripts/lib/daemon-api.sh`.
- **Found:** Node's `fetch` (undici) always sends `sec-fetch-mode: cors`, so refusing every `Sec-Fetch-*` header would have refused the HUD itself. The contract was narrowed to `Origin`, `Cookie`, `Sec-Fetch-Site`, `Sec-Fetch-Dest` and `Sec-Fetch-User`, which browsers always send and Node never does. An open-lab workspace backend's `installation.home` is the conversation home, so it resolves the key from its launch environment.
- **Verified:** `test_daemon_api_auth_209.py` (44), `test_daemon_api_callers_209.py` (21: real callers end to end against the real gate, plus a static sweep), HUD `daemon-key.test.js`, the VS Code real-daemon fixture (daemon creates its key and `federation-control.py status` authenticates).
- **Result:** pass. Group closed in 1 iteration.

## TG1b: local HUD key (T008, T009, T009a)

### Iteration 1 (2026-12-06)

- **Tried:** `src/security/local-auth.js` (key file, HMAC open link, `/api` gate, session and open routes, the legacy flag) wired into `server.js` before any feature route. Added the `/ws` and `terminal:connect` checks, the `PUT /api/env` allowlist, the HUD-12 chat rule, `netclaw hud open`, a minted link at `netclaw hud` start, removal of `HUD_API_KEY`, and the VS Code `HudClient` key.
- **Found:**
  1. Canvas branches seed a new thread with the parent's history, so refusing every client assistant turn would break branching. The rule is now: on an existing owned thread only the newest user turn is forwarded; a new thread may carry its seed.
  2. The configuration inventory exposes existing env-file keys, so the env allowlist is the catalog plus existing keys, minus a fixed process-control deny list.
  3. `Start-NetClaw.ps1` is not in the repository (only the `.cmd` stub; native Windows is a read-only WSL gate), so there was nothing to update.
- **Verified:** `local-auth.test.js` (7: the real server refuses unauthenticated `/api` and `/ws`, the link works once, replay and missing `Sec-Fetch-Site` are refused, legacy upgrade keeps conversations, a 0644 key stops startup, the legacy flag logs a deprecation), `server-access.test.js` (HUD-12 forged assistant turn not forwarded), VS Code `local-key.test.mjs`, and the real-HUD VS Code fixtures.
- **Result:** pass. Group closed in 1 iteration.

## TG1c: route-inventory sweep (T009b)

### Iteration 1 (2026-12-06)

- **Tried:** The daemon routes are extracted from the `handle_http` source and driven through the real dispatcher, with poisoned handler state. Every `EdgeChannel` method goes through an untrusted channel. The HUD routes are recorded at runtime by a test-only preload and driven with no key, a forged key, a forged cookie, a foreign origin, `Sec-Fetch-Site: cross-site` and a rebinding Host, both with `NETCLAW_HUD_LEGACY_LOCAL` off and on. The protected server is swept in-process.
- **Found:** `app._router.stack` cannot see routers mounted inside closures (protected operations, mobile enrollment), so the first protected run saw 1 route. The preload now wraps `Router.prototype.route`. An array mount path (`['/api/sessions','/api/session']`) compiles to an alternation, which the mount check now splits. No route was found unauthenticated.
- **Verified:** `tests/n2n/test_route_inventory_209.py` (92) and `src/security/route-inventory.test.js` (4). The mutation (strict sweep with the legacy flag on) fails. HUD suite: 626 passed, 1 skipped.
- **Result:** pass. Group closed in 1 iteration.

## TG3a: store primitives and the identity database (T010–T012)

### Iteration 1 (2026-12-06)

- **Tried:**
  - `private_database()` replaces the 64 MiB full read of `protected-owner.sqlite`.
  - The session touch is coarsened to 60 s.
  - scrypt moved outside the identity lock in `authenticate`, `insert` (precomputed credential), `_change` (precomputed proof and credential) and `restore`.
  - `identity_refusal` coalesces `login_refused` rows.
  - Added `DELETE` and `range_keys` to the HA store, with the `MemoryStore` mirror and `GroupView.delete`.
- **Found:**
  - Hashing before the lock would have let an unauthenticated caller trigger scrypt for `administer` and `restore`, so both now authorize under a short lock first.
  - A symlinked database surfaced as a raw `OSError(ELOOP)` and is now `unsafe_private_file`.
  - Importing the sentinel from `ha/store.py` would have pulled httpx into the standalone path.
  - HA hashed inside the retried work function and before authorization.
- **Verified:** `test_identity_retention_209.py` (12: zero content reads, a 100 MiB database, symlink/hard-link/0644/sidecar/foreign-owner/swap refusals, coalescing, no scrypt under the lock or before authorization, a racing password change, 60 s touch) and `test_ha_store_primitives_209.py` (7). Federation suite: 3389 passed, 14 skipped.
- **Result:** pass. Group closed in 1 iteration.

## TG1b-US1a: open-lab (T013–T015)

### Iteration 1 (2026-12-06)

- **Tried:**
  - An open-lab exclusion (`open_lab_conflict`) in the standalone and HA factories, the deployment validator and the HUD.
  - The `protected_execution:'read-only'` opt-in with a fixed `READ_ONLY_TOOLS`, enforced at prepare, combined prepare and approve (standalone), and in `ClusterBorderOperations._route` (HA). Phone enrollment only with the opt-in.
  - `unauthenticatedDeployment` in both runtime endpoints, a Dashboard banner, a VS Code warning and title, a Mobile banner, and posture DEGRADED.
- **Found:**
  1. The strict-all branch of `posture_ok_for_delegation` indexed `audit_gaps[0]` and would crash on any non-audit, non-containment gap. It now handles identity gaps explicitly.
  2. Existing open-lab fixtures and the R09 lab writers executed without an opt-in, so they were updated, as the design required.
  3. The combined summary uses `subnet_calculator_v6`, which the design's tool list omitted.
- **Verified:** `test_open_lab_exclusion_209.py` (17), HUD `protected-server.test.js` (18, including the new FR-005 test), federation 3406 passed / 14 skipped, HUD 628, VS Code 240, Flutter analyze clean.
- **Result:** pass. Group closed in 1 iteration.

## TG1b-US1b: legacy path in named mode (T016–T017)

### Iteration 1 (2026-12-06)

- **Tried:**
  - `ProtectedOperations._named()` and `_legacy_allowed()` in catalog, prepare, combined prepare, approve and `effect_authorize`. `bind_approval` and `effect_authority` refuse in named mode.
  - `owner.features` is session-scoped beyond `named`.
  - First approach: clients sent the session cookie on `/api/runtime` so the runtime could report the capability.
- **Found:**
  1. The VS Code suite rejected the first approach: the public identity probe must never disclose a saved session (an existing invariant). The capability now rides on the authenticated session response instead.
  2. The new HUD test caught `publicSession` comparing `{schema:1}` to `true`, which never matched.
  3. Mobile's `no_hardcoded_colors` test caught the T015 banner's `Colors.white`; the banner now uses theme error colours.
  4. The fixture executor counts `run()` before its effect gate, so the pre-upgrade approval test asserts no effect rather than no `run()` call.
- **Verified:** `test_legacy_path_named_209.py` (7), federation 3413 passed / 14 skipped, HUD 629, VS Code 241, Flutter analyze clean and 550 tests passed.
- **Result:** pass after one in-iteration correction. Group closed in 1 iteration.

## TG1b-US1c: device binding (T018–T019)

### Iteration 1 (2026-12-06)

- **Tried:**
  - Standalone and HA binding stores: a 60 s single-use ticket from `owner.access`, the `n2n/edge/operations/bind` edge RPC, and `DeviceAuthority` / HA `_owner` acting as the bound account (otherwise `device_unbound`).
  - `bootstrap` audits suspension. Offboarding revokes bindings.
  - HA `_check_work_context` refuses R14 new work for phones in named mode (`named_review_required`).
- **Found:**
  1. `sqlite3.executescript` commits implicitly, so the DDL would have broken the open `BEGIN IMMEDIATE` transaction. It now runs per statement.
  2. A refused bind would have rolled back the spent ticket. Refusals now commit the spent ticket and the audit row, then raise.
  3. The enrollment generation is a UUID string, unlike the data model.
  4. The HA bind join read the session bucket before it was observed (KeyError). The bucket is now observed first.
  5. HA sessions are per node, so a ticket is issued on the node that holds the session.
  6. The bootstrap audit row changed the audit-forwarding test's event count.
- **Verified:** federation 3429 passed / 14 skipped, HUD 630 (`protected-operations` 18), ruff clean on new files.
- **Result:** pass. Group closed in 1 iteration.

## TG2-US2a: linked-account lifecycle (T020–T022)

### Iteration 1 (2026-12-06)

- **Tried:**
  - Standalone link state and fallback tables, plus HA account fields.
  - `sso_password_disabled`, the 8 h fallback window, suspension on `sso_denied`, and `device_reauth_required` for linked phones.
  - Linked-issuer evidence in `session_permissions`, and the BDR-20 bound.
  - HUD `sso_policy_denied` carrying the verified subject, forwarded to `owner.sso_denied`.
- **Found:**
  1. The first BDR-20 check ran before the proof-time check and ignored clock skew. The HUD's freshness was not bound to `iat`. The check moved after `validate_proof_time` with skew, and the HUD clamps.
  2. `safe()` in `sso-providers.js` swallowed the policy refusal. It now passes it through with the subject.
  3. The 8 h boundary was inclusive (off by one). The comparison is now strict.
  4. HA refuses a stale re-admission with either `stale_provider_proof` or `stale_sso_membership`, depending on which bound is crossed first. The test accepts both.
  5. `test_team_knowledge_208` relied on password sign-in for a linked account. It now grants the explicit fallback and asserts the refusal without it.
- **Verified:** lifecycle tests 19 + HA 3; federation 3449 passed / 14 skipped (after the 208 update: 40/40 in the affected files); HUD 633 tests, 0 failures.
- **Result:** pass after in-iteration corrections. Group closed in 1 iteration.

## TG2-US2b: VS Code session lifecycle (T023)

### Iteration 1 (2026-12-06)

- **Tried:** CLI-01 transient-error retention, CLI-08 pending revocation, CLI-09 secret removal, CLI-10 identity indicator.
- **Found:**
  1. `tsc` reported a narrowing error and a pre-existing index-access error (T017's `refused` map). Both fixed.
  2. A `saveCloud` profile without a runtime is open-lab, so the Connection test uses a named profile.
- **Verified:** `tsc --noEmit` clean; VS Code 248 tests, 0 failures (4 new).
- **Result:** pass. Group closed in 1 iteration.

## TG2-US2c: confirmation method on the Border, CLI pending revocation (T024a, T025)

### Iteration 1 (2026-12-06)

- **Tried:**
  - An optional `confirmation_method` on every decide contract (named review, team knowledge, legacy, HA, edge), recorded in the audit only.
  - HUD validation on the three routes.
  - CLI pending-revoke file, retried on the next run.
- **Found:**
  1. The HA cross-group relay checks params exactly (`PARAM_FIELDS`), so it would have refused a relayed decision carrying the method. The relay now drops it: the attestation stays with the local group's audit.
  2. A HUD import cycle risk. The helper lives in `protected-client.js`, not `protected-operations.js`.
  3. The sso-client CLI had no tests at all. The new test drives the real CLI over HTTPS. CI wiring is deferred to R20B.
- **Verified:** `test_confirmation_method_209.py` 7 passed; federation 3458 passed / 14 skipped; HUD 635 tests, 0 failures; CLI 6 passed (sso-client 2 + sso-device 4).
- **Result:** pass. Group closed in 1 iteration.

## TG2-US2d: Mobile session, confirmation and phone binding (T024)

### Iteration 1 (2026-12-06)

- **Tried:** the shared confirmation gate, pending revocation, Remove this device (with a new Border `unbind` edge RPC), the phones panel, Bind this phone, deep-link confirmation, and hiding legacy operations in named mode.
- **Found:**
  1. In standalone named mode the R14 catalog refusal failed the whole phone connection. It now sets `namedReviewRequired` and hides legacy operations.
  2. "Remove this device" had no Border path without an HTTPS session. Added `n2n/edge/operations/unbind`, proven by the device key.
  3. The edge approval RPC accepted any `confirmation_method` string. It now accepts only known values.
  4. The cloud-session wipe deleted keys while iterating the map (caught by its test). It now copies the keys first.
  5. The widget test that taps "Approve once" needed an injected confirmer. A cancelled confirmation sends nothing, which a new test covers.
- **Verified:** Flutter analyze clean, 564 tests passed; Border unbind tests (standalone and HA) and the edge approval method test pass.
- **Result:** pass after in-iteration corrections. Group closed in 1 iteration.

## TG3-US4a: Shared retention config (T026, T027)

### Iteration 1 (2026-12-06)

- **Tried:** one policy file read by both the Border and the HUD, a bounded scheduler with per-store sweep registration, an admin-only status RPC, the HUD alias rules, and an installer writer that reuses the Border's validator.
- **Found:**
  1. A reviver-based duplicate-key check in the HUD could never fire, because `JSON.parse` merges duplicates before the reviver runs. Switched to the shared `strictJson`.
  2. HA sessions are bound to the issuing node's installation, so the admin check has to run on that node. The fixture was corrected; the behaviour is as designed.
  3. The HA policy read needs the directory key in the transaction, as `list_accounts` already does.
- **Verified:** `test_retention_config_209.py` 29 passed; `retention-config.test.js` 18 passed; HUD 653 tests, 0 failures; ruff clean on new files, unchanged on touched files.
- **Result:** pass. Group closed in 1 iteration.

## TG3-US4b: Standalone drain and sweep (T028, T029)

### Iteration 1 (2026-12-06)

- **Tried:** drain every event to GAIT, a delivery-time column, an endpoint-keyed sink cursor, 24 h housekeeping, and a watermark-gated audit sweep that keeps the highest sequence.
- **Found:**
  1. `emit_protected` refused non-named standalone rows (it required `named_audit`). It now requires the named audit exactly for named events.
  2. A "delivered" flag alone cannot be compared with a time-based export watermark. Added `delivered_ms`, with a safe migration stamp.
  3. Keying the cursor by the whole config re-sent the full history on every certificate rotation. It is now keyed by endpoint, with the legacy cursor adopted.
  4. `sqlite3.Row` membership tests values, not keys. The lint suggestion to drop `.keys()` would have been a bug; it is kept, with a `noqa`.
  5. Process slip: the new tests at first overwrote the existing T011 file. Restored from git and appended as part 2.
  6. The full run caught `sink_key` failing on an endpoint-less stub config (`test_border_login_202`). It now returns a stable key; the sender still validates the full config.
- **Verified:** `test_identity_retention_209.py` 23 passed; full federation suite 3500 passed / 14 skipped, plus the one corrected test (38 passed in the affected files).
- **Result:** pass. Group closed in 1 iteration.

## TG3-US4c: HA retention, compaction and snapshot paging (T030, T031)

### Iteration 1 (2026-12-06)

- **Tried:** coarse HA session touch, a paged and pinned snapshot export (schema 2, new limits), a compaction-aware store refusal, a quota alarm, a 10-minute etcd compaction window, and leader-only guarded compaction of review items and inactive SSO links.
- **Found:**
  1. The contract encoder caps dicts at 10,000 entries, so the old 16,384-key snapshot limit was never actually reachable. Added a byte-identical snapshot codec and moved every snapshot encode, hash and decode site to it (Border, scripts, labs).
  2. `Authority.mutate` writes a decision record per call, which would have made compaction itself a growth source. Compaction uses guarded direct transactions on the keys deleted plus `control` and `leader`.
  3. Test expectations: the fixture store holds one key; `int(Q * 0.8)` is just under 80%. Both tests were corrected; the code was right.
  4. The legacy single-read export test asserted the old design. It was rewritten to assert pinned pages and a refused truncated reply.
- **Verified:** `test_ha_retention_209.py` 15 passed; full federation suite 3516 passed / 14 skipped; scripts and labs compile.
- **Result:** pass. Group closed in 1 iteration.

## TG3-US4d: HA audit ring (T032, T033)

### Iteration 1 (2026-12-06)

- **Tried:** a required-only ring hold, optional-sink eviction with gaps, sessions free of audit capacity, overflow pages for security-reducing events, refusal coalescing, sink deregistration, and status alarms.
- **Found:**
  1. A newly registered optional sink could start behind the lag limit and be evicted at once, over and over. It now starts within the limit and records the skipped backlog as a gap.
  2. The page join and the registration computed different start points (the result would have mixed backlog and cursor). Both now use one helper, `_initial_cursor`.
  3. Eviction ran only at a wrap or mid-page, never when an event started an empty page (caught by the stale-sink test). It now runs on every append.
  4. Ring constants computed at import ignored the tests' smaller ring. They are now computed at call time.
  5. The R16 freeze test encoded the defect. Replaced, and recorded as a deliberate behaviour change.
- **Verified:** `test_ha_audit_ring_209.py` 9 passed; `test_ha_group_identity_202.py` 8 passed; full federation suite 3525 passed / 14 skipped.
- **Result:** pass after in-iteration corrections. Group closed in 1 iteration.

## TG3-US4e: GAIT segments, export, prune and the named audit floor (T034, T035)

### Iteration 1 (2026-12-06)

- **Tried:** one repository per segment (legacy root = segment 0), a hash-chained `checkpoints.jsonl`, `index.sqlite`, rotation at 1 day / 8 MiB / 50,000 events, bundle export with a verified watermark, whole-segment prune, `named_head` across segments, and a page-aligned named-review audit floor (standalone and HA).
- **Found:**
  1. The first `named_floor` used the earliest retained segment. Segment 0 is never pruned, so the floor never applied, and the gap after it would have failed chain verification. `named_head` now bridges each gap with the carried head from the checkpoint of the last pruned segment, and reports an anchor inside a gap as `named_audit_checkpoint_pruned`.
  2. `gait.lookup` reconciled only the active segment, so a lost index forgot sealed segments. It now reconciles every retained segment (a `rev-parse` each when current).
  3. The named audit listing walked pages to sequence 1, so a pruned page would have read as corruption. It now stops at `identity/reviews/audit-floor` and checks the floor's recorded hash; a forged floor is `named_audit_corrupt`.
  4. Exporting per node in HA cannot prove cluster-wide export. The floor therefore requires a GAIT receipt (delivered to some node's GAIT, which is itself only pruned after that node's verified export), `days.audit`, and no live review needing the receipt.
  5. A test used a cutoff far in the future and so expired its own live review; corrected to a realistic cutoff.
- **Verified:** `test_gait_segments_209.py` 11 passed; additions to `test_protected_audit_171.py` and `test_named_reviews_206.py` pass for both standalone and group; full federation suite 3539 passed / 14 skipped.
- **Result:** pass after in-iteration corrections. Group closed in 1 iteration.

## TG3-US4f: audit forwarders (T036, T037)

### Iteration 1 (2026-12-06)

- **Tried:** a multi-sink notification file with Splunk HEC, OTLP/HTTP and the existing mTLS JSON sink, one cursor per sink, the lowest cursor as the prune floor, and an `audit_export_stalled` alarm.
- **Found:**
  1. The standalone cursor adoption deleted every cursor but the configured one, which would have reset all but one sink each pass. It now keeps the cursors of every configured sink and adopts a legacy whole-config cursor only for a single sink.
  2. A GAIT export failure inside the audit sweep would have aborted pruning of rows that were already exported. The failure is now an alarm and the sweep continues.
  3. The fake OTLP collector matched only `/v1/logs`, not a base path; the forwarder correctly appends to the endpoint's path. Test corrected.
- **Verified:** `test_audit_forwarding_209.py` 6 passed; full federation suite 3545 passed / 14 skipped.
- **Result:** pass. Group closed in 1 iteration.

## TG3-US4g: team knowledge at scale (T038, T039, T040)

### Iteration 1 (2026-12-06)

- **Tried:** the Border authority here (sharded directory, active-only capacity with per-author quotas, cached policy evaluation, `inspect_many`, delete, purged feed, D-4 expiry). In parallel, a fork did the HUD (vector cache, authority-first confirm, batched inspection, delete, purge loop, pinned keep-alive cohort agent, persistent embedding worker) against a fixed contract.
- **Found:**
  1. HA refused the write when the open shard was full, because the next shard was not in the snapshot (`unobserved_identity_write`). The plan now declares the open shard and the next one.
  2. The HUD fork noted that a 512-entry `purged` page could split entries that share a timestamp. The Border now extends the page through equal timestamps and returns the last `at` as `now` when the feed is truncated.
  3. Contract deviation: `purged` is an op of `owner.team_knowledge`, not a separate bridge method, because the HUD's background loop has no session.
  4. Not done: scope storage dedup. Recorded in tasks.md with the capacity reasoning.
- **Verified:** `test_team_knowledge_scale_209.py` 14 passed; `test_team_knowledge_208.py` unchanged and passing; full federation suite 3559 passed / 14 skipped; HUD 663 tests, 662 pass, 1 existing skip, 0 failures (I re-ran the fork's suite myself).
- **Result:** pass. Group closed in 1 iteration.

## TG3-US4h: HUD purges, secret screen and IdP lookups (T041-T045)

### Iteration 1 (2026-12-06)

- **Tried:** a fork did the HUD purges, D-5, D-6 and the JS secret screen. Here: the Border secret screen (both recovery paths, display names, the `audit-secrets` report) and the IdP lookup limits.
- **Found:**
  1. I created `tests/fixtures/secret-screen-209.json` without checking for it, and overwrote the T002 fixture, which had a different schema. I restored its cases and schema, appended the new cases in the same format, and pointed both language tests at it. Both agree on every case, including the empty and Unicode accepts.
  2. My first throttling test sent every canned reply through the retry path (a 1 s `Retry-After` is retried by design). It now calls the HTTPS reader directly.
  3. The fork kept automatic memory capture permissive: screened text is skipped rather than refused, so a chat message is never blocked. Corrections and team-knowledge text are refused.
- **Verified:** `test_recovery_screening_209.py` 41 passed; full federation suite 3587 passed / 14 skipped; HUD 677 tests, 676 pass, 1 existing skip, 0 failures.
- **Result:** pass after in-iteration corrections. Group closed in 1 iteration.

## TG4-US1c: untrusted references (T053)

### Iteration 1 (2026-12-06)

- **Tried:** replaced the two `role:'user'` context injections in `private-workspace.js` (recalled notes and the reviewed team finding) with bounded `references[]`. Validated them in `workspace-runtime.js` and `worker.py`, rendered them as escaped JSON elements in an untrusted section in `native.py` for both harnesses, and added one workspace audit row per reference.
- **Found:**
  1. Defaulting `references` to `[]` in the worker changed the claim digest, so retrying an original nonce claimed before the upgrade would have returned 409. An empty list is now left out of the digest and left off the wire.
  2. The old 64 KiB budget counted the context turn inside history. Adding a separate 64 KiB of references could have pushed the 128 KiB runtime body over its limit, so references and history now share one 64 KiB budget.
  3. The audit `resource` column must be a UUID. Memory and team-knowledge ids both are, so the reference id goes in `resource` and its kind goes in `outcome`.
- **Verified:** HUD 678 tests, 677 pass, 1 existing skip, 0 failures (before: 677 tests, 676 pass, 1 skip). `test_workspace_runtime_209.py` and `_203.py`: 15 passed. No new ruff findings; `worker.py` keeps its 3 existing ones. `tests/n2n` does not import the changed code.
- **Result:** pass. Group closed in 1 iteration.

## TG5-US5: integration reads at the member (T047–T050)

### Iteration 1 (2026-12-06)

- **Tried:** moved NetBox inventory and the three ISE reads behind Border-signed assertions answered by the member with its own credentials, for standalone and HA; added the startup refusal, the verify limits and per-verification staleness.
- **Found:**
  1. The owner layer resolves plans inside a worker thread with no channel. A per-directory resolver that relays on the daemon loop, plus a `ContextVar` for the principal, reaches the member without changing every caller's signature.
  2. One test drove the Border claim on the loop thread; a blocking relay there would deadlock. The relay refuses on the loop thread, and the test runs the claim off the loop as production does.
  3. ISE profile `member` was validated as a catalog identifier, which rejects real member ids containing `/`.
  4. The HA fake used wall time while the pair's member used a fixed clock, so assertions looked expired. Test-only.
  5. Two existing tests encoded the old behaviour (a stop between ISE reads; sticky row staleness). Both now assert the new rules.
- **Verified:** new files 6 passed; full federation suite 3606 passed, 14 skipped (before: 3587).
- **Result:** pass. Group closed in 1 iteration. Open risk: the ServiceNow change-permit read still uses a Border token.

## TG5-US5c: ServiceNow change-record read at the member (T050a)

### Iteration 1 (2026-12-09)

- **Scope:** close the open risk above (FR-023, A-07, SC-007) the way T047–T050 moved NetBox and ISE.
- **Design:** the member already reads the change record in the permit gate, so it signs that read into the existing permit request (`netclaw.named.change-control.v1`). No new protocol method or negotiation change. The Border verifies and binds it, then runs its unchanged window admission on it.
- **Found:** the 206 change fixtures shared one state directory between Border and member, which hid that the Border read ServiceNow with the member's token file. They now split it (`border_servicenow_only`); the Border directory holds only `{origin}`.
- **Verified:** see the commit for counts.
- **Result:** pass in 1 iteration.

## TG5-US1d: R17 policy fixes (T055)

### Iteration 1 (2026-12-06)

- **Tried:** generalized the fail-closed deny guard, added deny warnings, delegate provenance with a review queue and root confirmation, the 7-day group-delegate horizon, distinct attestors for requester and approver, and the attestation burst alert.
- **Found:**
  1. Every named-review fixture had one manager vouch for everyone, so 61 tests failed under the new independence rule. That is the intended behaviour change; a helper now adds a second manager who vouches for approvers.
  2. Delivery code treats every `named_*` event except `named_person_attested` as a named-chain entry that must carry `{seq}.{digest}`. The alert is therefore `person_attestation_alert`, an ordinary identity event.
  3. `session_permissions` returns rewritten bindings, so a delegate's basis is computed from the stored policy bindings, not from the returned grants.
- **Verified:** new tests 9 passed; affected suites 247 passed; HUD 678 tests, 677 pass, 1 skip; full federation suite 3615 passed, 14 skipped.
- **Result:** pass. Group closed in 1 iteration.

## TG4-US5b: sign-in throttles, device-code approval and renewal by hash (T051, T052, T054)

### Iteration 1 (2026-12-06)

- **Tried:** a fork in an isolated worktree did:
  - `H/rate-limit.js` (per username+address, per address and global buckets, break-glass, the trusted `X-NetClaw-Client-Address`), set from the socket in the R09 front;
  - grant reservations in a v2 grant table;
  - the code-first, confirm and approve device flow, with the start time shown in the CLI and VS Code;
  - renewal by `session_hash` across the HUD, the bridge and both authorities.

  The Python changes stayed in the `sso_refresh` path.
- **Found:**
  1. Mocked `Date` did not reach the route clock, because `now=Date.now` was captured at mount. The default is now a lazy `()=>Date.now()`.
  2. The key-table bound counted existing keys as new, which would have refused legitimate callers early. It now counts only fresh keys.
  3. `new Date('2026-13-06T…Z').toISOString()` throws, so the client's start-time check now guards with `Date.parse`.
  4. Not done:
     - the Caddy fronts in `render_host.py` (Python, out of this fork's scope) do not set the client-address header;
     - `sso_device_completed` is a HUD journal line, not a Border audit row, which needs a new bridge method.

     Both are recorded in tasks.md.
- **Verified:**
  - **HUD:** 690 tests, 689 pass, 1 existing skip, 0 failures (was 677).
  - **`scripts/lib/sso-device.test.mjs`:** 5 pass.
  - **R09/R08 ingress:** 86 pass.
  - **VS Code `owner.test.mjs`:** 44 pass.
  - **Targeted Python** (`test_sso_refresh_hash_209.py`, 205 and 206): 26 passed.
  - **Full federation suite in the worktree:** 3499 passed, 15 skipped, 1 failed. The failure is `test_ha_r09_member` netbox, which needs the untracked `mcp-servers/netbox-mcp-server/src` that the worktree lacks.
  - **Full VS Code suite in the worktree:** `stdio.test.mjs` fails because there is no `dist/` build output, and `setup-assistants.test.mjs` hung and was stopped. Neither touches SSO.
  - **Ruff:** no new findings in touched Python files.
- **Result:** pass with 2 environment-only failures to re-run in the main checkout. Group closed in 1 iteration.

## TG4-US4g: growth harness (T046)

### Iteration 1 (2026-12-06)

- **Tried:** the SC-005 harness for standalone, HA and the HUD, with events bulk-written into production tables and the real sweeps, sign-in and measurements.
- **Found:**
  1. The first HUD bound used week 0's audit volume, before memory recall adds `reference_memory` dispatch rows. The oldest retained row was exactly 90 days old, so this was a bound error, not a retention bug. The bound now uses the busiest week, and the test also asserts that no row or tree older than the cutoff survives each purge.
  2. Real bug (T041): the HUD expired-tree check and the purge's recursive step each scanned the whole namespace, making 100 subjects × 3 years quadratic (264 s). Both are now scoped and indexed (22 s), with a query-plan regression test.
  3. Python standalone and HA bounds held on the first run; no source change was needed there.
- **Verified:** `pr` standalone 39 s and HA 30 s; `nightly` 312 s, both passing; HUD 680 tests, 679 pass, 1 existing skip (before: 678). Full federation suite in the worktree: 3606 passed, 15 skipped, 1 failed. The failure is `test_ha_r09_member::test_netbox_flavor_full_offline...`, which needs the untracked `mcp-servers/netbox-mcp-server` clone; that clone exists only in the main checkout, where the test passes.
- **Result:** pass. Group closed in 1 iteration.

## TG5-US5b-followup: Border audit for device sign-in decisions (T051, T052 loose ends)

- **Iteration 1:** added `owner.sso_device_event` (standalone and HA), its HUD call on approve and deny, and `X-NetClaw-Client-Address` in the R03/R04/R06 Caddy fronts.
- **Found:**
  1. An approval the Border cannot record must not complete. It is now refused with 503, and its grant is spent.
  2. `ha/identity.sso_admit` read `exc` inside a closure. That was safe only because the closure ran before the `except` block ended. The code is now captured first.
- **Verified:**
  - **Federation:** 3645 passed, 14 skipped.
  - **VS Code:** 245 pass, 3 skipped.
  - **HUD SSO routes:** 14 pass, including the 503 refusal.
  - **`test_sso_device_event_209.py`:** 22 cases on both authorities.
- **Result:** pass in 1 iteration. Three unrelated HUD tests failed only under three parallel suites. They passed twice in isolation and are recorded as load flakes.

## TG4-US4g review: T046 cherry-pick

- **Review:** the purge fix keeps the original meaning (walk up to the root, require a conversation, walk down).
- **Found:** the new upward walk used `UNION ALL`. A corrupted parent cycle made a read recurse forever, and the synchronous SQLite call would stall the HUD. Shown by a new test, which times out at 25 s with `UNION ALL`. The walk now uses `UNION`.
- **Result:** pass in 1 iteration.

## TG7-US3a: canonical cells, Keycloak fixture, matrix builder (T055a, T056, T057 part)

- **Iteration 1:** wrote 90 canonical cells, `kc.sh`/`admin.py`/`realm.template.json`, `test_keycloak_matrix_209.py`, `matrix.py` and its tests.
- **Found:**
  1. My bound check `FRESH_MS + CLOCK_SKEW_MS <= 330 s` was wrong. The Border caps a session at `now + FRESH_MS` by its own clock; skew only widens which proofs are accepted. The test now checks the real cap.
  2. Rules used invented role names and a `change` action. They now use R17's fixed roles (Viewer, Engineer) and actions.
  3. A GitHub team deny applies to everyone of the registration, because GitHub never reports non-membership. This is conservative by design and now asserted explicitly.
  4. The first hidden-team test was vacuous, because no allow covered the denied site. The allow scope was widened.
- **Iteration 2 (real Keycloak):**
  1. A copied distribution kept its database, so the bootstrap admin was ignored. The fixture now starts from an empty `data/`.
  2. `down` returned before the JVM exited. It now waits and escalates, and `up` refuses a port that already answers.
  3. Python 3.14's strict X.509 refused the fixture certificates (no AKI). Key identifiers were added.
- **Verified:**
  - **`test_keycloak_matrix_209.py`:** 24 deterministic pass; 3 `-m keycloak` pass against native Keycloak 26.8.2.
  - **`admin.py`:** every command works under Python 3.14.
  - **`test_r20a_matrix_209.py`:** 19 pass.
- **Result:** pass in 2 iterations. Keycloak stopped, with state kept for W0.

## TG7a-US6: evidence corrections (T067–T070)

- **Iteration 1:** every evidence.md claim was re-verified against the files before amending:
  - the R08 root is absent;
  - 182 `live-evidence.md:72-77`, with tasks at 19/77;
  - 185 negative reports (18 empty `log_evidence`) and `ocsf_net_denied: 0`;
  - 199 closure lines 13, 17 and 27 (Mac members, process pause);
  - the 199 SCP denial;
  - 203 `actual_compute_workers_in_this_campaign: false`;
  - 205 synthetic `identity_evidence`.

  Dated amendments were added without deleting the original text.
- **Found:**
  1. The audit's "README" means `docs/roadmap/issue-310/README.md`.
  2. `tests/gcp/test_docs_parity.py` pins the `R09B … **Complete**` text and the R10 and R15 rows, so the README markers are additive.
  3. The guides' warning blocks are pinned verbatim to `scripts/lib/*_warning.txt`, so the amendments go after them.
- **Verified:**
  - **GCP and Azure docs parity:** 8 + 8 passed.
  - **`verify-spec-artifacts`:** PASS (201 specs).
  - **`verify-catalog-coverage`:** PASS.
  - **`reconcile-mcp`:** the docs check passes. Its startup check fails in this worktree environment (25 modules missing, unrelated to docs).
- **Result:** pass in 1 iteration.

## TG7a-US6 review (coordinator)

- **Reviewed:** cherry-picked Fork E's `4b2ca2e8`. The amendments are additive and dated, and none of the original text was removed.
- **Open, for the owner:** the GCP project ID is in 39 tracked files, among them script defaults (`scripts/ha-*.sh`), tests and spec records. `198/closure-20261124.md` also records leader UUIDs, which are internal node IDs, not identities.
  - Removing the project ID from scripts would change how they run, and history would still contain it.
  - This is recorded as a sanitization decision for the owner in R20B. Neither the files nor the history were rewritten.

## TG7-US3b: cloud and run-lifecycle tooling (T057 half, T058 dry run)

- **Iteration 1:** wrote `campaign.py`, `clouds.py` (GCP, Azure and AWS drivers), `dns.py`, `teardown.py`, `watchdog.py`, the `scripts/r20a-*.sh` wrappers and `tests/test_r20a_campaign_209.py` with fake CLIs.
- **Found:**
  1. `labs/ha/matrix.py` shadowed the R20A `matrix.py` on `sys.path`. Modules now load by file path.
  2. Each tool loaded its own copy of `campaign`, so `GateError` did not match across tools. Loads are now cached in `sys.modules` by name.
  3. AWS describe parsing failed on an empty reply. It now tolerates missing keys.
- **Iteration 2:** T058 dry run.
  - The read-only `teardown.py --inventory --all` found one "local" R20A process. It belonged to another worktree's tooling, and `--apply` would have stopped it. Local matching is now limited to this checkout's `labs/cloud/r20a/` and the Keycloak fixture, with a regression test.
  - Entra is read only through `entra.py status`. `purge` is called only by `--apply --entra`, and was not run.
- **Verified:**
  - **`test_r20a_campaign_209.py`:** 22 pass. **`test_r20a_matrix_209.py`:** 19 pass.
  - **ruff:** clean. **`bash -n`:** clean on 7 scripts.
  - **`--plan`:** with 3× reruns GCP $3.34, Azure $3.84 and AWS $2.65, all under the $20 stop.
  - **Inventory:** GCP, Azure, DNS and local are 0. Entra is expected-present (1/1/202/3). AWS is unchecked because its SSO session expired.
  - **`reconcile-mcp.py`:** every check passes except `startup` (missing local Python modules for unrelated servers; no MCP changed).
- **Result:** pass in 2 iterations. Open: AWS inventory after `aws sso login`; the on-VM half (Fork D).

## TG7-US3c — T057 on-VM and cell tooling (local $0 proof)

- **Iteration 1:** wrote `bundle.py`, `site.py`, `hud.mjs`, `edge.mjs`, `cell.mjs` and their tests; brought up a T1 standalone Border and HUD on loopback behind `edge.mjs`, with the native Keycloak fixture.
- **Found (tooling, not product):**
  1. A standalone Border identity must be `<risk>/border`; `border-0` was refused with `identity_mismatch`.
  2. The readiness probe treated HTTP 4xx as down; any HTTP answer now counts as up.
  3. On a bare Border the capability list correctly drops `diagnose` (no members) and `knowledge_search` (no knowledge), so the cell's allowed case uses `audit` under an Auditor grant.
  4. A cell test overwrote argv[0] for a flag not in its base list.
- **Iteration 2:** headless cell for T1/keycloak/oidc-groups: signin, current_user, allowed and denied pass in under 1.2 s; revocation by group removal passed at 302 s (bound 330 s). The receipt passed `matrix.check_receipt` with no leaks.
- **Verified:** `test_r20a_bundle_209.py` 4 pass; `node --test` edge 4 + cell 2 pass; ruff clean on new Python.
- **Result:** pass in 2 iterations. Every local process stopped, my Keycloak state purged, and the private run directory removed.

## TG7-US3d W0 — T060 local cells (run r20a-20261207-ddca, $0)

- **Setup:**
  - `campaign.py init W0`.
  - One Let's Encrypt certificate (DNS-01, transient TXT records only) for r20a-local, r20a-ha and r20a-ha1..3. The names map to 127.0.0.1 only in Chrome (`--host-resolver-rules`) and in the poll.
  - The run's own native Keycloak (state in the run dir, port 48421). A Java hosts file lets it reach the back-channel URL.
  - **W0 recipe:**
    1. `bundle.py standalone` (T1) and `bundle.py group --nodes 3 --address 127.0.0.1 ×3` (T2).
    2. `site.py start etcd store` on each node.
    3. `site.py bootstrap`. It stops at the owner step until a leader exists.
    4. `start border` on each node.
    5. `bootstrap` again.
    6. A non-admin local account `engineer`, bound to Viewer and Auditor (`protected-owner.py add`, then `resource-policy replace` at revision 2).
    7. `start hud`, `edge-config --host 127.0.0.1`, `start edge`.
    8. A loopback `edge.mjs` on the login origin, forwarding to node 0, standing in for the load balancer.
- **Iteration 1:**
  - T2 `bootstrap` refused `cluster_uninitialized`: the quorum authority was never created.
  - It could not be rerun past its one-shot etcd and rqlite writes.
- **Iteration 2:**
  - T1 local and T1 Keycloak passed.
  - T2 HUDs answered `cluster_unavailable`. The manifest https endpoint lacked the loopback edge port that the HUD compares with its origin.
  - Fix in `bundle.py`. T2 was rebuilt as site `t2b`.
- **Iteration 3:** T2 local timed out at sign-in. The group HUD first shows "Trust this HA cluster". `cell.mjs --cluster-anchor` now accepts the prompt only when the bundle's anchor is displayed.
- **Iteration 4:**
  - T2 local passed.
  - T2 Keycloak failed its revocation case: the baseline was 0, 0, 0. The poll's host map was shadowed by the promise's `resolve`, so every poll went to public DNS.
  - This was a tooling bug, found because of the new baseline check. The archive is kept as `attempt1-poll-host-map.*`.
- **Iteration 5:** T2 Keycloak passed every case. Back-channel logout revoked the session on all three nodes in 206, 216 and 236 ms; the baseline was 200 on each.
- **Found (all tooling, no product change):**
  1. `site.py`: no authority bootstrap, and no resume.
  2. `bundle.py`: the endpoint port was missing.
  3. `cell.mjs`: the cluster trust prompt was not handled.
  4. `cell.mjs`: the poll host map was shadowed.
  5. `cell.mjs`: an empty `--ca` list replaced the system roots.
  6. `cell.mjs`: a session the Border never honoured could look revoked (baseline added).
  - The product behaved as specified throughout: cluster trust gate, origin-bound manifest, `policy_manager_required` for a Viewer, and back-channel revocation across the group.
- **Verified:**
  - `test_r20a_bundle_209.py`: 5 pass.
  - `node --test cell.test.mjs`: 5 pass.
  - `matrix.py --check`: exit 0, also with the run's private deny list. Totals: live 4, fixture 47, deferred 9, unqualified 30.
  - ruff is not installed on this host; `py_compile` is clean.
- **Result:** pass in 5 iterations.
  - Every process was stopped and `kc.sh purge` was run on the run's Keycloak state. The shared `r20a-keycloak` state was left untouched.
  - The certificates are kept in `<run>/certs`. No cloud resources and no DNS A records were created.

## TG7-US3e W1 — T062 unattended cells (run r20a-20261207-1e16, GCP + AWS)

- **Scope:** fork G, unattended part of W1. GCP project as configured in the run dir; AWS project "Lift Off Soon" in us-east-2 (us-east-1 is denied by SCP). Every resource tagged `roadmap=R20A` with the run's expiry; the launchd watchdog tears the run down at 2026-12-07T20:52Z.
- **Recipe:**
  1. `campaign.py reserve` per cloud; billing budgets with alerts.
  2. A run VPC `r20a-<hex4>-net` (the GCP project has no default network), firewalls for SSH and Keycloak from the owner /32 and the Border IPs, and the cluster ports inside the VPC only.
  3. The Keycloak VM (native fixture, port 8443, its own CA) with a DNS A record.
  4. T3a (one GCP VM behind a passthrough NLB), T3c (one AWS VM), T4a (three GCP zones/regions) and T4c (three AWS AZs), each from the W0 bundle recipe, with Let's Encrypt certificates (DNS-01).
  5. A non-admin local account `r20a-engineer` bound to Viewer + Auditor on every site.
  6. Cells via `cell.mjs` with Keycloak and local accounts; revocation on T4 (Keycloak back-channel logout, retargeted per cell with `admin.py backchannel`).
  7. FR-007 (`fr007.mjs`): owner password sign-in → link to Keycloak → password refused `sso_password_disabled` → unlink → password accepted again.
  8. LB health-check disclosure on GCP (TCP:443 health check, empty request and response).
- **Iteration 1:** GCP `instances create` failed: the project has no `default` network. `clouds.py` gained `R20A_GCP_NETWORK` and deletes `networks` last. Test added.
- **Iteration 2:** Keycloak `wait_ready` used the public name before its A record existed. Fixed in the run (hosts entry on the VM, then the record); no repo change.
- **Iteration 3:** AWS `CreateLoadBalancer` refused with `OperationNotPermitted` ("This AWS account currently does not support creating load balancers"). T3c and T4c run with the instance's public IP and the R20A TLS edge; new ingress value `aws-instance-direct` in `matrix.py` and `cell.mjs` (tests added). The load-balancer part of the AWS cells is **not claimed**. The partial target group was removed.
- **Iteration 4:** the first T4a Keycloak cell timed out at the trust gate. On a group, the login name serves only the SSO routes (authorize, callback, back-channel, signed-out) and refuses everything else with `ingress_refused`; the page is node 0's own origin. The cell used node 0's origin; pass. The failed attempt is archived as `attempt1-login-origin.*`.
- **Iteration 5:** FR-007 on T3a first hit a link conflict (the Keycloak engineer was already JIT-bound to another account) — the case now links the `visitor` subject — then a 429 on its last step; the retry passed. The rate-limited archive is kept.
- **Found:**
  1. `clouds.py`: no network choice for a project without a default VPC (fixed, tested).
  2. `keycloak/admin.py`: no way to point the realm client's single back-channel URL at the Border under test (`backchannel` subcommand, tested).
  3. `matrix.py`/`cell.mjs`: no ingress value for an AWS account that cannot create load balancers (fixed, tested).
  4. `cell.mjs`: no outsider case for a provider sign-in; `--outsider-profile` adds `outsider_refused` (a second headed profile; 403 and no owner cookie). Tested for its argument rules; exercised at sitting A.
  - Product behaved as specified: login-name route restriction, the cluster trust gate, `sso_password_disabled` after link, back-channel revocation across three regions/AZs.
- **Results:**
  - Live, all pass: T3a, T3c, T4a and T4c with Keycloak (`oidc-groups`) and local accounts (`local-roles`).
  - Revocation: T4a 1267/1529/1798 ms, T4c 1128/1246/1371 ms, baseline 200 on every node.
  - FR-007: pass on T3a, T3c, T4a and T4c.
  - GCP LB health check: TCP:443, 0 bytes exchanged, all backends HEALTHY; an anonymous request is refused 403 with no identity markers. AWS: no load balancer, not claimed.
  - `matrix.py --check`: exit 0. Totals: live 12, fixture 47, deferred 9, unqualified 22.
- **Staged for sitting A (not run):** T1 Google/GitHub/Apple, T3a Google/Apple, T3c GitHub; the GitHub cells include the outsider case with a throwaway account outside the organization. Commands and owner prerequisites (Google group resource name, Apple prelink) are kept privately in the run directory.
- **Teardown:** T4a and T4c deleted after their cells (inventory shows only the Keycloak VM, T3a with its LB, and T3c). Kept up for sitting A until the watchdog.
- **Result:** pass in 5 iterations; no blocker reached the 5-iteration limit.

### TG7-US3f Sitting A (T061), 2026-12-07, run r20a-20261207-1e16

1. GitHub T1: first window timed out unseen (no owner yet); kept privately as attempt 1. Headed windows open behind other apps: raise them with System Events after launch.
2. GitHub outsider: GitHub's anti-automation ("Access is temporarily restricted") blocked a new throwaway account in the Playwright window. Not circumvented. Member cells rerun without the outsider window: T1 and T3c github-team PASS. Outsider case recorded in the notes, not as a cell failure (matrix.py refuses hidden failures, correctly).
3. Google: the Workspace member's sign-in was refused twice ("someone else might be trying to access your account"), including with the admin's 10-minute login-challenge override. Not circumvented. T1/T3a google-groups UNQUALIFIED with the reason. Group lookup needed a quota project (temporary serviceUsageConsumer for the Workspace admin, revoked the same hour).
4. Apple: the staged "prelink" step was wrong (it sent the owner through sign-in). Prelinking is an owner action (`/api/hud/sso/link` with the provider subject). The owner's Apple subject was captured once with a window that intercepts the registered callback before the Border sees it, exchanged with the R20A key, kept privately; `r20a-engineer` linked on T1 and T3a.
5. cell.mjs bugs: `getByText('Signed in as')` hit a strict-mode violation on a prelinked page (two matches) and also matched Apple's own continue screen. Now waits to leave for /auth/… and return to the Border origin, then takes the first match. T1 and T3a apple/prelinked PASS.

Result: PASS for the cells the providers allowed (GitHub team ×2, Apple ×2); Google and GitHub outsider/org UNQUALIFIED with reasons. Matrix: live 16, fixture 47, deferred 9, unqualified 18.

## TG7-US3g W2 — T064 unattended cells and sitting-B staging (run r20a-20261208-f70f, Azure + GCP + AWS)

- **Scope:** fork H, the unattended part of W2 and the staging of sitting B (T063, T065). Azure, GCP and AWS (us-east-2 only). Every resource is tagged `roadmap=R20A` with the run's expiry. The watchdog tears the run down at 2026-12-08T19:58Z.
- **Recipe:**
  - W1's recipe (TG7-US3e), with Azure in place of GCP for T3b and T4b, and the Keycloak VM on Azure.
  - T5 is a three-cloud group: node 0 on Azure eastus2 behind a Standard LB, a GCP us-east1 member behind a passthrough NLB, and an AWS us-east-2 member using `aws-instance-direct`.
  - T1 and T2 are re-staged locally with the W0 recipe and the Entra provider.
- **Iteration 1 (budgets):** `clouds.py budget create` printed `created` without calling the cloud, so W1 also ran without budgets. GCP then refused the USD amount: the billing account is in CAD.
  - Fixed: the create now reaches the cloud, and the amount is converted to the account's currency. Tests added.
- **Iteration 2 (Azure bring-up):** three faults.
  - The run's resource group could not be "created" again in a second region.
  - `Standard_B2s` is `NotAvailableForSubscription` in canadacentral and eastus2, which offer only v7 sizes. In centralus the B-series v2 family quota is 0.
  - `vm auto-shutdown` needs the VM's own location.
  - Fixed: the group is created once. The size is the first entry of an x64 2-vCPU preference list that is both offered and within the family's free quota (v6/v7 sizes get the NVMe controller). The shutdown schedule carries `--location`. Tests added.
- **Iteration 3 (Azure LB):** Azure refuses an NSG rule that mixes the `AzureLoadBalancer` service tag with address prefixes. Fixed: the probe gets its own rule, `https-443-probe`. Test added.
- **Iteration 4 (cross-region and cross-cloud groups):**
  - T4b spans three Azure regions with overlapping default VNets, and T5 spans three clouds. The peers must therefore use public addresses.
  - The public address is NAT'd: it is not on the NIC, so etcd and rqlite cannot bind it.
  - Run tooling only, no repository change: on each member, the public address goes on `lo` and an iptables DNAT sends the inbound peer ports (12379, 12380, 4001, 4002, 7443) to it. Each cloud's firewall opens those ports to the other members' /32s.
  - Follow-up, not done: a listen/advertise split in `site.py` (etcd `--listen-*` on 0.0.0.0, rqlite `-http-adv-addr` and `-raft-adv-addr`) would remove the DNAT.
- **Iteration 5 (cells):**
  - T3b `local-roles` first failed its `allowed` case: the engineer's binding was not in force. Rebinding with the revision-probing binder fixed it.
  - The first T5 Keycloak revocation passed only by expiry, in 297.6 s, because the realm's single back-channel URL still pointed at T4b. After `admin.py backchannel` was retargeted to `r20a-mc`, it passed in 1181 ms. The first attempt's receipt is archived privately.
  - Local T2 failed with `workspace_store_config_invalid`: the three loopback nodes shared one approved location, which the HUD's cohort check rejects as a duplicate. The fix is in the run tooling: `local-1`, `local-2`, `local-3`.
- **Found:**
  1. `clouds.py`: four bugs (budget create, group location, size and quota, auto-shutdown location), plus the NSG tag mixing. All are fixed and tested.
  2. `entra.py`: the redirect URIs lacked the local loopback ports. Entra matches URIs exactly, port included.
     - `PORTS` now holds T1 on 48461 and T2's login edge on 48462.
     - The new `redirects` command patches the app behind the tenant guard. It keeps the other web settings and verifies that nothing is missing.
     - Applied: 14 URIs, 0 missing. Tests in `tests/test_r20a_entra_209.py`.
  3. Open: `cell.mjs` drives revocation only through the Keycloak admin. Entra sends the Border no back-channel logout, so the "revocation case scheduled" Entra rows (T2, T4b, T5) have no driver. This needs an owner decision.
  - The product behaved as specified throughout: the login name serves only SSO routes, the cluster trust gate held, `sso_password_disabled` applied after linking, back-channel revocation worked across three regions and three clouds, and the health probe saw nothing.
- **Results (all pass):**
  - T3b, T4b and T5 pass with Keycloak and with local accounts.
  - Revocation: T4b in 1650 ms, T5 in 1181 ms.
  - FR-007 passes on T3b, T4b and T5.
  - Azure LB probe (T3b and T4b-1..3): TCP:443 with no request path. A bare connect returns 0 bytes. An anonymous request returns 403 with no identity markers.
  - `matrix.py --check`: exit 0. Totals: live 22, fixture 47, deferred 9, unqualified 12.
- **Staged for sitting B (not run):** the Entra provider and its bindings are on T1, T2, T3b, T4b and T5. Users: r20a-member for groups and roles, r20a-overage on T1, r20a-nonmember on T1 into a private receipts folder. The commands and the iPhone (T065) prerequisites against T3b are kept privately in the run directory. Nothing was installed on the iPhone.
- **Result:** the unattended part passes in 5 iterations, and no blocker reached the limit. Open items: sitting B, Entra revocation (finding 3), and teardown with verified zero.

## TG8-US7 T073 — VS Code in an actual extension host against T2 (run r20a-20261209-b096, $0)

- **Setup:** W0 recipe for a three-node T2 group on loopback (locations local-1..3), with the run's own Keycloak (Docker, port 48421). VS Code 1.141.0 used an isolated profile. `scripts/editor-r20a.mjs` launches a normal development window with an observer extension that runs `test/editor-r20a-t2.cjs`. It also starts a real local HUD (`real-hud-fixture.mjs`).
- **Iteration 1:** the native "Trust cluster" prompt never appeared: VS Code refuses dialogs under `extensionTestsPath` ("DialogService: refused to show dialog in tests"). Switched to the observer pattern that `scripts/editor.mjs` uses for native review.
- **Iteration 2:** the HUDs did not start because the worktree had no `ui/netclaw-visual/node_modules` (run tooling; linked, not committed). Two suite bugs, both fixed:
  - The node poll kept node 0's cookie name. The name carries each node's installation, as in `cell.mjs`'s poll, so nodes 1 and 2 answered 401.
  - The start-time check also matched an over-strict client label.
- **Iteration 3:** UI timing in the workbench:
  - Quick-pick rows and dialog buttons animate. The suite now filters with Enter, waits for each input's title, and settles before clicking dialog buttons.
  - The pending-revocation case stopped only node 0's edge and did not yield a pending revocation, so it now stops every node's edge.
  - The local-key case read only `/api/runtime`, which is exempt, so it now makes a protected request.
- **Iteration 4:** every flow passes: cluster trust, SSO device flow with the approval page and matching start time, current-user indicator, transient-error keep, sign-out revocation on 3/3 nodes, pending revocation retried on connect (3/3 nodes 401), and the local HUD key.
- **Found:** no product defects. Tooling only: the dialog refusal under `extensionTestsPath`, and the per-node cookie name for polls.
- **Teardown:** the edges, HUDs, Borders, rqlite and etcd on all three nodes, the login edge and the run's Keycloak (`kc.sh purge`) were stopped. `teardown.py --inventory --run … --surfaces local` reports zero processes and containers. No launchd watchdog was created (`R20A_NO_LAUNCHD=1`).
- **Result:** pass in 4 iterations.

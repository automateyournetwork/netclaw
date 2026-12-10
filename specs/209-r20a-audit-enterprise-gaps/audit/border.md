# R20A — Independent security audit of the NetClaw Border authority (Python)

- Branch: `209-r20a-audit-enterprise-gaps` (equal to origin/main at fd4f42e7)
- Method: read-only code walk. No repository edits, no network or cloud access. Docs, specs and comments were not taken as evidence.
- Scope: `mcp-servers/protocol-mcp/bgp/federation/**` (with `ha/`), `bgp-daemon-v2.py` where it fronts Border authorization, and the listed `scripts/`.
- Where a Python path depends on the Node HUD (SSO token verification, R18/R19 content stores), the HUD code was read too and is marked "(HUD)".
- Paths below are relative to `mcp-servers/protocol-mcp/bgp/federation/` unless shown otherwise.
- Mapping labels come from the #310 §11 list in the R20 brief: *endpoint-authz*, *border≠admin*, *delegation*, *G4 credentials*, *unauthorized-MCP*, *indirect-tools*, *cross-user memory/knowledge*, *retention*, *concurrency*, *SSO lifecycle*.

## Summary

| Severity | Count |
|---|---|
| CRITICAL | 0 |
| HIGH | 5 |
| MEDIUM | 13 |
| LOW | 12 |

The following held up under review:

- **Named review approvals.** Requester and approver must differ by subject, attested person and attestor, checked in both directions. Expiry, single-use claims and exact plan/digest binding are enforced. The requester's and reviewer's current grants are re-checked at claim time and again at "possibly sent". Everything runs in one serialized identity transaction (flock + `BEGIN IMMEDIATE` locally; etcd compare-and-swap over every read key, including `leader`/`control`, in HA).
- **Peer and external users.** eN2N and external-group peers cannot act as a local user; they appear only as a pairwise alias, gated by the peer grant.
- **Legacy routes in protected mode.** `n2n/tools/call`, task submit, chat, knowledge and replication are all refused when protected mode is on.
- **Member-side checks.** The member enforces its own machine policy for named changes and device reads, and calls back to the Border to claim, which re-checks the initiating session.

The HIGH findings are gaps around that core: an unauthenticated local admin API, two authority paths that sit outside R17 RBAC, a lifecycle gap for SSO-linked accounts, and integration secrets held on the Border.

## Method inventory

**Owner bridge.** `protected_service.py:733` `OperatorBridge._handle`. Listens on 127.0.0.1 only, on an ephemeral port, and requires the Bearer token from `protected-operator.env` (mode 0600). Every row below is reached through it.

| Method | Authn | Per-resource authz | Notes |
|---|---|---|---|
| `catalog` / `prepare` / `status` / `reconcile` / `revoke` / `combined_*` | session (`OwnerAuthority.authorize`): generation, idle timeout, expiry; device-key or open-lab context | **None (no role or resource policy).** Ownership via `owner_subject` | Operator accounts can prepare and read the catalog (BDR-29) |
| `decision` (approve) | as above | Local accounts: `bind_approval` requires `roles==['owner']`. **No resource policy and no requester/approver separation**. Device-key principals skip it entirely | BDR-02, BDR-03 |
| `mobile.enrollment.*` | open-lab context | open-lab only | refused in named-local |
| `owner.sso_login` / `owner.sso_refresh` / `owner.sso_logout_event` / `owner.sso_denied` | bridge bearer; ID token checked in HUD Node | link or JIT allow policy; freshness ≤ 5 min | Python trusts the HUD's verification (BDR-20) |
| `owner.sso_link` | session + CSRF | owner role; protected accounts self-link only | |
| `owner.login` (password / ticket) | scrypt; lockout after 5 failures for 60 s / one-use ticket | linked accounts are **not** refused (BDR-04) | scrypt runs under the global identity lock (BDR-18) |
| `owner.session` / `owner.logout` | cookie (+ CSRF for logout) | self | |
| `owner.accounts` / `owner.manage` | session + CSRF | owner role (change-password: self plus current password); last-admin guard; protected-account rules | |
| `owner.features` | **none** | — | reveals whether named mode and resource authorization are on (BDR-29) |
| `owner.workspace_placement` | session | binds own subject once | |
| `owner.access` → `capabilities` | session + CSRF + `resource_enabled` | navigation only | each handler below re-authorizes |
| `owner.access` → `policy_read` / `policy_replace` | session | `policy_management.edit`: root managers need owner role; delegates need `administer` and stay within their own grants | BDR-08 |
| `owner.access` → `diagnose` / `diagnose_status` | session | `diagnose` on `{border,member,mcp,tool}`, re-checked at claim (`named_diagnostic_admit`) | member checks peer grant + Border signature only (BDR-09) |
| `owner.access` → `workflow*` | session | `diagnose` on direct and workflow units, re-checked per child | |
| `owner.access` → `knowledge_search` | session | `read` on `knowledge:<name>`, before and after | |
| `owner.access` → `device_*` | session | `diagnose` on the live NetBox unit; member `machine_permits` | BDR-27 |
| `owner.access` → `prepare` / `prepare_status` / `inbox` / `review` / `decide` / `status` / `audit` | session | `prepare` / `approve` + independence / `audit` per event | sound |
| `owner.access` → `execute` / `execute_status` | session | requester only; `execute` re-checked at permit; member-local policy | sound |
| `owner.access` → `peer_check` / `peer_diagnose*` | session | origin `diagnose` + peer `named_export`; HMAC pairwise alias | |
| `owner.team_knowledge` (preview / confirm / inbox / list / inspect / decide / verify / export) | session + CSRF | per op (see BDR-05, 14, 15, 25, 26, 28) | |

**Inbound iN2N RPCs** (pinned member channel, strict, possession-attested, `_channel` binding check):

| RPC | Checks |
|---|---|
| `execution/effect-authorize` | approval digest, tool-call digest, attempt, expiry; `effect_authority` re-checks the approving session (local principals only) |
| `execution/named-claim` | session decision with the same policy revision; single-use key |
| `execution/named-device-claim` / `execution/named-change-permit` | session decision; claim/send state machine |
| member-side `execution/*` | Border-signed envelope + catalog match + local policy (change/device) or peer grant (subnet) |

**Edge (phone) RPCs.** `n2n/edge/operations/*`, through `DeviceAuthority` / `ClusterDeviceAuthority`. They require a pinned key, an installation ID and enrollment generation match, and a live channel. **There is no person or RBAC check** (BDR-03).

**Daemon loopback HTTP API.** `bgp-daemon-v2.py:1832`, `127.0.0.1:8179`. **No authentication**: grants, classifications, approvals, members, enrollment tokens, invoke, route, trust, certs (BDR-01).

## Findings

### BDR-01 — HIGH — Unauthenticated, CSRF-able loopback admin API on every non-member Border
- **Maps to:** endpoint-authz; unauthorized-MCP; border≠admin.
- **Where:**
  - `bgp-daemon-v2.py:1832` starts `handle_http` on `127.0.0.1:BGP_API_PORT` (default 8179) with no authentication.
  - `bgp-daemon-v2.py:1397-1450`: the body is parsed with `json.loads` whatever the `Content-Type`; no `Origin` or `Host` check.
  - Routes include `POST /n2n/grants` (`:345`), `POST /n2n/classifications` (`:370`), `POST /n2n/approvals/<id>` (`:442`), `POST /n2n/members/add` (`:924`), `POST /n2n/enroll/token` (`:942`), `POST /n2n/trust`, `POST /n2n/invoke`, `POST /n2n/route`, `/n2n/certs/rotate`.
- **Scenario:** a browser on the Border host (the supported macOS install) visits a malicious page. The page sends `fetch('http://127.0.0.1:8179/n2n/grants',{method:'POST',body:'{"peer":"asX-…","target_type":"tool","target_name":"…","access_class":"read_write"}'})`. A `text/plain` simple request needs no preflight, so the write happens. Next, `POST /n2n/approvals/<id>` with `{"action":"approve"}` approves a pending peer invocation. `/n2n/classifications` can mark a write tool `read`, which satisfies `named_read_ceiling` on members (`authorization.py:601-604`).
  - Any local process can do the same, including an agent tool that can make loopback HTTP requests after a prompt injection.
  - DNS rebinding also lets the attacker read responses, for example an enrollment token from `/n2n/enroll/token`.
- **Mitigation present:** protected mode refuses inbound legacy `tools/call`, which limits what a new eN2N grant can reach on a protected Border. Grants still drive member named-read ceilings and every non-protected install.
- **Fix:**
  - Require a per-install bearer token (0600 file, like `protected-operator.env`), or move to a Unix socket with 0600 permissions.
  - Reject requests with an `Origin` header or a non-`application/json` content type, and check `Host` against `127.0.0.1:port`.
  - In protected mode, disable mutating routes or route them through the owner bridge with an owner session.
- **Status:** CONFIRMED (code). The issue predates R14–R19 but sits in front of the Border authorization store.

### BDR-02 — HIGH — R14 protected path lets an admin account self-approve and execute outside R17 resource policy and separation of duties
- **Maps to:** border≠admin; endpoint-authz; approvals (requester ≠ approver).
- **Where:**
  - `protected_service.py:215-312`: `prepare` and `decision` only call `self._owner(ctx)` → `OwnerAuthority.authorize` (`protected_owner.py:225-231`), which applies no role or resource check.
  - On approve, `bind_approval` (`protected_owner.py:213-221`) requires `roles==['owner']` only.
  - `effect_authorize` → `effect_authority` (`protected_owner.py:200-211`) checks the same thing.
  - `resource_policy` is never consulted (no `resource_*` call in `protected_service.py`). `_owned` binds the operation to the preparer, so the preparer is the only possible approver.
- **Scenario:** a named-local Border runs `protected_enabled` with R17 resource policy. A local account with `admin=1` (an SSO-linked admin account also qualifies) sends `prepare` and then `decision: approve` through the bridge. A cataloged member tool runs, for example a NetBox write.
  - No `execute` grant, no deny rule and no independent approver applies, which defeats the R17 policy, including site-scoped denies.
  - This route is not refused in standalone named-local mode. In HA named-local it is (`ha/border.py:76-81`).
- **Fix:** when `local.enabled(db)` is set, refuse the R14 `prepare`/`decision`/`combined_*` path for humans. Or require `resource_policy.decision(..., 'execute', resources)` plus an independent named review in `bind_approval` and `effect_authority`.
- **Status:** CONFIRMED.

### BDR-03 — HIGH — Enrolled-device authority is owner-equivalent and bypasses named RBAC, person attestation and approval separation
- **Maps to:** border≠admin; endpoint-authz; SSO lifecycle.
- **Where:**
  - `service.py:2112-2145`: `_edge_protected_handler` is installed whenever protected mode is on (`service.py:305-307`) and is not gated on `open_lab`.
  - `protected_service.py:115-121`: `_owner` returns `DeviceAuthority.authorize` with no reference to `OwnerAuthority`.
  - `protected_service.py:274` (`bind_approval`) and `:578-581` (`effect_authority`) run only when `principal['issuer']=='local'`. A `device-key` principal skips both.
  - `ha/border.py:76-81`: HA named-local explicitly allows `cluster-device-proof` contexts.
- **Scenario:** a phone enrolled earlier (open-lab, or legacy enrollment with `installation_id` set) keeps a valid `DeviceAuthority` after the operator switches the Border to named-local with R17 policy. That phone can `prepare` and `approve` its own protected operation and run any cataloged member tool.
  - It is not bound to any named person, R17 grant, deny or reviewer.
  - Disabling or removing a named account has no effect on it. Only removing the edge member does.
- **Fix:**
  - When named authority is enabled, bind each device enrollment to a named account and person, and evaluate `resource_policy` plus the review rules for device principals.
  - Otherwise refuse `n2n/edge/operations/*` whenever `local.enabled` or `identity_policy=='named-local-v1'`.
  - Revoke device enrollments when switching modes.
- **Status:** PLAUSIBLE. The code path is confirmed; reaching it requires a device enrolled before or outside named mode.

### BDR-04 — HIGH — Removal at the IdP does not end password login on an SSO-linked account, and group denies never apply to password sessions
- **Maps to:** SSO lifecycle (group removal, revocation).
- **Where:**
  - `local_accounts.py:169-199` and `ha/identity.py:221-256`: `authenticate` never consults `identity_sso_link`.
  - `resource_policy.py:122-141`: `session_permissions` skips every entitlement binding, denies included, when `registration is None`.
- **Scenario:** an admin links an Entra identity to an account that also has a password. The person is offboarded in Entra or added to a "deny execute site=X" group. Password login still succeeds with all direct account grants, and the group deny is ignored. The stated SSO bound (removal effective within the 5-minute session freshness) is defeated without limit.
- **Fix:**
  - When an account is SSO-linked, refuse password login unless the owner opts in for that account.
  - For a linked account's password session, treat group membership as unknown so that denies apply.
  - Write a distinct audit event for each password login on a linked account.
- **Status:** CONFIRMED.

### BDR-05 — HIGH — The Border stores and uses integration secrets (ISE Basic credentials, NetBox token)
- **Maps to:** G4 credentials.
- **Where:**
  - `team_knowledge_facts.py:142-155`: `read_ise` decodes `profile['credential_file']` and sends `Authorization: Basic …`.
  - `resource_catalog.py:176-191`: the NetBox token is read from `token_file` and sent as `Bearer`/`Token`; also used by `named_device` resolution.
- **Scenario:**
  - Compromising the Border yields the ISE admin credential and the NetBox token.
  - Any user with `read` + `diagnose` on a knowledge entry can call `verify` (`team_knowledge.py:434-451`) repeatedly. Each call makes the Border send three or more ISE requests and NetBox requests with its own credential. There is no rate limit.
- **Fix:** route ISE and NetBox reads through an enrolled member under the signed assertion and permit pattern `named_device` already uses, so the Border holds no integration secret. Until then, rate-limit `verify` per subject and per entry.
- **Status:** CONFIRMED.

### BDR-06 — MEDIUM — A deny on a dimension the caller never fills in silently has no effect
- **Maps to:** endpoint-authz (policy correctness).
- **Where:**
  - `resource_policy.py:61-66`: `_matches` returns False when a scoped key is missing from the resource.
  - `resource_policy.py:97-101`: the only guard covers missing `site/device_role/tag/device_group` on device resources.
  - `resource_catalog.py:205-219` builds change resources without `border`, `mcp` or `workflow`, and without `integration` for non-leaf tools.
  - Subnet diagnostic resources (`named_delegation.py:68-70`) have no `device`, `site` or `tag`.
- **Scenario:**
  - An admin adds `deny execute {"other":"*","border":["inst-A"]}` alongside a broad allow `{"other":"*","tool":["restconf-interface-description"]}`. Change resources never carry `border`, so the deny never matches and the allow wins.
  - Likewise `deny diagnose {"other":"*","site":["x"]}` never affects subnet diagnostics.
  - `validate_bindings` accepts these rules without warning.
- **Fix:** have each action declare the set of dimensions it always fills in, and reject or flag policies whose denies use a dimension that action never fills. Alternatively, make `permits` fail closed whenever an active deny names a dimension absent from the resource (generalizing the existing device guard).
- **Status:** PLAUSIBLE (depends on the policy written).

### BDR-07 — MEDIUM — One policy manager can create sock-puppet "persons" and satisfy approval independence alone
- **Maps to:** approvals (separation).
- **Where:**
  - `named_review_store.py:107-128` (`local_attest`): any manager can attest any account with any `person_id`. The only checks are `manager != subject` and `manager_person != person`.
  - `named_reviews.py:179-189` (`reviewer`).
  - `local_accounts.py:521-522`: admins may add accounts.
- **Scenario:** manager M creates accounts A and B, attests them with invented person IDs P1 and P2, and controls both passwords. A prepares a change and B approves. Every independence predicate passes, because M is the attestor of both but neither the requester nor the approver.
- **Mitigation present:** the reset-password route is blocked, because `invalidate` deactivates the person, and re-attestation by M makes M the attestor, which `row['requester'] != attestor` catches when M requests.
- **Fix:** require two distinct managers (or SSO-asserted identity) to attest persons. Forbid approval when requester and approver share an attestor. Alert when one manager attests several accounts within a short window.
- **Status:** CONFIRMED (logic).

### BDR-08 — MEDIUM — Grants made by a delegated policy administrator outlive the delegate's authority
- **Maps to:** SSO lifecycle; endpoint-authz.
- **Where:** `policy_management.py:89-146` (`edit`). Delegated `replace` writes plain account bindings, and no provenance or ceiling is kept.
- **Scenario:** D holds `administer` through group G and grants account X `execute` on site S until year-end. D is later removed from G. X's grant stays until a root manager removes it. Nothing ties it to D's continued authority.
- **Fix:** record a `granted_by` and `ceiling_ref` on each delegated binding. At decision time, require the granting delegate's current `administer` coverage, or cap delegated `until_ms` at a short horizon.
- **Status:** CONFIRMED (design).

### BDR-09 — MEDIUM — The member does not independently enforce user authority for named subnet diagnostics
- **Maps to:** delegation.
- **Where:**
  - `named_delegation.py:547-555`: the member builds its "grant" from the Border's own payload, which only checks that the scope tuple matches, and then checks the peer grant.
  - Contrast `named_change_wire.py:296-304` and `named_device` (`machine_permits` against a member-local policy).
- **Scenario:** a compromised or mistaken Border can sign a diagnose assertion for any subject it chooses, and the member accepts it as long as its peer grant allows the tool.
- **Impact:** small today (subnet calculator only), but the pattern will carry over to new tools.
- **Fix:** apply the same member-local `named-*-policy.json` `machine_permits` check used for changes and devices.
- **Status:** CONFIRMED.

### BDR-10 — MEDIUM — A stale audit sink permanently locks the HA identity system
- **Maps to:** retention; availability of revocation.
- **Where:**
  - `ha/identity.py:82-86, 180, 421, 815-818`: sinks are only ever added.
  - `ha/identity_delivery.py:54`: the sink cursor is keyed by a hash of the endpoint.
- **Scenario:** the SIEM endpoint is changed or becomes unreachable. Once 4096 further events are written, every `_active` call fails with `identity_audit_capacity`. Login, logout and revocation all stop cluster-wide. Unauthenticated failed logins speed this up.
- **Fix:** add an owner-audited "retire sink" action, count capacity only over sinks marked required, and alert when a cursor lags.
- **Status:** CONFIRMED.

### BDR-11 — MEDIUM — HA capacity counters only increase, so a granted peer can exhaust them
- **Maps to:** concurrency/capacity.
- **Where:**
  - `ha/named_records.py:25-27`.
  - `ha/named_external.py:378`: the peer chooses `operation_id`.
  - Same pattern: `ha/operations.py:141-143`, `ha/named_change.py:98-100`, `ha/authority.py:143` (`MAX_DECISIONS`), `ha/admission.py:72-73`.
- **Scenario:** an external group with a grant sends 1024 forwards with fresh UUIDs. Every named peer operation, in both directions, then fails until the cluster is regenerated.
- **Fix:** give each peer its own quota, and decrement or prune once records are terminal and acknowledged.
- **Status:** CONFIRMED.

### BDR-12 — MEDIUM — Border identity, audit and journal tables grow without limit
- **Maps to:** retention.
- **Where:**
  - `identity_event` (`local_accounts.py:27`; every failed login writes a row at `:197`, including unknown users).
  - `recovery_grant`, `identity_sso_link`, `named_approval`.
  - `named_review_data` audit pages and items (`named_review_store.py:93`).
  - `named_read_operation`, `named_read_ack`, `named_change_dispatch`, `named_workflow*`, `protected_operation`.
  - The GAIT repository.
  - The only `DELETE`s found are on sessions, tickets, SSO logout markers, `delegated_task` and the peer-limit tables.
- **Scenario:** unauthenticated login spraying (about 14k rows a day at the HUD's limit) and repeated diagnostics grow SQLite or etcd without bound. In HA this hits the etcd quota.
- **Fix:** set an explicit retention per table (for example 90 days, after witness or sink acknowledgement) and prune terminal journal rows.
- **Status:** CONFIRMED.

### BDR-13 — MEDIUM — Erasing a personal memory leaves the source conversation text and citations (HUD)
- **Maps to:** retention; cross-user memory/knowledge.
- **Where:**
  - `ui/netclaw-visual/src/hud-server/personal-memory.js:138` deletes only the memory row.
  - The source `nc_workspace_item` rows are never deleted (`private-workspace.js`, quota only).
  - Copies remain in `nc_team_knowledge.document` and `nc_workspace_knowledge_use.citation`.
- **Scenario:** a user erases a memory, or it expires after the 30-day default. The same text is still returned by `read` and re-sent as chat history.
- **Fix:** apply the same retention to conversation items, or redact the source span on erase, and cascade erase to citations. Enable `secure_delete`.
- **Status:** CONFIRMED.

### BDR-14 — MEDIUM — Team knowledge has no delete or purge, and one user can fill the shared 1024-entry limit
- **Maps to:** cross-user knowledge; retention.
- **Where:**
  - `team_knowledge.py:39-48`: no delete or retract operation.
  - `team_knowledge.py:270`: capacity of 1024.
  - `team-knowledge.js:297-306` (HUD): content is stored before the Border's `confirm`.
- **Scenario:** a user with `prepare` on the base scope loops preview/confirm and fills 1024 pending entries. Publishing is blocked installation-wide with no admin recovery path. Rejected drafts, which can contain copied personal memory, are kept forever.
- **Fix:**
  - Add an administer-gated purge.
  - Add a pending TTL and a per-author quota.
  - Write cohort content only after a successful `confirm`.
- **Status:** CONFIRMED.

### BDR-15 — MEDIUM — Another user's reviewed recommendation is injected as `role:'user'` into the victim's agent turn (HUD)
- **Maps to:** indirect-tools; cross-user knowledge.
- **Where:** `ui/netclaw-visual/src/hud-server/private-workspace.js:441-450`.
- **Scenario:** author A publishes a finding whose recommendation contains imperative or tool-directing text, and an independent Approver approves it. User B's matching turn then receives it as a user message to an agent running with B's tool authority.
- **Mitigation present:** an independent reviewer, "quoted data" framing, and fresh verification.
- **Fix:** deliver it as a tool-result or system-quoted block marked untrusted, and require explicit user confirmation before any tool call in such a turn.
- **Status:** PLAUSIBLE (depends on the runtime's tool access).

### BDR-16 — MEDIUM — One process-wide password-login limiter lets anyone block all password logins (HUD)
- **Maps to:** endpoint-authz (availability), break-glass.
- **Where:** `ui/netclaw-visual/src/hud-server/protected-operations.js:122-131` (more than 10 attempts per 60 s, globally).
- **Scenario:** 11 unauthenticated requests a minute deny every password login, including owner break-glass.
- **Fix:** limit per username and per source, and keep a separate recovery allowance.
- **Status:** CONFIRMED.

### BDR-17 — MEDIUM — Refused review commands commit their partial writes
- **Maps to:** concurrency (transaction correctness).
- **Where:** `named_review_store.py:89-106` (`local_run`), `:242-262`, `:312-316`. `run_with_audit` returns the `ProtectedError`, and the transaction then commits `tx.writes` and the db changes before raising.
- **Scenario:** no current path in `named_reviews.py` writes state before a check that can fail in a way that matters. But any future work function that does will commit partial state together with the refusal audit.
- **Fix:** on refusal, discard `tx.writes` and roll back to a savepoint, keeping only the audit append.
- **Status:** PLAUSIBLE (latent).

### BDR-18 — MEDIUM — Password scrypt runs while holding the global identity lock
- **Maps to:** concurrency/availability.
- **Where:**
  - `local_accounts.py:173-179`: `verifier()` (scrypt, n=2^15, 32 MiB) runs inside `authority.locked()`, which is `fcntl.LOCK_EX` plus `_thread_lock`.
  - Same at `administer` add/reset and `restore`.
  - `ha/identity.py:639` and `:753` hash before authorization.
- **Scenario:** unauthenticated login attempts serialize every identity operation (session checks, effect authority, review claims) behind roughly 100 ms of scrypt each, starving in-flight executions until they hit `approval_expired`.
- **Fix:** compute the verifier outside the lock (read salt, hash, then lock to compare and update), and authorize before hashing in HA.
- **Status:** CONFIRMED.

### BDR-19 — LOW — Local recovery can write a still-valid custodian factor into the audit log
- **Maps to:** G4 credentials (secret in audit).
- **Where:** `local_accounts.py:539-555`. The `reason` is stored in `identity_event` and forwarded to sinks. HA rejects a reason that contains the factor (`ha/identity.py:727-728`); local mode does not.
- **Scenario:** a custodian pastes the factor into the reason field and the attempt fails. The factor, still valid, is written to the event log and sent to SIEM.
- **Note:** rated LOW because it needs operator error. Under the strict "secret exposure" definition it would be HIGH.
- **Fix:** port the HA check.
- **Status:** CONFIRMED.

### BDR-20 — LOW — Python accepts the bridge's `fresh_until_ms` without checking it against proof issue time
- **Maps to:** SSO lifecycle.
- **Where:** `sso_identity.py:28` bounds `fresh_until_ms` by admission time, not by `proof_issued_at_ms`.
- **Scenario:** the bound is safe only because the HUD caps `validUntil ≤ iat + 5 min`. A bridge caller could otherwise outlive a logout marker by about 5 minutes.
- **Fix:** require `fresh_until_ms ≤ proof_issued_at_ms + FRESH_MS`.
- **Status:** CONFIRMED.

### BDR-21 — LOW — The Entra `iat` adjustment assumes Entra always back-dates tokens (HUD)
- **Maps to:** SSO lifecycle (iat/skew).
- **Where:** `ui/netclaw-visual/src/hud-server/sso-providers.js:20-21, 461` (`issuedAtMs = min(iat + 5 min, now)`).
- **Scenario:** a token that was not back-dated looks up to 5 minutes newer, so it can slip past a logout cutoff.
- **Fix:** derive the adjustment from `nbf` and `iat` together, or from receive time.
- **Status:** PLAUSIBLE.

### BDR-22 — LOW — Automatic SSO provisioning can fill the shared 256-account limit
- **Maps to:** SSO lifecycle.
- **Where:** `local_accounts.py:308-312`, `ha/identity.py:376-384`.
- **Scenario:** members of an allowed tenant fill the limit, which blocks admin-created accounts and new SSO users. Provisioned accounts are never reclaimed.
- **Fix:** give provisioned accounts their own limit and reclaim idle ones.
- **Status:** CONFIRMED.

### BDR-23 — LOW — HA `administer` add and `restore` run scrypt before authorization
- **Maps to:** endpoint-authz.
- **Where:** `ha/identity.py:639, 753`. About 64 MiB of CPU and memory per call, but only reachable with the bridge bearer token.
- **Fix:** authorize first, then hash.
- **Status:** CONFIRMED.

### BDR-24 — LOW — Identity secrets in exports, broad etcd credentials, and a raw old cookie stored by the HUD
- **Maps to:** G4 credentials.
- **Where:**
  - `ha/recovery.py:76-98`: `export_snapshot` includes `identity/*` (scrypt verifiers, session hashes, custodian digests).
  - `ha/factory.py:43`: every Border's etcd credential can write `identity/*` directly.
  - `ui/.../sso-routes.js:109-118`: the raw `oldCookie` is kept in the in-flight row (file mode 0600).
- **Fix:** exclude or encrypt identity in exports, scope etcd roles, and store only a hash of the old cookie.
- **Status:** CONFIRMED.

### BDR-25 — LOW — A user with `prepare` can supersede another author's approved finding
- **Maps to:** cross-user knowledge.
- **Where:** `team_knowledge.py:259-268`. There is no `prior['author'] == who` check. An approver is still needed and the old entry stays attributed.
- **Fix:** require the original author, or `administer`, to supersede (if that is the intended model).
- **Status:** CONFIRMED.

### BDR-26 — LOW — Pending entries from password-login authors never expire
- **Maps to:** retention; SSO lifecycle.
- **Where:** `named_review_store.py:56-66` (`consent_decision`, evaluated with `MAX_REVISION` and no age limit).
- **Fix:** add a `created + TTL` limit to pending entries.
- **Status:** CONFIRMED.

### BDR-27 — LOW — The device SSH target is not bound to the NetBox device that was authorized
- **Maps to:** unauthorized-MCP.
- **Where:**
  - `named_device.py:132-133`: the endpoint is bound to the device only for `netbox-device-summary`.
  - `named_device.py:446-452`: pyATS profile selection by digest.
  - `protected_contract.py:175`: `device_name` is not compared with the authorized device.
- **Scenario:** if the operator's device-reads file maps device-7 to a profile for another host, an authorized user gets `show version` from the unauthorized host.
- **Fix:** include the NetBox device ID in the profile digest, or check `device_name` against the name NetBox resolves, on both the Border and the member.
- **Status:** PLAUSIBLE (depends on operator configuration).

### BDR-28 — LOW — Any reader can flip the shared `stale` flag through `verify`, causing listing churn
- **Maps to:** cross-user knowledge.
- **Where:** `team_knowledge.py:448-451` (write) and `:422` (the resulting `knowledge_listing_changed`).
- **Scenario:** frequent `verify` calls make concurrent `list` calls fail with `knowledge_listing_changed`, a nuisance-level denial of service.
- **Fix:** rate-limit `verify`, and keep the stale state per verification rather than on the shared row.
- **Status:** CONFIRMED.

### BDR-29 — LOW — Information exposure on the R14 bridge in named mode
- **Maps to:** endpoint-authz.
- **Where:**
  - `protected_service.py:193-204, 215-248`: any active session, including `operator` accounts, can read the full member, model and tool catalog and create `protected_operation` rows. Approval is still refused.
  - `protected_service.py:46-55`: `owner.features` requires no session.
- **Fix:** gate the R14 methods on the owner role (see BDR-02), and require a session for `owner.features`.
- **Status:** CONFIRMED.

### BDR-30 — LOW — `Authorizer.admit` may fail to start its transaction on the shared connection
- **Maps to:** concurrency.
- **Where:** `authorization.py:579-597`. It issues `BEGIN IMMEDIATE` on the shared `manager._conn` (default Python sqlite3 isolation, which starts implicit transactions), while other coroutines' uncommitted DML may already have opened a transaction.
- **Scenario:** if another coroutine's DML is still uncommitted, `BEGIN IMMEDIATE` fails with "cannot start a transaction within a transaction". The approved invocation is then refused (fails closed), and it may also commit or roll back another coroutine's work unexpectedly.
- **Fix:** use a dedicated connection with `isolation_level=None` for approval consumption, as `ProtectedStore` does.
- **Status:** PLAUSIBLE.

## Item-by-item conclusions

1. **Authorization on every method.** The R17 `owner.access` and team-knowledge handlers re-authorize per resource, per action, inside the identity transaction. Gaps:
   - The R14 bridge methods have no role or resource policy (BDR-02, BDR-29).
   - The device-key path bypasses named RBAC (BDR-03).
   - The daemon loopback API has no authentication (BDR-01).
   - "Border access never implies admin": holds for R17 (plain operators get nothing without a binding; policy changes need owner role plus manager or delegated `administer`). Violated by the R14 path for local admins and by device-key principals.
2. **Delegation.** The Border-signed assertion carries subject, member, tool, arguments digest, resources, policy revision and expiry. The member claims back to the Border, which re-checks the initiating session's current decision, revision and expiry, and the claim is single-use.
   - Changes and devices are additionally checked against a member-local machine policy. Subnet diagnostics are not (BDR-09).
   - A peer grant cannot stand in for the user: both are required.
   - External peers act only as an HMAC pairwise alias under the peer grant, never as a local user.
3. **Approvals.** Strong separation (subject, person, attestor, cross-checked). Self-approval is refused. Expiry is enforced at decide, claim and send. Claims are single-use (`approved→claimed` in a serialized transaction). Plan and digest are bound exactly. Requester and reviewer grants are re-checked at claim and send. Audit receipts are required before the effect.
   - Double-consume is prevented by flock plus `BEGIN IMMEDIATE`, and in HA by etcd compare-and-swap including the `leader` key, which fences a stale leader.
   - Gaps: sock-puppet attestation (BDR-07); the R14 and device approval paths have no separation (BDR-02, BDR-03); latent partial-commit-on-refusal (BDR-17).
4. **Indirect tool access.** Workflows are bound to declared children and re-check `diagnose` per child. The device command is fixed to `show version`. Knowledge search needs `read` plus publication.
   - Gaps: the loopback API (BDR-01), recommendation injection (BDR-15), SSH target binding (BDR-27).
5. **Cross-user memory and knowledge.** Per-subject memory tables. Pending content is visible only to qualified reviewers. Editing is author-only.
   - Gaps: supersede by non-author (BDR-25), no purge or capacity abuse (BDR-14), erase does not cascade (BDR-13).
6. **Credentials and tokens.** No OIDC access, refresh or ID tokens are persisted. Only hashes of cookies, tickets and grants are stored; passwords use scrypt; private files are 0600 and directories 0700 with `O_NOFOLLOW`. Audit records carry subjects and digests.
   - Gaps: integration secrets on the Border (BDR-05), the recovery factor in the audit log (BDR-19), exports and etcd breadth (BDR-24).
7. **SSO lifecycle.** Linking uses issuer plus subject, never email. The ID token is checked in the HUD: nonce, audience/`azp`, issuer, `tid`, `at_hash`, max age 5 min (Entra 10). Entra Graph overage is resolved; Google requires `email_verified` plus `hd`; GitHub requires active org/team membership. Sessions are capped at `min(absolute, fresh_until ≤ 5 min)`, so group or IdP removal takes effect within about 5 minutes on refresh. Revocation in HA goes through the compare-and-swap identity store. Logout markers are de-duplicated by `jti`.
   - Gaps: password login on linked accounts (BDR-04), delegated grants persist (BDR-08), Python trusts the HUD's freshness value (BDR-20), Entra `iat` adjustment (BDR-21), JIT capacity (BDR-22).
8. **Retention and deletion.** Personal memory defaults to 30 days and is purged every 60 s together with its vector.
   - Gaps: source conversations and citations are kept (BDR-13); team knowledge cannot be purged (BDR-14); identity, audit and journal tables are unbounded (BDR-12); HA counters only increase (BDR-11); a stale sink locks HA identity (BDR-10).
9. **Concurrency.** Correct for grants, approvals and identity events in both standalone and HA mode.
   - Gaps: the lock is held during scrypt (BDR-18); the shared-connection `BEGIN IMMEDIATE` in the legacy Authorizer (BDR-30); latent partial commit (BDR-17).
10. **Security-review pass over the Python in the five diffs.** No `shell=True`, `eval`, `pickle`, unsafe YAML or SQL built from user input. f-string SQL appears only in `manager.py` and uses constant identifiers. TLS uses explicit `cadata` with no verification bypass. Temporary paths are created with `O_EXCL|O_NOFOLLOW` and mode 0600. Findings from this pass are folded in above.

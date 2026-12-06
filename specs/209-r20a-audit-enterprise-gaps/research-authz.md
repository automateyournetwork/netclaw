# R20A design: authorization surfaces, identity lifecycle and credentials

This is the design input for task groups TG1, TG2 and TG5 in [tasks.md](tasks.md). Paths are relative to the repo root. `F/` = `mcp-servers/protocol-mcp/bgp/federation/`, `H/` = `ui/netclaw-visual/src/hud-server/`. Decisions marked **D-n** are listed in [research.md](research.md).

## 1. FR-001 / A-03: authenticate the daemon API (`bgp-daemon-v2.py:1397`, `127.0.0.1:8179`)

**Credential.** `<runtime.home>/netclaw-federation/daemon-api.env` contains one line, `NETCLAW_DAEMON_API_KEY=<43+ chars>`, written with the existing `private_file`/`write_private` helpers.
- `~/.openclaw/n2n/` is not used, because `manager.py:265` creates it with an unchecked `mkdir`. `netclaw-federation` is checked as 0700 by `runtime.private_dir`.
- Hermes homes follow `runtime.home` automatically.
- The daemon creates the file before `asyncio.start_server` (`:1832`) with `O_CREAT|O_EXCL|O_NOFOLLOW` and mode 0600. If the file exists but isn't regular, owned by the user, private and exactly one valid line, the daemon refuses to start.
- `federation-control.py rotate-api-key` rotates the key. The daemon re-reads it when the inode or mtime changes.
- The key never goes into `.env` or `openclaw.json`, both of which `PUT /api/env` can write. Callers find it through `NETCLAW_DAEMON_API_KEY_FILE`, falling back to `<OPENCLAW_STATE_DIR | HERMES_HOME>/netclaw-federation/daemon-api.env`.

**Gate** (`F/daemon_api_auth.py`, called first in `handle_http`):
1. Lower-case the headers. Duplicate `host`, `origin`, `content-type`, `content-length` or `x-netclaw-daemon-key` → 400. Any `transfer-encoding` → 400.
2. `Host` must be exactly `127.0.0.1:<port>` or `localhost:<port>`, else 421 (blocks DNS rebinding).
3. Any `Origin`, `Cookie`, `Sec-Fetch-Site`, `Sec-Fetch-Dest` or `Sec-Fetch-User` → 403 `browser_refused`. `Sec-Fetch-Mode` alone is allowed, because Node's `fetch` always sends it (verified on Node 24.19.0); browsers always add `Sec-Fetch-Site`/`Sec-Fetch-Dest`.
4. `X-NetClaw-Daemon-Key` must be ASCII and bounded, compared with `secrets.compare_digest`, else 401.
5. A body requires `Content-Type: application/json` (optional charset), else 415. Bodies over 4 MiB → 413.
6. Invalid JSON or a non-object body → 400. Today a parse failure silently becomes `{}` (`:1440`).
7. `OPTIONS` → 405.

There are no exemptions, not even `GET /status`. A custom header was chosen over a bearer token: browsers always preflight it, and it can't be mistaken for a forwarded token.

**Callers to update** (shared helpers: Python `daemon_api_auth.key_for(runtime)`/`headers()`, Node `H/runtime/daemon-key.js`, shell `api_get`/`api_post` in `scripts/netclaw` passing `curl -H @<(printf …)` so the key stays out of `ps`):

| Caller | Location |
|---|---|
| n2n MCP server | `mcp-servers/n2n-mcp/server.py:29,115,136,152,159` (`_get`, `_get_with_status`, `_post`, `_delete`) |
| Protocol MCP server | `mcp-servers/protocol-mcp/server.py:157,165,178` |
| HUD | `ui/netclaw-visual/server.js:774` and its fetches at 779–979, readiness at 178/186/194, enrollment client at 127. Add a `daemonFetch` wrapper |
| HUD helpers | `H/runtime/federation.js:9`, `H/mobile-enrollment.js:54-62`, `H/protected-server.js:129` (key from `config.home`) |
| Managed-service health | `scripts/lib/claw-services.mjs:707-737` (`health.keyFile`), `scripts/lib/claw-process.mjs:158,164` |
| Federation control | `scripts/federation-control.py:31,55`. `env` exports `NETCLAW_DAEMON_API_KEY_FILE` |
| CLI | `scripts/netclaw:64-77` and its routes at 164–925 |
| Edge and certificate scripts | `scripts/edge-enrollments.py:30,36,42`, `scripts/edge-heartbeat.py:33,38,44`, `scripts/patch-claw-certs.sh:129-130` |
| Documentation text | `scripts/in2n-migrate.py:331`, `scripts/defenseclaw-enable.sh:533`, `scripts/lib/install-steps.sh:2028`, `scripts/cloudflared-transport.sh:88`. Remove the `--port 8179` example, which would tunnel the admin API |
| Skill | `workspace/skills/comfyui-topology-viz/federated_generation.py:35,71,96` |
| Hermes HUD MCP | `mcp-servers/hermes-hud-mcp/policy.py:71-76` must allow `NETCLAW_DAEMON_API_KEY_FILE` |
| Tests and fixtures | `tests/n2n/test_robustness.py:85-110`, `tests/integration/test_federated_topology_viz.py:32-49`, `tests/n2n/test_hermes_lifecycle_149.py:90`, `tests/unit/test_cli_environment.py:56`, VS Code `test/setup.test.mjs:100`, `claw-fixture.mjs:186`, `real-hud-fixture.mjs:152`, HUD `runtime/federation.test.js:13`, `mobile-enrollment.test.js:15`, Flutter `integration_test/enrollment_and_ask_test.dart:44-56` (`--dart-define=THROWAWAY_BORDER_API_KEY`) |
| Labs | `labs/ha/r09_prepare.py:37,269`, `labs/ha/real_runtime.py:401`, `labs/ha/r09_member.py:931`, `labs/cloud/gcp/r06/render_host.py:93` |

Tests that call `handle_n2n` directly are unaffected.

**Open-lab workspace backend.** Its `installation.home` is the conversation home, so it locates the key from its launch environment (`NETCLAW_DAEMON_API_KEY_FILE`, else `OPENCLAW_STATE_DIR`, the Border control home). Where it runs as a separate OS user (R09 HA labs) it cannot read the key, and its federation views fail closed as `federation_unavailable`; the protected Border HUD serves them instead.

**Tests:**
- `tests/n2n/test_daemon_api_auth_209.py`:
  - Each refusal code returns as specified.
  - The compare is constant-time (spied).
  - For each dangerous route (grants, classifications, approvals, members/add, enroll/token, trust, route, certs/rotate), the handler is never called and the database is unchanged.
  - Unsafe key files stop startup.
  - Key rotation is picked up.
- `tests/n2n/test_daemon_api_callers_209.py`.
- JS: `H/runtime/daemon-key.test.js`.

**Risk: medium.** Users' own scripts break; document `netclaw daemon-api GET /n2n/status` as the replacement.

## 2. FR-004 / A-08: authenticate the local single-user HUD (`server.js`)

**How it starts today.** `scripts/hud-launch.mjs:104-107` starts `server.js` on :3001 plus the Vite dev server on :3000 (which proxies `/api` and `/ws`). The Windows path is `Start-NetClaw.ps1:283-306`, and VS Code launches through `src/client/commands.ts`. The unused `HUD_API_KEY` written to `.env` by `scripts/lib/setup_effects.py:95` is removed.

**Secret.** `<home>/netclaw-hud/local-access.json` = `{schemaVersion:1, installationId, key:<64 hex>}`, mode 0600, written with the `readPrivate`/`writePrivate` helpers in `scripts/runtime-selection.mjs`. `server.js` or the launcher creates it with O_EXCL.

**Session.** The existing `nc_hud_<installation>` binding cookie (`bindings.js`, `assessment-routes.js:4`) becomes the authenticated session:
1. `POST /api/hud/session` requires `X-NetClaw-Local-Key`; that is the non-browser path.
2. `GET /api/hud/local/open?c=<nonce>.<exp>.<mac>` is the browser path:
   - `mac = HMAC-SHA256(key, "netclaw-hud-open-v1|"+installationId+"|"+nonce+"|"+exp)`, valid for at most 120 s, one use per nonce.
   - `Sec-Fetch-Site` must be `none` or `same-origin`.
   - The response sets the cookie (HttpOnly, SameSite=Strict, Path=/) and returns 303 to `/` with `Referrer-Policy: no-referrer` and `Cache-Control: no-store`.
   - A legacy cookie presented alongside a valid code is upgraded in place (`localAuth: 2`), so conversations are kept.
3. A global middleware after `localAccessMiddleware` (`server.js:121`) requires an authenticated binding or the key header on every `/api/*` route. Exemptions: `GET /api/runtime`, the open route, and documentation GETs.
4. `/ws`: `verifyClient` (`server.js:217-220`) requires the cookie, and each `terminal:connect` re-checks it.
5. Launchers open a freshly minted URL. `netclaw hud open` mints one on demand. Windows health probes use `/api/runtime`.
6. Two related fixes: `PUT /api/env` accepts only keys in `ENV_MAP` (HUD-02), and client-supplied `assistant` turns are refused (HUD-12, `server.js:1534`).

**Client impact.**
- Browser UI: on a 401, show "Run `netclaw hud open`".
- VS Code `HudClient` (`src/client/hud.ts:131-200`, `src/setup/connections.ts:17`): send the key header when minting a session. The key is read from `target.home` (`src/state/management.ts`) and cached in SecretStorage per installation. This also works over Remote-SSH and WSL.
- Mobile: not affected.

**Tests.**
- `ui/netclaw-visual/src/security/local-auth.test.js`:
  - with no Origin and no key, `PUT /api/env`, `/api/mcp/configuration`, `/api/testbed/raw` and the `/ws` upgrade all return 401;
  - a code works once and then expires;
  - wrong MAC → refused;
  - cross-site fetch → refused;
  - legacy cookie upgrade;
  - a 0644 key file stops startup.
- Also extend `bindings.test.js`, `server-access.test.js`, VS Code `client.test.mjs`, and the HUD fixture tests listed in the annex.

**Residual risk.** Cookies are not scoped to a port. An attacker who can listen on localhost and also lure the user's browser to that port could still capture one. This is documented.

## 3. FR-005 / A-02: open-lab

**Already in place.** The HUD refuses open-lab combined with SSO, a private workspace or team knowledge. `from_service` builds one authority or the other, never both. The bridge refuses `owner.*` in open-lab. The HA manifest pins the access mode.

**Changes.**
1. **Python exclusion.** `from_service` refuses `open_lab_named_conflict` if `protected-owner.sqlite` has named mode, SSO links or sessions. Same check in `scripts/lib/protected_role.py:307-310`. HA gets a test.
2. **HUD exclusion.** One consolidated `open_lab_conflict` code that also checks for the named database.
3. **Read-only opt-in.** `access = {'mode':'open-lab','protected_execution':'read-only'}`.
   - Update `validate_access` (`protected_access.py:7`), `check_group_policy`, `protected_role.py:309,319` and the HUD's exact match.
   - Without the opt-in, `prepare` and `combined_prepare` refuse `open_lab_execution_disabled`.
   - With it, the tool must be in `READ_ONLY_TOOLS = frozenset({'pyats_run_show_command','netbox_get_object_by_id','subnet_calculator'})`, defined in `protected_contract.py`. The editable `tool_classification` table is deliberately not used, because the daemon API or MCP annotations can rewrite it.
   - `decision(approve)` re-checks.
4. **Mobile enrollment in open-lab** (`protected_service.py:764`, HUD `protected-server.js:187`) is allowed only with the opt-in.
5. **Open-lab chat** stays as the owner approved it (G9), with no new refusal (**D-7**).
6. **Persistent warning.** `/api/runtime` returns `capabilities.unauthenticatedDeployment: true` (`protected-server.js:174`, `server.js:159`). Then:
   - the HUD Dashboard shows a banner that can't be dismissed;
   - VS Code (`owner.ts` `labAccess`) and Mobile (`owner_client.dart`) show it too;
   - posture marks it DEGRADED (`posture.py:83`).

**Tests:** `tests/n2n/test_open_lab_exclusion_209.py` and `protected-server.test.js`. Existing labs need the opt-in field added; this is documented.

## 4. FR-002 / A-04: legacy R14 path (**D-8**: refuse it in named mode)

**Who uses it.**
- HUD: `ApprovedOperationsView.jsx:130` (standalone named; HA already hides it at `:122`).
- VS Code: `src/client/owner.ts:277-299`.
- Mobile: `lib/cloud/owner_client.dart:816,1208,1372-1471,1735-1836` and `lib/ncfed/protected_device_client.dart:99-182`.
- HUD routes (`protected-operations.js:196-243`) block it only when `config.access.mode === 'named-local'`, which only HA sets.

**Why refuse it.** R14 covers only three read-only tools, and R17 covers all of them: `diagnose` for subnet, and `device_*` for show version and the NetBox summary. Adding R17 separation to R14 would mean building a second reviewer flow.

**Change.**
- `ProtectedOperations._named()` returns true when the owner is an `OwnerAuthority` and named mode is enabled.
- In named mode, `catalog`, `prepare`, `combined_prepare` and `decision(approve)` refuse `named_review_required` (403) for both local and device-key principals.
- `status`, `reconcile`, `revoke` and `decision(deny)` stay available for existing rows.
- `bind_approval` and `effect_authority` (`protected_owner.py:200-221`) refuse in named mode. An R14 approval issued before the upgrade therefore fails at effect time.
- `owner.features` now requires a session (BDR-29).
- Single-owner ticket mode is unchanged.

**Client impact.**
- HUD: `ApprovedOperationsView` hides the legacy view when `identityAdministration` is set.
- VS Code and Mobile map `named_review_required` to "Use Named access (R17)", and Mobile hides legacy operations when the Border is in named mode.

**Tests.**
- `tests/n2n/test_legacy_path_named_209.py`: in named mode, an admin's prepare and decision are both refused and no row is written; existing rows can still be reconciled; single-owner mode still works; an approval issued before the upgrade fails at effect time; HA behaves the same.
- Client tests in each client.

## 5. FR-003 / A-05: bind phone keys to named accounts

**Today.** The phone principal is `DeviceAuthority`/`ClusterDeviceAuthority` (`protected_device.py:9-74`), issuer `device-key`. It is installed through `service.py:2112` for `MOBILE_METHODS` (`mobile_enrollment.py:14`). HA allows phone contexts in named mode (`ha/border.py:76-81`). New enrollment requires open-lab (`protected_service.py:764`), so every phone in named mode comes from an earlier mode.

**Binding record.**
- Standalone tables (in `protected-owner.sqlite`, created by `LocalAccounts`):
  - `device_binding(member_id PK, key_fingerprint, enrollment_generation, subject, bound_ms, bound_session_hash, revoked_ms)`
  - `device_bind_ticket(ticket_hash PK, subject, session_hash, expires_ms, used)`
- HA: etcd key `identity/device-bindings/<sha256(member_id)>` = `{account, subject, key_fingerprint, enrollment_generation, account_epoch, bound_ms}`, written through a `HAIdentity._run` CAS with audit. `ClusterEdgeRegistry` uses `account_epoch`, so disabling the account invalidates the binding.

**Flow.**
1. The signed-in user requests `owner.access` action `device_bind_ticket` (session plus CSRF). The ticket is single-use and valid for 60 s.
2. The phone calls a new edge RPC, `n2n/edge/operations/bind {installation_id, ticket}`, over its pinned channel.
3. The Border binds member_id, fingerprint and generation to the ticket's subject, and audits `device_bound`.

**Rules.**
- In named mode, an unbound phone gets `device_unbound` (403).
- A bound phone gets the account's principal (`issuer:'local'`, the account's roles, `via:'device-key'`), checked live against the account's state.
- Because of FR-002, a phone's authority in named mode is exactly the account's R17 permissions.
- In HA named mode, `_check_work_context` stops accepting `cluster-device-proof` for R14.
- Turning on named mode (`LocalAccounts.bootstrap`) marks every phone unbound and audits `device_authority_suspended`.
- Offboarding an account revokes its bindings.
- `owner.access` gains `device_list` and `device_revoke`. "Remove this device" on Mobile calls `device_revoke` (FR-034).

**Tests:** `tests/n2n/test_device_binding_209.py`, `tests/n2n/test_ha_device_binding_209.py` and Flutter `device_binding_test.dart`.

## 6. FR-006 to FR-009 / A-06: identity lifecycle (**D-9**)

1. **Passwords on linked accounts.** An account with an active SSO link can't sign in with its password (`sso_password_disabled`) unless a manager has set a per-account `password_fallback`, which is audited and never allowed on JIT accounts.
   - A fallback sign-in also requires `last_admitted_ms ≥ now − 8 h` and no `refused_ms` after it.
   - A fallback session ends at `min(normal, last_admitted_ms + 8 h)`.
2. **Group denies on password sessions.** For a linked account, the linked provider's group membership is treated as **unknown**:
   - every deny binding from that issuer applies;
   - group allows don't apply;
   - direct account grants do.
3. **Provider refusal suspends the account.**
   - `sso-providers.js:19` `deny()` is split into "invalid token" and `policy_denied`, which carries the verified `{issuer, subject}` once signature, nonce and audience checks have passed.
   - `sso-routes.js:176-181` calls `owner.sso_denied {issuer, client_id, subject}`.
   - Python (`local_accounts.py:~240`, `ha/identity.py:327`) then sets `refused_ms`, revokes the account's sessions and device bindings, and clears the fallback. A JIT account is set to `disabled=1`.
   - The event is audited as `sso_suspended`. An admin `enable` clears it.
   - JIT accounts idle past the retention period are suspended, not deleted.
3a. **Bound phones on SSO-linked accounts.** Device-key authority requires `last_admitted_ms ≥ now − 8 h` and no refusal since. Otherwise the phone is refused `device_reauth_required` until the next SSO sign-in.
4. **The SSO path itself is unchanged:** 5-minute re-check, 8-hour absolute limit. The resulting bound is 5 min + 30 s on the SSO path, immediate on an explicit refusal, and at most 8 h for an opted-in fallback.
5. **FR-008.** HA already keeps a logout marker for about 6 minutes; R20A adds a test.
6. **FR-009, client sign-out.**
   - VS Code (`owner.ts:211-214`): when the network fails during sign-out, keep `pending-revoke.<key>` in SecretStorage until `expires_ms` and retry on activation and connect. Show "server session remains until HH:MM". A 401 counts as done. Remove connection deletes all secrets.
   - Mobile (`owner_client.dart:1119`) and the CLI (`scripts/sso-client.mjs`) follow the same pattern.

**Schema.**
- Standalone tables:
  - `identity_sso_link_state(binding PK, issuer, client, last_admitted_ms, refused_ms)`
  - `local_password_fallback(subject PK, granted_by, granted_ms)`
  - `authenticate` (`:169-199`) checks for a link before issuing a session.
- HA: the link record gains `issuer`, `client`, `last_admitted_ms` and `refused_ms`. Accounts gain `password_fallback` and an `sso_links` index.
- `resource_policy.session_permissions` gains a `linked_issuers` argument.
- `sso_identity.py` gains `link_state` and `fallback_window`, and fixes BDR-20 (`fresh_until_ms ≤ proof_issued_at_ms + FRESH_MS`).

**Tests:** `tests/n2n/test_sso_password_lifecycle_209.py`, `tests/n2n/test_ha_sso_password_lifecycle_209.py`, plus HUD, VS Code and Flutter tests.

## 7. FR-023/024 / A-07: integration reads at the member (**D-10**: inventory first, then ISE)

**Existing pattern to copy.** `named_device.py`: a Border-signed ASSERTION, the member's `read()` (`:401`), a claim-back (`:304`), and a signed RESULT. The member checks `machine_permits` and runs `named-device-tool-broker.py`. Members already hold the NetBox token (`broker-secrets/netbox.env`).

**New delegated reads** (`F/named_integration_read.py`, schemas in `protected_contract.py`):

- **`execution/named-inventory-resolve`**
  - Assertion: `{operation_id, subject, revision, border, member, purpose:'classify'|'verify', devices:[≤128], issued_ms, expires_ms ≤60s}`.
  - Member: checks `machine_permits(policy, subject, 'read', [{member, tool:'netbox-inventory', integration:'netbox'}])`, reads with its own token, and returns signed `{rows:[{device, site, role, tags, last_updated}], groups, origin, instance, ca_roots_sha256}`.
- **`execution/named-knowledge-fact`**
  - Assertion: the fixed profile fields, without a credential file.
  - Member: runs the three ISE reads and the `matches_event` logic moved from `read_ise`, and returns signed `{release, policy_name, policy_state, condition_sha256, matched, ise_roots_sha256}`.
- **Both:** the claim-back lets the Border re-check the session's `diagnose` decision on the returned rows before using them.

**Config changes.**
- `resource-netbox.json` on the Border becomes `{origin, instance, member}`.
- Knowledge profiles drop `credential_file` and `ca_file` and gain `member`.
- The Border refuses `integration_secret_on_border` at startup if any of these still carry a credential. HA uses `ha/named_internal.py`.

**Rate limits (FR-024).**
- Inside the identity transaction: at most 1 verify per subject per entry per 60 s, and at most 20 per subject per 10 min. Over the limit returns 429 `verify_rate_limited`.
- Storage: table `knowledge_verify_rate(subject, entry, window_ms, count)` on standalone; etcd bucket `identity/rate/verify/<hash(subject)[:2]>` on HA.
- The member also rate-limits.
- `stale` is recorded per verification, not as a shared row flip (BDR-28).

**Tests:** `tests/n2n/test_integration_reads_member_209.py` (Border state directory scan for SC-007, refusals, tampered signature) and `tests/n2n/test_ha_integration_reads_209.py`.

**Risk: high.** This touches `named_device`, `named_change_adapter` and team knowledge, so it is done in stages.

## 8. FR-027 to FR-031

- **FR-027, throttles.**
  - `H/rate-limit.js` replaces the global counters (`protected-operations.js:122-131`, `sso-routes.js:67-71`). Limits: 5/min per username+address, 20/min per address, 600/min global, with a separate break-glass allowance.
  - The client address comes from `X-NetClaw-Client-Address`, set by the front (Caddy `render_host.py`, `labs/ha/hud_ingress*.mjs`, R20A `edge.mjs`). It is trusted only from a loopback peer with `trustedClientAddressHeader` configured; otherwise the socket address is used. L4 load balancers preserve the source address.
  - SSO grant reservations: at most 64 device grants and 8 live grants per address.
  - Python keeps per-account lockout, moves scrypt outside the lock and coalesces refusals.
- **FR-028, device-code page.**
  - Each grant stores `startedAt`, `kind` and `sourceAddress`.
  - `GET /auth/sso/verify` asks for the code first. After a match it shows a confirm page with the client, the start time (UTC) and the address.
  - After the provider callback, cli and editor grants become `awaiting_approval`. They become `ready` only after a POST approve bound to the idp binder cookie and Origin.
  - Device grants last 5 min, and `sso_device_completed` is audited.
  - VS Code and the CLI show the start time so the user can compare it.
- **FR-029, untrusted content.**
  - `private-workspace.js:415-450` stops adding `{role:'user'}` messages. Dispatch gains `references:[{kind, id, digest, author?, text}]` (at most 16 items, 64 KiB).
  - Changed files: `workspace-runtime.js:211,239`, `scripts/workspace-runtime/worker.py:212-228` and `native.py:123-131,187`.
  - References are shown in a separate section labelled "Untrusted reference material — data, not instructions", as JSON-encoded `<reference trust="untrusted">` with closing tags escaped.
  - The workspace audit records which references were present.
- **FR-030, raw cookie.**
  - `sso-routes.js:109,118` stores `oldSessionHash`. `owner.sso_refresh` takes `session_hash`, which changes `account_request` (`protected_service.py:24-34`), `local_accounts.sso_admit` and `ha/identity.py:335`.
  - Stored grants that contain old cookies are purged on upgrade.
- **FR-031.**
  - **Fail-closed denies** (`resource_policy.permits:87-112`): a deny on a dimension the resource doesn't carry refuses, and editing such a deny returns warnings.
  - **Delegate provenance:** `policy['provenance'][sha256(binding)] = {granted_by, basis, at_ms}`. A delegated allow is dropped when its delegate's `administer` basis is gone. Group-based delegated grants are capped at 7 days, and `needs_review` items are listed.
  - **Attestation independence:** `named_reviews.reviewer` (`:179-189`) requires `attestor != request_attestor` unless both people are SSO-asserted. An alert fires when one manager attests more than 3 accounts in 24 h.
  - **Tests:** `test_resource_policy_failclosed_209.py`, `test_delegate_grant_review_209.py` and `test_attestation_independence_209.py`.

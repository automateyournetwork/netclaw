# R20A client audit: VS Code extension 1.6.2, NetClaw Mobile 1.0.4, SSO CLI

Scope: `extensions/netclaw-vscode/src/**`, `mobile/netclaw-mobile/lib/**`, `ios/Runner/*.swift`, `android/app/src/main/AndroidManifest.xml`, `scripts/sso-client.mjs`, `scripts/lib/sso-device.mjs` (plus `scripts/lib/sso-session-store.py`, which the CLI runs, and `ui/netclaw-visual/src/shared/access-review.js`, which the extension uses). Branch HEAD = origin/main = fd4f42e7. Method: read the code only; no changes made, no network calls. Static checks: `tsc --noEmit` (extension) exit 0. `flutter analyze --no-pub lib` reports no issues.

## Summary

| Severity | Count |
|---|---|
| CRITICAL | 0 |
| HIGH | 0 |
| MEDIUM | 6 |
| LOW | 15 |

Areas I checked and found clean (positive findings):

- **TLS.** Neither client bypasses TLS. The code has no `rejectUnauthorized:false`, `NODE_TLS_REJECT_UNAUTHORIZED` or `badCertificateCallback`. iOS has no `NSAllowsArbitraryLoads` and Android has no `usesCleartextTraffic`. Cloud origins must be canonical `https://` (`owner.ts:26-32`, `sso-client.mjs:39`, `HttpsOwnerTransport` `owner_client.dart:316`). Edge sockets are always `wss://` (`enrollment_qr_payload.dart:19-20`). Redirects fail closed everywhere (`redirect:"error"`, `followRedirects=false`). Plain `http://` is accepted only for the loopback local HUD (`hud.ts:33-42`). Trust beyond WebPKI is a pinned cluster anchor that the user confirms (`extension.ts:224`) or a pinned edge key. There is no SPKI pinning of the TLS leaf.
- **Session storage.** VS Code keeps cloud and local sessions only in `SecretStorage` (`connect.ts:58-60,87-103`). `globalState`/`workspaceState` hold only non-secret references: the mobile enrollment state is a nonce (`client/mobile.ts:41`), plus operation references. Mobile keeps the cloud cookie in `flutter_secure_storage` (`owner_client.dart:144-155`). CSRF tokens, tickets and reviews stay in memory. The edge private key is non-exportable in the Secure Enclave or AndroidKeyStore (`EdgeIdentityPlugin.swift:86-108`, `MainActivity.kt:95-130`). The enrollment file holds no token (`enrollment_store.dart:11`).
- **Tokens outside storage.** I found no token or cookie in logs, URLs, deep links or notification payloads. Error paths drop server text on purpose (`owner.ts:375-376`, `sso-client.mjs:159-163`). Approval deep links carry no authority (`SceneDelegate.swift:8-25`, `device_deep_link.dart:40-55`).
- **Cookie checks.** Every client validates `__Host-` name, Secure, HttpOnly, Path=/, SameSite=Strict and no Domain (`owner.ts:357-366`, `sso-client.mjs:84-91`, `owner_client.dart:1022-1036`).
- **Webviews.** All webviews use a strict CSP with nonces and escape interpolated values (`team-knowledge.ts:17-24,146`, `personal-memory.ts:180`, `webview/panel.ts:39`).
- **G4 holds.** Neither client stores, reads or forwards member integration credentials to a cloud Border. The only secret inputs are local-install settings, sent write-only to the loopback HUD (`views/settings.ts:110-160`; never read back) and setup-wizard secrets held in memory for one plan hash (`setup-wizard.ts:103-121`). The remote-HUD allowlist (`client/remote-hud.ts:18-32`) has no route for settings or secrets. Mobile has no integration-credential inputs.

## Findings

### CLI-01 MEDIUM: VS Code deletes the saved cloud session on any transient error (CONFIRMED)
- File: `extensions/netclaw-vscode/src/client/owner.ts:174-180` (and `:276`, `connection/connect.ts:77-78`)
- Failure scenario: `inspectSession()` calls `forget()` in its catch block for any failure, including a timeout, a 5xx or a dropped socket on `GET /api/hud/owner/session`. `forget()` deletes the `SecretStorage` cookie (`saveCookie("")`). `inspectAccess()` runs before every catalog, status, decision or reconcile call, so one network blip during an operation logs the user out. `Connection.connect` catches only 401, but the secret is already gone by then. Mobile does the opposite and keeps the cookie on transport errors (`owner_client.dart:966-971`), so the two clients behave differently when reconnecting.
- Fix: call `forget()` only on 401 or `installation_changed` (as `request()` already does at `:344`). Rethrow other errors with the cookie kept.

### CLI-02 MEDIUM: Any web page or app can trigger an agent request from the enrolled phone, with no confirmation (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/ncfed/device_deep_link.dart:163-193`, `android/app/src/main/AndroidManifest.xml` (intent filter for `netclaw` with BROWSABLE), `ios/Runner/SceneDelegate.swift:11-13` (non-approval `netclaw://` URLs pass through)
- Failure scenario: a hostile web page, QR code or other app opens `netclaw://device/core-sw1`. The listener immediately calls `askClient.ask("What is the current status of device core-sw1?")` as the enrolled device's principal. This works on cold start too (`getInitialLink`). The device ID is filtered to `[A-Za-z0-9_.:-]` so prompt injection is limited, but the request still runs an agent turn, which can mean tool calls against production devices and model spend. An attacker can repeat it and choose which device to probe. The QR scan screen (`device_scan_screen.dart:33`) has the same auto-submit.
- Fix: show the request and require a tap ("Ask Border about core-sw1?") before calling `ask()` for OS-delivered links. Keep auto-submit only for in-app QR scans, if at all. Rate-limit.

### CLI-03 MEDIUM: Edge approvals are reported to the Border as "biometric" even when the device passcode was used (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/ncfed/approval_confirmation.dart:30-31`, `approval_client.dart:80-88`
- Failure scenario: `LocalAuthentication().authenticate(localizedReason:)` uses the plugin default `biometricOnly: false`, so the device passcode satisfies it. The client still omits `confirmation_method`, and the Border records `resolved_via="biometric"`. A shoulder-surfed passcode therefore produces an audit trail that says "biometric". The decision also sends only `approvalId + action`, not a digest of what was shown (`approval_client.dart:84-88`), so the approval is not tied to the exact review the user saw. Resource-access decisions on the same phone do set `biometricOnly: true` (`resource_access_panel.dart:121-125`), so the app is inconsistent. In any case the server cannot verify a client-asserted method; it is a UI-only assurance.
- Fix: pass `biometricOnly: true` for "biometric", or report `confirmation_method:"device_owner"` when the fallback is allowed. Bind resolve to the pushed approval's digest. Document on the server that `resolved_via` is client-asserted.

### CLI-04 MEDIUM: "Remove this device" only works locally and leaves data and sessions behind (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/main.dart:1153-1161`
- Failure scenario: removal only deletes `ncfed_enrollment.json`. The Border keeps the member enrolled with its pinned key. The Secure Enclave or Keystore key stays on the device. `ConversationStore`, `MessageFeedStore`, the widget and App Group values and the cloud owner cookies in secure storage (`netclaw.cloud.v1.*`) all stay. If the phone is handed over, or re-enrolled to another Border or user, the previous user's chat history and feed are still there. Cloud sessions stay valid until they expire. This is the mobile "logout" journey, and it is incomplete.
- Fix: when reachable, send an unenroll or revoke RPC to the Border (best effort). Delete the identity key so the next enrollment gets a fresh key. Clear conversation, feed, widget and app-group stores and all `netclaw.cloud.v1.*` session keys. Show a server-side revocation reminder if the Border was unreachable.

### CLI-05 MEDIUM: Device-code phishing is possible in the editor and CLI SSO (PLAUSIBLE; the mitigation is server-side)
- File: `scripts/lib/sso-device.mjs:15-45`, `extensions/netclaw-vscode/src/client/owner.ts:199-210`, `scripts/sso-client.mjs:129-130`
- Failure scenario: the device flow is well formed: S256 PKCE verifier, the verification URI must be the same Border origin with no query or fragment, polling honours `slow_down`. But the initiator holds both the device code and the verifier. Anyone who can reach the Border can start `/api/hud/sso/device` with `client:"cli"`, then send a victim the genuine Border URL and user code ("re-verify your NetClaw access"). If the victim signs in, the attacker's poll receives a named session. PKCE does not help because the attacker is the initiator.
- Fix (server, with client copy): the verification page should show the requesting client type, source IP or geo, time, and a clear "only continue if you started this" warning. Use short lifetimes and an approval click after IdP sign-in. Consider removing the device flow for `editor` in favour of a loopback-redirect PKCE flow (RFC 8252), which VS Code can do through `vscode.env.asExternalUri`.

### CLI-06 MEDIUM: Mobile approvals are inconsistently gated: protected owner operations and team-knowledge decisions skip the biometric check (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/screens/cloud_owner_screen.dart` (approve/deny path has no `LocalAuthentication`), `lib/screens/team_knowledge_panel.dart:297-315` (`knowledge_decide`)
- Failure scenario: edge approvals and resource-access decisions require a biometric prompt. Approving a protected cloud member operation and approving publication of team knowledge need only an unlocked app (app lock is optional and has a grace period). Someone holding an unlocked phone can approve exactly the actions that are highest-impact for 2.0. This is an assurance gap; server RBAC still applies.
- Fix: route every approve or decide action through one shared confirmation helper with `biometricOnly` (or a declared device-owner method), as `resource_review.dart` does.

### CLI-07 LOW: Mobile SSO uses the external browser and a custom URL scheme, not ASWebAuthenticationSession or App Links (CONFIRMED; impact reduced by PKCE)
- File: `mobile/netclaw-mobile/lib/screens/cloud_owner_screen.dart:276-293`, `lib/cloud/native_sso.dart:48-59`, `ios/Runner/Info.plist:101-112`, `AndroidManifest.xml` (`ca.automateyournetwork.netclaw.mobile` scheme, `autoVerify=false`)
- Failure scenario: any other app can claim `ca.automateyournetwork.netclaw.mobile`. Android shows a chooser and iOS behaviour is undefined, so a hostile app can receive `code` and `state`. It cannot redeem them without the in-process verifier (S256, random 32-byte `state` and verifier, single use, origin-bound, expiry), assuming the server enforces the verifier. The user's sign-in still fails, and a hostile app can learn that it took place. Also, if iOS terminates the app while it is in Safari, the attempt (memory only) is lost and the callback is silently dropped.
- Fix: use `ASWebAuthenticationSession` (iOS) and Custom Tabs with verified App Links (Android), for example via `flutter_web_auth_2`. Keep PKCE and `state` as they are.

### CLI-08 LOW: Sign-out does not revoke the server session when the Border is unreachable or the session check fails (CONFIRMED)
- File: `extensions/netclaw-vscode/src/client/owner.ts:211-214`, `owner_client.dart:1121-1133`, `scripts/sso-client.mjs:142-152`
- Failure scenario: VS Code runs `inspectSession()` before DELETE. Any failure skips the DELETE but still clears the secret locally, so the server-side `__Host-` session stays valid until it expires. An expired session also shows an error ("Owner session expired…") even though sign-out succeeded. The CLI `logout` cannot clear its local file while the Border is unreachable (it throws before `store(null)`).
- Fix: try DELETE directly with the stored cookie and CSRF from the last session, always clear locally, and tell the user if server revocation was not confirmed. Let CLI `logout --local` clear the file.

### CLI-09 LOW: "Remove connection" leaves the session in SecretStorage (CONFIRMED)
- File: `extensions/netclaw-vscode/src/extension.ts:303-316`, `state/profiles.ts:123-130`
- Failure scenario: removing a profile deletes the profile and management binding but not the `owner-session.<sha>` or `session.<sha>` secret, and it does not revoke the session. Adding the same origin and installation again silently restores the old signed-in identity.
- Fix: before removal, revoke if connected, and delete the derived secret keys for the profile.

### CLI-10 LOW: The editor shows no persistent current-user or role indicator; Sign in and Sign out always both appear (CONFIRMED)
- File: `extensions/netclaw-vscode/src/extension.ts:607-610`, `views/owner.ts:148`
- Failure scenario: the signed-in principal appears only inside the "Cloud Border identity" JSON document and the accounts quick pick. The tree shows "Connected" and both sign-in items whatever the state, with no display name, role (owner or operator) or SSO provider. Users cannot tell which identity their personal memory and approvals act as. Mobile does show `Signed in: <display_name>` but not the role (`cloud_owner_screen.dart:604-615`).
- Fix: add a tree row or status-bar item such as "Signed in as X · Operator · via Entra" with expiry. Show only the relevant sign-in or sign-out action. Show the role on mobile.

### CLI-11 LOW: CLI and editor-assistant sessions are stored in plaintext files rather than the OS keychain (CONFIRMED)
- File: `scripts/sso-client.mjs:40-53` (`~/.local/state/netclaw/sso/<sha>.json`), `extensions/netclaw-vscode/src/assistants/service.ts:124-148` (`session.env`)
- Failure scenario: both files are 0600, owner-checked, opened with O_NOFOLLOW and written atomically (good). Any process running as the user, or any backup or sync tool, can still read the Border cookie or the local HUD cookie. These are the only persisted bearer credentials outside the platform secret stores.
- Fix: use the macOS Keychain or libsecret where available, keeping the file as an opt-in fallback. Exclude the paths from backups.

### CLI-12 LOW: iOS secure-storage defaults allow migration and survival across reinstall (PLAUSIBLE)
- File: `mobile/netclaw-mobile/lib/cloud/owner_client.dart:148-150`, `ncfed/app_lock.dart:37-38`
- Failure scenario: `const FlutterSecureStorage()` uses `KeychainAccessibility.unlocked`, not `*_this_device`. Owner cookies are included in encrypted backups, restored to a new device, and survive app uninstall and reinstall. A reinstalled app can silently resume a named session.
- Fix: use `IOSOptions(accessibility: KeychainAccessibility.first_unlock_this_device)` (or `unlocked_this_device`). On first launch after install, use a non-keychain marker to detect reinstall and wipe.

### CLI-13 LOW: Lock-screen notifications show message and answer previews (PLAUSIBLE)
- File: `mobile/netclaw-mobile/lib/ncfed/local_notifications.dart:177-230`
- Failure scenario: notification bodies contain network answer text and approval targets ("<target> — requested by <agent>"). No Android `visibility: NotificationVisibility.private` or public redacted version is set, so content can appear on the lock screen depending on OS settings.
- Fix: set private visibility with a generic public version, and use iOS `hiddenPreviewsBodyPlaceholder`.

### CLI-14 LOW: The watch-relay approval path relies entirely on the watch's own check (CONFIRMED by design)
- File: `mobile/netclaw-mobile/lib/ncfed/watch_relay.dart:84-95`
- Failure scenario: the phone resolves any approval it receives over WatchConnectivity with `watch_passcode`, with no check on the phone side. The watch does require `.deviceOwnerAuthentication` (`ApprovalsView.swift:53-71`). A compromised watch app, or a debug build sending `watch/approvals/resolve`, could approve with no human present. The phone also does not check that `approval_id` is currently pending before sending.
- Fix: check that the ID is in `currentPending`, rate-limit, and consider requiring that the phone be unlocked recently.

### CLI-15 LOW: The edge identity key cannot sign while the device is locked (PLAUSIBLE)
- File: `mobile/netclaw-mobile/ios/Runner/EdgeIdentityPlugin.swift:89-91`
- Failure scenario: `kSecAttrAccessibleWhenUnlockedThisDeviceOnly` blocks Secure Enclave signing while the device is locked. Background reconnect (`reconnect_supervisor.dart`, `background_refresh.dart`) and Siri headless asks then fail `in2n/hello` until the user unlocks. The result is reconnect storms and delayed approvals. Android has no such limit, so the platforms differ.
- Fix: use `AfterFirstUnlockThisDeviceOnly` for the device-identity key (approvals are gated separately), or detect the lock state and defer.

### CLI-16 LOW: Self-approval separation and quorum are enforced only in the client (CONFIRMED; acceptable if the server repeats them)
- File: `ui/netclaw-visual/src/shared/access-review.js:29-30,71-72`, `extensions/netclaw-vscode/src/client/owner.ts:307-309,510`, `mobile resource_access_panel.dart:228,548`
- Failure scenario: the clients refuse to let a requester approve their own review, block non-account routes for named groups, and gate on `clusterCanAdmit` and `canDecide`. These are hidden or blocked in the UI only. Any HTTP client holding the cookie bypasses them. Neither client sends a user ID, subject or session ID that the server could trust: identity comes from the cookie, edge identity from signed proofs (`edge_client.dart:184-245`), and the only client-asserted value is `confirmation_method` (CLI-03).
- Fix: the server audit should confirm that each of these is enforced on the server. No client change is needed.

### CLI-17 LOW: Session and cookie validation is implemented three times and has drifted (CONFIRMED)
- File: `owner.ts:160-173` (`acceptSession`), `sso-client.mjs:102-110` (`session`), `owner_client.dart:868-893` (`_retainSession`); cookie parsing at `owner.ts:357-366`, `sso-client.mjs:85-91`, `owner_client.dart:1022-1036`
- Failure scenario: VS Code requires the exact principal key set and `ownerIdentifier(subject)`. The CLI does not check the key set or subject charset, and requires `reference_subject` on every session. Mobile accepts extra principal keys. Provider-list validation is also duplicated in Dart (`owner_client.dart:1051-1066`) without the control-character check that `sso-device.mjs:9` has. A future server change will be accepted by one client and rejected by another.
- Fix: write one JSON-schema contract fixture and run all three validators against it in CI.

### CLI-18 LOW: Some deep-link parsers are loose (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/ncfed/device_deep_link.dart:61-91`
- Failure scenario: `parseChatDeepLink` takes any first path segment (no length or charset check, and query and fragment are ignored). `isDashboardDeepLink` and `isPlainChatDeepLink` ignore query, port and userinfo. The impact is navigation only, but this is inconsistent with the strict device and approval parsers.
- Fix: apply the same strict shape checks.

### CLI-19 LOW: Mobile resource-access decisions require a biometric with no fallback (CONFIRMED)
- File: `mobile/netclaw-mobile/lib/screens/resource_access_panel.dart:121-125`
- Failure scenario: `biometricOnly: true` with no alternative. Operators whose devices have no enrolled biometrics, or whose biometrics are locked out, cannot approve, reject or execute on mobile. There is no message explaining why.
- Fix: detect `canCheckBiometrics` and explain, or allow a declared device-owner method (see CLI-03).

### CLI-20 LOW: Release notes and versions do not reflect R14–R19 (CONFIRMED)
- File: `extensions/netclaw-vscode/package.json` (1.6.2) vs `CHANGELOG.md` (latest entry 1.6.1, "Unreleased" lists only connection management), `mobile/netclaw-mobile/pubspec.yaml:19` (`1.0.4+7`, unchanged across R16–R19)
- Failure scenario: SSO, accounts, resource access, personal memory and team knowledge ship with no changelog entry. The mobile build number was not bumped, so a store upload would collide. This is consistent with the release gate (nothing published), but release hygiene for 2.0 is missing.
- Fix: add 2.0 changelog entries and bump the versions at the release-gate step.

### CLI-21 LOW: VS Code pins the installation ID the origin advertises at first contact, without user confirmation (CONFIRMED)
- File: `extensions/netclaw-vscode/src/client/owner.ts:75-92`, `extension.ts:221-227`
- Failure scenario: for non-cluster Borders, VS Code saves whatever `installationId` the HTTPS origin returns (trust on first use, relying only on WebPKI). Mobile requires the user to type the installation UUID, and the CLI requires `--installation`. A wrong but valid DNS target (for example a typo-squatted origin with a valid certificate) is pinned silently.
- Fix: show the advertised installation ID in the add-connection confirmation, as is already done for cluster anchors, or let the user paste the expected value.

## Journey coverage for 2.0

### VS Code extension 1.6.2

| Journey | Present | Where | Notes / gaps |
|---|---|---|---|
| Sign-in, local named account | Yes | `views/owner.ts:99-111`, `client/owner.ts:181-192` | Also legacy one-use owner ticket |
| Sign-in, SSO (any Border-configured provider, e.g. Entra) | Yes, generic | `views/owner.ts:76-98`, device flow via `sso-device.mjs` | Provider list comes from the Border; no provider-specific code. Device-code UX only (CLI-05) |
| SSO renew | Yes | `views/owner.ts:78`, `owner.ts:199-209` | Same provider and same subject enforced |
| Current-user display | Partial | `views/owner.ts:148` (JSON doc), `views/accounts.ts` | No tree or status indicator, no role, no provider (CLI-10) |
| Personal vs shared labels | Yes | `named-workspace.ts:223-228`, `team-knowledge.ts:166-169,334` | "Private workspace", "Personal memory", "Private suggestions", "Confirm what the team will receive" |
| Role-aware actions | Partial | `views/accounts.ts:72-84`, capability-gated tree items `extension.ts:600-606` | Admin menu by role; Sign in/out not state-aware |
| Approvals | Yes, no biometric (N/A) | Protected ops `views/owner.ts:170-187`; resource reviews `resource-access.ts`; knowledge reviews `team-knowledge.ts:439-457` | Edge (n2n) device approvals are mobile-only |
| Personal memory | Yes | `personal-memory.ts` (list, search, read, correct, erase, export) | No manual "remember" (by design: chat creates memories) |
| Team knowledge | Yes | `team-knowledge.ts` (suggest, draft, preview, confirm, inbox decide, search, verify) | Parity with mobile |
| Reconnection | Manual | `connection/connect.ts:43-121` restores from SecretStorage | No automatic reconnect; transient error deletes the session (CLI-01) |
| Logout | Yes | `views/owner.ts:129`, `owner.ts:211-214` | Server revocation not guaranteed (CLI-08); Remove connection leaves the secret (CLI-09) |
| Account administration and SSO identity linking | Yes | `views/accounts.ts` | Owner-only menu; operators get change-password |

### NetClaw Mobile 1.0.4

| Journey | Present | Where | Notes / gaps |
|---|---|---|---|
| Sign-in, local named account | Yes | `cloud_owner_screen.dart:503-556` | Also legacy owner ticket; password field cleared before the request |
| Sign-in, SSO (any Border-configured provider) | Yes, generic | `cloud_owner_screen.dart:249-312`, `native_sso.dart` | Auth code + PKCE + `state` through an external browser and custom scheme (CLI-07) |
| SSO renew | Yes | `cloud_owner_screen.dart:558-565` | Same subject enforced (`owner_client.dart:1098-1105`) |
| Current-user display | Yes (name only) | `cloud_owner_screen.dart:604-615` | No role or provider shown (CLI-10) |
| Personal vs shared labels | Yes | `named_workspace_panel.dart:223`, `personal_memory_panel.dart:214`, `team_knowledge_panel.dart:388-442` | |
| Role-aware actions | Partial | `BorderAccountsPanel`, `ResourceAccessPanel` capability-gated | |
| Approvals with biometrics | Partial | Edge approvals `approval_confirmation.dart` (passcode fallback labelled biometric, CLI-03); notification actions use the same path; watch uses passcode (CLI-14); resource decisions biometric-only (CLI-19) | Protected owner ops and knowledge decisions have no biometric gate (CLI-06) |
| Personal memory | Yes | `personal_memory_panel.dart` (list, search, correct, erase, export) | |
| Team knowledge | Yes | `team_knowledge_panel.dart` | Parity with VS Code |
| Reconnection | Yes | Edge `reconnect_supervisor.dart`, `edge_client.reconnectInPlace`; cloud `owner_client.resume()` re-verifies on foreground | Edge reconnect fails while locked (CLI-15); SSO attempt lost if the app is killed (CLI-07) |
| Logout | Partial | Cloud "Sign out" `cloud_owner_screen.dart:608,811`; edge "Remove this device" `main.dart:1153` | Remove device is local-only and leaves history, sessions and key (CLI-04) |
| Account administration and SSO identity linking | Yes | `border_accounts_panel.dart` | |

### SSO CLI (`netclaw sso`)

| Journey | Present | Notes |
|---|---|---|
| providers / login / renew / status / logout / link / unlink | Yes | HTTPS-only origin, user-supplied installation, pinned cluster anchor, compare-and-swap session file. Local named-password login is not in the CLI. `logout` fails while the Border is unreachable (CLI-08) |

## Journey gap list (for R20B)
1. VS Code has no persistent current-user, role or provider indicator; Sign in/out items are not state-aware (CLI-10). Mobile shows the name but not the role.
2. Mobile approvals have no consistent biometric policy: protected owner operations and knowledge decisions are ungated, edge approvals accept the passcode but are labelled "biometric", resource decisions are biometric-only with no fallback (CLI-03, CLI-06, CLI-19).
3. Logout is incomplete on mobile: "Remove this device" leaves Border membership, key, history and cloud sessions (CLI-04). Server-side revocation is not guaranteed on either client (CLI-08, CLI-09).
4. Reconnection: VS Code loses the session on transient errors and never reconnects automatically (CLI-01). Mobile edge reconnect fails while the phone is locked (CLI-15).
5. SSO UX differs by client: VS Code and CLI use device code (open to phishing), mobile uses an external browser with a custom scheme. Neither uses the platform's native auth session (CLI-05, CLI-07).
6. The CLI has no local named-account login (SSO only). That may be intentional; state it explicitly in the docs.
7. Release notes and versions are missing for R14–R19 (CLI-20).

# Cluster F — clients (HUD `ui/**`, mobile, VS Code extension)

Assessed at HEAD e26176c7 on branch `211-security-audit`. Scope: `ui/netclaw-visual/**`, `mobile/netclaw-mobile/**`,
`extensions/netclaw-vscode/src/**`, and the HUD-side `mcp-servers/hermes-hud-mcp` digest and installation
parameters that Appendix C #3 and #4 point at. Live transcripts are in `../evidence/F-clients-live.txt`.

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-022 | Medium | FIXED (owner decision 2026-12-10: Border-signed push) | Border signs every push data payload with a dedicated ECDSA P-256 key (`push_notify.py`, `service.py` `push_signer()`); the public key reaches the phone in the authenticated `in2n/enroll`/`hello` replies; the phone (`push_signature.dart`, `push_message_ingest.dart`, `notification_deep_link.dart`) verifies member id, key id, ±300 s time window, signature and single-use nonce before anything enters the feed, approvals or a deep link; unsigned payloads show only a generic notice | `tests/n2n/test_push_signing_211.py` (23 pass), `mobile/netclaw-mobile/test/push_signature_211_test.dart` (15 pass, real CryptoKit), shared fixture `tests/fixtures/push-211/signed-push.json`; `evidence/F-022-push-signing.txt` |
| F-037 | Medium | ACCEPTED | none; owner decision recorded below | analysis; `enrollment_qr_payload.dart:96-125`, `edge_client.dart:352,562` |
| F-041 | Low | FALSE-POSITIVE | none | `app_lock.dart:62-66` (`biometricOnly:false`, OS lockout/passcode throttling) |
| F-046 | Low | FIXED | `server.js` `writeOpenClawEnvValue` now uses `updateEnvironment` (lstat refusal + 0600 temp + fsync + rename) | `ui/netclaw-visual/test/terra-env-211.mjs` (live server); `evidence/F-clients-live.txt` |
| F-047 | Low | FIXED | `validateArtifactContent` refuses a named unknown format (`Unsupported format`); absent format keeps JSON default | `ui/netclaw-visual/test/artifact-formats-211.mjs` |
| F-048 | Low | FALSE-POSITIVE | none | `artifact-formats.js` raw → label `Ready` (≠ `Validated`); consumers render as escaped text |
| F-066 | Low | FIXED | `pending_approval_store.dart` decodes every line before deleting, skips malformed lines | `mobile/netclaw-mobile/test/pending_approval_store_211_test.dart`; HEAD fails, fix passes |
| C#3 installationId | — | FALSE-POSITIVE | none | `hermes-hud-mcp/ledger.py:96-97`; HUD server compares to own id everywhere |
| C#4 seedDigest/bodyDigest | — | FALSE-POSITIVE | none | `hermes-hud-mcp/server.py:38,52`; HUD computes digest server-side `runtime/routes.js:73` |
| C#10 private-files.js | — | FALSE-POSITIVE | none | every caller passes a server-built path (listed below) |
| C#11 content_type | — | FALSE-POSITIVE | none | `push_message_ingest.dart:50` exact string equality; non-approval goes to strict `tryFromWire` |
| C#14 /status operation_id | — | FALSE-POSITIVE | none | `protected-operations.js:213-221` forwards session auth_context; `protected_service.py:157-163,358-366` `_owned` |
| C#15 dashboard cluster prop | — | FALSE-POSITIVE | none | `Dashboard.jsx:107` → `ClusterTrustGate.jsx:10` `verifyClusterDescriptor` with pin/anchor/origin |
| C#19 clusterCanAdmit/Decide null | — | FALSE-POSITIVE | none | `cluster-binding.js:125-130`; null = standalone (non-HA) mode; UI gate only, server enforces |
| C#20 requestControl action | — | FALSE-POSITIVE | none | all callers pass literals (`App.jsx:1700-1702`, `StandardChat.jsx:191-194`); server fixed suffixes `routes.js:106` |
| C#26 EdgeClient auth | — | FALSE-POSITIVE | none | `edge_client.dart:352,562` platform-verified `wss`; Secure-Enclave signature over Border nonce `:379-401,570-581` |
| C#30 TwitterPanel | — | FIXED | `handleSocketMessage` checks the envelope and payload, reports handler errors with `console.warn`, coerces text/content | `ui/netclaw-visual/src/panels/twitter-panel-211.test.js` |
| C#31 views/services.ts home | — | FALSE-POSITIVE | none | `client/commands.ts:20-31` (absolute, no CR/LF/NUL, `installation.json` id must equal connected id), `shellQuote` everything |

---

## F-022 · Foreground push messages enter the feed without a Border signature check — FIXED

**Report claim.** `_wireForegroundPushIngest` (main.dart) writes raw FCM/APNs `remote.data` into the feed and approvals.
The claimed trigger is an "attacker with leaked FCM/APNs token".

**What HEAD does.** `main.dart:930-952` → `ingestPushPayload` (`push_message_ingest.dart:41-71`). Approvals go to
`ApprovalClient.receiveApproval` (`approval_client.dart:59-64`). Other messages are strictly parsed and deduplicated
(`EdgeMessage.tryFromWire`). Nothing is signed, on the push path or on the live channel. The live channel is trusted
because it runs over TLS to the enrolled Border, not because of a per-message signature.

**Why ACCEPTED.**
- A device registration token is an address, not a credential. To send to it you need the Firebase project's
  service account or the APNs auth key. Here those are Border-held secrets: `FCM_SERVICE_ACCOUNT_JSON` and `APNS_KEY_PATH`
  (`mcp-servers/protocol-mcp/bgp/federation/push_notify.py:39,89`).
- So the real precondition is a compromised Border push credential. The trigger in the report is not enough.
- What a forged message can do is limited:
  - A forged feed item is display-only.
  - A forged approval can only be resolved by `approval_id` against the Border, through `n2n/edge/approval_resolve`
    over the authenticated channel. The Border decides on its own stored record.
- One residual risk remains. A forged push could reuse a *real* pending `approval_id` with a misleading description,
  because `receiveApproval` overwrites by id.
- Closing that properly needs a protocol change: Border-signed push payloads, or approvals accepted only from the live
  channel. That is a Border + app change and is out of scope for a minimal fix.

**Owner decision (2026-12-10): (a) sign on the Border.** Implemented. The Border holds a dedicated ECDSA P-256
push-signing key (0600, separate from the ACME-rotated TLS credential). The public key and its id travel to the phone
as `border.push_signing` in the `in2n/enroll` and `in2n/hello` replies over the authenticated edge WebSocket and are
stored in secure storage, scoped to the member id. The signature covers every content field, a version, a timestamp,
a 128-bit nonce, the target member id, the key id and the signed field list, in a length-prefixed encoding. The phone
refuses a payload unless the member id is its own, the key id is trusted, the timestamp is within 300 s, the
signature verifies and the nonce is unseen. Unsigned payloads (older Border) show only a generic notice; their content
never enters the feed or approvals. Notification taps deep-link only when signed for this member. The largest signed
payload measured is 3619 bytes (FCM/APNs limit 4096); larger content becomes a signed wake-up delivered by replay.
An older app on a new Border keeps the old behaviour until updated. Side finding fixed: a push-delivered approval id
arrived as a string and would have crashed the reader; the verified path converts it to a number.
Evidence: `../evidence/F-022-push-signing.txt`.

## F-037 · A forged QR code enrolls the phone into an attacker's Border — ACCEPTED

**Report claim.** `verifyClawDomainBeforeDial` only checks syntax and `border_host == claw_domain`. Any domain with a
valid TLS certificate is dialled and then pinned.

**What HEAD does.**
- `EnrollmentQrPayload.parse` (`enrollment_qr_payload.dart:63-74`) validates the size, the domain shape, the port, the
  path, the installation UUID and the cluster pins.
- The client then dials `wss://<claw_domain>` with platform TLS verification and no bad-certificate override
  (`edge_client.dart:352,562`).
- A single-use enrollment token is required. The device key never leaves the Secure Enclave, and the phone only sends
  signatures over a Border nonce (`edge_client.dart:379-401,570-581`).
- The enrolled domain is shown afterwards on the Dashboard (`dashboard_screen.dart:76`) and on the recovery screen
  (`endpoint_recovery_screen.dart:113`).

**Why ACCEPTED.** The QR code *is* the trust bootstrap; the phone has no trust anchor before it. The suggested fix
(sign the QR with Border or operator keys) adds nothing. An attacker signs their own QR with their own key, and the
phone cannot tell which key is legitimate. A comparison code only proves the phone is talking to the server that issued
the QR, which is the attacker's in this scenario.

Here is what a successful phish achieves:
- The phone enrolls to the attacker's own publicly certified domain.
- The attacker learns the device's public key and push token.
- No credential for the real Border is exposed, and nothing can be replayed against it.

This is the same "scan to pair" residual risk as any QR-based pairing. It depends on the user recognising the domain.

**Owner decision (optional UX hardening).** Add a modal before the dial: "Connect this phone to `<claw_domain>`?"
This makes the domain explicit before the device key is presented. No code change was made because it is a user-facing
flow change that needs the owner's approval.

## F-041 · App lock has no app-level cooldown — FALSE-POSITIVE

**What HEAD does.** `authenticateForAppLock` calls
`LocalAuthentication().authenticate(..., biometricOnly: false)` (`app_lock.dart:62-66`).
- Biometric attempts are rate-limited by the OS:
  - iOS: LocalAuthentication locks biometry after 5 failures and requires the passcode.
  - Android: BiometricPrompt has a 30-second lockout after 5 failures, then a permanent lockout until device credentials
    are entered.
- The fallback is the device passcode, which the OS throttles with escalating delays, or erase on iOS if configured.

**Why it is not a defect.** An app-level counter cannot add strength. Every prompt goes through the same OS gate, and
the strongest factor is the device passcode, which the OS already throttles. Adding app-level backoff would only lock
legitimate users out after an OS-level success path. `_authenticating` already prevents concurrent prompts
(`main.dart:195-208`).

## F-046 · Visual UI writes .env in place without an atomic rename or symlink check — FIXED

**What HEAD did.** `server.js:420-431` used `fs.writeFileSync(OPENCLAW_ENV, text, {mode:0o600})`. That follows a
symlink, writes in place, and only sets the mode when it creates the file, so an existing 0644 file stayed 0644.

**Proof against the real HEAD server on 127.0.0.1** (`evidence/F-clients-live.txt`):
- A symlink planted at `$OPENCLAW_HOME/.env` was followed. The PUT returned 204 and the decoy target was overwritten.
- A pre-existing 0644 `.env` stayed 0644.

**Change.** `writeOpenClawEnvValue` now calls `updateEnvironment(OPENCLAW_ENV, {[key]: value})`, the same private writer
the rest of `server.js` already uses. That writer:
- refuses a symlinked or non-regular target with `lstat`;
- writes a 0600 temp file with `wx`, fsyncs it, and renames it into place;
- removes duplicate key lines.

The route already rejects CR, LF and NUL and enforces the length limit (`server.js:1609-1611`). The dotenv reader
(`parseEnvData`) reads the writer's JSON-quoting, and OpenAI-style keys are written unquoted, so `getTerraConfig` sees
identical values.

**Other locations the report listed.**
- `terminal-local-request.js:38-52` is a loopback and Origin guard, not a writer. Unchanged.
- `runtime-selection.mjs` does not exist at HEAD.

**Proof.** `node test/terra-env-211.mjs` runs the real server and checks:
- 204 response, mode 0600, other lines preserved, one key line, no leftover temp file;
- a symlinked `.env` gets 500 and the decoy is left untouched.

The canvas runner auto-discovers this test, so CI runs it under `tests/canvas-terminal/run-tests.sh`. It fails against
the HEAD `server.js` and passes with the fix.

## F-047 · Unknown artifact format IDs silently fall back to JSON — FIXED

**What HEAD did.** `artifactFormat()` mapped any unknown id to JSON (`artifact-formats.js:14-16`), and
`validateArtifactContent` validated content against that.

**Reachability.** Builders pass dropdown values. Saved canvas sessions in IndexedDB are re-validated with
`node.artifactFormat` on load (`App.jsx:1193-1199`), so a tampered or stale stored format reached the JSON fallback.

**Change.** `validateArtifactContent` returns `{status:'invalid', message:'Unsupported format'}` when a format is named
but unknown (`artifact-formats.js:346-351`). The JSON default for an absent format is kept on purpose, and so is
`artifactFormat()`'s normalisation contract, which `test/artifact-formats.mjs` asserts. An invalid result withholds the
content (`ResultLane.jsx:173`), so it fails closed.

**Test.** `test/artifact-formats-211.mjs`.

## F-048 · The raw artifact format labels any input "Ready" — FALSE-POSITIVE

`raw` is a declared plain-text pass-through (`ARTIFACT_FORMATS` "Raw text", `text/plain`). It already gets a different
label, `Ready`, rather than `Validated` (`artifact-formats.js:377`), and `test/artifact-formats.mjs:112` asserts that
behaviour.

No consumer treats `status:'valid'` as sanitised:
- Content is rendered as React text in a `<pre>` (`ResultLane.jsx:165`).
- Downloads are `text/plain`.
- The built-artifact path already strips NULs and caps the size at 1 MB (`normalizeSource`).

There is nothing to validate in free text, so nothing was changed.

## F-066 · One half-written line in the approval queue drops every item — FIXED

**What HEAD did.** `loadAndClear()` (`pending_approval_store.dart:20-29`) deleted the file and then ran `jsonDecode` on
each line with no guard. One truncated line threw `FormatException` after the file was already gone, so every queued
approval was lost.

**Change.** The method now decodes every line first. It keeps only JSON objects and skips (does not throw on) any
`FormatException` or non-object line, and deletes the file only after decoding. A skipped line fails closed: that
approval is not shown, is never approved, and stays pending on the Border.

**Test.** `test/pending_approval_store_211_test.dart` covers a truncated tail and non-object lines. It fails on the HEAD
file (FormatException, `-2`) and passes with the fix; the 4 existing tests still pass.

## Appendix C items

- **#3 installationId (caller-supplied).**
  - The HUD-private MCP binds strictly to its own id. `scoped(installationId)` → `Ledger.scope` raises `owner_invalid`
    unless the value equals `NETCLAW_HUD_INSTALLATION_ID` (`hermes-hud-mcp/server.py:23-25`, `ledger.py:96-97`).
  - Every HUD server route that accepts `X-NetClaw-Installation` compares it to the server's own
    `installation.installationId`: `server.js:164-165`, `protected-operations.js:96`, `mobile-enrollment.js:14,57`,
    `remote-hud.js:92,140`, `sso-routes.js:90`, `convergence.js:73`, `mcp-configuration.js:312`,
    `testbed-document.js:733`.
  - FALSE-POSITIVE.
- **#4 seedDigest/bodyDigest optional.**
  - In the HUD, `bodyDigest` is computed on the server (`hash({text,seed})`, `runtime/routes.js:73`;
    `intent.js:27`). It is never taken from the browser.
  - In `hermes-hud-mcp/server.py:38,52`, the digest is computed by the same caller over parameters that caller also
    supplies. It is a transport-consistency check, not authentication; requiring it would add no integrity guarantee.
  - Admission idempotency is enforced by the ledger on `(requestId, clientNonce)`.
  - FALSE-POSITIVE.
- **#10 private-files.js containment.**
  - `writePrivateAtomic` and `updateEnvironment` are primitives. Containment belongs at the call sites, and every one
    passes a server-built path:
    - `server.js`: `OPENCLAW_ENV`/`ROOT_ENV` (`:415-417`), `path.join(installation.home,'openclaw.json')` (`:1361`),
      `LAYOUT_FILE` (`:1474`), `TESTBED_FILE` (env/config).
    - `bindings.js:16`: `<dir>/<sha256(cookie)>.json`, after a hex-cookie regex.
    - `open-lab-bindings.js:37`: a fixed file name.
    - `pal-store.js`: `this.file`, set by the constructor.
    - `mcp-configuration.js:264-277`: `<env>.backups/<ts>-<uuid>.env`, with an lstat-checked directory.
  - No browser input reaches a path.
  - FALSE-POSITIVE.
- **#11 push content_type.** `data['content_type'] == 'approval'` is an exact equality test
  (`push_message_ingest.dart:50`). Anything else goes to the strict `EdgeMessage.tryFromWire` parser. Approval spoofing
  itself is F-022. FALSE-POSITIVE.
- **#14 HUD /status operation_id ownership.**
  - The HUD route checks only the identifier's shape (`protected-operations.js:249-250`) and forwards it together with
    the session-derived `auth_context` (`:213-221`).
  - The Border bridge enforces ownership: `status` → `_owned(operation_id, principal)` requires
    `owner_subject == principal.subject`, or in open-lab mode the review principal (`protected_service.py:157-163,358-366`).
  - The browser cannot pick the principal.
  - FALSE-POSITIVE. The Python side belongs to cluster A and is cited only.
- **#15 dashboard cluster prop provenance.**
  - The `cluster` prop comes from same-origin `/api/runtime` (`Dashboard.jsx:107`).
  - It is never trusted directly. `ClusterTrustGate.jsx:7-15` requires HTTPS and runs `verifyClusterDescriptor` with the
    sessionStorage pin, or first-use anchor review shown to the operator.
  - That check validates the ECDSA manifest signature, the anchor certificate, the origin endpoint and the installation
    id. Only the verified descriptor is passed to views.
  - FALSE-POSITIVE.
- **#19 clusterCanAdmit/clusterCanDecide null.**
  - `!c` means the installation is a standalone (non-HA) Border with no cluster descriptor, so no cluster-authority gate
    applies. It does not mean "verification failed": a failed verification never produces a null binding, because
    `ClusterTrustGate` renders a refusal instead.
  - These are client-side button gates only. The Border enforces admission and decision authority.
  - The VS Code copy (`client/cluster.ts:20,26`) has the same semantics.
  - FALSE-POSITIVE.
- **#20 requestControl action.** Every caller passes a literal: `'stop'` or `'approval'` (`App.jsx:1700-1702`,
  `StandardChat.jsx:191-194`). The server registers only fixed suffixes (`runtime/routes.js:106`), and `requestId` is
  already encoded. FALSE-POSITIVE.
- **#26 EdgeClient authentication.**
  - The client uses `IOWebSocketChannel.connect('wss://…')` with platform TLS verification and no
    `badCertificateCallback`.
  - The Border sends `n2n/edge/challenge`, and the phone signs a proof over the nonce, member and purpose with its
    Secure Enclave or Keystore key.
  - Cluster challenges are validated field by field, including expiry (`edge_client.dart:176-250,352-420,562-581`).
  - FALSE-POSITIVE: the path was traced and no defect was found.
- **#30 TwitterPanel.** FIXED. HEAD dereferenced `payload` fields with no guard, so `payload:null` threw inside a
  catch-all that swallowed everything. Worse, a mention without `text` stayed in `this.mentions`, and every later
  `renderMentions()` then threw on `mention.text.length`, silently freezing the panel. The change:
  - adds `handleSocketMessage`: it still ignores non-JSON, requires a known type with an object payload, and reports
    handler faults with `console.warn`;
  - coerces mention `text`/`author_handle` and tweet `content` to strings.

  XSS was already covered by DOMPurify (`setSafeHtml`). Test: `src/panels/twitter-panel-211.test.js` (3 tests, run by
  `npm test`).
- **#31 views/services.ts home from input box.**
  - `serviceCommand` (`client/commands.ts:20-31`) requires absolute paths with no CR, LF or NUL.
  - It reads `<home>/netclaw-hud/installation.json` with `lstat` (regular file, ≤ 8 KB), and the stored `installationId`
    must equal the connected install's `installationId`. That binds the path to the authenticated installation.
  - Every argument is passed through `shellQuote`.
  - The command is only staged with `sendText(command, false)`, after a modal confirmation, and is never executed by the
    extension.
  - `serviceCommand` validates before the `# ${home}` comment line is built.
  - FALSE-POSITIVE.

## Tests run

| Suite | Result |
|-------|--------|
| HUD unit `npm test` (ui/netclaw-visual, all `src/**/*.test.js`) | 711 tests: 710 pass, 0 fail, 1 skipped (pre-existing skip) |
| HUD `npm run test:canvas` (all `test/*.mjs`, incl. the new `terra-env-211.mjs`, `artifact-formats-211.mjs`) | 33/33 suites pass |
| HUD `npm run test:bundle` | pass (bundle budget OK) |
| HUD `npm run test:experience` | 11/11 pass |
| Mobile `flutter test` (mobile/netclaw-mobile) | 576 pass, 0 fail; `flutter analyze` on the changed files is clean |
| VS Code extension `npm run check` / `npm run build` (local dev build into the git-ignored `dist/`, no packaging) | pass / pass |
| VS Code extension `npm test` | 260 tests: 255 pass, **2 fail (pre-existing environment issue)**, 3 skipped |
| Contract suite `hermes-hud --prepare` | **fails (pre-existing environment issue)** |

**Pre-existing environment failures (not caused by this cluster).** This host has only Node 25.3.0.
- `claw-hud-launch.test.mjs` (openclaw and hermes) runs the real `scripts/hud-launch.mjs`, which refuses with
  "HUD requires Node 24.19+ (qualified runtime)".
- The `hermes-hud` contract suite stops with "HUD requires Node >=24.19.0 <25 or >=26.1.0".

CI pins Node 24. Cluster F changed no file on either path.

## Requests for cluster G

None. No pin changes were needed. The new HUD tests are picked up by the existing runners: `run-unit-tests.mjs`
discovers `src/**/*.test.js`, and `test/run-canvas.mjs` discovers `test/*.mjs`. `package.json` was not edited.

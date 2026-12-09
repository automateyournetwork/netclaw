# R20A quickstart: running the checks, and the owner sittings

## Deterministic checks (no cloud, no owner)

```bash
# from the repo root
python3 scripts/run-contract-tests.py --suite n2n --prepare      # federation, including *_209
(cd ui/netclaw-visual && npm test)                                # HUD (Node 24.19.0)
(cd extensions/netclaw-vscode && npm run check && node --test test/*.test.mjs)
(cd mobile/netclaw-mobile && flutter analyze && flutter test)
python3 scripts/reconcile-mcp.py
```

**Keycloak fixture:**
1. Run `labs/cloud/r20a/keycloak/kc.sh up`. It uses Docker when Docker is running. Otherwise it runs a Keycloak 26.8.2 distribution natively: set `NETCLAW_KC_DIST` and `NETCLAW_KC_JAVA` (JDK 21).
2. Run `set -a; . ~/.local/share/netclaw/r20a-keycloak/env; set +a` and then `pytest -m keycloak tests/n2n`.
3. Stop it with `kc.sh down`, which keeps its private state. `kc.sh purge` deletes that state.

Its private state (secrets, TLS, realm, database) lives only in `~/.local/share/netclaw/r20a-keycloak` (mode 0700). The repository holds only the template.

**Growth harness:** `NETCLAW_GROWTH_PROFILE=pr` (every PR) or `NETCLAW_GROWTH_PROFILE=nightly` (R20B nightly).

## Cloud windows (standing owner authorization, $25 per cloud, stop at $20 projected)

```bash
scripts/r20a-run-init.sh <window>          # run-id, expiry, ledgers, budgets check, watchdog
R20A_GO=<window> scripts/r20a-cloud.sh gcp up   # likewise azure / aws; tags roadmap=R20A, expiry
scripts/r20a-cloud.sh <cloud> lb           # L4 passthrough LB + DNS record
node labs/cloud/r20a/cell.mjs --cell <id>  # sanitized receipt → specs/209-…/receipts/
scripts/r20a-cloud.sh <cloud> down && python3 labs/cloud/r20a/teardown.py --verify-zero
scripts/r20a-run-fini.sh <window>          # refuses until every cloud reports zero
```

## Before the sittings: owner checklist, all in one pass

Everything else is prepared without the owner.

1. **AWS:** run `aws sso login` (or refresh the profile) so `teardown.py --inventory` can verify AWS and W1 can start. As of 2026-12-06 no AWS session is active.
2. **Google console:** one Web client with the two callbacks listed below. Add the authorized domain and the test users: one in the mapped Workspace group and one not in it. Put the client secret file under `~/.local/share/netclaw/r20a-providers/` (0600).
3. **GitHub:** two OAuth Apps, one per host (below), and a test account in the mapped org team plus one outside it. Put the secrets as private files.
4. **Apple:** a Services ID with the domains `r20a-local.<base>` and `r20a-gcp.<base>` and the two return URLs below, plus a **new** .p8 key. No earlier key was kept. Record the key file path privately.
5. **Entra:** no console work. The app, groups and test users were registered with `az` on 2026-12-06. In sitting B the owner completes Authenticator MFA registration for `r20a-member`, `r20a-nonmember` and `r20a-overage`. Their passwords are in `~/.local/share/netclaw/r20a-entra/test-users.json`.
6. **iPhone:** tethered, unlocked, on a network allowed by the T3b load balancer. The owner approves the debug-build install in sitting B.
7. **Owner /32:** re-checked automatically at the start of each window.

## Owner sitting A: provider console callbacks, then Google, GitHub and Apple sign-ins (about 60 min)

**Console checklist.** Complete it once, before W1. Base: `lobsternet.automateyournetwork.com`. The local T1 edge listens on loopback port 48461 (an unprivileged process cannot bind 443 on macOS loopback), so the local callbacks carry that port; re-stage T1 with `--login https://r20a-local.<zone>:48461`.

| Provider | What to add |
|---|---|
| Google (one Web client, authorized domain `lobsternet.automateyournetwork.com`, test users added) | `https://r20a-local.lobsternet.automateyournetwork.com:48461/auth/sso/callback/google`<br>`https://r20a-gcp.lobsternet.automateyournetwork.com/auth/sso/callback/google` |
| GitHub, OAuth App "NetClaw R20A local" | `https://r20a-local.lobsternet.automateyournetwork.com:48461/auth/sso/callback/github` |
| GitHub, OAuth App "NetClaw R20A AWS" | `https://r20a-aws.lobsternet.automateyournetwork.com/auth/sso/callback/github` |
| Apple (Services ID of the owner's choosing, domains `r20a-local.…` and `r20a-gcp.…`, .p8 key) | `https://r20a-local.lobsternet.automateyournetwork.com:48461/auth/sso/callback/apple`<br>`https://r20a-gcp.lobsternet.automateyournetwork.com/auth/sso/callback/apple` |

Client secrets and the Apple .p8 key go into private files under `~/.local/share/netclaw/r20a-providers/` (directory 0700, files 0600), never into the repo or chat.

**Sign-ins, with headed Chrome pre-staged.** Each cell needs a sign-in, then the allowed and denied checks (automatic):
- T1 (local): Google, GitHub, Apple
- T3a (GCP): Google, Apple
- T3c (AWS): GitHub

Each group-based cell needs a test account that is in the mapped Google group or GitHub team, and one that is not.

## Owner sitting B: Entra sign-ins and the physical iPhone

**Entra.** We register the Entra app ourselves in the owner's dev tenant with `az`, so no console work is needed. Cells:
- T1: sign-in, groups, Graph overage, app roles
- T2: HA sign-in plus revocation
- T3b: Azure behind the load balancer
- T4b: three-region revocation
- T5: multi-cloud revocation

The owner completes Authenticator MFA for each test user.

**Physical iPhone.** All journeys use the Border's HTTPS named-session path through the T3b load balancer on 443 (owner client). Protected Borders in named mode issue no new edge enrollments (`owner_issuance_unqualified`), so the edge WebSocket is not used.

Tether the iPhone to the Mac and unlock it. The affected journeys run against the T3b Border (Azure, publicly resolvable name; the T2 loopback names resolve only in the Mac's Chrome):

1. Sign-in (local, then SSO), with the current user and role shown.
2. Personal vs shared views.
3. An approval confirmed with Face ID is recorded in the decision audit as client-asserted `biometric`. A passcode approval is recorded as `passcode`. Every protected approval kind is gated the same way (T024, T024a).
4. Personal memory and team knowledge, read and erase.
5. Reconnect after airplane mode and after the phone has been locked.
6. Sign-out and Remove connection revoke the server session.

The edge-only affected paths are qualified by deterministic and Flutter tests and stay **UNQUALIFIED and open on a physical device** (G13), because they need an edge enrollment that a protected named Border does not issue:
- device binding (FR-003);
- edge-path confirmation-method recording;
- "Remove this device" edge-membership revocation (FR-009, FR-034, CLI-04).

The phone must reach T3b from a network allowed by the load balancer and NSG: the owner's current /32, re-checked at the start of the sitting.

The app is installed only after the owner approves it in the sitting. On iOS 27 a debug build stalls on the splash screen without an attached debugger (and Flutter may choose the wireless path even when the phone is cabled), so build a release build (`flutter build ios --release` or `flutter run --release`) and install it with `xcrun devicectl device install app --device <udid> build/ios/iphoneos/Runner.app`, then `xcrun devicectl device process launch`. The Border must have a workspace runtime binding and, for the team-knowledge approvals, a team-knowledge configuration and a separate reviewer account (T065 findings). No other device writes happen.

## Teardown evidence

Every window ends with `teardown.py --verify-zero`, which writes a receipt listing zero remaining resources per cloud, zero R20A DNS records, the purged Entra app and test users, and stopped local processes.

# 2.0.0 client re-verification against built artifacts (spec 210 T050)

**Date:** 2026-12-09.
**Source:** commit `b148371c` (all components at 2.0.0).
**Run:** W0 `r20a-20261209-90c4` (local, $0), torn down with verified zero.

Nothing was tagged, published, uploaded or announced. The private evidence (screenshots, journey output, driver output) stays in the session scratch area, and only paths and outcomes are recorded here. The file holds no installation IDs, passwords or emails.

| # | Artifact | Check | Method | Outcome | Evidence |
|---|---|---|---|---|---|
| 1a | VS Code VSIX `netclaw-2.0.0.vsix` (sha256 `813b2a926b73a925ee33327e7bf685979b0d142bb1d08c32fa17bc70899c16b0`, built by `npm run package` from a clean checkout of `b148371c`) | Installs and reports its version | `code --user-data-dir <tmp> --extensions-dir <tmp> --install-extension`, then `--list-extensions --show-versions` | **PASS**: `netclaw.netclaw@2.0.0` | install output |
| 1b | Same VSIX | Activates in a real extension host | An isolated VS Code with an observer development extension that activates `netclaw.netclaw`, lists its commands and quits | **PASS**: `version 2.0.0`, `isActive true`, 101 `netclaw.*` commands, including `ownerSignIn`, `manageBorderAccounts`, `openResourceAccess` and `openNamedWorkspace` (from the manifest) | observer report (private) |
| 2 | HUD `dist` (vite build at `b148371c`) | Serves a protected standalone Border; named sign-in and identity bar | `bundle.py standalone --dist <built dist>`, `site.py start border hud edge`, self-signed edge on `localhost`. Then `admin-journey.mjs` steps 1–2 in headless Chrome | **PASS**: `owner_identity_bar` = "Signed in as R20A owner · Identity administrator · Resource roles: Administrator · local account"; `owner_admin_screens` = Audit, Retention, Recovery. Steps 3+ need a pre-created operator account file (a lab precondition Fork H prepared by hand) and were out of scope: the full 17-step journey on the same code is in [hud-admin.md](../evidence/hud-admin.md) | journey output (private) |
| 3 | iOS simulator `Runner.app` (`flutter build ios --simulator`, iPhone 17 Pro) | Installs, reports its version, reaches the first screen | `simctl install`, `launch`, `listapps`, `io screenshot` | **PASS**: `CFBundleShortVersionString 2.0.0`, `CFBundleVersion 8`. The first screen ("NetClaw Mobile is a companion app", consent, "Connect as cloud Border owner") renders | `vcheck/ios-first-screen.png` (private scratch) |
| 4 | Android debug APK | Build | `flutter build apk --debug` | **UNQUALIFIED**: no Android SDK on this host (`No Android SDK found`). Android is declared unqualified for 2.0 ([Mobile platform limits](../../../docs/MOBILE-PLATFORM-LIMITS.md)) | build log |
| 5 | **Published VS Code extension 1.6.2** client code (commit `2529c777`, `src/client/owner.ts` bundled with esbuild) against the live 2.0 Border from check 2 | What a 1.x VS Code user sees | Ran the real 1.6.2 calls: `discoverCloudBorder`, `OwnerClient.connect`, `login(ticket)`, `inspectSession`, `catalog` | **FAIL against the documented claim** (behaviour below). The old client cannot use a multi-user Border, and it shows **no upgrade message** | driver output (private) |
| 6 | **Mobile 1.0.4+7** (commit `6a8a0a2f`, `lib/cloud/owner_client.dart`) | What a 1.x Mobile user sees | **Code reading, FIXTURE-ONLY** (not run live) | **FAIL against the documented claim** (behaviour below) | source at `6a8a0a2f` |
| 7 | A 1.x client against an **open-lab** 2.0 Border | Old clients keep working with open-lab Borders | not run: the R20A bundle builds protected Borders only | **UNQUALIFIED** | — |
| 8 | Teardown | Zero resources and processes | `site.py stop`, `r20a-run-fini.sh` with `AWS_PROFILE=NetClaw`; isolated VS Code and simulator shut down | **PASS**: "verified zero, ledgers closed, watchdog unloaded"; 0 run processes | fini output |

## Check 5 in detail: VS Code 1.6.2 against a 2.0 multi-user Border (observed live)

| User action in 1.6.2 | What the 2.0 Border does | What the user sees |
|---|---|---|
| **Add Connection → Cloud Border** (first connection, `discoverCloudBorder`) | `/api/runtime` advertises no `access` (owner-session contract) | "This HTTPS address did not advertise an available open-lab cloud Border. Check the address and server mode." |
| Reopen a saved connection (`connect`) | Runtime accepted: kind openclaw, role border, protected capabilities | Connects |
| **Sign in to Cloud Border** with a one-use owner ticket | A named Border never issues tickets (`protected-owner.py ticket` → `ticket_disabled`); the login POST returns 403 | "The Border refused this request (HTTP 403). Check the same operation before continuing; nothing was resent." |
| Any owner action (session, catalog) | 401 without a session | "Owner session expired or was revoked. Sign in again to recover existing work." |

1.6.2 also accepts only an owner principal with `issuer: local` and `roles: ["owner"]`, so even a valid named session would be rejected client-side. This is not new in 2.0: 1.6.2 predates named Borders (spec 202).

## Check 6: Mobile 1.0.4 (code reading)

- A runtime with no `access` key is accepted as the owner-session contract, so it connects.
- Sign-in uses the same one-use ticket: `POST /api/hud/owner/session {ticket}`. The 403 maps to `access_refused`: "The cloud Border refused access. Check the same operation; nothing was resent."
- No upgrade message.

## Fix applied (docs; reversible by the owner)

The published 1.x clients cannot be changed, and their error text comes from client-side constants. A Border-side error code would not change what they show. The minimal fix is in the documentation. In `docs/UPGRADE-2.0.md`, `docs/releases/2.0.0.md` and `docs/MOBILE-PLATFORM-LIMITS.md`, replace "a client older than 2.0 shows an upgrade message where it cannot work with a 2.0 Border" with:

> Clients older than 2.0 cannot sign in to a multi-user (named) Border, because named Borders do not issue one-use owner tickets. VS Code 1.6.x reports "did not advertise an available open-lab cloud Border" when you add the connection, or "The Border refused this request (HTTP 403)" when you sign in with a ticket. Mobile 1.0.x reports "The cloud Border refused access". Update every client to 2.0 before signing in to a multi-user Border. Open-lab Borders are unaffected (not re-verified).

An optional product follow-up, for future clients only: give the 2.0 clients a version or contract check that names the required client version when a Border advertises a contract newer than the client knows.

**Applied 2026-12-09 (coordinator):** the documentation fix above, in `docs/UPGRADE-2.0.md`, `docs/releases/2.0.0.md` and `docs/MOBILE-PLATFORM-LIMITS.md`. No product code changed. A client-side version check that names the required client version is a candidate for a later release.

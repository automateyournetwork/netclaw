# R16 client qualification

The client campaign ran on December 2, 2026, against the production protected HTTPS Border implementation and a private Keycloak 26.8.2 realm. The Border and realm used separate HTTPS origins and a campaign-specific trust anchor. Test accounts and private browser profiles belonged to the campaign.

| Client | Observed result |
| --- | --- |
| Chrome HUD | A permitted user chose the configured provider, signed in, reloaded the HUD and renewed through the provider. The local subject survived, the cookie rotated, and the stored eight-hour absolute deadline matched across both sessions. Ordinary sign-out removed access. The separate provider logout link reached Keycloak. A fresh browser could not sign in as the excluded visitor. |
| CLI on Node 24.19 | A CLI subprocess discovered the configured provider, displayed the verification URL and user code, and received a local named session after code entry and Keycloak sign-in in Chrome. A second interactive authorization renewed the CLI session. Status confirmed the subject and logout removed the saved session. |
| VS Code 1.148 on macOS | An isolated extension host used the normal connection picker and sign-in command. The user chose a second browser, entered the displayed device code and authenticated. The extension inspected the named Border session and signed out. A second run used the standard sign-in command to renew that same subject. The Border cookie rotated. Keycloak revoked the exact renewed session. The first subsequent editor session read returned 401 and the sign-in command displayed its original provider chooser. |
| iPhone 17 Pro simulator on iOS 26.5 | The native Border screen opened Safari for Keycloak sign-in. iOS returned through the registered reverse-domain URI and the client exchanged its one-use code with S256. The signed-in UI appeared and normal sign-out cleared it. A second native run renewed the same subject and rotated the Keychain cookie. Keycloak revoked only that renewed session. Returning to NetClaw from iOS Settings triggered a real HTTP 401 on the next session read. Mobile cleared the cookie and reopened its signed-out provider chooser. |

Focused regressions cover polling intervals, slowdowns, cancellation, denial, expiry, destination validation, secure cookie scope, explicit administrator linking and concurrent CLI session replacement. Mobile regressions cover the callback state, S256 proof, secure storage, a superseded attempt, background and foreground transitions, token reuse and expiry. Existing production client regressions cover isolation after local account switches and revocation.

The campaign found two issues that HTTP-only tests missed. The verification form needed a same-origin referrer policy so Chrome could send its Origin. A separate document between that form and the upstream authorization page kept the strict form destination policy compatible with a provider on another origin. The native callback also exposed competition between Flutter's automatic URL routing and the app's existing app_links handler. Both platform manifests give app_links ownership of deep links. [Flutter deep-link migration guidance](https://docs.flutter.dev/release/breaking-changes/deep-links-flag-change)

## Regression and retirement

| Local suite | Result |
| --- | --- |
| Protected HUD dashboard | 37 passed |
| VS Code extension on Node 24.19 | 232 passed, three skipped |
| Flutter | 537 passed |
| CLI device grants and private session storage | Four passed |

The Mobile acceptance used an iPhone 17 Pro simulator running iOS 26.5. Android's manifest registers the same reverse-domain URI. Physical iOS devices, Android emulators and physical Android devices were outside this qualification. The dedicated simulator, editor processes and user profiles, CLI state and private native build copies were removed. The private campaign retains the sanitized client receipts and suite logs under `native/`.

The SHA-256 digest of the private `native/client-receipts.json` index is `43cf9d8dae6b217123538017f1498093db9260ed8f1fc3188fad1ec06ec807a4`. The index covers each client witness, the regression counts and the client retirement record.

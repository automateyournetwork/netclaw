# R15b native client qualification

On November 29, 2026, two named accounts with the same display name used an isolated on-prem Border. The Border ran the production protected HTTPS service, the R15a identity bridge and a single-voter rqlite 10.8.1 content store. Both accounts signed in with their own credentials.

| Client | Observed through the client |
| --- | --- |
| Chrome 158 | Each account created a private conversation, read a native model reply and background job result, opened a pinned read-only SSH terminal and submitted a follow-up command on it. Both saved and edited text files and diagrams. Canvas drew the saved connections and exposed accessible text. A selected binary file downloaded byte-for-byte. |
| Two Chrome tabs | Two tabs edited the same file. The stale save returned HTTP 409 and the current revision survived. Signing out in one tab cleared the other tab’s open private reader. The next account saw its own directory. |
| VS Code 1.147 extension host | The normal private workspace command resumed a Chrome conversation, created a conversation, and switched accounts. An editor added a line to the original browser Canvas and verified its new revision. The native command control resumed an existing SSH terminal. Native file open and save dialogs round-tripped binary bytes. Signing out with a private webview open disposed the reader before the next account signed in. |
| iPhone 17 Pro simulator, iOS 26.5 | The app used its normal Border profile and native credential storage. Each account resumed its own Chrome conversation. The app created a private conversation and excluded the other account’s history after sign-out and sign-in. After Keychain restored the verified session, the engineer saved and reopened a Unicode Canvas revision, read the original SSH terminal, submitted another read-only command, and saw its pinned result in the app. |

The OpenClaw and Hermes witnesses used actual isolated runtimes and a deterministic local provider transport. Terminal witnesses used campaign SSH servers and separate pinned credentials. The runtime and cloud evidence in the main verification record covers provider execution and content placement separately.

## Regression coverage

All three clients verify the installation, named session and CSRF token for workspace reads and writes. The HA regression fixtures exercise the signed group pin and node-local sign-in. Other tests cover delayed delivery after logout or suspension, original-nonce retry, stale edits and keeping user text out of the recovery journal. Mobile also clears an expired private reader while idle.

Native platform acceptance covered macOS Chrome, the macOS VS Code extension host and the iOS simulator. The HUD suite covering protected operations and workspaces passed 36 tests on Node 24.19.0. The complete editor suite passed 230 tests on that runtime, with three platform skips. Flutter analysis passed and the full mobile suite passed 535 tests, including a real TLS socket regression for Unicode JSON. A simulator failure traced the previous loss of a diagram arrow to Dart’s default Latin-1 request writer. The production transport now sends explicit UTF-8 bytes.


## Retirement and private receipts

The campaign stopped its four standalone service processes and verified all five recorded local TCP ports closed. The dedicated simulator, its temporary build cache, five editor user profiles and the qualification watchers were retired. Private records remain under the campaign’s `native/` directory. `client-receipts.json` indexes the client witness and regression SHA-256 digests. `native-retired.json` contains the retirement checks.

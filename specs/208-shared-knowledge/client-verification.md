# R19 native client verification

On December 4, 2026, VS Code 1.149.0 on macOS and the production Flutter CloudOwnerScreen on an iPhone 17 Pro simulator running iOS 26.5 each completed the author, independent reviewer and reader workflow through the protected HTTPS workspace. Each used three separate named Border accounts, an account-owned R18 finding and a unique synthetic ISE proposal. The trusted profile read the qualification environment’s inventory and simulated identity service.

| Workflow | Observed in both clients |
| --- | --- |
| Author consent | The author opened an automatically suggested finding, edited a projection, read the exact recommendation, provenance and team audience, then cancelled. A different reviewer found no corresponding assignment. The author then selected a memory manually, previewed the new projection, submitted it and signed out. |
| Independent review | An ordinary reader’s search did not return the pending title. The assigned reviewer inspected the exact recommendation, source and digest and approved publication. The clients reread the assigned revision before opening its details and again before submitting the decision. |
| Scoped retrieval | A paraphrased question found the approved title. The reader saw provenance, reviewer, affected scope, confidence and the match explanation. The proposed remedy appeared after the successful fresh applicability check. Signing out cleared the knowledge screen. |

VS Code passed the TypeScript check, extension build and 238 tests, with three existing skips. Flutter analysis returned no issues and all 550 unit and widget tests passed. Both suites included focused assertions for a changed review digest and a stale verification response containing a remedy. Those controlled cases refused the decision and withheld the remedy, respectively.

The editor observer exercised the real extension host, workbench sign-in, named workspace selector and team knowledge webview. The Flutter observer ran on the iOS simulator, entered credentials through the normal app, switched accounts and tapped the production controls. Account sign-ins were spaced to respect the shared Border rate limit. Earlier qualification proposals created against an earlier authority revision were preserved. An early iOS build needed a format-valid synthetic Firebase configuration for the application to launch.

## Reproduction

Use a fresh HTTPS Border with the R19 workspace capability, a verified observation profile, an author with a reusable personal memory, an independently attested Approver, and a reader with the appropriate read and diagnose grants. The shared fixtures used the profile `ise-auth-case` and a synthetic source containing the author’s username followed by “investigated”. The verification profile must currently match the incident condition. [Workspace contract](contracts/workspace.md)

Run the tracked cloud-editor launcher with `NETCLAW_CLOUD_SCENARIO=team-knowledge`, the installed VS Code executable, the private CA in `NODE_EXTRA_CA_CERTS` and a short private editor user directory. The private config supplies `origin`, `profile`, `author`, `reviewer`, `reader` and a `passwordFiles` mapping from username to private password-file path. [Extension-host observer](../../extensions/netclaw-vscode/test/editor-team-knowledge.cjs)

Run `flutter test integration_test/team_knowledge_test.dart -d <simulator-id>`. Once the app creates `Documents/r19-ready`, provide a private `Documents/r19-input.json` with `origin`, `installation`, `ca`, `profile`, the three role usernames, and each username’s password under its own key. The app consumes the input. The integration-runner log records the completed exercise. [iOS simulator observer](../../mobile/netclaw-mobile/integration_test/team_knowledge_test.dart)

## Private receipts

The evidence directory is `~/.local/share/netclaw/spec208-native-20261204/`. The dedicated simulator, five temporary editor user directories and synthetic source plist were removed after qualification.

| Receipt | SHA-256 |
| --- | --- |
| `editor-UcVSMH/result-1796421971468.json` | `774caa4fa4e3b253df18518bc8add0fc9ef3dd811ad371599ebada3ee895af3d` |
| `ios-integration-final.log` | `6e6f11da5ae26c5955addaf25407767cc9f1201e843e862c049a23db55eaa77a` |
| `editor-suite.log` | `9467aa0e8220ae9ad4300d647a39769a795a1de2655d9f5c64800aff97e5d473` |
| `mobile-suite.log` | `483e63c6af8aa1d3e14ceb35558b0514a673a9d7444ad845527d5710ff4888f1` |
| `analyze.log` | `dc702e5da4a3800ef6a0e1df1187238c60ed222670d31defa347f6463c81a41e` |
| `retirement.json` | `fb3433078ba326674cc759ed8272d7b9d997e070313948b7260fc3befc5e2e32` |

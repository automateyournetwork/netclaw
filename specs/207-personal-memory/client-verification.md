# R18 native client qualification · December 4, 2026

**VS Code and Mobile passed their R18 client workflows against a live protected HTTPS Border.** Each client used two independent named accounts and its own capture from the runtime qualification. The ordinary private workspace only offered memory controls once the Border advertised schema 1. No client request supplied a subject or collection selector. [Workspace contract](contracts/workspace.md)

| Client | Observed outcome |
| --- | --- |
| VS Code 1.149.0 on macOS | A real extension host opened Personal memory from the named workspace. The operator searched for a previously captured finding, opened its full reader, corrected it and saved a fresh JSON export through VS Code’s native destination picker. The observer found the corrected content in the resulting file. Cancelling erasure kept the record. After sign-out, a second named user saw its own finding and a search for the first user’s correction returned zero matches. The original user signed back in, confirmed erasure and saw the record disappear. |
| iPhone 17 Pro simulator, iOS 26.5 | The Flutter integration runner mounted the production CloudOwnerScreen. Both accounts used real sign-in, session storage, HTTPS workspace actions and the normal Flutter controls. The user read the source reference, searched, corrected and exported the record. The observer inspected the UTF-8 JSON file at the share-plugin boundary and confirmed the temporary file disappeared after the handoff. It substituted the platform share response, so the system share sheet and any external destination were outside this run. Cancellation preserved the record, account switching cleared it, the foreign search returned zero results, and the original user confirmed erasure. |

VS Code passed type checking, its extension build and 236 unit tests with three skips. The focused cases covered account loss during the save picker, a record expiring during correction, and limiting a fresh export to the documented fields. Flutter analysis passed and all 548 unit and widget tests passed. The two added Mobile cases advanced the clock to the exact retention boundary with a correction open and verified that a rejected stale revision cleared its draft after one attempt. Physical iOS and Android were outside the native campaign.

The first editor profile exceeded the macOS Unix socket path limit before launch. The tracked launcher used a short, private user directory. A later fresh launch needed the same Node TLS transport settings as the existing HA qualification to trust the private CA. The final tracked launcher passed with a newly captured record. The clean simulator build required the existing ignored Firebase configuration file. An isolated synthetic plist satisfied the build input. The simulator, four dedicated editor user profiles, temporary fixture listener and synthetic plist were retired.

## Reproduce the client exercises

Build the extension using the repository-supported Node runtime. Select `NETCLAW_CLOUD_SCENARIO=personal-memory` in the [cloud-editor launcher](../../extensions/netclaw-vscode/scripts/cloud-editor.mjs). Its owner-private config carries the protected origin, two named usernames in `first` and `second`, and a `passwordFiles` map pointing to private credential files. Supply the campaign CA via `NODE_EXTRA_CA_CERTS`. Each test account starts with a distinct synthetic finding containing its username and the phrase “Amber cable”. Use fresh test accounts because the successful exercise erases the first account’s test finding. [Extension-host observer](../../extensions/netclaw-vscode/test/editor-personal-memory.cjs)

Use a fresh simulator and run `flutter test integration_test/personal_memory_test.dart -d <simulator-id>`. Once the running app writes `Documents/r18-ready`, deliver its private `r18-input.json` containing the origin, installation, CA PEM, two usernames in `first` and `second`, and each username’s test password under its own key. The app consumes the input and produces a bounded outcome receipt. [Mobile integration test](../../mobile/netclaw-mobile/integration_test/personal_memory_test.dart)

## Private evidence

The original receipts and logs are retained under `~/.local/share/netclaw/spec207-personal-memory-20261204/native-evidence/`.

| Exercise | Private relative file | SHA-256 |
| --- | --- | --- |
| VS Code extension host | `editor-verified/result-1796417846839.json` | `035896148e13aaaa16ca7f04ed5def7eea8b550ac7751d2cbda4e9725eaa65d7` |
| VS Code selected JSON export | `editor-verified/personal-memories.json` | `460439ea8bf8cb74cf4195020a5c1c2181459d184f58df41a3024b57541eaf41` |
| VS Code full unit suite | `extension-suite-final.log` | `bad4862c07d797c5ba8eca2cdded3ff5635bade18a40daf0d2ce1d7c6dd3a0d9` |
| VS Code boundary tests | `editor-boundaries.log` | `859d4b56611576a4d29c4812fb40acea1acc9221e66133074953977b014bf5da` |
| iPhone simulator | `ios-result.json` | `925f3df2265dc87394abe34d17061324cbb7f4ddc4c267a175922bb18427d1f7` |
| Mobile full unit and widget suite | `mobile-suite.log` | `66069561a0767f2e64850116707261d2d1d00530823cbc7787030af51c934747` |
| Mobile expiry and concurrent revision | `mobile-expiry.log` | `19accfb8c9171e4acfa98de44841e958c875ea83861dde79c7adee4ddf574eed` |
| Flutter analyzer | `flutter-analysis.log` | `8093d948c688fb5e06ee81e1ffa8d2ee20ee910142ebb1d76e888f782f037da3` |
| Dedicated fixture retirement | `retirement.json` | `967396d220b3274b7c137cf4a2de86a9ebf752b0da84ef6ed4c78c2853c838e7` |

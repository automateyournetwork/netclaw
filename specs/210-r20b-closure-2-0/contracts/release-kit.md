# Contract: 2.0 release kit

| Component | Version file | 1.x → 2.0 |
|---|---|---|
| Border/installer | `VERSION`, `CHANGELOG.md` | 1.27.1 → 2.0.0 |
| HUD | `ui/netclaw-visual/package.json` (+lock) | 1.0.0 → 2.0.0 |
| VS Code | `extensions/netclaw-vscode/package.json` (+lock, README, CHANGELOG) | 1.6.2 → 2.0.0 |
| Mobile | `mobile/netclaw-mobile/pubspec.yaml` | 1.0.4+7 → 2.0.0+8 |

- `prepare-release.py --check` and `release-metadata.yml` accept `2.x.y`. The tag pattern is `v[12].*.*`.
- Artifacts are built locally: the `.vsix`, the HUD `dist`, the iOS simulator `.app` and the Android debug APK.
- `release/reverify-checklist.md` lists each client check with its outcome against the built artifacts.
- **Forbidden without owner approval at that moment:** `git tag`, `vsce publish`, App Store or TestFlight upload, release push, announcement.

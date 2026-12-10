# NetClaw Mobile changelog

## 2.0.0 (build 8) — NetClaw 2.0 (prepared, not uploaded; App Store and TestFlight release gate applies)

- **Version check:** if the app is older than the Border's `netclaw.minimumClient`, it says so and offers **Update NetClaw**, which opens a store listing built into the app. A 1.x Border still connects, with an upgrade notice.
- **Remove this device** now also deletes the device identity key from the iOS Keychain and Android Keystore, after the phone's local data is cleared (CLI-04, spec 210 T027).
- Named sign-in to a 2.0 cloud Border, with the current user, role and Personal/Shared views (specs 202–209; qualified on a physical iPhone in spec 209 T065).
- Platform limits: see [Mobile platform limits](../../docs/MOBILE-PLATFORM-LIMITS.md). Android is unqualified.

## 1.0.4 (build 7)

Previous release; see the [Mobile README](README.md).

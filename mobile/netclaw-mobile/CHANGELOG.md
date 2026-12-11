# NetClaw Mobile changelog

## 2.0.0 (build 9) — NetClaw 2.0 (prepared, not uploaded; App Store and TestFlight release gate applies)

Build 9 supersedes an unpublished pre-security-audit build 8, which must not be uploaded.

- **Signed push (spec 211, F-022):** the Border signs every push payload with its own ECDSA P-256 push key, which the phone receives over the authenticated enrollment/hello channel. Before anything enters the feed, approvals or a deep link, the phone checks the member, key id, a ±300 s time window, the signature and a single-use nonce. An unsigned or invalid payload shows only a generic notice ("New activity on your Border"), and the content arrives by replay over the authenticated channel. Older Borders keep working through replay.
- **Version check:** if the app is older than the Border's `netclaw.minimumClient`, it says so and offers **Update NetClaw**, which opens a store listing built into the app. A 1.x Border still connects, with an upgrade notice.
- **Remove this device** now also deletes the device identity key from the iOS Keychain and Android Keystore, after the phone's local data is cleared (CLI-04, spec 210 T027).
- Named sign-in to a 2.0 cloud Border, with the current user, role and Personal/Shared views (specs 202–209; qualified on a physical iPhone in spec 209 T065).
- Platform limits: see [Mobile platform limits](../../docs/MOBILE-PLATFORM-LIMITS.md). Android is unqualified.

## 1.0.4 (build 7)

Previous release; see the [Mobile README](README.md).

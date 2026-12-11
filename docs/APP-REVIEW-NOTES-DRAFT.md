# App Review notes — Mobile 2.0.0 (9)

Draft for the 2.0.0 submission (build 9). Not yet submitted: each upload and submission needs the
owner's approval. Contact information remains private in App Store Connect.

NetClaw Mobile is a companion for NetClaw software that an operator runs on their own
infrastructure (a "Border"). It is not a hosted service, and the developer runs no account
system: every account belongs to the operator's own Border.

## How sign-in works in 2.0

A NetClaw 2.0 Border can be multi-user. The app supports two ways in:

1. **Named sign-in to a cloud Border.** Enter the Border's HTTPS address, check the origin and
   installation the app shows, then sign in with a **username and password** for a local account
   on that Border, or choose the Border's company sign-in provider (Microsoft Entra ID, Google,
   GitHub, Sign in with Apple or another OIDC provider). Company sign-in opens the system browser
   and returns to the app. Accounts are created by the Border's administrator; the app has no
   sign-up screen.
2. **QR enrollment** (as in 1.0.4). The operator generates a fresh, single-use QR code in the
   NetClaw HUD or VS Code; scanning it creates a device identity scoped to that Border. QR codes
   expire, so a screenshot of an old code cannot provide access.

After sign-in the app shows the current user, role and sign-in method, labels content Personal or
Shared, and hides actions the role does not allow. Notifications are signed by the Border and
verified by the app before their content is shown. If the app is older than the Border's minimum
client version, it says so and offers **Update NetClaw**, which opens the store listing built into
the app.

Without an operator-managed Border the app stays at onboarding, which explains the companion
requirement.

## Demo access for App Review

> **OWNER TO SUPPLY before submission:** a reachable demo NetClaw 2.0 Border (HTTPS address and
> the installation id the app will show) and a demo **local account** (username and password)
> with a non-administrator role, for example Viewer or Engineer. Enter them in App Store Connect
> → App Review Information → Sign-in required, not in this repository. Keep the Border and
> account available until review completes, and remove or rotate the account afterwards.

## References

- [Mobile changelog](../mobile/netclaw-mobile/CHANGELOG.md)
- [NetClaw 2.0.0 release notes](releases/2.0.0.md)
- [Mobile platform limits](MOBILE-PLATFORM-LIMITS.md)
- Previous submission (1.0.4, build 7): [release evidence](../specs/175-cloud-mobile-enrollment/release-verification.md)

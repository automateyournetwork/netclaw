# NetClaw Mobile: platform limits (2.0)

This page says what was qualified, where, and what was not. "Physical" means a real phone, "simulator" an iOS Simulator, and "emulator" an Android Emulator. "Unqualified" means it is implemented and covered by automated tests but has not been shown working on that platform.

## iOS

| Journey | Physical iPhone | Simulator | Evidence |
|---|---|---|---|
| Local sign-in, current user and role shown | **Qualified** (iPhone 13, iOS 27.2.1, release build, against a cloud Border behind a load balancer) | Qualified | Spec 209 T065 |
| Personal vs shared views | **Qualified** | Qualified | Spec 209 T065 |
| Reconnect after airplane mode, Wi-Fi loss and screen lock | **Qualified** | n/a | Spec 209 T065 |
| Sign-out with server-side logout | **Qualified** (confirmed in the Border audit) | Qualified | Spec 209 T065 |
| Company sign-in (SSO), Entra with MFA | Shown in the iPhone **web client** (Safari); not separately shown in the native app | Qualified | Spec 209 T065 |
| Approval with Face ID or passcode, and the method recorded | Unqualified (owner decision) | Qualified by tests | Spec 209 T024/T024a |
| Personal memory and team knowledge: read and erase | Unqualified (owner decision) | Qualified by tests | Spec 209 T024 |
| Remove connection / Remove this device, including deleting the device identity key | Unqualified | Qualified by tests with a platform-channel fake | Spec 210 T027 |
| QR enrollment with the physical camera; Secure Enclave key | Unqualified | Simulator uses generated QR images | Spec 175 |

## Android

**Android is declared unqualified for 2.0.** No physical Android device was offered for testing. What has been shown:
- debug builds install and run on an Android Emulator (API 34);
- enrollment and an `ask` round trip against a throwaway Border.

Not exercised on Android:
- AndroidKeyStore key generation and signing end to end;
- biometric approval;
- real camera capture;
- the multi-user cloud journeys.

## Paths that do not apply to a protected (multi-user) Border

A protected Border issues no edge enrollment. Edge-only paths are therefore not available on a multi-user Border and are unqualified there. These are device binding through edge enrollment, edge confirmation recording, and "Remove this device" for an edge-enrolled phone. The cloud sign-in paths above are the multi-user route.

## Versions

Mobile ships as **2.0.0** with the 2.0 Border, HUD and VS Code extension. An app older than 2.0 (for example 1.0.4) cannot sign in to a multi-user Border. It shows "The cloud Border refused access", because it was released before the version check. Update the app before signing in to a 2.0 multi-user Border. From 2.0 on, an outdated app says "This Border needs a newer NetClaw app" and shows an **Update NetClaw** button. The button opens the store listing built into the app, never an address supplied by a Border. A 2.0 app on a 1.x Border shows an upgrade notice. App Store and TestFlight releases are made only with the owner's approval.

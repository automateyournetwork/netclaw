# Implementation plan · R16
Use existing protected Border ingress, R15 identity authority, workspace subject binding, and installation-bound clients. No provider SDK in the client. A system browser talks to the identity provider. Only the trusted Border exchanges codes and asks its account authority to issue a session.

## Constitution and boundaries
Protected Border role and private home validation precede mounting login. Risk members expose zero human entry points. Sessions and account mutations require the existing authority. Public output omits tokens, secrets, directory membership and personal identifiers other than the signed-in user's display. Retain local emergency custody, bounded operations, immutable audit and the release hold. Local regression runs and independently observed acceptance provide evidence.

## Delivery sequence
1. Fix scope and cross-check the roadmap, HA topology and client requirements.
2. Implement provider configuration, verification and directory policies. Implement account binding, group leases, revocation and local recovery.
3. Mount browser, device and Mobile flows at protected ingress. Use one-use transactions and pin the selected origin. Add client login, renewal and management.
4. Exercise focused regressions and a real isolated HTTPS Keycloak realm. Exercise group isolation and client handoffs. Run full relevant suites.
5. Complete approved live provider registrations, human sign-ins and restriction tests. Review discrepancies in bounded Ralph iterations before recording closure.

## Technology and layout
Existing Python federation authority, etcd quorum, Node/Express HUD, TypeScript VS Code, Dart Mobile and Node CLI. Provider adapters and grant handling live in the HUD server. HA transaction storage uses the existing authenticated SQL cohort adapter. A standalone Border uses its private SQLite store. Native clients only see display data and their own issued session. See the contracts, data model, and qualification record in this directory.

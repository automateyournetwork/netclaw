# Border login contract
Only a protected named Border serves these routes. Client API requests pin the installation and, for HA, the group ID and generation. Mutations use a matching Origin or the native bootstrap header. Link mutations also require a current administrator session and CSRF.

| Method and route | Contract |
| --- | --- |
| GET /api/hud/sso/providers | Bounded list of configured IDs and display labels. |
| POST /api/hud/sso/start | Provider ID and optional renewal flag. Return a same-Border launch URL. |
| POST /api/hud/sso/device | Provider, S256 challenge and client type. Renewal includes the active session, its CSRF and renew=true. Editor/CLI receive device and display codes, verification URI, expiry and polling interval. Mobile sends state and receives a trusted launch URL. |
| POST /api/hud/sso/token | Device code plus verifier, or Mobile one-use code plus state and verifier. Return the existing R15 named-session projection and secure cookie. |
| POST /api/hud/sso/link | Explicit link/unlink with named account, issuer and subject. Return confirmed update. |
| POST /auth/sso/backchannel/{provider} | Verify the signed provider logout event, audience and lifetime. Revoke the matching upstream session or subject within the group. |
| GET /auth/sso/signed-out | Static completion landing after an optional provider sign-out. |
| GET /auth/sso/callback/{provider} | Trusted provider return. Enforce the transaction, browser binding, provider and expiry before completing. |

The canonical callback can be served by a group Border at the configured HTTPS login origin. Redirect only to origins committed in the issuing transaction. Mobile callback uses the fixed ca.automateyournetwork.netclaw.mobile:/sso/complete URI. Keep grants and secrets out of logs, evidence, extension state and source.

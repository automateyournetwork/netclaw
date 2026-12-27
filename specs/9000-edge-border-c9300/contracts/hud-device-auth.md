# Contract: HUD sign-in delegated to the switch

1. `GET /` over TLS (certificate for `netclawoncatalyst.automateyournetwork.com`) serves only the sign-in page; every other route returns 401 until a session exists.
2. `POST /auth/login {username, password}`:
   - rate limit per source address (default 5 failures / 5 min, then block 5 min); generic failure message; log source and username (never the password);
   - authenticate to the switch over SSH with the supplied credentials, so the switch's AAA (local, TACACS+, RADIUS) is the single decision point;
   - on success read `show privilege`; map 15 -> `approver`, 1-14 -> `read-only`, 0 -> refuse.
3. Response: short-lived signed session token (cookie, `HttpOnly`, `Secure`, `SameSite=Strict`); idle timeout default 15 min; re-authentication to resume.
4. `POST /auth/logout` invalidates the session. Credentials are used for the check only and are not stored; the Border's own device access uses the service credentials from the environment.
5. If the switch is unreachable the sign-in fails closed with a clear "device unreachable" message; it never falls back to open access.
6. Every success, failure, block and logout is an audit record with source address and device identity.

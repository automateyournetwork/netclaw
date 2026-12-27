# NetClaw Mobile on the Edge Border (CatClaw)

Enroll the NetClaw Mobile app to an Edge Border, and only let a phone in after it signs in with the **host parent device**
(the Catalyst switch's own login). Once enrolled, the app shows a CatClaw area with the same health and evidence as `/edge`.

Status: **built and tested offline; not run against a real phone or a real switch.** See "Verified and not verified".

## Flow

1. An operator signed in to `/edge` with **privilege 15** opens **Mobile** (`/edge/mobile`) and presses *Create enrollment code*.
2. The page shows a QR, a 5-minute countdown, and the same content as one line of text for *Enter manually*. The code is
   single use and a new code replaces the old one.
3. In the app: *Scan Border QR Code*. The QR carries `host_login: true`, `catclaw: true`, the switch display name and the Edge origin.
4. The app shows **Sign in to \<switch\>** (username, password, plain-words explanation). Nothing is dialed or saved before that.
5. The app sends the login inside the `in2n/enroll` request (wss). The **Border** checks it against the switch (read-only login
   test), reads the account's privilege, pins the phone's device key (TOFU, as before), and records who enrolled the phone and at
   what privilege. The password is discarded.
6. Wrong login: nothing is enrolled, the code is **not** spent, the app stays on the sign-in screen with the reason in plain words.

### Is there a way to force sign-in with the host parent device after the QR? Yes.

The Border enforces it, not the phone. With `NETCLAW_EDGE_REQUIRE_HOST_LOGIN` on (the default on an Edge Border), `in2n/enroll`
is refused with `host_login_required` unless a valid switch username/password accompanies the token and the device-key proof.
A modified app, an old app, or a copied QR cannot skip it. Codes made by `risk token --edge` are refused on such a Border too.

## Security model

| Property | How |
|---|---|
| Who may mint a code | `/edge` session with privilege 15, header `X-Edge-Action: mobile`, 10 codes per 10 min per session |
| Code | single use, 5 min (`ttl_seconds` 30-900 on the daemon), only the hash is stored, never audited or logged |
| Login check | `bgp/federation/host_login.py`: `show privilege` over SSH on `C9K_HOST`, or the Edge sign-in backends (TACACS+/RADIUS) via `NETCLAW_EDGE_HOST_LOGIN_CHECKER=mobile_enroll:host_login_checker` |
| Password | only in the wss request and one checker call; not stored, logged, audited or echoed; strings are redacted in the app |
| Lockout | 5 failures in 5 min locks the source IP, the user name and the code for 5 min. Checked **before** the switch is contacted |
| No password oracle | the switch is only contacted for a still-usable code from a phone that proved key possession |
| Fail closed | no checker, unreachable switch, HA cluster Border: refused (`host_login_unavailable`), never "no login" |
| Privilege 15 | the phone may resolve approvals (still behind the app's biometric confirmation, spec 068) |
| Privilege 1-14 | ask-only: questions and alerts; `n2n/edge/approval_resolve` is refused with a plain message |
| Privilege 0 / none | refused, nothing enrolled |
| Record | additive `member` columns `host_login_user`, `host_login_privilege`, `host_login_at` (idempotent migration), audit row `enroll_host_login` with the user name and privilege only |

The app's mapping of privilege to `member.scope` was **not** done with scope entries: scope entries are routed as skills, so a
marker there would show up as a skill. The privilege lives in its own column and is enforced at the one approval method.

Logging rule: the `websockets` library logs raw frames at DEBUG. Keep that logger at INFO or higher on a Border that uses host login.

Lockout state is in memory: a Border restart clears it. Locking a user name stops that user's phone enrollment for 5 minutes;
it does not touch their switch account.

## What the phone can do

| | Privilege 15 | Privilege 1-14 |
|---|---|---|
| Ask NetClaw, receive alerts, CatClaw read-only screens, embedded pages (read session) | yes | yes |
| Resolve approvals (biometric) | yes | no |
| Open `/edge` with change access (biometric, write session) | yes | no (`privilege` refusal) |

Revoke a phone on `/edge/mobile`: the device key is unpinned, its channel closes, and the web sessions the Border minted for it
end at once (when revoked on that page; otherwise within 10 minutes).

## CatClaw area in the app

Detected from the QR (`catclaw: true`, remembered with the enrollment) and from `GET <edge origin>/api/runtime`
`capabilities.edgeProfile = {schema: 1, features: [...]}`. Either is enough; an absent marker is tolerated (all routes assumed).
An ordinary Border never shows it: the CatClaw button needs a stored `catclaw` flag.

Screens (app bar paw icon): status header (red/yellow/green plus its one-sentence reason, polls every 20 s) and tabs
**Findings** (by severity then card), **Timeline** (episodes, expandable evidence, window 1h/6h/24h/7d, severity filter),
**Cards** (each check with its sentence, *Why?* evidence, *Ask NetClaw* box when `explain_ask` is available, read-only),
**Members** (cold/warm/hot, NCFED remote members), **Routing** (neighbours), **Time & Border** (NTP / clock / container checks).
Menu: embedded `/edge`, `/edge/viz`, `/chat`, and `/edge` with change access.

Web session: the phone calls `POST /edge/api/mobile/session/challenge`, signs `netclaw.edge.web-session/v1\0 + nonce` with its
device key, and posts it to `POST /edge/api/mobile/session`. The Border has the daemon verify it against the pinned key
(`POST /n2n/mobile/device-proof`) and returns a 10-minute cookie. Read scope for everyone; write scope only after the app's
biometric confirmation **and** only for a privilege-15 phone. The WebView accepts only the Border's own https origin and has
no JavaScript channel. The cookie value is in memory and handed to the WebView cookie store; the switch password is never
involved. `webview_flutter` is a new dependency (`pubspec.yaml`, `^4.9.0`); run `flutter pub get`.

Red alert: while the app runs, a transition to red posts a local notification (`CatClawColourWatcher`, once per change).

## Endpoints

Edge (`mobile_enroll.routes(rt, need)`): `GET /edge/mobile`, `/edge/mobile/mobile.js|.css`, `GET /edge/api/mobile/devices`,
`POST /edge/api/mobile/token`, `POST /edge/api/mobile/revoke`, `POST /edge/api/mobile/session/challenge`,
`POST /edge/api/mobile/session`, `GET /edge/api/mobile/catclaw`.
Daemon (additive): `POST /n2n/mobile/enrollment/host-login`, `POST /n2n/mobile/device-proof`; `GET /n2n/members` gains
`host_login_user`, `host_login_privilege`, `enrolled_at`.

## Wiring (done by the owner of `edge_app_main.py` / `hud_page.py`)

```python
import mobile_enroll                                   # edge_app_main.py, next to the viz block
routes.extend(mobile_enroll.routes(rt, need))
```
```html
<li><a href=/edge/mobile><span class=ico aria-hidden=true>&#x1F4F1;</span>Mobile</a></li>   <!-- hud_page.py side nav, under Open -->
```
Daemon environment on the Edge Border: `NETCLAW_EDGE_HOST_LOGIN_CHECKER=mobile_enroll:host_login_checker` (needs
`catalyst-edge-mcp` on the daemon's `PYTHONPATH`) or rely on the built-in SSH checker (needs `paramiko` in the daemon's
Python and `C9K_HOST`). Optional: `NETCLAW_EDGE_PUBLIC_ORIGIN=https://<name>:8443`, `NETCLAW_EDGE_SWITCH_NAME`.
The QR itself is drawn by the daemon (`qrcode`, already in `protocol-mcp/requirements.txt`); `catalyst-edge-mcp` needs nothing
new. If the daemon lacks `qrcode`, the page still works through the manual text.

## Honest limits

- The phone must reach the Border's address. The enrollment socket (`N2N_EDGE_WS_PORT`) and the Edge origin must both be
  reachable and the TLS name must verify against a public CA (`wss://<claw_domain>`). A switch on a private LAN needs a
  reachable name (today a tunnel through the Mac, or a public name).
- The Edge origin is taken from `NETCLAW_EDGE_PUBLIC_ORIGIN` or the host you used to open `/edge/mobile`, and the app requires it
  to be the same name as the enrollment domain.
- The biometric gate for write sessions is the phone's report, the same trust model as approvals.
- Cluster (HA) and protected-mode Borders are not covered: host login is refused there rather than skipped.
- Notification while the app is closed needs a Border-side push when the colour turns red. **Designed, not built** (needs a hook
  in `catclaw_health` calling the daemon's `/n2n/edge/push`).
- Card ids for *Time & Border* are matched by name (`ntp|time|clock|border|container|iox`); the real ids are unverified.

## Verified and not verified

Verified (offline):
- Python: `tests/n2n/test_edge_host_login.py` (12), `tests/catalyst_edge/test_mobile_enroll.py` (11), existing edge enrollment
  tests (`test_edge_enrollment`, `test_mobile_enrollment_175`, `test_enrollment`, ...) still pass. Run with
  `PYTHONPATH=mcp-servers/protocol-mcp:tests/n2n python -m pytest tests/n2n/test_edge_host_login.py` (needs `qrcode` for the 175 suite).
- Dart: `test/host_login_enrollment_test.dart` (12) and `test/catclaw_test.dart` (19), plus the existing suite, run with
  `flutter test` against a scratch copy whose dependency versions were loosened (the repo's own `pubspec.lock` cannot be solved
  with the Flutter installed here: path_provider needs a newer SDK). Three suites need repo paths outside the app and fail only in
  that scratch layout.
Not verified: a real phone, a real switch login, the QR scanned from the page, WebView behaviour on iOS and Android (cookie
store, `WebViewCookieManager` cannot mark cookies Secure/HttpOnly), the daemon's checker on the box, local notification
delivery, the Time & Border card ids, behaviour behind a real TLS front door.

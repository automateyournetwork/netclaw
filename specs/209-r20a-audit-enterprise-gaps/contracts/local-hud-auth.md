# Contract: local single-user HUD authentication (FR-004)

- **Key file:** `<home>/netclaw-hud/local-access.json` (mode 0600). A file at any looser mode stops startup.
- **Browser bootstrap:** `GET /api/hud/local/open?c=<nonce>.<exp>.<mac>`.
  - `mac = HMAC-SHA256(key, "netclaw-hud-open-v1|"+installationId+"|"+nonce+"|"+exp)`.
  - `exp ≤ now+120 s`, and each nonce works once.
  - `Sec-Fetch-Site` must be `none` or `same-origin`.
  - On success: `303 /`, the `nc_hud_<installation>` cookie (HttpOnly; SameSite=Strict; Path=/), `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
  - Any other request gets 401.
- **Non-browser sessions:** `POST /api/hud/session` requires `X-NetClaw-Local-Key: <key>`.
- **Every other `/api/*` route:** requires an authenticated binding cookie or the key header, else 401 `local_auth_required`. Exempt: `GET /api/runtime`, the open route, and documentation GETs.
- **`/ws` upgrade:** requires the cookie, and each `terminal:connect` re-checks it.
- **`PUT /api/env`:** accepts only keys in `ENV_MAP` (400 `env_key_not_declared` otherwise).
- **Client `assistant` turns (HUD-12):** never reach the gateway on an existing owned thread; there the gateway transcript is authoritative and only the newest user turn is forwarded. A brand-new thread (a canvas branch) may carry its seed. Without an owned thread, only user turns are accepted. Refusing every assistant turn outright was rejected because canvas branches seed a new thread with the parent's history.
- **CLI:** `netclaw hud open` mints and opens a fresh URL.
- **Dated exception:** `NETCLAW_HUD_LEGACY_LOCAL=1` (off by default) accepts the pre-2.0 cookie flow with a logged deprecation warning on every use. It is removed in R20B before 2.0 ships. The route sweep (T009b) runs in both flag states, and the flag-off state is authoritative.

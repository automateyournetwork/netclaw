# Contract: daemon HTTP API authentication (FR-001)

Applies to every request to `127.0.0.1:${BGP_API_PORT:-8179}`, with no exemption.

| Check, in order | Failure |
|---|---|
| Duplicate `host`, `origin`, `content-type`, `content-length` or `x-netclaw-daemon-key`; any `transfer-encoding` | 400 `bad_request` |
| `Host` ∉ {`127.0.0.1:<port>`, `localhost:<port>`} | 421 `host_refused` |
| Any `Origin`, `Sec-Fetch-*` or `Cookie` header | 403 `browser_refused` |
| Missing, non-ASCII, over-long or mismatched `X-NetClaw-Daemon-Key` (constant-time compare) | 401 `daemon_unauthorized` |
| Body present and `Content-Type` is not `application/json` (optional `;charset=utf-8`) | 415 `unsupported_media_type` |
| Body larger than 4 MiB | 413 |
| Body is not a JSON object | 400 `invalid_json` |
| `OPTIONS` | 405 |

On a refusal the route handler is never invoked and no state changes.

**Key file:** `<runtime.home>/netclaw-federation/daemon-api.env`. It must be a regular file, owned by the service user, mode 0600, not a symlink, and contain one line `NETCLAW_DAEMON_API_KEY=…`. If any of that fails, the daemon refuses to start.

**Callers:** callers locate the file through `NETCLAW_DAEMON_API_KEY_FILE` or the runtime-home default. The key never travels in argv, `.env` or `openclaw.json`.

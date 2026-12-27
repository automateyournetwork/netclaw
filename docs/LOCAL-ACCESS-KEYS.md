# Local access keys: the daemon API and the local HUD

NetClaw 2.0 (spec 209) puts a key on both local control surfaces. Earlier, anything that could reach the loopback ports could use them (audit findings A-03 and A-08). Each key is created on first start, is private to the service user, and never leaves the machine.

| Surface | Key file | Header | How you use it |
|---|---|---|---|
| Daemon HTTP API (`127.0.0.1:8179`) | `<home>/netclaw-federation/daemon-api.env` | `X-NetClaw-Daemon-Key` | `netclaw daemon-api GET /status` |
| Local single-user HUD | `<home>/netclaw-hud/local-access.json` | `X-NetClaw-Local-Key` | `netclaw hud open` |

`<home>` is the selected runtime home: `~/.openclaw` for OpenClaw, or the Hermes home.

## File rules

Both files must be regular files: not symlinks, not hard-linked, owned by the service user, and mode `0600` in a `0700` directory. An unsafe file stops the service from starting. NetClaw never loosens the permissions for you.

- `daemon-api.env` holds one line, `NETCLAW_DAEMON_API_KEY=<random token>`. Set `NETCLAW_DAEMON_API_KEY_FILE` to use another location, for example a secrets mount.
- `local-access.json` is `{"schemaVersion":1,"installationId":"…","key":"<64 hex>"}`. The installation id must match the HUD's. A file copied from another installation is refused.

**Rotating keys:**
- **Daemon key:** run `python3 scripts/federation-control.py rotate-api-key`. The file is replaced atomically and the running daemon picks up the new key without a restart.
- **Local HUD key:** stop the HUD, delete the file and start the HUD again. A new key is created, and existing browser bindings stop working.

## The daemon API: `netclaw daemon-api`

```bash
netclaw daemon-api GET /status
netclaw daemon-api POST /some/route '{"field":"value"}'   # METHOD PATH [JSON]
```

Use this command instead of raw `curl`. It reads the key with shell builtins and passes it to curl through a header file, so the key never appears in `ps` output or in the environment. A request without the key gets `401`. The daemon also refuses invalid JSON bodies with `400 invalid_json`.

## The local HUD: `netclaw hud open`

Every `/api` route of the local HUD needs one of these:
- the owner's binding cookie, set when a browser opens a sign-in link;
- the key in `X-NetClaw-Local-Key`, for non-browser clients such as the VS Code extension, which reads the file itself.

`netclaw hud open` mints a **single-use link that is valid for 2 minutes** and opens it in the default browser. Use `netclaw hud open --print` to print the link instead. The HUD prints one link at start-up. Later sign-ins use `netclaw hud open` again.

`NETCLAW_HUD_LEGACY_LOCAL`, the pre-2.0 switch that restored key-less access, was **removed in NetClaw 2.0**. If it is still set, the HUD refuses to start with `legacy_local_removed`. Unset it, update older clients (the VS Code extension reads the key file itself), and use `netclaw hud open` to sign a browser in.

### Upgrading local HUD sessions (spec 293)

End any active Pal sessions before upgrading or rotating a key. Pal ties the
session and its balance confirmation to the old cookie. Confirm the balance
again before starting another Pal session.

Restart the HUD after upgrading. Sign in again with `netclaw hud open` or your
Itential Platform. Existing untagged sessions require fresh authentication.
For a still-valid local binding, open the link in the same browser to move its
conversations to a new cookie. Itential sessions always start separately.

The HUD checks the issuing key, installation, sign-in mode, identity and
expiration when accepting a cookie. An ordinary restart keeps current sessions.
After key rotation, previous cookies no longer authorize API calls, WebSocket
upgrades or terminal connections. Stop **all** HUD processes for that home
before rotating. New sessions after rotation start without the old conversations.
Signing out cancels unredeemed VS Code handoffs. Already connected clients
have their own sessions and must sign out separately.

Use the documented capitalization for API routes. The HUD stores empty,
private sign-in receipts under `<home>/hud-bindings/redeemed`. Do not remove
them while links could still be valid. A new redemption removes expired
receipts. If storage is unavailable, fix ownership and permissions and request
a new link. Use mode `0700` for private directories and `0600` for key files.

Before downgrading, stop all HUD processes and move the binding directory
to private backup storage. An older server cannot enforce the new session
checks. After restoring the older version, sign in again.

## Open-lab

An **open-lab** HUD has no sign-in at all: anyone who can reach it can use it. It is only for a disposable lab. It is exclusive (no named or protected features alongside it), read-only for operations, and its URL must stay private. Scripted cloud deployments that still run in open-lab say so in their guides. Use a protected Border with SSO for anything shared.

## Protected HUD behind a front

A protected HUD only accepts loopback sockets. In a cloud deployment, a TLS front (Caddy, or the R20A lab edge) proxies to it. The sign-in throttles count requests per client address, so a front must tell the HUD which client a request came from:

- set `"trustedClientAddressHeader": true` in the protected HUD server JSON;
- have the front **set** `X-NetClaw-Client-Address` to the socket's remote address, overwriting any value the client sent. In Caddy use `header_up X-NetClaw-Client-Address {remote_host}`; `header_up` replaces the header. The R03, R04 and R06 fronts and the R20A edge do this.

The header is trusted only from the loopback front. Without the setting, every request counts as coming from the front itself, so one noisy client can throttle sign-in for everyone.

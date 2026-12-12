# Contract: scripts/netscaler-mcp.sh

| Subcommand | Behaviour |
|---|---|
| `policy [--user U] [--policy P]` | Print the ALLOW + DENY command policies, `add system user`, and the two bindings (DENY priority 10, ALLOW 20). Refuses nsroot/root names |
| `set-secret NETSCALER_NITRO_PASSWORD\|NETSCALER_MCP_TOKEN` | Value from a hidden prompt or stdin; `scripts/write-env.py` semantics (atomic, 0600, no symlinks); never printed |
| `tls-init [--force]` | `openssl`: P-256 CA (`ca.pem`, `ca.key`) and a server certificate for IP 127.0.0.1, ::1, DNS localhost with SKI/AKI and serverAuth; dir 0700, keys 0600 |
| `up [--dry-run] [--lab-insecure] [--mcp-http] [--network N] [--name C]` | Preflight (`problems()`) then `docker run` (below). Exit 2 with every problem listed |
| `down`, `status` | Remove the container and the mounted password file; show state, image and port bindings |
| `diagnose [--lab-insecure] [--mcp-http]` | Offline checks; exit 0 ready, 1 with `FIX` lines |

Arguments starting `--password`, `--token`, `--secret` are refused before parsing.

## Preflight refusals

nsroot/root user; empty password; NITRO HTTP without `--lab-insecure`; no or unreadable
`NETSCALER_NITRO_CA_BUNDLE` (HTTPS, not lab); image not pinned by `@sha256:`; MCP port outside 1024-65535;
`--mcp-http` without `--lab-insecure`; missing server certificate (HTTPS); `NETSCALER_MCP_URL` not https
(or not `http://127.0.0.1:` with `--mcp-http`).

## docker run

`--platform linux/amd64 --memory 1g --memory-swap 1g --cpus 1 --pids-limit 256 --cap-drop ALL
--security-opt no-new-privileges:true --read-only --tmpfs /tmp --user <uid>:<gid>
-p 127.0.0.1:<port>:10000`, `NS_IP/NS_PORT/NS_PROTOCOL/NS_USERNAME` passed by name from the launcher's
environment, the password file mounted at `/run/secrets/nitro_password:ro` and exported by
`/bin/sh -c` inside the container, `NS_ENABLE_CERT_VALIDATION=true` + `NS_CACERT_PATH=/app/certs/nitro-ca.pem`
(CA mounted read-only), server certificate and key mounted read-only, `MCP_SERVER_PROTOCOL=https`,
`TOOL_MODE=discovery`, optional `MCP_NS_OAUTH_ISSUER`/`MCP_NS_JWKS_URI`, the pinned image.

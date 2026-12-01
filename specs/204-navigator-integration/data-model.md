# Data Model

- **Registration** (`openclaw.json` `mcpServers["navigator"]`): `command` (absolute path of navigator-mcp),
  `args` (`[]`), `transport` (`stdio`), `env.NAVIGATOR_BOOTSTRAP` (absolute path of NAVIGATOR's settings
  file). Invariant: no secret value.
- **Backup**: `openclaw.json.bak-navigator-<YYYYmmdd-HHMMSS>`, mode 0600, written before every change.
- **Finding**: `[OK|INFO|WARN|FAIL] <text>`; exit 1 when any FAIL.
- **Hermes pair**: chat profile `P` (`mcp_servers.navigator`, `plugins.enabled` without `push-approve`),
  approval profile `A != P` (`plugins.enabled` with `push-approve`, no `mcp_servers.navigator`).
- **State transitions**: absent -> enabled -> disabled (entry removed, NAVIGATOR untouched). Idempotent.

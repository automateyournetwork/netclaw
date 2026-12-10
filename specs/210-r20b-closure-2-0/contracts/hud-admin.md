# Contract: HUD admin and UX additions

All additions extend the existing dispatchers (route inventory unchanged in shape):
- `/api/hud/owner/accounts` GET: `accounts[].links[]` (Linked account summary). POST actions `allow-password-fallback`, `revoke-password-fallback` (already server-side) are now in the UI.
- `/api/hud/operator/access` POST actions:
  - `retention_read`: needs the `audit` or `administration` capability.
  (Break-glass actions are not HTTP-reachable; see FR-012.)
  - `retention_write`: administration only, CSRF-protected, audited as `retention_write`, validated like the CLI.
  - `recovery_status`: administration only. Returns `{custodians: n, window_open: bool, last_restore_at}`, read-only.
  - `audit`: gains filters (`actor`, `action`, `outcome`, `since`, `until`), plus `scope: workspace` for workspace audit.
- Every new action, called by a non-admin, returns 403 `forbidden` and is audited.
- **UI:**
  - An identity bar (name · role · provider) on every protected view.
  - `Personal`/`Shared` badges on Chat, Canvas, terminal, memory and knowledge items.
  - Controls hidden when absent from `capabilities`.
  - Admin screens: Accounts (with Linked accounts), Roles & grants, Audit, Retention, Recovery (status plus CLI instructions).
- `NETCLAW_HUD_LEGACY_LOCAL` set → the server refuses to start with `legacy_local_removed`.

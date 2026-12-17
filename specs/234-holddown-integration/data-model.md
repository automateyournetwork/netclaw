# Data Model

- **Registration**: the existing `junos-mcp` entry in the runtime `openclaw.json`. See [contracts/registration.md](contracts/registration.md).
- **Record**: `openclaw.json.holddown-original.json`, mode 0600: `{"server": "junos-mcp", "original": {...}, "guarded": {...}}`.
  Written by `enable`, removed by `disable`.
- **Backup**: `openclaw.json.bak-holddown-<YYYYmmdd-HHMMSS>`, mode 0600, before every change.
- **Finding**: `[OK|INFO|WARN|FAIL] <text>`; `diagnose` exits 1 on any FAIL.
- **States**: direct -> guarded (local or bastion) -> direct. `enable` on a guarded entry with other options is refused:
  `disable` first, so the record always holds the direct entry.

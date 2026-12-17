# CLI Contract: scripts/holddown-enable.sh

| Command | Effect | Exit |
|---|---|---|
| `enable [--command P] [--policy P] [--home D] [--dry-run]` | `junos-mcp` starts Holddown on this machine | 0; 2 refused |
| `enable --bastion USER@HOST --identity KEY [--home D] [--dry-run]` | `junos-mcp` starts Holddown on the bastion over SSH | 0; 2 refused |
| `status [--home D]` | prints findings | 0 |
| `diagnose [--home D] [--live] [--timeout S]` | findings; `--live` starts the registered command for `tools/list` | 0; 1 any FAIL |
| `disable [--home D]` | puts the original entry back | 0; 2 refused |

Never installs software, reads device logins, writes a policy, or approves a change.

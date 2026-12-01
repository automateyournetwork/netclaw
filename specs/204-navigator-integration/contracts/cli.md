# CLI Contract: scripts/navigator-enable.sh

| Command | Effect | Exit |
|---|---|---|
| `enable [--command P] [--bootstrap P] [--home D] [--dry-run]` | writes `mcpServers.navigator` (backup first) | 0; 2 refused |
| `hermes --profile P [--approvals A] [--no-restart] [--dry-run]` | runs `navigator-setup connect hermes` | its exit; 2 refused (A == P) |
| `status [--home D] [--hermes-profile P] [--approvals A]` | prints findings | 0 |
| `diagnose [same] [--live] [--command P] [--timeout S]` | findings; `--live` starts the server for `tools/list` | 0 ok; 1 any FAIL |
| `disable [--home D]` | removes `mcpServers.navigator` only | 0 |

Never installs software, reads credentials, or approves a change.

# Contract: `scripts/elastic-enable.sh`

| Command | Options | Effect | Exit |
|---|---|---|---|
| `enable` | `--kibana-url URL` (required), `--space ID`, `--namespaces LIST\|all`, `--allow-http`, `--key-stdin`, `--dry-run` | Validates, backs up `.env`, writes key/URL/Space/namespaces via `write-env.py`, writes registration | 0; 2 invalid input; 1 refused file |
| `update` | same target options, no key | Recomputes registration from arguments or stored settings | 0; 2 |
| `rotate` | `--key-stdin` | Replaces key only (backup first) | 0; 2 |
| `disable` | `--purge-credential` | Removes registration; optionally the four settings | 0 |
| `status` | `--json` | Registration, settings, `key_set`, env mode; never the key | 0 |
| `diagnose` | `--live`, `--json`, `--policy`, `--endpoint-override` (loopback, tests) | Findings in data-model.md; never calls a tool | 0 only for OK |
| `policy-check` | `--tools-file F` or `--live` | allowed / denied / unlisted, DefenseClaw block lines | 0 |

Common: `--home DIR` (default `~/.openclaw`), `OPENCLAW_CONFIG_PATH` override. Any argument shaped like
`--key`, `--api-key`, `--token`, `--secret`, `--password`, `--bearer`, `--authorization` is refused.

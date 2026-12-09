# Data Model: R20B (spec 210)

## Isolation consideration (`tests/isolation/considerations.json`)
| Field | Type | Rule |
|---|---|---|
| `id` | string | One of the 12 fixed ids: `endpoint-authz`, `websocket-authz`, `cross-user-retrieval`, `temp-files-terminals`, `credentials-tokens`, `unauthorized-mcp`, `indirect-tool-access`, `retention-deletion`, `concurrency`, `delegation-authority`, `border-not-admin`, `sso-session-lifecycle` |
| `title` | string | The #310 wording |
| `tests[]` | list of TestRef | At least 1 |
| `runtimes` | list | Optional. `["openclaw","hermes"]` for Border-side cases (R5) |
| `live_receipts[]` | list of paths | Optional. R20A `receipts/*.json` |

**TestRef:** `{runner: pytest|node|vscode|flutter, path, select?, requires?: keycloak}`

**Report** (`isolation-report.json`): `{generated_at, commit, keycloak: bool, considerations: [{id, status: pass|fail, tests: [{ref, outcome}], live_receipts}]}`. A skip or a missing test → `fail`.

## Install record (`<runtime home>/netclaw-install.json`, 0600)
| Field | Rule |
|---|---|
| `schemaVersion` | 1 |
| `version` | Semver of the installed source (`VERSION`) |
| `source` | `{path, ref, commit}` |
| `runtime_kind` | `openclaw` or `hermes` |
| `role` | `focused`, `border` or `member` |
| `multi_user` | bool |
| `history[]` | `{from, to, at, snapshot, outcome}` |
| `pending` | null or the upgrade journal: `{id, from, to, step, snapshot, started_at}` |

**States:** `installed` → (`plan`) → `upgrading{step}` → `installed@2.0` | `rolled-back@1.x`. `resume` continues from `step`; `rollback` is allowed from any `upgrading` step or after completion while the snapshot exists.

## Upgrade snapshot (`~/.local/share/netclaw/upgrade/<stamp>/`, 0700)
`manifest.json` holds `{from, to, created_at, entries: [{path, sha256, bytes}]}` plus the copied files. The snapshot is never pruned automatically.

## Linked account summary (HUD/VS Code, read-only)
`{provider_id, issuer_host, display_name, linked_at, password_fallback: none|allowed|suspended}`. No raw subject id or email is exposed.

## Retention settings (existing `retention.json`, written by the admin action)
The schema is unchanged (`docs/RETENTION.md`). Writes go through the same validator as `retention-config.py` and are audited as `retention_write`.

## Release kit entry
`{component: border|hud|vscode|mobile, from, to: 2.0.0[+build], changelog_ref, artifact, reverify: [{check, outcome, note}]}`

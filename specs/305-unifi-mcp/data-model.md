# Data model: UniFi Network integration (spec 305)

No database. State is the shared pin file, a few 0600 files and `.env` values. For read-only and lab (user unit) files live under `<runtime-home>/unifi/`; in two-person they live in `/etc/unifimcp` and `/var/lib/unifimcp`, owned by the `unifimcp` system user, with a root-owned `/usr/local/bin/rustunifimcp` (research D2). `<runtime-home>` is the existing `RUNTIME_HOME` resolution (OpenClaw or Hermes), as for spec 286.

## External server pin (`config/external-binaries.json`, one new entry)

Schema and helper unchanged from [spec 286](../286-proxmox-mcp/data-model.md). The `unifi` entry:

| Field | Value |
|---|---|
| `repo` | `mechubsec/rustunifimcp` |
| `version` | `0.9.1` |
| `assetTemplate` | `rustunifimcp_{version}_amd64.tar.gz` (`.sha256` and `.cosign.bundle` appended) |
| `sha256` | `e11f24ade0464a1520a728281f1520b8d2bd09268ee9e398a97e6911ea4834dd`; **empty would mean unreleased and install refuses** |
| `binaryMember` | `rustunifimcp_{version}_amd64/rustunifimcp` |
| `signature` | same issuer and mecmcp reusable-workflow regexp as `proxmox` |
| `platform` | `{os: linux, arch: x86_64}` |
| `minWriteVersion` | `0.9.1` |

State: `<runtime-home>/unifi/bin/<version>/rustunifimcp`, symlink `bin/current`, `bin/installed.json` written last. The tarball's `BUILD-INFO` `binary_sha256` is checked against the extracted binary by the install function as a fourth, advisory check.

## Integration configuration (`.env`, names only in `.env.example`)

| Variable | Default | Notes |
|---|---|---|
| `UNIFI_CONTROLLER_NAME` | `unifi` | the name used as `controller` in every tool call |
| `UNIFI_ENDPOINT` | none | `https://host`, required; `https` is enforced by the server |
| `UNIFI_SITE` | `default` | default site identifier |
| `UNIFI_API_KEY` | none | private; rendered to `secrets/<name>.key` (0600). **Blanked by `migrate-system`; two-person refuses while it is set** |
| `UNIFI_CA_PATH` | empty | PEM trust anchor for a private CA; there is no skip-verify option |
| `UNIFI_ALLOW_PRIVATE_API` | empty (derived) | controller `allow_private_api`. Empty derives to `false` in `read-only` and `true` in `lab` and `two-person`; an explicit `true` or `false` always wins (explicit `false` with writes on: `configure` warns, `diagnose` reports). Needed for most resource kinds, all statistics, parts of the workflows, `locate`, backups and every change set of a private-surface kind (research D11) |
| `UNIFI_CONTROLLERS_FILE` | empty | operator-managed multi-controller file; overrides the single-controller variables; not supported with two-person yet (manage `/etc/unifimcp/controllers.json` yourself) |
| `UNIFI_WRITE_MODE` | `read-only` | `read-only`, `lab`, `two-person` (requires the system form) |
| `UNIFI_AGENT_SITES` | empty | optional token `--sites` for the operational tools in the token; empty means no site restriction |
| `UNIFI_ALLOW_DIRECT_COMMIT` | `false` | maps to `--allow-direct-commit` and adds `unifi_client_action` to the token; ignored in `read-only`. Gates only the seven actions upstream gates |
| `UNIFI_APPROVAL_TIMEOUT_SECS` | `900` | always passed as `--approval-timeout-secs` (upstream default 300); runs from staging, not restarted by approval or waiver |
| `UNIFI_MCP_PORT` | `30033` | loopback port |
| `UNIFI_MCP_TOKEN` | generated | agent bearer, private, written by `configure` |
| `UNIFI_MCP_BIN` | empty | optional operator binary (version gate still applies) |

The approver token is **not** a variable. `configure` refuses to continue if `.env` holds a key named like `UNIFI_APPROVER_*`.

## Rendered inventory (`controllers.json`, mode 0600)

`{"version":1,"devices":{"<name>":{"endpoint","site","api_key_file","ca_pem_path"?,"allow_private_api"}}}`. No key value in this file; `allow_cloud` is never written.

## Write mode (derived, never stored separately)

| `UNIFI_WRITE_MODE` | direct flag | Unit flags | Agent token tools |
|---|---|---|---|
| `read-only` | ignored | none | `*` (11 read tools) + `unifi_device_action`, `unifi_backup_action` (13) |
| `lab` | off | `--lab-mode` | the above + 7 change-set tools (20) |
| `lab` | on | `--lab-mode --allow-direct-commit` | above + `unifi_client_action` (21) |
| `two-person` (system unit only) | off / on | none / `--allow-direct-commit` | as `lab` off / on |

The 7 change-set tools: `unifi_create_change_set`, `unifi_stage_change`, `unifi_diff_change_set`, `unifi_validate_change_set`, `unifi_apply_change_set`, `unifi_get_change_set`, `unifi_cancel_change_set`. Expected `tools/list` sizes 13, 20 and 21, to be measured on the pinned release (task T040). `unifi_approve_change_set` and `unifi_add_controller` are in no NetClaw-minted token.

Direct-commit gate on the server (`--allow-direct-commit`): `restart`, `adopt`, `upgrade`, `port_action` on `unifi_device_action`; `block`, `unblock`, `reconnect` on `unifi_client_action`. Not gated by the server, and not behind the flag in NetClaw: `locate`, backup `trigger` and `list`. `unifi_device_action` mixes both kinds, so its tool is always in the token and the server refuses the gated actions while the flag is off; `unifi_client_action` has only gated actions, so it is in the token only with the flag. All three operational tools are in the server's `WRITE_TOOLS`, so `*` never reaches them and they are named explicitly. They use private routes, so they also need `allow_private_api`.

Flags common to every unit: `--controllers-file`, `--tokens-file`, `--state-file <dir>/changesets.json`, `--approval-timeout-secs ${UNIFI_APPROVAL_TIMEOUT_SECS}`, `--audit-hmac-key-file`, `--transport streamable-http`, `--host 127.0.0.1`, `--port ${UNIFI_MCP_PORT}`, `--audit-format json`, `--audit-log-file`. No TLS, allowed-host, allowed-origin or `--allow-insecure-bind` flag (loopback).

## Token profiles (`tokens.json`, digests only)

| Name | `actor_type` | Secret lives in | Scope |
|---|---|---|---|
| `netclaw-agent` | `agent` | `.env` `UNIFI_MCP_TOKEN` | table above, `--devices` the configured controllers, optional `--sites` |
| operator-chosen approver | `human` | the operator's password manager, supplied to the helper at run time | exactly `unifi_get_change_set,unifi_approve_change_set` on the controllers they approve |

## Change set (server-owned; NetClaw reads it)

States as reported: `draft` (in memory, nothing staged), `planned` (awaiting approval), `approved` (two-person, approver recorded) or `approved` with `approval_waiver=lab-mode` and `approver: null`, then `applied`, `applied_unverified`, `failed`, `partial`, `partial_rollback_failed`, `refused_stale`, `expired`, `cancelled`. Fields NetClaw records: `change_set_id`, `creator`, `controller`, `description`, `plan_digest`, `expected_preimage_fingerprint`, `expires_at_unix`, the stored preview, the apply outcome. `refused_stale` and `expired` are terminal for that set: NetClaw re-observes and stages a new one.

## GAIT record for a write (one turn per step)

1. baseline: controller, site, resource kind and id, current object (credential-shaped text redacted), mode named to the operator;
2. plan: change set id, preview, digest, expiry, CR number (two-person, production);
3. approval: waiver marker (lab) or approver and time (two-person);
4. apply outcome (`applied`, `partial`, and so on) with the server's reported counts;
5. verification: expected vs observed state from a fresh read, pass or fail;
6. on failure: rollback change set id and outcome.

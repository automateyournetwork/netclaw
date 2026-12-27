# Contract: registration, service and modes

## MCP registration (`config/openclaw.json`)

```json
"unifi-mcp": {
  "url": "http://127.0.0.1:${UNIFI_MCP_PORT}/mcp",
  "headers": { "Authorization": "Bearer ${UNIFI_MCP_TOKEN}" }
}
```

Streamable HTTP, loopback only (Principle V declaration). Same `url` + `headers` shape as `proxmox-mcp` and `jenkins-mcp`; no `env` block. `config/mcp-env-defaults.json` adds `"unifi-mcp": {"UNIFI_MCP_PORT": "30033"}`. Hermes: `scripts/openclaw-to-hermes-mcp.py` expands from `.env` and emits `enabled: false` while `UNIFI_MCP_TOKEN` is empty. Catalog id `unifi` owns server `unifi-mcp` and skill `unifi-ops`.

## Service (`scripts/unifi-enable.sh`)

Two forms, one script: **user** (read-only, lab) and **system** (two-person, `unifimcp` user). Verbs and exit codes are 286's.

| Command | Effect |
|---|---|
| `enable` / `disable` | `configure` then `start`; `stop` and disable, keep files |
| `configure` | validate `.env`, refuse `UNIFI_APPROVER_*` and non-`https` endpoints, render `controllers.json` (`allow_private_api` derived from the mode unless `UNIFI_ALLOW_PRIVATE_API` is set; warn on an explicit false with writes on) and the key file, create `tokens.json` and the agent token on first run (secret to `.env` via `scripts/write-env.py`), apply mode scopes (`token set-scope --yes`, SIGHUP), render the unit, `daemon-reload`. Restart a running server when the rendered `controllers.json` changes. Two-person without the system form: exit 6 |
| `start` / `stop` / `restart` | server version gate (writes need >= 0.9.1), then `systemctl --user` or `sudo systemctl` |
| `status` | unit state and scope, server and controller version, mode, direct-commit flag, effective private-API setting, approval window, listening address |
| `diagnose [--live]` | offline: file modes, no `--allow-self-approval` in any token record, binary version and pin, the unit has no `@PLACEHOLDER@`; two-person: system scope, process user `unifimcp`, `tokens.json`, `changesets.json` and the binary not writable (tokens not readable) by the current user, no `UNIFI_API_KEY` in `.env`. `--live`: `initialize` with the agent token, `tools/list` (13, 20 or 21 tools, no approve or add-controller), `unifimcp_status` (`lab_mode` equals the configured mode, `controller_version` >= 10.5.67, each controller reachable) |
| `migrate-system` | one sudo session: create `unifimcp` user and dirs from the verified tarball's sysusers and tmpfiles, install the root-owned binary and the rendered unit, render `/etc/unifimcp`, mint a **fresh** `tokens.json` with a new agent token (to `.env`), start `changesets.json` empty, carry only `audit.jsonl`, blank `UNIFI_API_KEY`, stop and disable the user unit, start the system unit, run `diagnose`. Output: restart the gateway, re-plan open changes, mint approver tokens |
| `migrate-user` | reverse; refuses unless mode is `read-only` or `lab`; the operator re-enters `UNIFI_API_KEY` |
| `remove [--purge]` | stop and disable either form, delete unit and binary; keep config, credentials, state and audit unless `--purge` |

Exit codes: `0` ok, `2` usage or configuration error, `3` version gate refused, `4` service manager unavailable, `5` diagnose failure, `6` two-person requested without the system form.

## Unit (rendered, user form, lab, direct commit off)

```
ExecStart=<runtime-home>/unifi/bin/current/rustunifimcp \
  --controllers-file <home>/unifi/controllers.json --tokens-file <home>/unifi/tokens.json \
  --state-file <home>/unifi/changesets.json --audit-hmac-key-file <home>/unifi/audit-hmac.key \
  --transport streamable-http --host 127.0.0.1 --port 30033 \
  --audit-format json --audit-log-file <home>/unifi/audit.jsonl \
  --approval-timeout-secs 900 --lab-mode
Restart=on-failure
UMask=0077
```

The system form is the tarball's unit with only `ExecStart` replaced (hardening verbatim, no placeholder), paths under `/etc/unifimcp` and `/var/lib/unifimcp`, and no `--lab-mode`. `--lab-mode` only for `lab`; `--allow-direct-commit` only when the flag is true and the mode is not `read-only`; `--approval-timeout-secs` always (default 900). No TLS, allowed-host, allowed-origin or insecure-bind flag.

## Agent-visible behavior

- Every planned change: the skill names the mode and the controller first.
- Refusals (direct-commit off, stale plan, expired set, scope, version) are reported verbatim; no retry and no alternate tool.
- Unreachable controller, 401 or controller below 10.5.67: halt and report (Principle I).

## HUD

`ui/netclaw-visual/server.js`: node `{ id: 'unifi', name: 'UniFi Network', category: <as catalog>, prefixes: ['unifi-', 'unifi_', 'unifimcp_'], transport: 'http', toolEstimate: <measured, T040> }` plus the keyword annotation (`unifi`, `ubiquiti`, `access point`); `env-map.js` regenerated from the catalog.

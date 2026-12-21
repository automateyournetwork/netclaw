# Contract: registration, service and modes

## MCP registration (`config/openclaw.json`)

```json
"proxmox-mcp": {
  "url": "http://127.0.0.1:${PROXMOX_MCP_PORT}/mcp",
  "headers": { "Authorization": "Bearer ${PROXMOX_MCP_TOKEN}" }
}
```

- Transport: streamable HTTP, loopback only (Principle V declaration). Same `url` + `headers` shape as `jenkins-mcp`; no `env` block.
- `config/mcp-env-defaults.json` adds `"proxmox-mcp": {"PROXMOX_MCP_PORT": "30031"}`.
- Hermes: `scripts/openclaw-to-hermes-mcp.py` copies `url` and `headers`, expands from `.env`, emits `enabled: false` while `PROXMOX_MCP_TOKEN` is empty. There is no separate Hermes registration.
- Catalog id `proxmox` owns server `proxmox-mcp` and skill `proxmox-ops`; coverage resolves by the `-mcp` suffix rule.

## Service (`scripts/proxmox-enable.sh`)

Two forms, one script: **user** (read-only, lab) and **system** (two-person, `proxmoxmcp` user). The form is detected from what is installed; commands below act on it.

| Command | Effect |
|---|---|
| `enable` | `configure` then `start`; the operator's one step after `install.sh` (verbs match `holddown-enable.sh`) |
| `disable` | `stop` and disable the unit, keep files (re-`enable` restores) |
| `configure` | validate `.env`, refuse `root@pam` and `PROXMOX_APPROVER_*`, render `clusters.json` and the secret file, create `tokens.json` and the agent token on first run (secret to `.env` via `write-env.py`), apply mode scopes (`token set-scopes --yes`), write the unit, `daemon-reload`. Two-person without the system form: refuse (exit 6) and point at `migrate-system` |
| `start` / `stop` / `restart` | version gate (writes need >= 1.1.0), then `systemctl --user` or `sudo systemctl`; scope or token changes send `SIGHUP` |
| `status` | unit state and scope, version, mode, direct-commit flag, listening address |
| `diagnose [--live]` | offline: file modes, no `--protectedtag` in the unit or live command line, binary version, pin recorded; two-person: system scope, process user `proxmoxmcp`, tokens/state/binary not writable (tokens not readable) by the current user, no `PROXMOX_TOKEN_SECRET` in `.env`. `--live`: `initialize` with the agent token, `tools/list`, confirm no `approve_*` tool is callable by it |
| `migrate-system` | one sudo session: create `proxmoxmcp` user and dirs from the verified tarball's `packaging/` (sysusers, tmpfiles, unit), install root-owned binary and drop-in, move `tokens.json` and state, render `/etc/proxmoxmcp` files, blank `PROXMOX_TOKEN_SECRET` in `.env`, stop and disable the user unit, enable and start the system unit, run `diagnose` |
| `migrate-user` | reverse (research D4); refuses unless mode is `read-only` or `lab` |
| `remove [--purge]` | stop and disable either form, delete unit and binary; keep config and credentials unless `--purge` |

Exit codes: `0` ok, `2` usage or configuration error, `3` version gate refused, `4` service manager unavailable (message names the fix), `5` diagnose failure, `6` two-person requested without the system form.

## Unit (rendered; user form, `lab`, direct commit off)

```
ExecStart=<runtime-home>/proxmox/bin/current/rust-proxmoxmcp \
  --clusters-file <home>/proxmox/clusters.json --tokens-file <home>/proxmox/tokens.json \
  --state-file <home>/proxmox/changeset-state.json --transport streamable-http \
  --host 127.0.0.1 --port 30031 --audit-format json --audit-log-file <home>/proxmox/audit.jsonl \
  --lab-mode
Restart=on-failure
UMask=0077
```

The system form is upstream's `rust-proxmoxmcp.service` plus a drop-in with the same flags minus `--lab-mode`, with paths under `/etc/proxmoxmcp` and `/var/lib/proxmoxmcp`. `--lab-mode` only for `PROXMOX_WRITE_MODE=lab`; `--allow-direct-commit` only for `PROXMOX_ALLOW_DIRECT_COMMIT=true`; `--protectedtag` never. Allowed-host and allowed-origin flags are not passed (loopback).

## Agent-visible behavior

- Every planned change: the skill names the active mode first (lab or two-person) and the cluster.
- Refusals (protected guest, direct-commit off, stale plan, scope) are reported verbatim; no retry, no alternate tool.
- Unreachable cluster or 401: halt and report (Principle I).

## HUD

`ui/netclaw-visual/server.js`: node `{ id: 'proxmox', name: 'Proxmox VE', category: 'Labs & Simulation', prefixes: ['proxmox-', 'proxmox_'], transport: 'http', toolEstimate: <measured from 1.1.0 tools/list> }` plus the keyword annotation entry (`proxmox`, `pve`, `hypervisor`); `env-map.js` regenerated from the catalog.

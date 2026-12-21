# Contract: approval helper (two-person mode)

```
scripts/proxmox-approve.sh [--url URL] [--token-stdin] guest    <cluster> <vmid> <change_set_id>
scripts/proxmox-approve.sh [--url URL] [--token-stdin] firewall <cluster> <change_set_id> --scope cluster|node|guest --object OBJ [--node N] [--vmid V] [--name NAME]
scripts/proxmox-approve.sh [--url URL] [--token-stdin] ha       <cluster> <change_set_id> --rule RULE
```

Wraps `scripts/proxmox_approve.py` (stdlib only). `guest` covers destroy, restore and snapshot change sets. Default URL is `http://127.0.0.1:$PROXMOX_MCP_PORT/mcp` from the operator's environment, else `30031`; the helper connects over loopback to the system service.

| Kind | Preview tool | Approve tool | Arguments |
|---|---|---|---|
| `guest` | `get_proxmox_change_set` | `approve_proxmox_change_set` | cluster, vmid, change_set_id |
| `firewall` | `get_firewall_change_set` | `approve_firewall_change` | cluster, change_set_id, scope, object, node?, vmid?, name? |
| `ha` | `get_ha_rule_change_set` | `approve_ha_rule_change` | cluster, change_set_id, rule |

## Inputs

- Approver bearer token: hidden tty prompt or one line on stdin with `--token-stdin`. Not accepted as an argument, environment variable or file. The helper never reads NetClaw's `.env`, `tokens.json` or `PROXMOX_MCP_TOKEN`.
- The URL must be loopback unless `--allow-remote` and an `https://` URL are given.

## Flow

1. `initialize`, keep `mcp-session-id`, send `notifications/initialized`.
2. Call the kind's preview tool. Print change set id, owner, target, state, plan digest, then the stored preview **verbatim** between delimiters (control characters and ANSI escapes shown as `\xNN`). Exit 3 if the state is not awaiting approval or there is no preview.
3. Prompt `Type "approve <change_set_id>" to approve, anything else cancels:`. Exact match required; no unattended mode.
4. Call the kind's approve tool with the same arguments. Print the resulting state and the approver the server recorded.
5. Print a one-line receipt (id, state, approver, time). NetClaw reads the change set itself and records the approval in GAIT.

## Exit codes

`0` approved, `1` operator cancelled, `2` usage or connection error, `3` refused before approving (state, missing preview), `5` server refused the approval (token not `human`, lacking scope, or the planner).

## Never

Echo the token, place it in a process argument, write it anywhere, retry a refused approval, approve without having printed this run's stored preview, or be callable by the agent (the skill lists the helper as operator-only).

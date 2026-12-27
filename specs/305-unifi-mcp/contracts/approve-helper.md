# Contract: approval helper (two-person mode)

```
scripts/unifi-approve.sh [--url URL] [--token-stdin] <controller> <change_set_id>
```

Wraps `scripts/unifi_approve.py` (stdlib only), cloned in shape from [286's helper](../../286-proxmox-mcp/contracts/approve-helper.md). UniFi has a single change-set kind, so there is one tool pair: preview `unifi_get_change_set(controller, change_set_id)`, approve `unifi_approve_change_set(controller, change_set_id, expected_digest)`. Default URL `http://127.0.0.1:$UNIFI_MCP_PORT/mcp`, else `30033`.

## Inputs

Approver bearer: hidden tty prompt or one line on stdin with `--token-stdin`; never an argument, environment variable or file. The helper never reads NetClaw's `.env`, `tokens.json` or `UNIFI_MCP_TOKEN`. The URL must be loopback unless `--allow-remote` and an `https://` URL are given.

## Flow

1. Refuse every HTTP redirect (the bearer is never re-sent). `initialize`, keep `mcp-session-id`, send `notifications/initialized`.
2. `unifi_get_change_set`. Print id, controller, creator, state, expiry and `plan_digest`, then the stored preview **verbatim** between delimiters (control characters and ANSI escapes shown as `\xNN`). Exit 3 if the state is not `planned`, the expiry has passed, or there is no preview. The preview includes the server's statement that apply is not atomic.
3. Prompt `Type "approve <change_set_id>" to approve, anything else cancels:` on `/dev/tty` and read the answer there, even with `--token-stdin`. No controlling terminal: exit 3 before connecting.
4. Call `unifi_approve_change_set` once with `expected_digest` set to the `plan_digest` printed in step 2, so a set that moved on is refused. Success requires a well-formed reply whose state is approved.
5. Print a one-line receipt (id, state, time). NetClaw reads the set itself and records the approval in GAIT.

## Exit codes

`0` approved, `1` operator cancelled, `2` usage or connection error, `3` refused before approving (state, expiry, missing preview, no terminal), `4` outcome unknown (the request was sent, then Ctrl-C, a lost reply or an unclear reply; never retried; read the set and decide), `5` server refused (token not `human`, lacking scope, the owner, a digest mismatch, HTTP 401 or 403).

## Approver token (operator-minted, not part of the helper)

`sudo -u unifimcp /usr/local/bin/rustunifimcp token add --tokens-file /var/lib/unifimcp/tokens.json --name approver-<you> --devices <controller> --actor-type human --tools unifi_get_change_set,unifi_approve_change_set`, then `sudo systemctl kill -s HUP rustunifimcp.service`. No staging tool on this token (a combined token is refused), and never `--allow-self-approval`.

## Never

Echo the token, put it in a process argument, write it anywhere, retry a refused approval, approve without having printed this run's stored preview, or be callable by the agent (the skill lists the helper as operator-only).

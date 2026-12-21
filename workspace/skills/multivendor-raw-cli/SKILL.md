---
name: multivendor-raw-cli
description: "Check reachability and run operational CLI on platforms owned by multivendor-cli-mcp. Use after confirming device ownership; Cisco and Juniper use their dedicated servers."
---

# Multivendor Raw CLI

Run a command on a device whose platform has no dedicated NetClaw server, and get its real output.

**MCP server:** `multivendor-cli-mcp` · **Tools:** `run_command`, `check_reachability`

## Check routing first

Refuses raw execution on Cisco and Juniper, naming `pyats` / `junos-mcp`. Those servers are richer for
their own platforms. Use `list_devices` and look at `owning_server` before reaching for this.

## Start with `check_reachability`

On any newly added device, run it first. It separates three failures that look identical in a generic
error message and need three different fixes:

| Status | Means | Fix |
|---|---|---|
| `unreachable` | TCP/port problem | network, or the device is down |
| `auth_failed` | credentials resolved but rejected | check Vault path or env vars |
| `platform_mismatch` | inventory platform ≠ reality, or no driver | correct the inventory |
| `not_found` | device in no inventory source | add it |

## Command policy

Filtering is **server-side and runs before connecting** — a denied command never opens a session.
Preview a command with `check_command_policy` and the exact inventory platform. That preview always
uses the raw-read policy and cannot authorize writes.

Commands must be printable, single-line text of at most 512 characters. Separators, redirection,
command substitution and terminal controls are refused. Native CLIs may use one display filter after
`show`, `display` or `get` (`include`, `exclude`, `begin`, `section`, `match`, `except`, `find`,
`count`, `no-more` or `json`). Unknown platforms and shell-backed drivers reject pipes.

Linux, FRR, Cumulus Linux and Edgecore SONiC accept only `uptime`, `who`, or one supported wrapper
query such as `vtysh -c "show ip route"`, `cli -c 'show version'` or `birdc show protocols`.
Edgecore SONiC also permits a direct literal `show` query. VyOS raw reads require a direct literal
`show` query. Keep wrapper queries on one line and omit pipes, extra flags and multiple `-c`
invocations. `vtysh -c "configure terminal"` remains denied.

## Platform strings

Aliases are normalised, so `nokia_srl`, `srl` and `nokia_srlinux` all resolve to the same policy — and
to the SR Linux-specific denylist rather than only the universal baseline.

Verified live against Nokia SR Linux (native CLI) and FRR (shell-hosted).

## Caveat: CLI reach is not full vendor support

netmiko also drives **Fortinet, Palo Alto PAN-OS and Check Point**, so this server gives *CLI-level*
reach to them today. That is **not** equivalent to their dedicated API integrations:

| Vendor | What CLI gives you | What it does NOT give you |
|---|---|---|
| Fortinet | FortiOS CLI reads | FortiManager policy packages, ADOM model, install preview |
| Palo Alto | PAN-OS CLI reads | Panorama device groups, templates, commit validation |
| Check Point | GAiA CLI reads | Management API policy layers, threat intel |

Roadmap items **R3** (Fortinet) and **R4** (Palo Alto) are still needed. Do not treat CLI reach as
completing them.

## SSH trust and write boundary

SSH host keys are verified by default. If an unknown or changed key is refused,
verify the identity through a trusted console/administrator and follow
`docs/MULTIVENDOR-SSH-MIGRATION.md`; never disable checking as an automatic retry.
Raw commands remain read-only even when write tools are enabled. Configuration
must use the gated `apply_config` path with the required approvals and baseline.

## MCP Tasks

For eligible tools, a client declaring the current Tasks extension may receive a task handle. Retain it and poll for the terminal result; do not resubmit pending work. Ordinary clients continue receiving foreground results. A handle is not execution success or approval: preserve required baseline/change-control checks before invocation and verify the completed result afterward. Cancellation cannot undo commands already sent. Investigate unknown outcomes before retrying. pyATS retains completed results in SQLite and lets started work finish; other FastMCP tools default to ephemeral state and cooperative cancellation. See `docs/MCP-TASKS.md`.

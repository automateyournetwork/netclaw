# Research: spec 234

## R1 The Junos path today

`config/openclaw.json` registers `junos-mcp` as `python3 -u jmcp.py -f devices.json -t stdio`. The installer binds it to
the component's runtime and absolute paths, and writes it under `mcp.servers` in the runtime `openclaw.json` (or under
`mcpServers` when that key exists). `load_and_commit_config` commits; the guardrails are in `junos-network/SKILL.md`.

## R2 Where to put Holddown

Holddown is an MCP server to the agent and an MCP client to the server it guards. It lists the guarded server's tools
under their own names, adds a few (`holddown_wait_for_approval` and three for change sets), and refuses calls.

| Option | For | Against |
|---|---|---|
| A second entry, `holddown` | Like specs 191 and 204 | The direct `junos-mcp` stays callable beside it |
| **Change `junos-mcp` to start Holddown** | One path; same name and tools, so skills are unchanged | The installer sees a custom launch command |

The second is chosen. It was run that way with NetClaw 2.0.7 and 2.1.11; see verification.md.

## R3 The installer and a changed entry

`merge_config` in `scripts/install-mcp-config.py` compares `command`, `args` and `cwd` with the template and with what it
last wrote. On a difference it raises `Preserved custom launch commands; reconcile these registrations before retrying:
junos-mcp` and writes nothing. Checked by calling it on a changed entry. No change to that script is proposed: making it
accept the entry would also make it overwrite it.

## R4 What is recorded to undo it

A backup of the whole file goes stale as soon as another server is added. `enable` therefore also records the one entry it
replaced and the one it wrote, in `openclaw.json.holddown-original.json` (0600: an entry's `env` can hold values).
`disable` puts the original back only when the current entry is still the one it wrote.

## R5 What can be checked from here

- That the answer comes from Holddown: its own tools (`holddown_*`) are in `tools/list`. This works over SSH too, where
  the command line says nothing about the far end.
- That nothing can approve: no tool name looks like an approval, other than `holddown_wait_for_approval`.
- Not checked: that the agent has no other way to a router. `diagnose` names the registered servers that could be one, and
  warns when the local device list is not empty (by its size; it holds logins and is not read).

## R6 Version

0.48.0, the release run with NetClaw 2.1.11. The guide and the installer function pin it; a test keeps them equal.
Holddown needs Python 3.11 or newer and is installed in an environment of its own (`uv tool install`), so it does not
touch the component runtimes.

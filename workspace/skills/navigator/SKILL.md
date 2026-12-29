---
name: navigator
description: NAVIGATOR change control (external MCP, navigator-mcp) for device reads and configuration changes that a person approves out of band. Use when NAVIGATOR is enabled and the user asks to look at, or change, devices in a NAVIGATOR inventory. Reads go through `device`; every change is `change action=propose`, then a person answers `/pushok CODE` in a separate approval channel, then NAVIGATOR applies exactly that diff with a rollback. The agent never sees, asks for or relays an approval code.
license: Apache-2.0
user-invocable: true
metadata:
  openclaw:
    requires:
      - navigator
---

# NAVIGATOR change control

## Status and limits (read first)

- NAVIGATOR is a separate open-source project (`navigator-mcp` on PyPI). It holds the inventory and the
  encrypted device credentials and talks to the devices. NetClaw only registers it
  (`scripts/integrations/navigator-enable.sh`) and uses its tools. Setup: `docs/NAVIGATOR.md`.
- One MCP server, `navigator`, with one tool per area and an `action` argument: `inventory`, `device`,
  `change`, `project` and others. Discover the exact tools with `tools/list`; do not assume more.
- **Only a person approves.** You have no tool that can approve. Approval happens only when a person answers `/pushok CODE` in the approval
  channel, which belongs to a different bot. The code goes to that channel only and never reaches you.
- Devices marked PRODUCTION take the same approval path; the request flags them for the approver. Tell the user
  when a change includes one.

## Rules

1. For a device that is in a NAVIGATOR inventory, read and change it **only** through `navigator`. Do not
   use another MCP server, `scripts/mcp-call.py` or a shell command on the same device: that would bypass
   the approval.
2. Never ask the user for an approval code, never repeat one, never try to approve, and never say a change
   is approved or applied until NAVIGATOR says so. The result is posted once, by NAVIGATOR.
3. Never fill `reply_to` or `requested_by`: the host fills them.
4. Put every item the user asked for in `lines`. Never drop an item silently.
5. A project in LOCAL mode never sends its data to a cloud model. If NAVIGATOR refuses a call because of
   the mode, tell the user; do not work around it.

## Read

```
inventory action=list                                  inventories you may use (credentials only as tags)
inventory action=show name=<INV>                       one line per device
device action=read inventory=<INV> devices=[...] category=bgp          or commands=["show version"]
device action=facts inventory=<INV> devices=[<one device>]
```

Only commands on the platform's list run; others are refused with a reason. Every output is saved.

## Change

1. **Propose.** `change action=propose inventory=<INV> devices=[...] lines=[...] description="..."`
   (+ `verify_commands`, `expect`, `save`). Lines are in the platform's own syntax: EOS config lines; Cisco
   as in the running config with children indented; PAN-OS `set` / `delete` lines. One kind of device per
   change. NAVIGATOR checks the lines, locks the devices, saves a baseline, makes a dry-run diff and sends
   the approval request with a one-time code to the approval channel.
   - Several devices: one change is one ticket and one approval, applied all or nothing. `lines` is one list (the
     same lines everywhere) or a map with each device's own lines: `lines={"LEAF1": [...], "LEAF2": [...]}`.
   - "Apply at 02:00": add `at` ("02:00", "2026-11-13 02:00 EST"). It runs after a 30 s notice.
   - "Wait 1 hour for approval": add `wait_min=60` (5-1440) only when the user says so and the server
     advertises `wait_min` (navigator-mcp 0.3.4 or newer); otherwise the host's default wait applies
     (30 min unless changed). Not with `at`.
2. **Tell the user** the change is waiting for approval in their approval channel, with the ticket.
   Nothing has changed yet.
3. **Approval** is out of band: a person answers `/pushok CODE` (or rejects with `/pushno CODE`) there.
4. **Apply.** NAVIGATOR applies by itself right after the approval. It first makes the diff again; if the
   running config drifted after the approval, the change is refused. Arista uses a configuration session
   with a commit timer, Cisco a checkpoint and rollback, PAN-OS a saved config and commit. It then runs the
   verify commands and rolls back on failure.
5. `change action=status ticket=<ID>` for the state; `change action=list` to search changes.

## When a change does not go through

| State | What to do |
|---|---|
| `failed` in the dry run (a line refused) | Find out why with reads, record it: `change action=investigate ticket=<ID> finding="..." alternative=[...]`, tell the user, then propose the alternative as a **new** change with all the other items |
| `rejected` | Tell the user; do not propose the same change again unless asked |
| `expired` | Nobody approved in time; nothing changed. Propose again if the user wants |
| refused: drift | The device changed after the approval. Show the user, propose again on the new config |
| `interrupted` | RUDDER stopped mid-change; it lists the devices to check. Read them and tell the user; nothing is retried |

## With NetClaw's change gate

NAVIGATOR does not change NetClaw's own servers or their ServiceNow gate. Its own ServiceNow option
(`SERVICENOW.MODE link | gate`, set on the NAVIGATOR host) can add a second layer: the change request
approves the change at a high level, `/pushok` approves the exact config. With the gate on, pass the change
request number as the project's `ticket_id`; NAVIGATOR reads ServiceNow itself, never from your words.

## Troubleshooting (administrator)

```bash
scripts/integrations/navigator-enable.sh status
scripts/integrations/navigator-enable.sh diagnose --live                     # starts the server, checks that no tool can approve
scripts/integrations/navigator-enable.sh diagnose --hermes-profile <chat> --approvals <approval bot>
```

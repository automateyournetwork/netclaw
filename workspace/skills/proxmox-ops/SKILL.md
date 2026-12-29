---
name: proxmox-ops
description: "Read this for any question about Proxmox VE (PVE): clusters, nodes, guests (VMs and LXC containers), storage, snapshots, backups, tasks and firewall rules, for example when a vSRX, vMX or other lab guest runs on a hypervisor. Routes to the proxmox-mcp server, covers addressing by cluster and VMID, the several-cluster rule, what to do when it is not installed, when the token is refused or the cluster is unreachable, and what never to print. Also covers lab write mode: the governed plan, preview, apply and verify workflow with a GAIT record."
license: Apache-2.0
user-invocable: true
metadata:
  openclaw:
    requires:
      - proxmox-mcp
---

# Proxmox VE: what the hypervisor says

## Status and limits (read first)

- `proxmox-mcp` is the external `rust-proxmoxmcp` server (pinned release, MIT) on loopback. It is optional and off by
  default: `./scripts/install.sh --add "proxmox"`, then `./scripts/integrations/proxmox-enable.sh enable` (`docs/PROXMOX.md`).
- The agent token is **read-only** unless the operator set `PROXMOX_WRITE_MODE=lab` or `two-person` (with
  `PROXMOX_AGENT_GUESTS`). In read-only mode do not offer to start, stop, snapshot, clone, resize or delete a guest:
  decline a write request and say the mode. Direct tools (stop, start, clone and so on) additionally need the operator's
  `PROXMOX_ALLOW_DIRECT_COMMIT=true` (lab and two-person only); see "Direct-commit" below.
- **Not installed** (no `proxmox-mcp` tools in the list): say the Proxmox component is not installed and name the
  installer component `proxmox`. Do not try pyATS, SSH, `pvesh` or another tool instead.

## Rules

1. **Observe, do not assume.** Every answer about a cluster, guest or rule comes from a tool result in this turn.
2. **Address guests by `(cluster, vmid)`.** The server finds the node itself, because guests migrate. Do not name a
   node unless the user asks where a guest is; report the node the server returns.
3. **Cluster names.** There is no tool that lists clusters. The name is the operator's inventory name (`PROXMOX_CLUSTER_NAME`,
   default `pve`; with `PROXMOX_CLUSTERS_FILE` the keys of its `devices` object). Do not search config files for it: use the
   name the operator gave, else ask, and confirm it with a cluster-scoped read such as `get_cluster_status`. Every cluster,
   node and guest call takes `cluster`, and every guest call takes `(cluster, vmid)`.
4. **Several clusters:** every guest-addressed call names its cluster. If more than one is configured and the user did
   not say which, ask. Never guess the cluster from a VMID: the same VMID can exist on two clusters.
5. **Halt on failure.** A 401, a refused token, an unreachable cluster or a timeout stops the work. Report it as it came
   back and point at `./scripts/integrations/proxmox-enable.sh diagnose --live`. Do not retry in a loop or fill in state from memory.
6. **Refusals are final.** Report a refusal verbatim. Do not rephrase the request or reach for another tool.
7. **Never print a credential.** Guest configs can hold passwords, keys and `cipassword`-style values: replace anything
   credential-shaped with `[redacted]`. Never echo `PROXMOX_TOKEN_SECRET`, `PROXMOX_MCP_TOKEN` or a token id's secret,
   and never run the server's `token` subcommands.
8. **Protected guests** carry the Proxmox tag `protected` (and any VMIDs listed in the cluster entry). When asked, say
   whether a guest has it; it is read from the guest's tags, not from your memory.
9. **After a server restart in the middle of a change**, read the reconciled change set and the guest's state and
   report that final state before doing anything else.

## Tools by tier (read-only agent view: 36 tools)

| Group | What it answers |
|---|---|
| Cluster and nodes | `get_cluster_status` (quorum, nodes), `get_nodes`, `get_node_status`, `get_node_updates` |
| Guests | `get_vms`, `get_containers`, `get_guest_status`, `get_vm_config`, `get_container_config`, `get_container_ip` |
| Storage and content | `get_storage`, `list_isos`, `list_templates`, `list_backups`, `list_snapshots` |
| Tasks | `list_tasks`, `get_task_status` |
| Firewall (cluster, node, guest) | `get_cluster_firewall_rules`, `get_cluster_firewall_options`, `get_node_firewall_rules`, `get_node_firewall_options`, `get_guest_firewall_rules`, `get_guest_firewall_options`, `list_firewall_aliases`, `list_guest_firewall_aliases`, `list_firewall_ipsets`, `list_guest_firewall_ipsets`, `get_firewall_ipset_entries`, `get_guest_firewall_ipset_entries`, `list_firewall_security_groups`, `get_firewall_security_group_rules` |
| HA | `list_ha_rules`, `get_ha_rule` |
| Change sets | `get_proxmox_change_set`, `get_firewall_change_set`, `get_ha_rule_change_set`: read a change set. Planning one needs lab mode (below) |

In read-only mode the write tools are outside the agent token; a call is refused by scope.

## Write workflow (lab mode only)

Lab mode (`--lab-mode` on the server) waives **two-person approval and nothing else**: protected guests are still
refused. By default every guest is in scope; if the operator set `PROXMOX_AGENT_GUESTS`, only matching guests are, and
**guest-level reads** (config, status, snapshots, guest firewall) for other guests are refused too, because the token has
one guest selector. Cluster, node and storage reads are unaffected. It is for lab clusters, never production. The
agent has `plan_*`, `apply_*` and `get_*change_set` tools and no `approve_*` tool; direct-commit tools (`stop_vm`,
`start_vm`, `create_snapshot`, `clone_vm` and friends) are off unless the operator set `PROXMOX_ALLOW_DIRECT_COMMIT=true`
(next section), so by default state changes go through a change set.

1. **Name the mode and the cluster first** ("lab mode, cluster pve-lab, no second approver") before any plan. If the
   mode cannot be confirmed (no write tools in the list), stop and say so.
2. **Observe** with `get_vm_config` or `get_container_config`, `get_guest_status`, `list_snapshots` or the firewall or HA
   reads. Confirm the target guest's name, node and tags and that it is not `protected`.
3. **GAIT baseline** via `gait-session-tracking`: cluster, guest name, node, tags, status, config excerpt (redact
   credential-shaped values), and the mode you named.
4. **Plan** with `plan_proxmox_destroy` (destroy, delete or rollback snapshot, restore, migrate, VM config),
   `plan_restore_new_vmid`, `plan_firewall_change` or `plan_ha_rule_change`. Show the server's preview **verbatim**.
5. **Apply** with the matching `apply_*` tool and the change set id, then follow the task with `get_task_status`.
6. **Verify**: re-read the guest and compare observed against expected state; report both.
7. **GAIT record**: change set id, preview, approval waiver (`lab-mode`, no approver), task id, expected versus observed,
   pass or fail.

- A refusal (protected guest, out-of-scope guest, direct-commit off, scope, any server error) is reported verbatim: no
  retry, no other tool, no rewording of the request to get around it.
- A **stale plan** (the guest changed between plan and apply) is terminal for that change set: re-observe, then plan again.
- A **failed verification** is not retried silently: plan a rollback change set, show its preview, and **ask the operator**
  before applying it.
- Never run the server's `token` subcommands and never edit `tokens.json`; scopes are the operator's.

## Direct-commit (opt-in, lab and two-person)

With `PROXMOX_ALLOW_DIRECT_COMMIT=true` the server runs with `--allow-direct-commit` and the agent token also holds the
16 direct tools: `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`,
`update_container_resources`, `clone_vm`, `create_vm`, `create_container`, `resize_disk`, `create_backup`, `start_vm`,
`start_container`, `create_snapshot`, `download_iso`. They act in one call, with **no change set and no second approver**.
Only use them when the operator named this switch as on; if the tools are not in your list, it is off: say so and offer a
change set instead of improvising.

- **Refused with "direct-commit tools are disabled on this server; pass --allow-direct-commit":** the switch is off. Report
  it verbatim, name `PROXMOX_ALLOW_DIRECT_COMMIT=true` as the operator's setting, and do not retry or reword.
- **Production still needs a CR.** The switch changes how a call is made, not the change-request rule: on any cluster the
  operator calls production, follow `servicenow-change-workflow` before a direct call, exactly as before a plan.
- **Every call is GAIT-logged** (baseline, the call and its task id, verification): same steps as the write workflow,
  with the approval line reading "direct-commit, no approver".
- **Protection is partial for direct tools.** On a `protected` guest the server refuses `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources` and `create_backup` in `stop` or `suspend` mode; report and stop. It
  allows `start_vm`, `start_container`, `create_snapshot`, `create_backup` (snapshot mode), `clone_vm`, `resize_disk` (grow only; a shrink is refused outright), `create_vm`, `create_container` and `download_iso` on a protected guest by design. Do not use that to touch a guest the operator called production or
  protected without asking first; operators keep those off by narrowing `PROXMOX_AGENT_GUESTS`, and guests outside it are refused.

## Two-person mode (production)

The server runs as a system service under its own OS user, so you cannot read or edit its token store, replace its
binary or signal it. You hold the same `plan_*`, `apply_*` and `get_*change_set` tools as in lab mode and **no
`approve_*` tool**: a person approves, never you.

1. **Change request first.** In production no plan is made until `servicenow-change-workflow` reports the CR approved;
   follow that skill for the CR and do not repeat its steps. Name the mode, cluster and CR number to the operator.
2. Observe, GAIT baseline, then **plan** exactly as in the lab flow and show the preview verbatim.
3. **Stop and hand over.** Tell the operator the change set id and the exact command to run at their own terminal:
   `./scripts/integrations/proxmox-approve.sh guest <cluster> <vmid> <change_set_id>`, or `firewall <cluster> <change_set_id> --scope
   cluster|node|guest --object <object> [--node N] [--vmid V] [--name NAME]`, or `ha <cluster> <change_set_id> --rule
   <rule>`. Then wait.
4. The helper is **operator-only**: it needs a person at a terminal (it reads a typed confirmation from `/dev/tty`) and
   the approver's own token. Never run it, never pipe input to it, never ask the operator for the approver token, never
   try to approve by any other route, and never put an approver credential anywhere you can write.
5. When the operator says it is approved, read the change set with the `get_*change_set` tool and confirm its state is
   approved before `apply_*`. Then verify and write the GAIT record with the approver's name and time (from the operator
   and the change set), not a waiver.
6. **CR rejected, withdrawn or expired at any point:** halt. Do not apply an approved change set whose CR is no longer
   approved, say so, and let `servicenow-change-workflow` close it out.
7. Approval refused by the server (the planner or an agent token cannot approve) is reported verbatim and is final.

Token and scope changes need `sudo -u proxmoxmcp ... token ...` and a service signal. You have no sudo and must not run
`token` subcommands; ask the operator.

## GAIT and ServiceNow integration

- **GAIT:** every write follows `gait-session-tracking` (branch at session start, a turn per workflow step above).
- **Change requests:** lab mode is the one exception to the change-request gate (Principle III), because it is for lab
  clusters only. Anything else, including a cluster the operator calls production, is handled by
  `servicenow-change-workflow`: follow it for the CR, approval and closure; this skill does not repeat its steps, and no
  plan is made until that skill says the CR is approved.

## Example

> Which guests are on pve-lab, and is vmid 600 protected?

1. `get_cluster_status` for `pve-lab`: report quorum and nodes.
2. `get_vms` and `get_containers` for `pve-lab`: table of vmid, name, node, status, tags.
3. `get_vm_config` for `(pve-lab, 600)`: say whether tags include `protected`; redact credential-shaped values.

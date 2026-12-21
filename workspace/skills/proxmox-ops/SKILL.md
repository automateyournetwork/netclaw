---
name: proxmox-ops
description: "Read this for any question about Proxmox VE (PVE): clusters, nodes, guests (VMs and LXC containers), storage, snapshots, backups, tasks and firewall rules, for example when a vSRX, vMX or other lab guest runs on a hypervisor. Routes to the proxmox-mcp server, covers addressing by cluster and VMID, the several-cluster rule, what to do when it is not installed, when the token is refused or the cluster is unreachable, and what never to print. This skill covers the read-only tools; write modes are documented as they land."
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
  default: `./scripts/install.sh --add "proxmox"`, then `./scripts/proxmox-enable.sh enable` (`docs/PROXMOX.md`).
- Today NetClaw's agent token is **read-only**. Do not offer to start, stop, snapshot, clone, resize or delete a guest.
  Write modes are documented as they land; until then a write request is declined with that reason.
- **Not installed** (no `proxmox-mcp` tools in the list): say the Proxmox component is not installed and name the
  installer component `proxmox`. Do not try pyATS, SSH, `pvesh` or another tool instead.

## Rules

1. **Observe, do not assume.** Every answer about a cluster, guest or rule comes from a tool result in this turn.
2. **Address guests by `(cluster, vmid)`.** The server finds the node itself, because guests migrate. Do not name a
   node unless the user asks where a guest is; report the node the server returns.
3. **Several clusters:** every guest-addressed call names its cluster. If more than one is configured and the user did
   not say which, ask. Never guess the cluster from a VMID: the same VMID can exist on two clusters.
4. **Halt on failure.** A 401, a refused token, an unreachable cluster or a timeout stops the work. Report it as it came
   back and point at `./scripts/proxmox-enable.sh diagnose --live`. Do not retry in a loop or fill in state from memory.
5. **Refusals are final.** Report a refusal verbatim. Do not rephrase the request or reach for another tool.
6. **Never print a credential.** Guest configs can hold passwords, keys and `cipassword`-style values: replace anything
   credential-shaped with `[redacted]`. Never echo `PROXMOX_TOKEN_SECRET`, `PROXMOX_MCP_TOKEN` or a token id's secret,
   and never run the server's `token` subcommands.
7. **Protected guests** carry the Proxmox tag `protected` (and any VMIDs listed in the cluster entry). When asked, say
   whether a guest has it; it is read from the guest's tags, not from your memory.
8. **After a server restart in the middle of a change**, read the reconciled change set and the guest's state and
   report that final state before doing anything else.

## Tools by tier (read-only agent view: 36 tools)

| Group | What it answers |
|---|---|
| Cluster and nodes | `get_cluster_status` (quorum, nodes), `get_nodes`, `get_node_status` |
| Guests | `get_vms`, `get_containers`, `get_guest_status`, `get_vm_config`, `get_container_config`, `get_container_ip` |
| Storage and content | `get_storage`, `list_isos`, `list_templates`, `list_backups`, `list_snapshots` |
| Tasks | `list_tasks`, `get_task_status` |
| Firewall (cluster, node, guest) | `get_*_firewall_rules`, `get_*_firewall_options`, `list_*firewall_aliases`, `list_*firewall_ipsets`, `get_*firewall_ipset_entries`, `list_firewall_security_groups`, `get_firewall_security_group_rules` |
| Change sets | `get_proxmox_change_set` and its firewall and HA siblings: read a change set that exists; none can be planned in this mode |

The write tools exist on the server but are outside the agent token in this mode; a call is refused by scope.

## Example

> Which guests are on pve-lab, and is vmid 600 protected?

1. `get_cluster_status` for `pve-lab`: report quorum and nodes.
2. `get_vms` and `get_containers` for `pve-lab`: table of vmid, name, node, status, tags.
3. `get_vm_config` for `(pve-lab, 600)`: say whether tags include `protected`; redact credential-shaped values.

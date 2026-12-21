# Proxmox VE (spec 286)

NetClaw can read a Proxmox VE cluster through [rust-proxmoxmcp](https://github.com/mechubsec/rustproxmoxmcp), an external
MIT-licensed server. Lab and virtual-network work (vSRX, vMX, other guests on PVE) then gets live answers about nodes,
guests, storage, snapshots, tasks and firewall rules instead of guesses. It is optional and off by default.

This page covers the **read-only** setup, which is the default, and **lab** write mode. Two-person and direct-commit
modes are documented here as they land; they are refused today.

```
NetClaw --(Bearer, http://127.0.0.1:30031/mcp)--> rust-proxmoxmcp --(API token, HTTPS)--> Proxmox VE
```

| | |
|---|---|
| Needs | Linux x86_64 (WSL2 x86_64 included; no macOS or arm64 build upstream), `curl`, `tar`, `sha256sum`, `systemd --user` |
| Server | rust-proxmoxmcp 1.1.0, pinned in `config/external-binaries.json` |
| Skill | `proxmox-ops` |
| Transport | streamable HTTP on loopback, `PROXMOX_MCP_PORT` (default 30031), bearer `PROXMOX_MCP_TOKEN` |
| Tools | 36 in the read-only agent view (cluster, nodes, guests, storage, tasks, snapshots, firewall reads) |

## 1. On Proxmox: a token with audit rights only

Never use `root@pam`; `proxmox-enable.sh` refuses it. Create a service user and an API token:

1. Datacenter, Permissions, Roles: add a role with `VM.Audit,Sys.Audit,Datastore.Audit`.
2. Add a user such as `netclaw@pve` and an API token `agent` for it (untick "Privilege Separation" or grant the token the
   same role).
3. Datacenter, Permissions: give the user or token that role on path `/`.
4. Tag every guest that must never change `protected`. The server refuses writes to those guests whatever mode is on.

For writes later, the server README's `ProxmoxMcp` role is used instead of the audit-only one.

A cluster with a private CA: save its CA certificate as PEM and set `PROXMOX_CA_PATH`. There is no option to skip
certificate verification.

## 2. Install and enable

```bash
./scripts/install.sh --add "proxmox"      # verified binary only; nothing started
```

Put these in the runtime `.env` (names are in `.env.example`; the token secret is shown once by Proxmox). The runtime home
is OpenClaw's (`~/.openclaw`) or Hermes' (`~/.hermes`), resolved like `install.sh` does (`NETCLAW_RUNTIME`, `HERMES_HOME`);
`RUNTIME_HOME` overrides it:

```
PROXMOX_ENDPOINT=https://pve.example.org:8006
PROXMOX_TOKEN_ID=netclaw@pve!agent
PROXMOX_TOKEN_SECRET=<secret>
```

```bash
./scripts/proxmox-enable.sh enable            # render files, mint the agent token, write the user unit, start
./scripts/proxmox-enable.sh diagnose --live   # initialize + tools/list over loopback with the agent token
```

`enable` writes `PROXMOX_MCP_TOKEN` to `.env` and renders `clusters.json`, the secret file (0600) and the unit under
`<runtime-home>/proxmox/`. Restart the gateway so the `proxmox-mcp` registration is picked up. Then ask:
"cluster health", "list guests on pve", "firewall rules for guest 600".

**WSL2:** `systemd --user` is needed. Add `[boot]` and `systemd=true` to `/etc/wsl.conf`, run `wsl --shutdown`, reopen
the shell and run `loginctl enable-linger $USER`. Without it the script exits 4 and prints this fix.

## 3. Lab write mode (lab clusters only)

```
PROXMOX_WRITE_MODE=lab
PROXMOX_AGENT_GUESTS=tag:disposable        # optional; default is every guest (*)
```

```bash
./scripts/proxmox-enable.sh enable        # re-renders the unit with --lab-mode and widens the agent token's scopes
```

- **What lab mode is:** the server runs with `--lab-mode`, which waives two-person approval for every change set and
  **lifts no guest protection**. A guest tagged `protected` (or listed in `PROXMOX_PROTECTED_VMIDS`) is still refused.
  NetClaw never passes `--protectedtag`, and `diagnose` fails if it appears in the unit or on the live command line.
  Use it on lab clusters; production needs the two-person flow.
- **`PROXMOX_AGENT_GUESTS`** is optional. Unset, lab writes reach **all guests** (the server's `protected` tag and
  `PROXMOX_PROTECTED_VMIDS` still refuse protected ones). Set it (`vmid:600-699`, `tag:x`, `pool:x`, `node:x`,
  `type:qemu|lxc`, comma-separated) to narrow the token. The token has one guest selector, so narrowing it **also narrows
  guest-level reads** (guest config, status, snapshots, guest firewall) to those guests; cluster, node and storage reads
  are unaffected. This matches rustjunosmcp's single device scope.
- **What the agent can do:** plan and apply change sets (`plan_proxmox_destroy`, `plan_restore_new_vmid`,
  `plan_firewall_change`, `plan_ha_rule_change` and their `apply_*` and `get_*change_set` tools). It has no `approve_*`
  tool, and the direct-commit tools (stop, start, clone, snapshot create and so on) stay off.
- **Needs rust-proxmoxmcp >= 1.1.0** (`minWriteVersion` in `config/external-binaries.json`): `configure`, `start`,
  `restart` and `diagnose` exit 3 on an older binary, including a `PROXMOX_MCP_BIN` override. Reads are unaffected.
- **Back to read-only:** set `PROXMOX_WRITE_MODE=read-only`, run `enable`. The token narrows to `read` (signalled with
  SIGHUP) and `--lab-mode` leaves the unit.

The agent follows `workspace/skills/proxmox-ops`: name the mode, observe, GAIT baseline, plan, show the preview, apply,
verify, GAIT record. Change requests for anything beyond a lab go through `servicenow-change-workflow`.

## Inventory formats

`PROXMOX_CLUSTERS_FILE` points at an operator-managed multi-cluster file and overrides the single-cluster variables. Only
the canonical envelope is accepted:

```json
{"version": 1, "devices": {"pve": {"endpoint": "https://pve.example.org:8006", "token_id": "netclaw@pve!agent",
  "token_secret_file": "/path/to/pve.token", "protected_vmids": [], "protected_tags": ["protected"],
  "ca_pem_path": "/path/to/ca.pem"}}}
```

`token_secret_env` may replace `token_secret_file`; `ca_pem_path` is optional. The flat-map Junos and array PAN-OS
inventory formats are refused on purpose, so a file written for another server is never half-read.

## Tools by tier

All 36 tools below are readable by the agent token in read-only mode. The write tools exist on the server but are outside
that token (except the change-set lifecycle in lab mode), so they are refused by scope.

| Group | Tools |
|---|---|
| Cluster and nodes | `get_cluster_status`, `get_nodes`, `get_node_status`, `get_node_updates` |
| Guests | `get_vms`, `get_containers`, `get_guest_status`, `get_vm_config`, `get_container_config`, `get_container_ip` |
| Storage and content | `get_storage`, `list_isos`, `list_templates`, `list_backups`, `list_snapshots` |
| Tasks | `list_tasks`, `get_task_status` |
| Firewall | `get_cluster_firewall_rules`, `get_cluster_firewall_options`, `get_node_firewall_rules`, `get_node_firewall_options`, `get_guest_firewall_rules`, `get_guest_firewall_options`, `list_firewall_aliases`, `list_guest_firewall_aliases`, `list_firewall_ipsets`, `list_guest_firewall_ipsets`, `get_firewall_ipset_entries`, `get_guest_firewall_ipset_entries`, `list_firewall_security_groups`, `get_firewall_security_group_rules` |
| HA | `list_ha_rules`, `get_ha_rule` |
| Change sets | `get_proxmox_change_set`, `get_firewall_change_set`, `get_ha_rule_change_set`: read only |

Guest-addressed tools take `(cluster, vmid)`; the server resolves the node, so migration does not break a question.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `PROXMOX_CLUSTER_NAME` | `pve` | name used in every tool call |
| `PROXMOX_ENDPOINT` | none | `https://host:8006`, required |
| `PROXMOX_TOKEN_ID` | none | `user@realm!tokenid`; `root@pam` refused |
| `PROXMOX_TOKEN_SECRET` | none | private; rendered to a 0600 file |
| `PROXMOX_CA_PATH` | empty | PEM for a private CA |
| `PROXMOX_PROTECTED_TAGS`, `PROXMOX_PROTECTED_VMIDS` | `protected`, empty | written to the cluster entry; `protected` is always included |
| `PROXMOX_CLUSTERS_FILE` | empty | multi-cluster file, see above |
| `PROXMOX_WRITE_MODE` | `read-only` | `read-only` or `lab`; `two-person` is refused (exit 6) |
| `PROXMOX_AGENT_GUESTS` | empty (`*`) | guest selector for the agent token in `lab`; narrows guest reads too |
| `PROXMOX_MCP_PORT` | `30031` | loopback port |
| `PROXMOX_MCP_TOKEN` | generated | agent bearer, written by `enable` |
| `PROXMOX_MCP_BIN` | empty | operator-supplied binary (the version gate still applies) |

## Day to day

```bash
./scripts/proxmox-enable.sh status | start | stop | restart | disable
./scripts/proxmox-enable.sh diagnose [--live]
```

If a token is refused or the cluster is unreachable, NetClaw stops and reports it instead of assuming state. Exit codes:
0 ok, 2 usage or configuration, 3 version gate (writes need >= 1.1.0), 4 service manager unavailable, 5 diagnose failure,
6 two-person requested without the system unit.

## Upgrade and remove

```bash
cp ~/.openclaw/proxmox/changeset-state.json ~/.openclaw/proxmox/changeset-state.json.pre-upgrade   # if the file exists
# bump version and sha256 in config/external-binaries.json, then:
./scripts/install.sh --add "proxmox" && ./scripts/proxmox-enable.sh restart
./scripts/proxmox-enable.sh remove            # unit and binary; keeps config and credentials
./scripts/proxmox-enable.sh remove --purge    # also deletes them
```

A tampered tarball or a checksum or signature mismatch aborts the install and leaves no binary or registration behind.

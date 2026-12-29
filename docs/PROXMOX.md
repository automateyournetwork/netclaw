# Proxmox VE (spec 286)

NetClaw can read a Proxmox VE cluster through [rust-proxmoxmcp](https://github.com/mechubsec/rustproxmoxmcp), an external
MIT-licensed server. Lab and virtual-network work (vSRX, vMX, other guests on PVE) then gets live answers about nodes,
guests, storage, snapshots, tasks and firewall rules instead of guesses. It is optional and off by default.

This page covers the **read-only** setup (the default), **lab** write mode and **two-person** mode on a system unit.
Direct-commit (single-call stop, start, clone and so on) is an opt-in switch for lab and two-person, see below.

```
NetClaw --(Bearer, http://127.0.0.1:30031/mcp)--> rust-proxmoxmcp --(API token, HTTPS)--> Proxmox VE
```

| | |
|---|---|
| Needs | Linux x86_64 (WSL2 x86_64 included; no macOS or arm64 build upstream), `curl`, `tar`, `sha256sum`, `systemd --user` |
| Server | rust-proxmoxmcp 1.1.2, pinned in `config/external-binaries.json` |
| Skill | `proxmox-ops` |
| Transport | streamable HTTP on loopback, `PROXMOX_MCP_PORT` (default 30031), bearer `PROXMOX_MCP_TOKEN` |
| Tools | 36 in the read-only agent view (cluster, nodes, guests, storage, tasks, snapshots, firewall reads); 44 in lab, 60 in lab with direct-commit (measured on 1.1.2) |

## 1. On Proxmox: a token with audit rights only

Never use `root@pam`; `proxmox-enable.sh` refuses it. Create a service user and an API token:

1. Datacenter, Permissions, Roles: add a role with `VM.Audit,Sys.Audit,Datastore.Audit`.
2. Add a user such as `netclaw@pve` and an API token `agent` for it (untick "Privilege Separation" or grant the token the
   same role).
3. Datacenter, Permissions: give the user or token that role on path `/`.
4. Tag every guest that must never change `protected`. The server refuses writes to those guests whatever mode is on.

For writes later, the server README's `ProxmoxMcp` role is used instead of the audit-only one. Add to it what the
change sets you plan need, or apply fails with a redacted `proxmox api rejected` error:

- guest firewall change sets: `VM.Config.Network` (checked on the guest; grant it with the role, on `/` or the pool);
- cluster or node firewall and HA rule change sets: `Sys.Modify` on `/`. This also lets the token reboot nodes and
  change node network and disks, so leave it out unless you need those change sets.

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
./scripts/integrations/proxmox-enable.sh enable            # render files, mint the agent token, write the user unit, start
./scripts/integrations/proxmox-enable.sh diagnose --live   # initialize + tools/list over loopback with the agent token
```

`enable` writes `PROXMOX_MCP_TOKEN` to `.env` and renders `clusters.json`, the secret file (0600) and the unit under
`<runtime-home>/proxmox/`. Restart the gateway so the `proxmox-mcp` registration is picked up. Then ask:
"cluster health", "list guests on pve", "firewall rules for guest 600".

**WSL2:** `systemd --user` is needed. Add `[boot]` and `systemd=true` to `/etc/wsl.conf`, run `wsl --shutdown`, reopen
the shell and run `loginctl enable-linger $USER`. Without it the script exits 4 and prints this fix.

**User-unit sandbox** (checked on Ubuntu with systemd 259): a user manager enforces seccomp and no-new-privileges
directives, and the unit relies on those: `NoNewPrivileges`, `SystemCallFilter=@system-service`, `RestrictAddressFamilies`,
`MemoryDenyWriteExecute`, `LockPersonality`, `RestrictNamespaces`, `RestrictRealtime`, `RestrictSUIDSGID`, plus
`UMask=0077`. `ProtectSystem`, `ProtectHome`, `PrivateTmp` and `ProtectKernelTunables` need a mount namespace, which a
user manager cannot create where unprivileged user namespaces are restricted (Ubuntu's default): they start but do
nothing there (the unit keeps `PrivateTmp` for hosts where it applies). `IPAddressDeny` is not enforced in a user manager. `PrivateDevices` and `ProtectKernelModules` stop the unit
from starting. The two-person system unit has upstream's full sandbox.

## 3. Lab write mode (lab clusters only)

```
PROXMOX_WRITE_MODE=lab
PROXMOX_AGENT_GUESTS=tag:disposable        # optional; default is every guest (*)
```

```bash
./scripts/integrations/proxmox-enable.sh enable        # re-renders the unit with --lab-mode and widens the agent token's scopes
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
  tool, and the direct-commit tools (stop, start, clone, snapshot create and so on) stay off unless you set
  `PROXMOX_ALLOW_DIRECT_COMMIT=true` (next bullet).
- **Direct-commit (opt-in):** `PROXMOX_ALLOW_DIRECT_COMMIT=true`, then `configure` or `enable`. It does two things together:
  adds `--allow-direct-commit` to the unit (drop-in in two-person) and adds exactly 16 tools to the agent token:
  `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources`,
  `clone_vm`, `create_vm`, `create_container`, `resize_disk`, `create_backup` (all refused by the server without the flag)
  plus `start_vm`, `start_container`, `create_snapshot`, `download_iso` (not gated by the server; NetClaw keeps them
  behind the same switch). These act in one call with **no change set and no second approver**; the server logs each
  with `direct_commit_allowed=true`. Without the switch the server answers "direct-commit tools are disabled on this
  server; pass --allow-direct-commit" and the tools are not in the token. **Protection is partial for these tools:** on a
  `protected` guest the server refuses `stop_vm`, `shutdown_vm`, `reset_vm`, `stop_container`, `restart_container`, `stop_task`, `update_container_resources` and `create_backup` in `stop` or `suspend` mode. It deliberately **allows** `start_vm`, `start_container`, `create_snapshot`, `create_backup` (snapshot mode), `clone_vm`, `resize_disk` (grow only; a shrink is refused outright), `create_vm`, `create_container` and `download_iso`, so a protected guest can still be
  started, snapshotted, backed up or cloned. A guest selector cannot say "not protected", so to keep those off production
  guests, narrow `PROXMOX_AGENT_GUESTS` to the guests the agent may touch. Production
  still needs an approved change request and the agent writes a GAIT record per call. In `read-only` the variable is
  ignored with a notice. Setting it back to `false` and running `configure` narrows the token (SIGHUP), re-renders the
  unit and restarts a running service, so the flag leaves the live process too; `status` shows `direct-commit: on|off`
  and `diagnose` fails if the unit and the setting disagree.
- **Needs rust-proxmoxmcp >= 1.1.0** (`minWriteVersion` in `config/external-binaries.json`): the gate judges the binary the
  **unit runs** (its `ExecStart`). `configure` and `enable`, which re-render the unit from `PROXMOX_MCP_BIN`, exit 3 for
  an older override; `start`, `restart` and `diagnose` exit 3 only if the unit already runs an older binary, so with an
  override not yet applied they exit 0. `diagnose --live` exits 3 when the running server reports an older version.
  Reads are unaffected. On 1.1.0 every firewall and HA-rule apply against a non-empty object is refused with
  `fingerprint changed` (rustproxmoxmcp #271); 1.1.1 fixes it.
- **Back to read-only:** set `PROXMOX_WRITE_MODE=read-only`, run `enable`. The token narrows to `read` (signalled with
  SIGHUP) and `--lab-mode` leaves the unit.

The agent follows `workspace/skills/proxmox-ops`: name the mode, observe, GAIT baseline, plan, show the preview, apply,
verify, GAIT record. Change requests for anything beyond a lab go through `servicenow-change-workflow`.

## 4. Two-person mode (production)

Lab mode waives approval. Two-person mode keeps it: the agent plans, **a human approves with their own token**, the agent
applies and verifies. That only means something if the agent's OS account cannot read or edit the token store, replace
the binary, signal the service or read the Proxmox API secret, so two-person **needs the system form**: the service
runs as `rust-proxmoxmcp.service` under the dedicated `proxmoxmcp` user, not as a `systemd --user` unit. Without it,
`configure`, `enable`, `start` and `restart` exit 6 and name `migrate-system`.

The agent's account also **must not have passwordless sudo** (or be root): `sudo cat` would read the approver's token
and the Proxmox secret, and the separation would be gone. Password-protected sudo is fine, since the agent cannot type
the password. `diagnose` fails (exit 5) when `sudo -k -n true` succeeds or `sudo -k -n -l` lists any `NOPASSWD` grant,
even a narrow one such as `NOPASSWD: /usr/bin/cat`.

```
PROXMOX_WRITE_MODE=two-person
PROXMOX_AGENT_GUESTS=tag:disposable        # optional, as in lab mode
```

```bash
./scripts/integrations/proxmox-enable.sh migrate-system   # one sudo session; runs diagnose at the end
```

`migrate-system` needs `sudo` and `systemd`, and works from the packaging in the verified tarball (kept in
`<runtime-home>/proxmox/bin/<version>/packaging/`, no second download). It stops the user unit, creates the `proxmoxmcp`
user and directories, installs the binary root-owned at `/usr/local/bin/rust-proxmoxmcp`, mints a fresh agent token in
`/var/lib/proxmoxmcp/tokens.json`, moves only the audit log there, renders `/etc/proxmoxmcp/clusters.json` and `secrets/<cluster>.token` from
`.env`, writes a drop-in with NetClaw's flags (loopback HTTP; never `--lab-mode` or `--protectedtag`), starts the unit,
deletes the copies in the runtime home, and **blanks `PROXMOX_TOKEN_SECRET` in `.env`**. Two-person refuses to run while
that variable is set, because the agent could otherwise call Proxmox directly. The user-unit token store and open change
sets are not carried over, because the agent's account could write them (a planted approver token would approve its own
plans). So the agent gets a new bearer in `PROXMOX_MCP_TOKEN`: **restart the gateway** so its `proxmox-mcp` registration
sends it, re-plan open changes, and mint approver tokens. A failed run can be repeated. `PROXMOX_CLUSTERS_FILE` is not supported with two-person yet: manage `/etc/proxmoxmcp/clusters.json`
yourself.

After editing a clusters file yourself (`PROXMOX_CLUSTERS_FILE`, or `/etc/proxmoxmcp/clusters.json` in two-person), run
`restart`. A SIGHUP applies protection pin and tag changes only from rust-proxmoxmcp 1.1.2 (#275), and endpoint, credential,
CA and cluster-list changes always need a restart. `configure` restarts a running server itself when the file it renders
changes.

The agent token gets the plan, apply and `get_*` tools and no `approve_*` tool. `start`, `stop`, `restart`, `status`,
`diagnose` and `remove` act on whichever form is installed (system commands run through `sudo`; `remove` keeps
`/etc/proxmoxmcp` and `/var/lib/proxmoxmcp` unless `--purge`). `diagnose` in this form fails unless the unit is
system-scope and runs as `proxmoxmcp`, its command line is loopback with no `--lab-mode` or `--protectedtag`, `tokens.json`
and the API secret are neither readable nor writable by you, the state file, clusters file and binary are not writable by
you, and `.env` has no `PROXMOX_TOKEN_SECRET`.

**Mint an approver token** (a person, never the agent; the secret is printed once, so copy it to your password manager from
your own terminal and never into a NetClaw directory or `.env`):

```bash
sudo -u proxmoxmcp /usr/local/bin/rust-proxmoxmcp token add --tokens-file /var/lib/proxmoxmcp/tokens.json \
  --name approver-<you> --devices '*' --guests '*' --actions read,low,destructive --actor-type human \
  --tools get_proxmox_change_set,approve_proxmox_change_set,get_firewall_change_set,approve_firewall_change,get_ha_rule_change_set,approve_ha_rule_change,<operation tools>
sudo systemctl kill -s HUP rust-proxmoxmcp.service
```

Add the operation tools of the kinds this person may approve (the server authorises an approval against the concrete
operation, for example `delete_vm` or `create_firewall_rule`; the list is `OPERATION_TOOLS` in `scripts/integrations/proxmox_enable.py`).
Later token or scope changes need the same `sudo` plus the signal; `proxmox-enable.sh configure` re-scopes the agent token
for you when you run it with sudo available.

**Approve a change set.** NetClaw plans (after an approved ServiceNow CR for production) and gives you the id; you run
the helper at your own terminal:

```bash
./scripts/integrations/proxmox-approve.sh guest    <cluster> <vmid> <change_set_id>
./scripts/integrations/proxmox-approve.sh firewall <cluster> <change_set_id> --scope cluster|node|guest --object <obj> [--node N] [--vmid V] [--name NAME]
./scripts/integrations/proxmox-approve.sh ha       <cluster> <change_set_id> --rule <rule>
```

It asks for the approver token on a hidden prompt (or one line on stdin with `--token-stdin`), prints the server's stored
preview, then asks you to type `approve <change_set_id>` on the controlling terminal. With no terminal it refuses (exit 3),
so it cannot be scripted by the agent. The URL defaults to `http://127.0.0.1:$PROXMOX_MCP_PORT/mcp` (loopback only unless
`--allow-remote` with `https://`). Exit codes: 0 approved, 1 you cancelled, 2 usage or connection, 3 refused before
approving (state, no preview, no terminal), 4 outcome unknown (the request was sent but no confirmed `Approved` reply came
back: read the change set before deciding, never re-run blindly), 5 the server refused the approval (token not human,
missing scope, or you are the planner).

**What the OS separation covers, and what it does not.** It stops an agent running as your login from reading or editing
the token store and state, replacing the binary, signalling or stopping the service, or reading the cluster's API secret
(now root- and `proxmoxmcp`-owned). It does not help if the agent has `sudo`, if you run the agent as root or as
`proxmoxmcp`, if you paste the approver token where the agent can read it, or if an operator approves without reading the
preview. Run the agent without `sudo`. The system unit inherits upstream's sandbox.

**Back to lab or read-only:** set `PROXMOX_WRITE_MODE=read-only` (or `lab`), put `PROXMOX_TOKEN_SECRET` back in `.env`, then
`./scripts/integrations/proxmox-enable.sh migrate-user`. It stops the system unit, copies the token store and state back to your
runtime home, re-renders the user unit and removes the system unit, binary and `/etc` and `/var/lib` files (the
`proxmoxmcp` account stays).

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
| `PROXMOX_TOKEN_SECRET` | none | private; rendered to a 0600 file. Blanked by `migrate-system`; two-person refuses while it is set |
| `PROXMOX_CA_PATH` | empty | PEM for a private CA |
| `PROXMOX_PROTECTED_TAGS`, `PROXMOX_PROTECTED_VMIDS` | `protected`, empty | written to the cluster entry; `protected` is always included |
| `PROXMOX_CLUSTERS_FILE` | empty | multi-cluster file, see above |
| `PROXMOX_WRITE_MODE` | `read-only` | `read-only`, `lab` or `two-person` (needs `migrate-system`, else exit 6) |
| `PROXMOX_AGENT_GUESTS` | empty (`*`) | guest selector for the agent token in `lab` and `two-person`; narrows guest reads too |
| `PROXMOX_ALLOW_DIRECT_COMMIT` | `false` | `true` adds `--allow-direct-commit` and the 16 direct tools to the agent token (lab and two-person; ignored in read-only) |
| `PROXMOX_MCP_PORT` | `30031` | loopback port |
| `PROXMOX_MCP_TOKEN` | generated | agent bearer, written by `enable` |
| `PROXMOX_MCP_BIN` | empty | operator-supplied binary (the version gate still applies) |

## Day to day

```bash
./scripts/integrations/proxmox-enable.sh status | start | stop | restart | disable
./scripts/integrations/proxmox-enable.sh diagnose [--live]
./scripts/integrations/proxmox-enable.sh migrate-system | migrate-user     # sudo; see section 4
```

If a token is refused or the cluster is unreachable, NetClaw stops and reports it instead of assuming state. Exit codes:
0 ok, 2 usage or configuration, 3 version gate (writes need >= 1.1.0), 4 service manager unavailable, 5 diagnose failure,
6 two-person requested without the system unit.

## Upgrade and remove

Upgrade (user form):

```bash
cp ~/.openclaw/proxmox/changeset-state.json ~/.openclaw/proxmox/changeset-state.json.pre-upgrade   # if the file exists
# bump version and sha256 in config/external-binaries.json, then:
./scripts/install.sh --add "proxmox"          # runs extbin_upgrade: installs alongside, flips `current` only after --version passes
./scripts/integrations/proxmox-enable.sh restart
```

The new version is downloaded and verified (pin hash, published hash, cosign) next to the old one. `bin/current` moves
only once the new binary reports the pinned version, and the old version directory is deleted only after that. Any
failure leaves the previous install exactly as it was. `restart` is separate on purpose: nothing restarts the service for
you.

Upgrade (two-person, system form): the root-owned copy is not touched by the install. After the steps above, replace it
and restart (`restart` then runs the version gate on the new copy):

```bash
sudo install -m 0755 -o root -g root ~/.openclaw/proxmox/bin/current /usr/local/bin/rust-proxmoxmcp
./scripts/integrations/proxmox-enable.sh restart
```

Remove:

```bash
./scripts/integrations/proxmox-enable.sh remove            # unit(s) and binaries; keeps config, credentials, tokens and state
./scripts/integrations/proxmox-enable.sh remove --purge    # also deletes them
```

In the system form `remove` stops and disables `rust-proxmoxmcp.service` and deletes the unit, drop-in and
`/usr/local/bin/rust-proxmoxmcp` through `sudo`; `/etc/proxmoxmcp` and `/var/lib/proxmoxmcp` stay unless `--purge`.
PROXMOX_* values in `.env` are never edited by `remove`.

A tampered tarball or a checksum or signature mismatch aborts the install and leaves no binary or registration behind.

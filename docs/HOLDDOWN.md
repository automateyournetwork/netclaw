# Holddown change firewall for Junos (spec 234)

[Holddown](https://github.com/Jitter00/holddown) (`holddown` on PyPI, MIT) is an MCP proxy between an agent and the MCP
server for its routers. It applies fixed rules to every call. This guide puts it in front of `junos-mcp`, the Junos server
NetClaw already ships. It is optional and off by default.

```
before:  NetClaw --> junos-mcp-server --> routers
after:   NetClaw --> Holddown --> junos-mcp-server --> routers
```

On a router labelled production, which is every router the policy does not list:

- the exact change is dry-run first, and the rules read the diff the router reports, not what the agent says;
- anything beyond an allowlisted kind of change (an interface description by default) needs a person to approve that
  diff, signed with their SSH key, or in Slack if that is set up;
- the commit has to be a `commit confirmed`, which the router takes back by itself unless it is confirmed;
- the confirm is refused until the router was looked at and its BGP sessions are as the change means them to be;
- a change that could cut management access is refused, and only `show` commands are run.

Every decision is in Holddown's audit log (`holddown log`).

NetClaw's part is this guide, the `holddown` skill and `scripts/integrations/holddown-enable.sh`, which changes the `junos-mcp` entry
and checks it. Tool names stay the same, so the `junos-network` skill needs no change. ServiceNow gating stays as it is.

| | |
|---|---|
| Needs | the Junos component (`./scripts/install.sh --add junos`), Python 3.11+, the OpenClaw runtime |
| Run with | NetClaw 2.0.7 and 2.1.11, Junos 20.4R3.8 (vSRX) |
| Not run with | the Hermes runtime, multi-user Borders, a newer Junos |
| Full documentation | <https://github.com/Jitter00/holddown> |

## One machine, or a bastion

Holddown on NetClaw's own machine is enough to try it. There it is **advisory**: the agent's shell runs as the same user,
so it can read the router logins and go round it. To enforce the rules, put Holddown and the logins on another machine
that is the only one the routers accept management from, and let NetClaw start it there over SSH. Steps 1 to 3 are for one
machine; the bastion has its own section below.

## 1. Install Holddown

As the user NetClaw runs as, into an environment of its own:

```bash
uv tool install holddown==0.48.0
```

## 2. Policy, topology and approver

```bash
scripts/integrations/holddown-enable.sh enable
```

Without a policy this changes nothing and prints the `holddown init` command for the Junos server you have registered.
Put your lab routers in it (`--lab NAME` for each; leave `--lab` out if there are none) and run it. Then:

1. Read `~/.config/holddown/policy.yaml`. The `devices` section has the labels.
2. Fill in `~/.config/holddown/topology.yaml`: sites, addresses and links. The impact analysis shown to the approver is
   made from it.
3. Make an approver key **with a passphrase** and allow it. Without the passphrase, an agent on this machine could sign:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/holddown_approver -C "holddown approvals"
holddown allow-signer <name> ~/.ssh/holddown_approver.pub
```

**Junos 20.4.** There `junos-mcp-server` does not find its own pending commit, so a confirm does nothing and every change
rolls back when its timer ends, with Holddown or without
([junos-mcp-server PR 40](https://github.com/Juniper/junos-mcp-server/pull/40)). Until that is merged, see
[Holddown's patch](https://github.com/Jitter00/holddown/blob/main/patches/README.md).

## 3. Enable it

```bash
scripts/integrations/holddown-enable.sh enable --dry-run    # shows the entry
scripts/integrations/holddown-enable.sh enable              # writes it, after a backup
openclaw gateway restart
```

It changes `command` and `args` of `junos-mcp` in the runtime `openclaw.json` and keeps the rest of the entry. The
original entry is recorded beside the file for `disable`.

## On a bastion

1. Install Holddown on the bastion and give it the routers:
   [Bastion install](https://github.com/Jitter00/holddown/blob/main/docs/deployment.md#bastion-install).
2. On NetClaw's machine, as its user, run Holddown's
   [`deploy/setup-agent.sh`](https://github.com/Jitter00/holddown/blob/main/docs/deployment.md#agent-machine). It makes a
   key and prints the command with which the bastion's administrator ties that key to the proxy and nothing else.
3. Point `junos-mcp` at it, then restart the gateway:

```bash
scripts/integrations/holddown-enable.sh enable --bastion holddown@bastion.example.net --identity ~/.ssh/holddown_agent_junos
```

4. Take the router logins off NetClaw's machine: the Junos device list and its key, and any testbed or environment value
   for the same routers. No other NetClaw server (pyATS, `multivendor-cli-mcp`, gNMI) may have a login on a router
   Holddown guards. Delete the login NetClaw had on the routers as well: the record `disable` uses and the backups still
   name the old server and its device list.
5. Let the routers accept management from the bastion only:
   [an example filter](https://github.com/Jitter00/holddown/blob/main/docs/deployment.md#management-from-the-bastion-only).

## 4. Check

```bash
scripts/integrations/holddown-enable.sh status
scripts/integrations/holddown-enable.sh diagnose --live
```

`diagnose --live` starts what is registered, lists its tools, and fails if Holddown is not what answers or if a tool could
approve a change. It calls no tool.

## 5. First change

On a production router, ask for a read, then for a small change, then for one that needs an approval:

> show me the BGP summary of edge-1

> set the description of ge-0/0/1 on edge-1 to "uplink to core"

> add the NTP server 192.0.2.123 on edge-1

The last one stops at `approval-required`. NetClaw tells you the request id; in your own terminal:

```bash
holddown pending
holddown approve <id>
```

NetClaw then commits with a rollback timer, checks and confirms.

## Turn it off, and NetClaw's installer

```bash
scripts/integrations/holddown-enable.sh disable     # the original junos-mcp entry again; then restart the gateway
```

While Holddown is enabled, an installer run that writes the Junos entry stops with `Preserved custom launch commands;
reconcile these registrations before retrying: junos-mcp`. The entry is left alone: that is meant, or an update would take
the firewall out. Run `disable`, the installer, then `enable`, and restart the gateway only after that.

## Troubleshooting

| Symptom | Check |
|---|---|
| `holddown not found` | Step 1, or `enable --command /path/to/holddown` |
| `no Holddown policy` | Run the command it prints (step 2) |
| `policy ... is for the adapter ...` | `holddown init` was run without `--adapter junos` |
| `--live`: it stopped before answering | Run `holddown proxy` by hand: it prints what is wrong with the policy. On a bastion, run the registered `ssh` command |
| `--live`: none is Holddown's | The entry does not reach Holddown; run `status` to see what it starts |
| Every change rolls back although it was confirmed | Junos 20.4, step 2 |

## What NetClaw does not verify

The rules are Holddown's and are tested in its own repository; its record of runs with NetClaw is in
[docs/netclaw.md](https://github.com/Jitter00/holddown/blob/main/docs/netclaw.md). NetClaw's tests cover the entry, the
checks and the documents, offline. Holddown is not affiliated with NetClaw, OpenClaw or Juniper Networks.

# AristaClaw: NetClaw Edge on Arista EOS

A preview for lab switches, qualified on vEOS-lab only. [Specification](../../specs/9002-aristaclaw/spec.md) ·
[What was tested](../../specs/9002-aristaclaw/verification.md)

## What runs on the switch

| EOS daemon | Runs as | Does |
|---|---|---|
| `EdgeCollector` | root on the host | Fixed `show` commands every 30 seconds, written to `/run/eos-edge/snapshot.json` |
| `EdgeApp` | uid 10001 in a Podman container | Dashboard, local chat, changes and MCP reads |

## Install

1. Build from the repository root:

   ```bash
   docker build --platform linux/amd64 -t netclaw-edge-eos:latest -f deploy/catalyst-edge/eos/Dockerfile .
   docker save netclaw-edge-eos:latest -o image.tar
   ```

2. Copy `image.tar`, `edge.env` (below), `deploy/catalyst-edge/eos/edge-on-switch.sh` and
   `mcp-servers/catalyst-edge-mcp/eos/collector.py` to `/mnt/flash/aristaclaw` on the switch. Root must own the directory and
   nobody else may write to it.
3. As root on the switch, run `/mnt/flash/aristaclaw/edge-on-switch.sh load`, then delete `image.tar`.
4. Configure EOS:

   ```text
   management api http-commands
      protocol https
      protocol unix-socket
      no shutdown
      vrf MGMT
         no shutdown
   daemon EdgeCollector
      exec /mnt/flash/aristaclaw/edge-on-switch.sh collect
      no shutdown
   daemon EdgeApp
      exec /mnt/flash/aristaclaw/edge-on-switch.sh app
      no shutdown
   ```

5. Permit TCP 8443 from your management stations in the management VRF's control-plane ACL. Copy the default ACL and add to it:
   replacing it with a short list can lock you out.

`edge.env` holds no secrets:

```bash
EDGE_VRF=MGMT
EDGE_INTERVAL=30
EOS_HOST=127.0.0.1
NETCLAW_EOS_DEVICE=leaf-a
NETCLAW_EOS_CERT_SHA256=<sha256 of the switch's eAPI certificate>
NETCLAW_EOS_SERVICE_USERS=<accounts that must not sign in>
NETCLAW_EDGE_LISTEN=192.0.2.11
NETCLAW_EDGE_PORT=8443
# Lab changes stay off unless both of these are set
# NETCLAW_EDGE_MODE=lab
# NETCLAW_EOS_CHANGE_DEVICE=leaf-a
```

## Before you rely on it

- **Set an enable secret.** Without one, EOS lets any login become privilege 15 in its own CLI.
- The dashboard starts with a self-signed certificate. Put your own in `data/tls`.
- Applied changes go to the running configuration and are not saved for you.

## Remove

`no daemon EdgeApp`, `no daemon EdgeCollector`, restore the control-plane ACL, then delete `/mnt/flash/aristaclaw`.

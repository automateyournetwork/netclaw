# AristaClaw: NetClaw Edge on Arista EOS

A preview for lab switches, qualified on vEOS-lab only. [Specification](../../specs/9002-aristaclaw/spec.md) ·
[What was tested](../../specs/9002-aristaclaw/verification.md)

## What runs on the switch

| EOS daemon | Runs as | Does |
|---|---|---|
| `EdgeCollector` | root on the host | Fixed `show` commands every 30 seconds, written to `/run/eos-edge/snapshot.json` |
| `EdgeApp` | uid 10001 in a Podman container | Dashboard, chat page, changes and MCP reads |
| `EdgeAgent` (optional) | uid 10003 in a second Podman container | The AI agent (OpenClaw) that answers chat. The only container that gets the AI key |

## Install

1. Build from the repository root. The first line rebuilds the chat page; until the rebuilt files are committed, chat without the AI
   agent rejects EOS answers:

   ```bash
   (cd ui/netclaw-visual && npm ci --ignore-scripts && npx vite build -c vite.chat-edge.config.js)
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

## Add the AI agent

Without it, chat answers come from a local lookup with no AI. With it, the model decides what to read, reads this switch through seven
read-only tools, and writes the answer. The app adds no prepared facts to the question.

1. Build and copy the second image, then `load` as above:

   ```bash
   docker build --platform linux/amd64 -t netclaw-edge-eos-agent:latest -f deploy/catalyst-edge/eos/agent.Dockerfile .
   docker save netclaw-edge-eos-agent:latest -o agent.tar
   ```

2. Add to `edge.env`: `NETCLAW_EOS_CHAT=gateway` and `NETCLAW_AGENT_MODEL=anthropic/claude-sonnet-5-5`.
3. Add `daemon EdgeAgent` with `exec /mnt/flash/aristaclaw/edge-on-switch.sh agent`, and restart `EdgeApp`.
4. Type the key: `edge-on-switch.sh key`, as root on the switch. The management VRF must reach `api.anthropic.com`.

### How the key is kept

- Typing it shows nothing. It is checked with Anthropic at no cost before it is saved, and is never a command argument.
- On flash it is encrypted (AES-256, `anthropic-key.enc`). It is opened only into RAM, for the agent's container.
- It is never in `edge.env`, the EOS configuration, an image, the dashboard or the app's container.
- **The limit:** the agent starts unattended, so the switch can open the key by itself. The opening key is in `/persist/secure`, where EOS
  keeps its SSH host keys, and EOS writes that area to flash. Root on the switch, or someone with the whole flash, can recover the AI
  key. Use a separate key with a low spend limit.
- `edge-on-switch.sh forget` removes it.

### What the agent may do

Seven reads and its own session status. No shell, files, web, schedules or delegation, and it cannot propose a change. The list is in
`eos/agent.py`; OpenClaw enforces it.

## Before you rely on it

- **Set an enable secret.** Without one, EOS lets any login become privilege 15 in its own CLI.
- The dashboard starts with a self-signed certificate. Put your own in `data/tls`.
- Applied changes go to the running configuration and are not saved for you.

## Remove

`edge-on-switch.sh forget`, `no daemon EdgeAgent`, `no daemon EdgeApp`, `no daemon EdgeCollector`, restore the control-plane ACL, then delete `/mnt/flash/aristaclaw`.

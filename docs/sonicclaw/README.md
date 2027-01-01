# SonicClaw: NetClaw Edge on SONiC (EdgeCore)

Lab packaging for a NetClaw edge agent that runs as a Docker container on a SONiC switch. The large model stays off the switch. This path is for lab use until it has been validated on physical EdgeCore hardware.

CatClaw is the Catalyst 9300 IOx app. SonicClaw is the same idea on SONiC: the agent lives on the switch, reads local state, and calls an external model when you configure one.

## What runs on the switch

| Piece | Where | Does |
|---|---|---|
| Collector | Host Python, systemd `sonic-edge-collector` | Fixed `show` commands and one STATE_DB read, written to `/var/lib/sonic-edge/samples/snapshot.json` |
| Edge container | Docker, uid 10001, read-only root | `/healthz`, read-only tools, model settings. No switch credential |

The container never runs `show` itself. It reads the snapshot the collector published.

## Packaging choice

This install uses plain Docker (`docker load` and a systemd unit), not a SONiC feature container and not `sonic-package-manager`.

Feature containers are built into the SONiC image and registered in CONFIG_DB. Adding one means changing that image or shipping a SONiC Application Extension package. Community SONiC, EdgeCore builds, and vendor forks do not share one extension installer, and `sonic-package-manager` is not on every switch. A lab install on a running switch can load a container without rebuilding the NOS.

The cost is lifecycle: a NOS upgrade can drop a container that is not a registered feature. After an upgrade, load and start again. Persistence across reload is not claimed.

## Resource envelope

The container is started with 512 MB RAM, 1 CPU, a read-only root filesystem, no capabilities, and a 32 MB `/tmp`. That is a starting limit for a coordinator with no local model. It has not been measured on a physical EdgeCore switch. If the control plane is tight, lower `NETCLAW_SONIC_MEMORY` only after you have watched `docker stats` on that box.

## Install

Workstation: Python 3, SSH, SCP, and Docker to build. Put these names in a `.env` with mode 0600. Never commit values.

| Name | Purpose |
|---|---|
| `SONIC_HOST` | Management address of the SONiC switch |
| `SONIC_USER` | SSH user, default `admin` |
| `SONIC_SSH_KEY` | Optional private key path |
| `ANTHROPIC_API_KEY` or `SONIC_MODEL_API_KEY` | Optional. Copied to `edge.secrets.env` on the switch, mode 0600 |

```bash
deploy/sonic-edge/build.sh
scripts/sonic-edge/install.sh --check
scripts/sonic-edge/install.sh install
```

The build writes `build/sonic-edge/netclaw-sonic-edge-amd64.tar` and `netclaw-sonic-edge-arm64.tar`. EdgeCore platforms in the field are mostly x86_64. Some newer switches are arm64. The installer picks the tar that matches `uname -m` on the switch.

Manual path, if you prefer to copy files yourself:

1. Build the tarballs.
2. Copy the matching tar, `on-switch.sh`, `collector.py`, `policy.py`, the two unit files, and `edge.env` to the switch.
3. As root: `on-switch.sh load` then `on-switch.sh start`.

## Status

```bash
scripts/sonic-edge/install.sh status
curl http://<switch-mgmt>:9108/healthz
```

On the switch: `sudo /opt/sonic-edge/on-switch.sh status`.

`/healthz` reports `ok: true` when the snapshot is present, successful, and younger than 120 seconds. Read tools:

```bash
curl -s http://<switch-mgmt>:9108/v1/tools
curl -s -X POST http://<switch-mgmt>:9108/v1/tools/call -H 'Content-Type: application/json' -d '{"name":"sonic_version"}'
```

Writes are refused with HTTP 403 and a line in `/var/lib/sonic-edge/data/audit.log`.

## Model settings

The model is external. `edge.env` names the provider. The key goes in `edge.secrets.env`. `/v1/model` reports whether a provider and key are present. It never returns the key. Chat against that model is not part of this first packaging path: the container is the coordinator and the tool runner.

## Community SONiC and EdgeCore builds

Both run Docker and the `show` CLI. They differ in image name, default containers, and whether an application extension manager is installed. This installer talks to Docker and systemd, which both families provide. It does not call vendor-only commands. If `show platform summary` does not mention EdgeCore or Accton, the check warns and continues, because some lab images use a generic platform string.

## Remove

```bash
scripts/sonic-edge/install.sh uninstall
```

That stops the units, removes the `netclaw-sonic-edge` container and image, and deletes `/opt/sonic-edge` and `/var/lib/sonic-edge`. It does not touch `bgp`, `swss`, `syncd`, or other SONiC containers.

## Recovery

If health stays on `waiting-for-snapshot`, check `systemctl status sonic-edge-collector` and that `/var/lib/sonic-edge/samples/snapshot.json` exists. If the container is down, `sudo systemctl restart sonic-edge`. After a NOS upgrade, copy the bundle again and run `load` and `start`. Do not reload a lab switch just to test this agent.

## Honest limits

- Lab only. Not validated on physical EdgeCore hardware.
- Not qualified for production.
- Survival across reload or NOS upgrade is not claimed.
- No dashboard, no change workflow, no on-switch model.
- Read-only. There is no approval path for configuration changes in this release.

Specification: [`specs/300-sonic-edgecore-edge/`](../../specs/300-sonic-edgecore-edge/).

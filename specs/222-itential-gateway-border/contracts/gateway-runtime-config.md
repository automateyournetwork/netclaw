# Contract: NetClaw gateway container runtime

## Build

| Build arg | Required | Meaning |
|---|---|---|
| `GATEWAY5_IMAGE` | yes | Upstream Itential Gateway 5 image reference (5.5.x, amd64) |
| `OPENCLAW_VERSION` | no (default `2026.7.1-2`) | Qualified OpenClaw pin |

`deploy/itential-gateway/build.sh` checks Docker free space (needs 6 GB) before building and never prunes.

## Volumes

| Mount | Owner | Content |
|---|---|---|
| `/etc/gateway` | gateway (upstream) | Gateway DB, runner state |
| `/var/lib/netclaw` | NetClaw | Border and member homes, provisioning record, tokens, audit, GAIT |
| `/etc/ssl/gateway5` (read-only) | operator | `gw-manager.pem`, `gw-manager-key.pem`, `secrets.key` |
| `/run/netclaw-secrets` (read-only) | operator | `border.env` (model key, e.g. `OPENROUTER_API_KEY`), `netbox.env`, optional `testbed.yaml` |

## Environment

| Variable | Required | Meaning |
|---|---|---|
| `GATEWAY_CONNECT_HOSTS` | yes | Platform gateway-manager host:port |
| `GATEWAY_APPLICATION_CLUSTER_ID` | yes | Cluster id registered with `itential-gateway-register.py` |
| `GATEWAY_*` (all other upstream variables) | as upstream | Passed to `iagctl server` unchanged |
| `NETCLAW_RISK_NAME` | no (default cluster id, lowercased) | NCFED Risk name |
| `NETCLAW_MEMBERS` | no (default `netbox,pyats`) | Members to provision |
| `NETCLAW_BORDER_MODEL` | no | Border model id (OpenClaw provider/model form) |
| `NETCLAW_HUD_UI_PORT` | no (default 3000) | HUD UI port |
| `NETCLAW_BORDER_MCP_PORT` | no (default 8766) | Loopback Border MCP port |

## Published ports

| Port | Purpose | Default publish |
|---|---|---|
| 1179/tcp | NCFED (Border only) | host, all interfaces |
| 3000/tcp | HUD UI | host loopback only (`127.0.0.1:3000`) |

Nothing else is published. The gateway's own gRPC port stays unpublished unless the operator opts in.

## Commands

| Command | Meaning |
|---|---|
| `docker exec <c> netclaw-gateway health` | Exit 0 only if every supervised program runs and the Border daemon answers |
| `docker exec <c> netclaw-gateway version` | Image, NetClaw, OpenClaw, gateway versions |
| `docker exec <c> netclaw-gateway hud-url` | Prints the HUD URL and the local-access login instructions |

## HUD and the Platform

The Platform cannot proxy the HUD, because the gateway connects outbound only. The HUD URL is served from the gateway host. From the 2.1 identity spec, Itential credentials sign in to the HUD, and the Platform can show the link in Work Center tasks or forms.

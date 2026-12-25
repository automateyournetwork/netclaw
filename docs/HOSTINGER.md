# NetClaw on a Hostinger VPS

This template runs one single-user NetClaw from a single Compose file, with no
installer to answer. It works on any amd64 VPS with Docker. For a team, use the
[Admin guide](ADMIN-GUIDE.md) instead.

[![Deploy on Hostinger](https://assets.hostinger.com/vps/deploy.svg)](https://www.hostinger.com/docker-hosting?compose_url=https://raw.githubusercontent.com/automateyournetwork/netclaw/main/deploy/hostinger/docker-compose.yml)

You can also open **Docker Manager → Compose → Compose from URL** and paste:

```text
https://raw.githubusercontent.com/automateyournetwork/netclaw/main/deploy/hostinger/docker-compose.yml
```

It includes OpenClaw, the HUD and the `minimal` profile: pyATS, GAIT audit trail,
subnet calculator, draw.io and RFC lookup.

## Settings

| Variable | Use |
|---|---|
| `ANTHROPIC_API_KEY` or `OPENROUTER_API_KEY` | One is needed for chat |
| `NETCLAW_MODEL` | Optional `provider/model`; empty uses a default for your key |
| `NETCLAW_DOMAIN` | Optional public hostname, for example `netclaw.example.com` |
| `NETCLAW_HUD_PASSWORD` | Required with a domain; at least 12 characters |
| `NETCLAW_HUD_USER` | User name for that password; default `netclaw` |
| `NETCLAW_HTTP_PORT`, `NETCLAW_HTTPS_PORT` | Host ports; default 80 and 443 |

In a Compose `.env` file, put a password that contains `$` in single quotes.

## Open the HUD

**Private (default).** Nothing is reachable from the internet. On your computer:

```bash
ssh -L 3000:127.0.0.1:3000 root@YOUR_VPS_IP
```

**Public.** Point the domain's DNS record at the VPS, set `NETCLAW_DOMAIN` and
`NETCLAW_HUD_PASSWORD`, and redeploy. Caddy obtains the certificate, which needs
ports 80 and 443. If Traefik or another project already uses them, stay private
or change the ports and put that proxy in front yourself; this file does not
configure Traefik.

In both cases, get a one-time sign-in link, valid for two minutes, by running
this in the container's terminal in Docker Manager:

```bash
netclaw-login
```

Or over SSH on the VPS:

```bash
docker exec "$(docker ps -q --filter label=com.docker.compose.service=netclaw)" netclaw-login
```

The start-up log also prints one link.

## Security

- NetClaw can hold credentials for your network devices. Prefer private access,
  or restrict ports 80 and 443 to your addresses in the VPS firewall.
- The container runs as a non-root user with no Linux capabilities.
- A VPS cannot reach private devices by itself. Connect it with a VPN you control.
- Anyone who can administer the VPS can read the state volume and the variables.

## Data, updates and limits

Settings, conversations, the testbed and certificates live in the `netclaw-data`
volume. Back it up before updating, then pull the new image and redeploy. The
update refreshes bundled skills and tools; it keeps your configuration, persona
files and testbed (`workspace/testbed/testbed.yaml` in the volume). To go back,
set `NETCLAW_IMAGE` to the earlier version and restore the backup.

Deleting the volume deletes all of it.

Other components are not installed at run time, because a container replacement
would discard them. Build your own image with another
[install profile](../README.md#quick-install):

```bash
docker build -f deploy/hostinger/Dockerfile --build-arg NETCLAW_PROFILE=cisco -t netclaw-hostinger:cisco .
```

Only `minimal` has been checked. Components that need Docker, raw sockets or
extra system packages will not work in this image as it stands.

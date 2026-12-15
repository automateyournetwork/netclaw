# Quickstart: NetClaw Border on an Itential gateway

Experimental (NetClaw 2.1 series). Workstation with Docker and access to an Itential Platform where you may create a gateway cluster.

1. **Pull the upstream gateway image** (5.5.x, amd64) from your Itential registry. Keep its reference handy as `GATEWAY5_IMAGE`.
2. **Register a new cluster.** This writes an endpoint certificate into `./certificates/` and refuses an existing cluster id.
   ```bash
   python3 scripts/itential-gateway-register.py --cluster NetClaw --out ./certificates
   ```
   Platform credentials come from an env file you point to with `--env`. The script never takes them as arguments.
3. **Build the image.** The script checks for 6 GB free first and never prunes.
   ```bash
   GATEWAY5_IMAGE=<upstream ref> deploy/itential-gateway/build.sh
   ```
4. **Prepare runtime secrets** in a private directory (0700):
   - `border.env` holds the Border model key, for example `OPENROUTER_API_KEY=...`
   - `netbox.env` holds `NETBOX_URL=...` and `NETBOX_TOKEN=...`
   - optionally `testbed.yaml` for the pyATS member and lab devices
5. **Run it.** Copy `deploy/itential-gateway/compose.example.yml`, set `GATEWAY_CONNECT_HOSTS` and the cluster id, then:
   ```bash
   docker compose up -d
   docker exec netclaw-gateway netclaw-gateway health
   docker exec netclaw-gateway netclaw-gateway hud-url
   ```
6. **Check on the Platform**:
   - Gateway Manager shows the cluster connected.
   - The gateway lists one MCP service, `netclaw-border`.
   - The services `netclaw-netbox-query` and `netclaw-netbox-tofu-sites` run from the Platform.
7. **Peer test.** Start a second container from the same image as another Border (different cluster id and Risk name), then peer the two over NCFED (port 1179).

**Verification**: the spec 222 success criteria are recorded in `specs/222-itential-gateway-border/verification.md`.

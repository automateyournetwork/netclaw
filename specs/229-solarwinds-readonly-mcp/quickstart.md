# Quickstart: SolarWinds Orion MCP (spec 229)

1. In Orion (Settings > All Settings > Manage Accounts), create an account for NetClaw with no
   administrator rights and node, unmanage, alert and report management switched off.
2. Export the SWIS certificate (port 17774) as a PEM file.
3. Install the component: `./scripts/install.sh --components solarwinds` (or `--add solarwinds`), and set
   `SOLARWINDS_HOST`, `SOLARWINDS_USERNAME`, `SOLARWINDS_PASSWORD` and `SOLARWINDS_CA_BUNDLE`.
4. Check what the account can read: `python3 mcp-servers/solarwinds-mcp/probe.py` (versions, timings and counts only).
5. Ask NetClaw: "Which devices are down and which alerts are active?" The `solarwinds-npm-ops` skill
   starts with `solarwinds_health` and uses its SWQL recipes.

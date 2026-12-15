# Quickstart: Palo Alto Panorama MCP (spec 228)

1. In Panorama, create an admin role (Panorama > Admin Roles) with XML API Report, Log, Configuration
   and Operational Requests only, and an admin account in that role.
2. Install the component: `./scripts/install.sh --components panorama` (or `--add panorama`).
3. Make the API key in your own terminal (the password is asked at a hidden prompt, sent once, never stored):
   `python3 mcp-servers/panorama-mcp/keygen.py <username> --host https://panorama.example.com [--ca /path/to/ca.pem]`
4. Check what the key can do: `python3 mcp-servers/panorama-mcp/probe.py` (versions, timings and counts only).
5. Ask NetClaw: "Is 192.0.2.10 allowed to reach 198.51.100.7 on TCP 443?" The `paloalto-panorama` skill
   starts with `panorama_health` and ends with `panorama_policy_match` on the firewall itself.

Upgrading from the earlier integration: `PANOS_HOSTNAME` and `PANOS_API_KEY` are still read when
`PANORAMA_HOST` / `PANORAMA_API_KEY` are unset. `PANOS_MCP_CMD` is no longer used.

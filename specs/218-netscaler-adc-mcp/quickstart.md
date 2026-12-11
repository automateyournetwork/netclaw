# Quickstart (operator)

```bash
# 1. On the NetScaler primary (superuser session): create the dedicated read-only account
scripts/netscaler-mcp.sh policy                     # prints the add system cmdPolicy / user / bind lines

# 2. NetClaw host: settings (names only here; values go in ~/.openclaw/.env)
#    NETSCALER_NSIP, NETSCALER_NITRO_USER=netclaw_ro, NETSCALER_NITRO_CA_BUNDLE=/path/to/appliance-ca.pem
scripts/netscaler-mcp.sh set-secret NETSCALER_NITRO_PASSWORD   # hidden prompt or stdin, stored 0600
scripts/netscaler-mcp.sh tls-init                   # local CA + 127.0.0.1 certificate for the container
scripts/netscaler-mcp.sh diagnose                   # offline checks, no secrets printed
scripts/netscaler-mcp.sh up --dry-run               # review the docker command
scripts/netscaler-mcp.sh up                         # pinned image, 127.0.0.1:10443, HTTPS, 1 GiB cap

# 3. Install the proxy component and restart OpenClaw
./scripts/install.sh --add netscaler

# 4. Ask NetClaw: "netscaler status", "why is vserver web_lb down?", "which certificates expire in 30 days?"
```

Validate offline: `python3 scripts/run-contract-tests.py --suite netscaler --prepare` then
`python3 scripts/run-contract-tests.py --suite netscaler`. Docker lab (opt-in):
`.contract-test-envs/netscaler/bin/python tests/netscaler/live_lab.py`.
Stop: `scripts/netscaler-mcp.sh down`.

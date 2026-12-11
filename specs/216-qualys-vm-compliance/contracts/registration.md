# Contract: registration (spec 216)

`config/openclaw.json` → `mcp.servers.qualys-mcp`:

```json
{
  "command": "mcp-servers/qualys-mcp/.venv/bin/python",
  "args": ["-u", "mcp-servers/qualys-mcp/netclaw_qualys_server.py"],
  "env": {
    "QUALYS_PROFILE": "${QUALYS_PROFILE}",
    "QUALYS_PC_POLICY_IDS": "${QUALYS_PC_POLICY_IDS}",
    "QUALYS_VM_STALE_DAYS": "${QUALYS_VM_STALE_DAYS}",
    "QUALYS_PC_STALE_DAYS": "${QUALYS_PC_STALE_DAYS}",
    "QUALYS_MCP_DENY_WRITE": "1",
    "QUALYS_MCP_ALLOWED_MODULES": "vm,pc,doctor"
  }
}
```

- No secret in `env`. The password is in the OS keyring of the account that runs NetClaw.
- The two guard values are repeated for readability; the launcher forces them regardless.
- Starting `qualys-cli-mcp` directly is a misconfiguration; `scripts/qualys-admin.sh diagnose` fails on it.
- Installer component `qualys` (`component_install_qualys`) creates the venv and installs
  `mcp-servers/qualys-mcp/requirements.txt` under `config/python-components/qualys.txt`.

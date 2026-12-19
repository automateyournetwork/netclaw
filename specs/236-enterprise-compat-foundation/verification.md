# Verification
- `python3 scripts/enterprise-compat.py validate`: 17 registry entries and the budget policy valid.
- `pytest tests/enterprise-compat`: 6 passed, including preview leaving a temp installation byte- and mtime-identical, and a first run that caught an id-prefix bug for unregistered MCP servers.
- `enterprise-compat.py matrix` on this checkout: 138 MCP servers and 253 skills plus registry rows; 1 SUPPORTED, 8 PARTIALLY_SUPPORTED, 4 NOT_IMPLEMENTED, 392 NOT_QUALIFIED, 1 NOT_VERIFIED.
- **Not verified:** nothing here runs against Foundry, a live Border, a protected member or an Entra tenant. The `mcp:ise-mcp` row matches a server registered under that name; the installer registers ISE at install time, so check the name on a real installation.

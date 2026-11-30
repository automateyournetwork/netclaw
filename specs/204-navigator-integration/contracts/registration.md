# Registration Contract

```json
{"navigator": {
  "command": "<absolute path of navigator-mcp>",
  "args": [],
  "transport": "stdio",
  "env": {"NAVIGATOR_BOOTSTRAP": "<absolute path of navigator.yml>"}
}}
```
Written by `scripts/navigator-enable.sh enable` into the runtime `openclaw.json`. No other keys, no secret.
Hermes profiles get the equivalent `mcp_servers.navigator` from NAVIGATOR's `navigator-setup connect hermes`.

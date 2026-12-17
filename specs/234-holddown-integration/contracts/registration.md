# Registration Contract

On one machine. Every other key of the entry (`cwd`, `env`, ...) is kept; `HOLDDOWN_POLICY` is added to `env` only with
`--policy`:

```json
{"junos-mcp": {"command": "<absolute path of holddown>", "args": ["proxy"]}}
```

On a bastion. The local server's `env` and `cwd` are dropped:

```json
{"junos-mcp": {
  "command": "ssh",
  "args": ["-T", "-i", "<absolute path of the agent key>", "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
           "<user>@<bastion>"]
}}
```

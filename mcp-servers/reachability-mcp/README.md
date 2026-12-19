# reachability-mcp

The communication analysis engine for [issue #481](https://github.com/automateyournetwork/netclaw/issues/481):
"can this source reach this destination on this port, and if not, why". Standard library only.

This release (2.1.24, [spec 248](../../specs/248-reachability-core/spec.md)) provides the engine and a read-only
CLI. It is not registered as an MCP server yet; that is a later milestone. See [docs/REACHABILITY.md](../../docs/REACHABILITY.md)
for what works, the acceptance matrix and the limitations.

```bash
python3 analyze.py --snapshot snapshot.json "can 10.0.12.85 reach 10.0.13.212 on tcp 443"
python3 analyze.py --testbed testbed.yaml --bigip HOST:8443 --insecure --cache ~/.local/share/netclaw/reachability \
    --output json '{"source": "10.0.12.85", "destination": "10.0.13.212", "protocol": "tcp", "port": 443}' --json
```

Live mode runs only allowlisted `show` commands (IOS/IOS-XE, over SSH with `paramiko`) and REST GETs (BIG-IP,
credentials from `F5_USER`/`F5_PASS`). Exit codes: 0 result, 3 a clarifying question, 4 budget exhausted.

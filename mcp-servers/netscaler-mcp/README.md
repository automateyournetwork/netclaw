# netscaler-mcp (NetClaw proxy, spec 218)

FastMCP stdio server that fronts the official `netscaler/netscaler-mcp-server` (Tech Preview,
experimental, pinned digest). It is the only NetScaler server registered with OpenClaw; the vendor
container runs on 127.0.0.1 and is started by `scripts/netscaler-mcp.sh up`.

| Module | Role |
|---|---|
| `ns_policy.py` | Deny-by-default classification of upstream tool names (read, write, denied) and argument checks |
| `ns_config.py` | Environment parsing; fail-closed URL, TLS and lab rules; output bounds |
| `ns_upstream.py` | MCP client over verified HTTPS (no redirects, no proxy env, 4 MiB response cap) |
| `ns_shape.py` | Outcome classification of NITRO answers, pagination and character budget |
| `ns_gates.py` | ServiceNow change-record check (fails closed), redaction, GAIT JSONL |
| `ns_service.py` | The nine tools: HA-aware reads, composite diagnostics, gated change |
| `server.py` | FastMCP registration |

Install: `./scripts/install.sh --add netscaler`. Setup, command policy, TLS and limits:
`docs/NETSCALER.md`. Contract: `specs/218-netscaler-adc-mcp/contracts/`. Tests:
`python3 scripts/dev/run-contract-tests.py --suite netscaler`.

# reachability-mcp

An operator can opt into [authorized evidence profiles](../../docs/AUTHORIZED-EVIDENCE.md) from the CLI, MCP or named HUD. This mode accepts targeted observations, includes an offline replay exercise and never falls back to a direct collector. Its adaptive transports use the installed MCP SDK. The native mode below remains available with its existing source configuration.

The communication analysis engine for [issue #481](https://github.com/automateyournetwork/netclaw/issues/481):
"can this source reach this destination on this port, and if not, why". Standard library only.

Released in 2.1.24 ([spec 248](../../specs/248-reachability-core/spec.md)) and extended through 2.1.38. From
[spec 262](../../specs/262-reachability-mcp/spec.md) it is a registered MCP server (`reachability-mcp`, component
`reachability`, skill `reachability-analysis`). See [docs/REACHABILITY.md](../../docs/REACHABILITY.md) for what works,
the acceptance matrix and the limitations.

## MCP server (`server.py`, stdio)

| Tool | Use |
|---|---|
| `reachability_analyze(request \| source, destination, protocol, port, tenant, compare, reference, max_devices, max_commands, max_age_minutes, max_references)` | Verdict, paths, root causes, hypotheses, limitations, advisory remediation |
| `reachability_sources()` | Which evidence sources are configured (kinds and counts only) |

The operator decides what the server may reach; the agent passes only the question.

| Variable | Meaning |
|---|---|
| `REACHABILITY_SNAPSHOT` | A saved snapshot JSON: offline, no device contacted |
| `REACHABILITY_TESTBED` | pyATS testbed of IOS, IOS-XE, NX-OS, ASA or FTD devices (credentials may be `%ENV{NAME}`) |
| `REACHABILITY_BIGIP` | One BIG-IP, `name=host[:port]` or `host[:port]` (then named `BIGIP_1`) |
| `REACHABILITY_KNOWN_HOSTS` | OpenSSH `known_hosts` required for normal SSH |
| `REACHABILITY_SOURCE_PROFILES` | Absolute path to [tenant-bound REST source profiles](../../docs/REACHABILITY-SOURCES.md), required for multiple appliances of one kind |
| `REACHABILITY_LAB_ALLOW_UNKNOWN_SSH` | `1` skips SSH peer verification on an isolated lab instance |
| `REACHABILITY_F5_USER` / `REACHABILITY_F5_PASSWORD` | BIG-IP REST credentials (a read-only role is enough) |
| `REACHABILITY_INVENTORY` | Inventory JSON for targeted collection at scale |
| `REACHABILITY_CACHE` | Evidence cache directory |
| `REACHABILITY_ISE` | Cisco ISE node `host[:port]`: endpoint sessions (MnT) and downloadable ACLs (ERS, optional), GET only (spec 267) |
| `REACHABILITY_ISE_USER` / `REACHABILITY_ISE_PASSWORD` | ISE credentials (a read-only admin is enough) |
| `REACHABILITY_INSECURE` | `1` disables TLS peer verification for legacy REST sources (lab only) |

Routing recommendations (spec 264): `remediation` entries with `category: routing` give the prefix, VRF, next hop,
mechanism, dependencies and `needs` for a confirmed routing root cause. Advisory only.

Memory (spec 263): `remembered` takes the memory MCP's `memory_get_facts` responses; each result returns
`memory_facts` to store with `memory_record_fact`. Current evidence always wins over memory.

Outcomes include `result`, `clarification`, `budget_exhausted`, `invalid_request`, `not_configured`, `collection_refused` and `collection_failed`
(the error type only, so no credential can leak). Install: `scripts/install.sh --add reachability`. Offline tests:
`tests/reachability/`. Protected multi-user analyses use the contract v3 tool of the same name (spec 261).

## Single-command evidence

A trusted operator snapshot can include `route_lookups` from the managed pyATS `route_evidence` mode.
Standalone `reachability_analyze` accepts optional `vrf` and `source_device` selectors.
Use the [walkthrough](../../docs/REACHABILITY.md#targeted-route-evidence) for freshness, provenance and limits.
The result's lookup paths remain separate from the simulated flow. No extra credential or registration is required.

## CLI

```bash
python3 analyze.py --snapshot snapshot.json "can 10.0.12.85 reach 10.0.13.212 on tcp 443"
export REACHABILITY_KNOWN_HOSTS="$HOME/lab/known_hosts"
python3 analyze.py --testbed testbed.yaml --source-profiles "$HOME/lab/sources.json" --cache ~/.local/share/netclaw/reachability \
    --output json '{"source": "10.0.12.85", "destination": "10.0.13.212", "protocol": "tcp", "port": 443}' --json
```

Live mode uses allowlisted SSH reads and REST queries. APIC and FMC also perform a login.
The CLI exits with 0 for a result, 2 for a refusal or failure, 3 for a clarification and 4 for an exhausted budget.

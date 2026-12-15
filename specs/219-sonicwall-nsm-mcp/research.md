# Research: SonicWall NSM MCP integration (spec 219)

Date: 2026-12-15. Upstream: `GTalksTech/sonicwall-mcp` at `19700c204dacc1a54be49d5188fb3c49584d2c73`
(merged to its main as part of PR #2).

## R1. Integration kind

**Decision**: installed on demand from upstream with `clone_or_pull`, registered in `config/openclaw.json`
through `scripts/component-launch.py` (the NetBox / Wikipedia pattern from spec 147).
**Rationale**: the contributor maintains the server upstream and also runs it outside NetClaw; vendoring
would fork it. `clone_or_pull` already pins a reviewed commit from `config/fastmcp-external-patches.json`
and keeps operator edits on re-install, so updates reach NetClaw by moving one hash in a follow-up PR.
**Alternatives**: vendor under `mcp-servers/` (rejected: two copies drift); remote HTTP registration
(rejected: needs an always-on service and an inbound key for a single-user component).

## R2. Transport

**Decision**: stdio. The upstream gained `MCP_TRANSPORT=stdio` (PR #2): `mcp.run(transport="stdio")`,
JSON log lines moved to stderr, unknown values refuse to start. HTTP remains its default.
**Rationale**: every component-launched NetClaw server is stdio; the upstream's per-call JSON log line
went to stdout and would have corrupted an stdio stream, so the upstream change was required.
**Evidence**: upstream tests list 46 (full) and 6 (compact) tools over a real stdio subprocess; this
spec's suite does the same through the pinned commit, and verification.md records a handshake through
`scripts/component-launch.py` itself.

## R3. Manifest ceiling

**Decision**: register with `MCP_TOOL_PROFILE=compact` (upstream PR #1): five grouped tools
(`sonicwall_fleet`, `sonicwall_site`, `sonicwall_changes`, `sonicwall_telemetry`, `sonicwall_hosts`)
dispatching to the same 46 reads, plus `sonicwall_help(report)`.
**Measured** (chars / 3.4, the `tests/fortinet/test_manifest_size.py` estimate): full profile about
13,900 tokens; compact about 2,000. `tests/sonicwall/test_upstream_contract.py` enforces <= 5,000.

## R4. FastMCP and Python

**Decision**: isolated component runtime with `fastmcp==4.1.2`, `fastmcp-slim==4.1.2`, `mcp==2.3.0`,
`requests==2.34.2`, `keyring==25.7.0` (`config/python-components/sonicwall.txt`). No source patch.
**Evidence**: the upstream pins fastmcp 3.4.7 for its own image, but its full suite and
`scripts/check-fastmcp-external.py --components sonicwall` pass on 4.1.2 / mcp 2.3.0 with Python 3.10
(46 tools, both protocol modes). So `patches` is empty and the reviewed commit is used as-is.
`uvicorn` is not installed: it is imported only on the HTTP path.

## R5. Read-only boundary

**Decision**: rely on the upstream's two layers and test them from NetClaw: `NsmSession.request`
refuses POST/PUT/PATCH/DELETE before any I/O (`READ_ONLY = True`), and no module other than
`nsm_auth.py` ever constructs `read_only=False`. Operators should use a MySonicWall key whose NSM role is
ReadOnly. No NetClaw proxy: there is no write tool to gate.

## R6. Environment and defaults

**Decision**: the registration forwards `MSW_API_KEY_READONLY`, `MSW_TENANT_ID`, `NSM_TENANT_SERIAL`,
`MSW_TENANT_NAME`, `NSM_URL`, `SWEEP_ENABLED` plus two literals (`MCP_TRANSPORT=stdio`,
`MCP_TOOL_PROFILE=compact`). Defaults: `NSM_URL=https://nsm-uswest.sonicwall.com`, `SWEEP_ENABLED=0`, the
rest empty (empty means auto-discover or keyring). Tuning keys (sweep interval and delay, LAN subnets,
keyring user) are allowed by the launcher's `environment_keys` and read from `.env` only when set.
**Why sweep off**: the sweep polls every firewall through NSM every 30 minutes; it should be an operator
choice, not a side effect of installing.

## R7. Credentials

Never in argv, logs or tool output. The upstream resolves the key from env or the OS keyring; with
neither, every read returns `data_status: unavailable` with a setup hint (tested offline with a failing
keyring backend and sockets refused).

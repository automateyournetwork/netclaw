# Verification: spec 219 SonicWall NSM MCP integration

Date: 2026-12-15. Host: Linux container, Python 3.10.20 (component runtime) and 3.13 (system).
Upstream: `GTalksTech/sonicwall-mcp` at `19700c204dacc1a54be49d5188fb3c49584d2c73`.

## Honest status

| Area | Status |
|---|---|
| Registration, launcher contract, defaults, pin, catalog, `.env.example` | **Offline contract suite** (`tests/sonicwall/test_registration.py`) |
| Pinned upstream over stdio: exact 6 tools, manifest <= 5,000 tokens, no write-shaped tool | **Offline**, real subprocess (`test_upstream_contract.py`) |
| Read-only boundary (non-GET refused before I/O; no writable session outside `nsm_auth.py`) | **Offline** |
| No credential: fleet, site, health and change reads return `unavailable`, never data | **Offline** (failing keyring backend, sockets refused) |
| Site verdicts; config diff with seeded secrets returns key names only | **Fixture-tested** with invented, sanitized payloads (`test_fixture_answers.py`) |
| End-to-end through `scripts/component-launch.py` with the registered env | **Done once by hand** (below), not part of CI (needs an installed runtime record) |
| Live NSM tenant through NetClaw | **Not validated yet** (task T022). Fleet-posture counts (US2) and host search (US4) are exercised only for their unavailable path offline |
| Upstream behaviour on a live tenant outside NetClaw (HTTP, full profile) | Used by the contributor; not evidence for this integration |

## Offline gates

| Command | Exit |
|---|---|
| `python3 scripts/run-contract-tests.py --suite sonicwall --prepare` | 0 |
| `python3 scripts/run-contract-tests.py --suite sonicwall` | 0 (PASS; 24 passed) |
| `python3 scripts/run-contract-tests.py --suite reconcile` / `skill-limits` / `token-budget` / `fastmcp` / `installer` / `setup-installer` | 0 (PASS each) |
| `python3 scripts/run-contract-tests.py --suite unit` | 1: only `tests/unit/test_rag_url.py` (3 tests), which fails identically on pristine main in this container; every other unit test passes, including the two updated inventory-count tests |
| `python3 scripts/run-contract-tests.py --matrix` | 0 |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | 0 |
| `python3 scripts/reconcile-mcp.py --surface skill-limits` | 0 (250 skills; prompt chars at 84%, existing note) |
| `python3 scripts/reconcile-mcp.py` (all) | 1: only `startup`, for servers whose modules are absent from this host's interpreter, the same condition spec 218 recorded; `sonicwall-mcp` itself starts (next row) |
| `NETCLAW_RUNTIME_ROOT=<test runtime> python3 scripts/check-server-startup.py --only sonicwall-mcp` | 0 (PASS) |
| `python3 scripts/check-fastmcp-external.py --sources <staging> --python <fastmcp 4.1.2 / mcp 2.3.0, Py 3.10> --components sonicwall` | 0 (pass, 46 tools, both protocol modes; default full profile) |
| `python3 scripts/build-catalog.py --check` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 (124 components, 250 skills) |
| `python3 scripts/verify-catalog-coverage.py` / `verify-inventory-counts.py` / `check-package-references.py` | 0 each |
| `python3 scripts/check-mcp-tasks.py` / `check-fastmcp-compat.py` | 0 each (no owned server changed) |
| `python3 scripts/prepare-release.py --check` | 0 (2.0.8; released as 2.1.0) |
| `npm test` in `ui/netclaw-visual` (env map regenerated) | 0 (710 passed, 0 failed) |
| `python3 scripts/verify-spec-artifacts.py` | 1: only spec 220 (merged to main as a spec-only scope review in #449); spec 219 passes. The spec 220 implementation PR adds its plan, tasks and research |

## End-to-end through the NetClaw launcher

Upstream cloned at the pin into `mcp-servers/sonicwall-mcp`, a runtime record pointing at a Python 3.10
environment with `config/python-components/sonicwall.txt`, then a FastMCP client launched
`python3 -u scripts/component-launch.py sonicwall --server sonicwall-mcp` with the registered env
(`MCP_TRANSPORT=stdio`, `MCP_TOOL_PROFILE=compact`, default `NSM_URL`, `SWEEP_ENABLED=0`, no key):

- `tools/list`: `sonicwall_changes`, `sonicwall_fleet`, `sonicwall_help`, `sonicwall_hosts`,
  `sonicwall_site`, `sonicwall_telemetry`
- `sonicwall_site(view="status", site_or_serial="x")`: `data_status: unavailable` with the keyring setup
  hint; the per-call JSON log line arrived on stderr, and the MCP stream stayed clean.

## Success criteria

| Criterion | Result |
|---|---|
| SC-001 install to first answer < 15 min | Not measured live (T022) |
| SC-002 manifest <= 5,000 | PASS: about 2,000 by the chars/3.4 estimate, enforced in CI |
| SC-003 offline tests pass with no credentials | PASS |
| SC-004 unavailable never reported as healthy, clean or zero | PASS offline for fleet, site, health and change reads; the skill states the rule |
| SC-005 seeded secrets never appear | PASS for config_diff fixtures |
| SC-006 live verification recorded | Pending (T022) |

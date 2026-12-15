# Verification: SolarWinds Orion MCP (spec 229)

Date: 2026-12-15. Branch `227-solarwinds-readonly-mcp` (spec 229), rebased on `main` at `24ac066c` (NetClaw 2.1.5 plus spec 228, Panorama); every gate below was rerun after the rebase.
Host: Linux x86_64, Python 3.12 contract environments created by `scripts/run-contract-tests.py --prepare`.

## Gates

| Command | Result |
|---|---|
| `python3 scripts/run-contract-tests.py --suite solarwinds --prepare` | PASS (52 tests: guard, client, certificate pinning incl. 3 over real TLS on 127.0.0.1, tools, probe, settings, MCP server over an in-memory client) |
| `python3 scripts/verify-spec-artifacts.py` | PASS |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | PASS |
| `python3 scripts/verify-catalog-coverage.py` | PASS |
| `python3 scripts/verify-inventory-counts.py` | PASS (251 skills, 192 MCP integrations: 137 registered + 55 external) |
| `python3 scripts/build-catalog.py --check`, `python3 scripts/check-catalog-metadata.py` | PASS (125 components, 251 skills) |
| `python3 scripts/check-skill-limits.py` | PASS (prompt budget at 84%, as before) |
| `--suite reconcile`, `--suite installer`, `--suite setup-installer`, `--suite contract`, `--suite fastmcp`, `--suite skill-limits`, `--suite token-budget` | PASS |
| `--suite unit` | 1 failure, `tests/unit/test_hermes_hud_installer.py::test_select_and_repeat_preserves_populated_owner_files`, which fails the same way on an untouched `main` checkout on this host. Not related to this spec |

Unit tests changed by this spec: launcher contract count 22 -> 23 and env-default count 72 -> 73
(new `solarwinds` / `solarwinds-mcp` entries).

## Stdio handshake

`server.py` started over stdio with a FastMCP client lists 4 tools; the manifest is about 2,500
characters (about 630 tokens), under the 5,000-token ceiling. Every tool has `readOnlyHint=true` and
`destructiveHint=false`. Unconfigured, `solarwinds_health` returns a tool error naming the missing settings.

## Read-only evidence

- The fake session in `tests/solarwinds/` implements only `post()`; any other method fails the test.
- `ClientTests.test_only_the_query_endpoint_is_ever_called`: every request goes to the one Query URL,
  every statement the server sends passes its own guard, and the client exposes no method but `query`.
- `ClientTests.test_guard_runs_inside_the_client` and `ToolTests.test_query_refusals_send_nothing`:
  refused statements record no request.
- Every SWQL recipe in `workspace/skills/solarwinds-npm-ops/SKILL.md` passes `guard.check_query`.

## Live run

See [live-results.md](live-results.md): SolarWinds Platform 2026.2.3.6019, probe and all 4 tools pass,
all 9 skill recipes pass unchanged, the 4 refusal checks are refused before any request. The live run
found that the stock SWIS certificate cannot pass ordinary verification; the fix (pin the certificate
when it is in `SOLARWINDS_CA_BUNDLE`) is described in research.md R4. `PinningOverRealTlsTests` checks
the pin end to end: removing the fingerprint check makes `test_pin_refuses_a_different_certificate_later` fail.

## Source release 2.1.7

The maintainer selected [2.1.7](../../docs/releases/2.1.7.md) for [PR #463](https://github.com/automateyournetwork/netclaw/pull/463), following the separate [Panorama release](../../docs/releases/2.1.6.md). T016 updates `VERSION`, the [changelog](../../CHANGELOG.md) and the release notes.

### Combined checks on macOS

The original Linux and live results above predate integration with Panorama. The following checks used Python 3.12, Node 24 and local fixtures.

- All 56 SolarWinds and 55 Panorama tests passed. Four additional SolarWinds tests cover certificate pinning for proxy connections, an oversized first row, upstream error text and the host name in probe errors. A separate loopback HTTPS test through a local proxy accepted the trusted certificate and sent no HTTP request to the fixture presenting a different certificate.
- The OpenClaw and Hermes installer preflights accepted both components. Stdio discovery through the component launcher in empty test homes returned the 12 Panorama and four SolarWinds read-only tools. Both health calls reported missing credentials as expected.
- Catalog generation, metadata and coverage, spec artifacts, all six declaration checks, the 125 installer effect hashes, skill limits and inventory passed. The inventory now contains 251 skills and 192 MCP integrations (137 registered and 55 external).
- The HUD built and all 733 tests passed with the three-voter datastore fixture and test concurrency limited to three. All 12 experience tests passed, including separate configuration cards and credential masking for both integrations.

The local unit contracts passed with a standard file creation mask and Python 3.12 on the DefenseClaw fixture path. The macOS system interpreter on its default path was 3.9. These checks used no live SolarWinds or Panorama environment.

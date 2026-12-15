# Verification: Palo Alto Panorama MCP (spec 228)

Date: 2026-12-15. Branch `226-panorama-readonly-mcp` (spec 228), rebased on `main` at `1eb99131` (NetClaw 2.1.5); every gate below was rerun after the rebase.
Host: Linux x86_64, Python 3.12 contract environments created by `scripts/run-contract-tests.py --prepare`.

## Gates

| Command | Result |
|---|---|
| `python3 scripts/run-contract-tests.py --suite panorama --prepare` | PASS (55 tests: guard, client, tools, audit comments, probe, keygen, settings, MCP server over an in-memory client) |
| `python3 scripts/verify-spec-artifacts.py` | PASS |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | PASS |
| `python3 scripts/verify-catalog-coverage.py` | PASS |
| `python3 scripts/verify-inventory-counts.py` | PASS (250 skills, 191 MCP integrations) |
| `python3 scripts/build-catalog.py --check` | PASS |
| `--suite reconcile`, `--suite installer`, `--suite setup-installer`, `--suite contract`, `--suite fastmcp`, `--suite skill-limits`, `--suite token-budget` | PASS |
| `--suite unit` | 1 failure, `tests/unit/test_hermes_hud_installer.py::test_select_and_repeat_preserves_populated_owner_files`, which fails the same way on an untouched `main` checkout on this host (`node scripts/hud-launch.mjs select hermes` exits 1). Not related to this spec |
| `tests/n2n/test_member_*`, `tests/unit/test_equinix.py`, `tests/convergence-read/test_members.py` (profiles that read `in2n-profiles.py`) | PASS (262 passed, 9 skipped) |

Unit tests changed by this spec: launcher contract count 21 -> 22 and env-default count 71 -> 72
(new `panorama-mcp` entries); the installer-preflight Python upper-bound examples moved from
`panorama` (whose PyPI package had `<3.13`) to `netconverter`, and a case asserts `panorama` now
installs on Python 3.14.

## Stdio handshake

`server.py` started over stdio with a FastMCP client lists 12 tools; the manifest is about 11,700
characters (about 2,900 tokens), under the 5,000-token ceiling. Every tool has `readOnlyHint=true`
and `destructiveHint=false`.

## Read-only evidence

- The fake session in `tests/panorama/` implements only `get()`; any other method fails the test.
- `GuardTests.test_writes_and_other_types_are_refused` covers commit, import, export, user-id, keygen
  and unknown types; config `set`/`edit`/`delete` and reads of admin accounts and certificates are refused.
- `ServerTests.test_only_get_reaches_panorama` checks every request recorded through the MCP server
  passes the guard.

## Live run

See [live-results.md](live-results.md): Panorama on PAN-OS 11.1.16-h4, the probe and all 12 tools pass
through the MCP server over stdio, the API key appears in no answer, and no code change was needed.

## Source release 2.1.6

[PR #462](https://github.com/automateyournetwork/netclaw/pull/462) merged as `24ac066c` after 2.1.5. The maintainer selected a separate 2.1.x release for Panorama. T023 updates `VERSION`, the [changelog](../../CHANGELOG.md) and the [2.1.6 notes](../../docs/releases/2.1.6.md).

The release check on macOS with Python 3.12 passed all 55 offline Panorama tests, the spec artifact check, the six declaration reconciliation checks, inventory counts, catalog generation, coverage and metadata checks. The live results above are the contributor’s original run.

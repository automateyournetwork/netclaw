# Verification: Tines stories MCP (spec 231)

Date: 2026-12-16. Branch `231-tines-stories-mcp`, rebased on `main` at `348a0207` (NetClaw 2.1.8; renumbered from 230, which #467 used); every gate below was rerun after the rebase.
Host: macOS (Darwin 27.2, arm64), Python 3.14; contract environments created by `scripts/run-contract-tests.py --prepare`.

## Gates

| Command | Result |
|---|---|
| `python3 scripts/run-contract-tests.py --suite tines --prepare` | PASS (40 tests: client routes and ID checks, errors without secrets, read tools, switches off, writes, runs, settings, probe, export redaction and secret restore, MCP server) |
| `python3 scripts/verify-spec-artifacts.py` | PASS (222 specs, 6 legacy exceptions) |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | PASS |
| `python3 scripts/verify-catalog-coverage.py` | PASS (126 catalog entries, 138 registered servers, 56 external integrations) |
| `python3 scripts/verify-inventory-counts.py` | PASS (252 skills, 194 MCP integrations) |
| `python3 scripts/build-catalog.py --check` | PASS |
| `python3 scripts/check-catalog-metadata.py` | PASS (126 components, 252 skills) |
| `--suite reconcile`, `installer`, `setup-installer`, `contract`, `fastmcp`, `skill-limits`, `token-budget` | PASS |
| `--suite unit` | 2 failures, `tests/unit/test_installer_tui.py::InstallerKeyboardTests::test_explicit_runtime_skips_runtime_menu` and `::test_selected_hermes_reaches_profile_menu` ("Prompt/read not ready"); both fail the same way on an untouched `origin/main` worktree on this host. Not related to this spec |
| `node --test ui/netclaw-visual/test/mcp-configuration.mjs` | PASS (5 tests, including the new Tines settings test) |
| Stdio handshake (`server.py` over `StdioTransport`) | 13 tools, manifest about 2,600 tokens (ceiling 5,000); `tines_update_story(confirm=true)` with writes off answers "writes are switched off" |

## Mutation checks

Each safety check was disabled in turn and the suite rerun; each made it fail, and it passed again once restored:

| Disabled | Failing tests |
|---|---|
| Write switch in `tools._gate` | `SwitchedOffTests::test_every_write_and_run_is_refused_before_any_request` |
| Team scope in `tools._check_team` | 3 (`RunTests::test_run_scope`, create and update scope tests) |
| Secret restore in `replace_story` | 2 (`test_replace_round_trips_secrets_and_diffs`, unmatched placeholder test) |

Unit tests changed by this spec: launcher contract count 23 -> 24, env-default count 73 -> 74.

## Not tested

- **No live Tines tenant** (SC-005, T018: `NEEDS_LIVE_CREDENTIALS`). Endpoint paths, bodies and answer shapes follow the Tines API docs (research.md); the fake session mirrors them. Not checked against a tenant: import `versionReplace` against a change-controlled story, the run-events key name, the webhook response with an exit action, and team/tenant-auth webhooks (`/webhook/<path>` with the API key).
- The hosted Tines Stories MCP (OAuth) is listed, not exercised.
- Full HUD suite (`npm test`) and HUD build not run; only `mcp-configuration.mjs`.

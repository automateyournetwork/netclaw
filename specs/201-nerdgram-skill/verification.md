# Verification notes: spec 201 (NerdGram remote MCP + skill)

Date: 2026-11-29. Host: Linux (Ubuntu), Python 3 system interpreter, Node.js for the catalog builder and HUD tests. Base: `main` at `7b83fb87`.

## Run, with real results

| Check | Result |
|---|---|
| `bash tests/nerdgram/run-tests.sh` | PASS: 71 checks, 0 failed; offline, no token, no NerdGram |
| Negative check: appended an invented tool name to the skill | the suite failed "skill names no tool outside the 21"; the change was reverted |
| `python3 scripts/run-contract-tests.py --suite nerdgram` | PASS; `NEEDS_LIVE_CREDENTIALS` (NERDGRAM_TOKEN) reported separately, not counted as a pass |
| `tests/nerdgram/live-api.sh` against a loopback mock (port 18899; 401 without bearer, SSE replies) | read scope: 8 tools, PASS; read-write scope: 21 tools, PASS; no token: exit 2 (SKIP) |
| `python3 scripts/run-contract-tests.py --suite unit --prepare` | PASS (110 s) |
| `python3 tests/runner/test_run_contract_tests.py` | 19 passed, 0 failed |
| `python3 scripts/verify-spec-artifacts.py` | PASS (192 specs) |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | exit 0, every surface pass |
| `python3 scripts/check-fastmcp-compat.py` / `check-mcp-tasks.py` | 0 failures / PASS |
| `node scripts/build-catalog.mjs --check` | Skill descriptor parity: PASS (244) |
| `python3 scripts/build-catalog.py --check` | Catalog generation parity: PASS |
| `python3 scripts/check-catalog-metadata.py` | PASS (118 components, 244 skills) |
| `python3 scripts/verify-catalog-coverage.py` | PASS, zero unexplained gaps |
| `python3 scripts/verify-inventory-counts.py` | PASS (244 skills; 184 MCP = 131 registered + 53 external) |
| `python3 scripts/check-skill-limits.py` | ok; 99,509 of 122,000 characters (81%; main was 98,996, already 81%) |
| `python3 scripts/check-package-references.py` | PASS (the skill invokes no npx/uvx package) |
| `python3 -m unittest discover -s tests -p test_setup_catalog.py` (+ `test_pyats_testbeds.py`, `test_testbed_setup.py`) | OK. Required `effects.json`, `plan-steps.sh` and `catalog-baseline.json` updates |
| `pytest tests/unit/test_plan_steps_routing.py tests/unit/test_mcp_env_defaults.py` | 12 passed, 1 skipped |
| `python3 scripts/check-catalog-links.py --base-ref <main sha>` | 0 dead; 2 `needs_review` (the two NerdGram GitHub links; the same checker also reports the existing Topolograph GitHub link as `needs_review` on this host, and both answer HTTP 200 to curl) |
| `ui/netclaw-visual`: `npm ci && npm test` | 554 passed, 0 failed |
| `python3 scripts/prepare-release.py --check` / `scripts/test-prepare-release.py` | PASS (1.27.0) / OK |
| Secret scan of the diff | no token, key or password value; only `${NERDGRAM_TOKEN}` references and `<token>` placeholders |

## Source facts re-checked

`server/src/mcp/server.ts` at NerdGram `main` (release v2.6.0) defines exactly the 21 `nerdgram_` tools in `contracts/mcp-tools.md`, with scopes `read` (8) and `write` (13).

## NOT verified

- No live NerdGram or real token: the real server's `initialize`/`tools/list`, the 401 path and tool calls were exercised only against a mock.
- Whether the OpenClaw gateway resolves `${NERDGRAM_MCP_URL}` in `url` and `${NERDGRAM_TOKEN}` in `headers` at runtime; the shape is identical to the existing `topolograph-mcp` entry but was not run against a live gateway.
- No skill workflow was exercised end to end by an agent (diagram from LLDP, refresh, links, layers, replace).
- DefenseClaw allow/block lines were not applied (DefenseClaw not installed on this host).
- `scripts/reconcile-mcp.py --surface startup` and `--surface skill-review` (tessl) were not run; the startup surface launches stdio servers only and NerdGram is remote.
- Not done: WordPress milestone post (Principle XVII, maintainer decision); `scripts/build-hud-reference.py` regeneration of `docs/reference/*` (spec 191 records that it produces large unrelated churn); curated install-profile membership (intentional, see spec Clarifications).

## Live run, 2026-12-01 (1.27.1 hotfix)

Run against a real NerdGram 2.6.4 (`a2f916e`) on loopback and OpenClaw 2026.10.9, with the
skill on an iN2N member of a local Border, and pyATS, CML and NetBox members supplying data.

| Check | Result |
|---|---|
| `/mcp` without a bearer | 401 |
| `tools/list`, read-write token (direct) | 21 tools |
| `openclaw mcp probe nerdgram-mcp` with the 1.27.0 entry (bare `url`) | **FAIL**: `SSE error: Non-200 status code (400)`; OpenClaw selects `sse` when `transport` is omitted |
| Same probe with `"transport": "streamable-http"` | 21 tools, resources, prompts |
| `nerdgram_upsert` `format: cdp` from CML console CDP of R1/R2/SW1/SW2 | 4 nodes, 3 links, matching the CML link table; lint 0 problems |
| `nerdgram_upsert` `format: csv` from NetBox cables (6) | 7 nodes, 6 links; lint 0 problems |
| `nerdgram_baseline`, `nerdgram_create` with `click` links, `nerdgram_history` | pass |

1.27.1 adds the `transport` field, an offline test for it, and the contract text. The installer
already carries `transport` into existing registrations (`scripts/install-mcp-config.py`).

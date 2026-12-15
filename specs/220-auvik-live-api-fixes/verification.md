# Verification: spec 220 Auvik MCP live-API corrections and triage tools

Date: 2026-12-15. Host: Linux container, Python 3.12 (contract runtime `.contract-test-envs/auvik-mcp`)
and 3.13 (system). Base: NetClaw `bf9cacf` (2.0.7).

## Honest status

| Area | Status |
|---|---|
| `thruTime` always sent, one clock, inverted window refused (6 windowed tools) | **Offline** (`test_spec220_live_api.py`) |
| Live statistic shape mapped; `requested_stat` / `stat_type` reported; raw mode unchanged apart from top-level `requested_stat` | **Offline**, synthetic live-shape fixtures |
| Lifecycle filters local and case-folded; `has_problem`; values unaltered | **Offline** (`test_lifecycle.py`) |
| Alert entity from `relationships`; no-entity alerts | **Offline** |
| `auvik_alert_summary`, `auvik_config_changes` | **Offline** (`test_spec220_triage.py`, 16 tests) |
| Manifest no larger than the spec 036 baseline | **Offline** (`test_manifest_size.py`): 22 tools, 21,568 chars, about 6,343 tokens (baseline 6,956). Still above 5,000 (research R5) |
| The 20 spec 036 tool contracts unchanged | **Offline**: real catalog probe (`check-fastmcp-compat.py --probe`) matches `specs/141-.../upgraded-catalogs.json` for all 20 existing tools, ignoring descriptions |
| Live Auvik tenant | **Not validated yet** (task T020, `quickstart.md`). The deviations themselves were observed live by the contributor's server; this integration has not been run against a tenant |

## Offline gates

| Command | Exit |
|---|---|
| `python3 scripts/run-contract-tests.py --suite auvik-mcp` | 0 (PASS; 435 passed) |
| `python3 scripts/run-contract-tests.py --suite reconcile` / `skill-limits` / `token-budget` / `fastmcp` / `installer` / `setup-installer` | 0 (PASS each) |
| `python3 scripts/run-contract-tests.py --suite unit` | 1: only `tests/unit/test_rag_url.py`, which fails identically on pristine main in this container |
| `python3 scripts/verify-spec-artifacts.py` | 0 (211 specs; spec 220 now has plan, tasks and research, which also clears the failure main has had since the spec-only PR #449) |
| `python3 scripts/check-mcp-tasks.py` | 0 (Tasks adoption: PASS) |
| `python3 scripts/check-fastmcp-compat.py` | 0 (42 owned FastMCP servers; 0 failures) |
| `python3 scripts/build-catalog.py --check` / `scripts/check-catalog-metadata.py` | 0 / 0 |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface packages --surface portability` | 0 |
| `python3 scripts/verify-inventory-counts.py` / `scripts/check-package-references.py` | 0 / 0 |
| `python3 scripts/prepare-release.py --check` | 0 (2.0.8; released as 2.1.0) |

## Tests written before the fix

Against the spec 036 code, `test_spec220_live_api.py` fails at collection (no window helper). Run by hand
against the spec 036 `models/responses.py`, the live-shape statistic fixture shapes to only
`{id, type, interval}` (no series, no device, no stat name), and the live-shape alert has no `entity_id`.
The four spec 036 lifecycle tests that asserted the status filters were sent upstream were replaced by tests
of the new contract (local, case-folded matching) in `test_lifecycle.py`.

## Live verification (T020)

Pending. Steps in `quickstart.md`. Results go here as pass/fail and counts only, with no tenant, device,
site or address names.

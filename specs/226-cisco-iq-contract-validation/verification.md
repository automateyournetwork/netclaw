# Verification: Spec 226 (issue #445)

**Offline only.** Synthetic loopback fixtures; no Cisco IQ key. Run on 2026-12-15, stacked on spec 225.

| Check | Exit |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` (11 suites, incl. `test_contract_validation` 24 tests) | 0 |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | 0 after rebase on main with #455 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 |
| `python3 scripts/prepare-release.py --check` | 0 (2.1.4) |

## Issue #445 acceptance

| Item | Status |
|---|---|
| Reproduction 1: tools/list RPC error | `RPC_ERROR` (tested) |
| Reproduction 2: empty describe envelope | `MALFORMED_RESPONSE` (tested) |
| Reproduction 3: hyphenated and automation list actions; discover input | extracted; mock requires `intent` (tested) |
| C1 variant test (both import orders) | met (synthetic and published) |
| C1 full inventory incl. read-only POST, `x-forge-selected-operations` | **deferred**; GET/HEAD matrix from spec 223 |
| C1 unfamiliar coverage line status | met (kept raw, no grant inferred) |
| C2 lifecycle, SSE id, pagination, repeated cursor, sessions | met for the administrative client; native client **not qualified** |
| C2 trace ids, pre-API HTML 403, tool error inside HTTP 200 not replayed | met |
| Partner Viewer row | added; tool set **not quoted** |
| Evidence levels per capability | documented; live level empty |

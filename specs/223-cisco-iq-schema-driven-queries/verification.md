# Verification: Spec 223 (issue #442)

**Mock-tested, not live-validated.** No Cisco IQ key was available. Run on 2026-12-15, on top of `main` 16b12d6a.

| Check | Exit |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` (8 suites, incl. `test_query_planning` 19 tests, `test_coverage_rules` 13 tests) | 0 |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | 0 |
| `python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability --surface skill-limits` | 0 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 |
| `python3 scripts/prepare-release.py --check` | 0 (2.1.1) |

## Success criteria

- **SC-001**: met. Offline suite passes.
- **SC-002**: met. 171 of 171 documented GET/HEAD reads are in the matrix; the 10 gaps are named; a test checks the matrix against the fixture.
- **SC-003**: met. SKILL.md is 11,064 bytes (< 12 KB).
- **SC-004**: met. Every new document carries the mock-tested label.

## Issue #442 acceptance criteria

| AC | Status |
|---|---|
| F1 executable coverage | Routes documented for every read and gaps named. **Not met as a live claim**: a working route needs a live read; the matrix is labelled not live-verified. |
| F2 query composition | Operator guidance (select, expand, groupby/apply/having, compute, nested cursors; inverse aggregate is not a list) in `query-planning.md`. Not exercised live. |
| F3 reliable retrieval | MCP side covered (cursors, RATE_LIMITED without Retry-After, shrink). REST browsing is an integration gap (NetClaw is MCP-only). Paging corrections: spec 224 (#443). |
| F4 coverage and entitlement | Met offline: `explain-coverage` and 13 tests (line vs agreement, inclusive dates, open bounds, warranty exclusion, highest ordinal, null tier, unclassified values). |
| Offline reproduction (two paths, remove preferred, remove both) | Met: `test_query_planning.EquivalentPaths`. |

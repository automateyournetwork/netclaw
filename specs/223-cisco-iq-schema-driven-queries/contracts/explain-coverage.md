# Contract: `explain-coverage`

```
scripts/cisco-iq-enable.sh explain-coverage --file <asset.json> [--as-of YYYY-MM-DD]
```

Input: one asset record as Cisco IQ returns it from `query` with `coverages` expanded, each coverage with its `source` expanded (`status`, `sourceType`, `startDate`, `endDate`, `coverageLineStatus`), and optionally `effectiveEntitlementTier` expanded with `name` and `ordinal`. A full `query` response (`{"items": [...]}`) is also accepted.

Output: JSON (see data-model.md). Exit 0 when the file parses; 2 when it does not. Offline only: no network, no key.

Rules (from `references/coverage-entitlement.md`):

1. A row is in force only when its `status` is `ACTIVE`, its source's `coverageLineStatus` is `ACTIVE`, and its dates include the as-of date (inclusive, UTC, open bounds).
2. `EXPIRED`/`TERMINATED` row, or `EXPIRED`/`INACTIVE` line: not in force. Missing line status or other row status: `unknown`.
3. A row contributes a tier only if rule 1 holds, its `type` and its source's `sourceType` are not `WARRANTY`, the source `status` is `ACTIVE`, the source window includes the date, and `entitlementTier` is set.
4. Expected effective tier = the contributing tier with the highest `ordinal`.
5. Unfamiliar enum values are listed under `unclassified` and never treated as active.

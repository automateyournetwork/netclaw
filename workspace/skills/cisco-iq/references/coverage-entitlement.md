# Coverage and entitlement (spec 223)

Sources: `iq-asset` and `iq-assessment` OpenAPI specs, fetched 2026-12-16 (`asset.Coverage`, `asset.CoverageSource`, `asset.CoverageStatus`, `asset.CoverageLineStatus`, `asset.PhysicalAsset.effectiveEntitlementTier`, `iam.EntitlementTier`, `assessment.Assessment.supportTiers`). **Mock-tested, not live-validated.**

Offline check of a saved asset: `scripts/integrations/cisco-iq-enable.sh explain-coverage --file <asset.json> [--as-of YYYY-MM-DD]`.

## Is a coverage row in force?

Read the row **and** its source (`coverages[].source`):

1. The source's `coverageLineStatus` governs. Cisco: "A line can be terminated under an agreement that is still live, so prefer this over `status`." `EXPIRED` or `INACTIVE` means not in force, even when the agreement (`source.status`) is active. Null means unknown.
2. The row's `status`: only `ACTIVE` asserts coverage outright. `EXPIRED` and `TERMINATED` answer it negatively. `OVERDUE` and `SIGNED` do not assert coverage.
3. Dates are **inclusive** and UTC: a row ending today covers today. Missing bounds are open. Rows where one ends on the day the other starts overlap for that day.
4. Each coverage `type` (SUPPORT, LICENSE, WARRANTY …) stands alone: an item can be license-covered and support-uncovered.
5. An unfamiliar status value is kept raw and reported as **unclassified**. Keep the row and infer nothing. "New values may be added without a breaking change."

## Entitlement tier

- A row grants its `entitlementTier` only when the row is `ACTIVE`, the row `type` is not `WARRANTY`, the source is `ACTIVE`, the source type is not `WARRANTY`, and both the row's and the source's date windows include the current UTC date.
- The asset's `effectiveEntitlementTier` is the **highest** contributing tier by `ordinal`, never a sum, with a No Support floor. Brand rules apply: Partner accounts count every brand, other accounts only Cisco-branded templates. Report the returned value. If it differs, check visible `account.kind` and `source.coverageTemplate.serviceBrand` before explaining why. Do not "correct" it.
- A **null** `effectiveEntitlementTier` is not No Support: "every finding of the asset is hidden until the tier is derived". An empty findings list for such an asset proves nothing.
- Each assessment lists its `supportTiers`. A finding is visible only when the asset's effective tier matches one of them. A finding in several assessments is visible if any of them accepts the tier. An entitled tier does not prove an assessment ran.

## Collection evidence

An expanded array and the locally tested `{items, next}` envelope can carry rows. The latter
is a fixture convention pending authenticated wire confirmation. An absent child `next` or
explicit null ends that collection only if the evidence is otherwise complete. A nonempty cursor,
inconsistent count, duplicate ID, malformed row, unresolved URI or truncated collection precludes
an aggregate conclusion. A link alone has no row evidence. A visible empty list cannot establish
that there is no contract. Keep partial line findings separate from any conclusion about the asset.

An omitted effective tier leaves visibility unknown. Explicit null has the meaning above.
Require ordinal values and sufficient brand, source and date evidence before comparing tiers.
A missing entitlement, an unavailable assessment and an evaluated finding are distinct.

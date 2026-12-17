# Assessment evidence (spec 224)

Sources: `assessment.FindingResult`, `assessment.Assessment.supportTiers`, `asset.PhysicalAsset.effectiveEntitlementTier`, `product.VulnerabilityProductStatus` (OpenAPI, fetched 2026-12-15) and issue #443. **Mock-tested, not live-validated.**

## Three questions, answered separately

| Question | Evidence | Not evidence |
|---|---|---|
| Is the device **visible**? | Resolved to exactly one asset by vendor, model and serial, virtual `deviceIdentifier` or a typed ID | A hostname-only match, two candidates |
| Is the read **complete**? | Every page read until the cursor was `null`, every nested list finished, no tool error | An exact visible `count`; a short page; HTTP 200 |
| Was the check **evaluated**? | A finding for that check (`procedure`) with `PASS`, `FAIL`, `WARNING` or `NOT_APPLICABLE` | `ERROR`; no finding; an empty list; an entitled tier; an asset with a null `effectiveEntitlementTier` (its findings are hidden) |

`FindingResult` values:

- `PASS`: the check passed. It supports only its own check, never "no vulnerabilities".
- `FAIL`, `WARNING`: report as returned.
- `NOT_APPLICABLE`: the check ran and does not apply.
- `ERROR`: the evaluation did not complete, so the device is **incomplete** for that check.

## Denominator and reconciliation

- The **requested set**, de-duplicated and authorized, is the denominator. It is never the set a join returned.
- Every requested record lands in exactly one state: assessed, not visible or ambiguous, or incomplete. The counts add up to the requested total. For example: "3 requested: 2 assessed, 1 unresolved (not represented in the results; cause unknown)".
- Duplicates count once. A stale, contradictory or ambiguous match is unresolved: it proves neither presence nor absence.
- Keep the source and observation time (`identifiedAt`) for each claim, and qualify each claim by check.
- Account scope, row filtering and a missing entitlement all look the same, as fewer rows. Name the cause only when it is independently known.

## Identifier namespaces

- A finding's `asset` is an asset id. Its `procedure` is a `system.procedureDef` id.
- `affectedProducts` on an advisory references catalog products (`product.Product`).
- `vulnerabilities[].productStatuses[].productId` references an advisory-local `product.AdvisoryProduct` in the same advisory. Two advisories can reuse the same tree id for different products, so never match it across advisories.
- A null CVE or an absent bulletin reference is reported as not set. It does not mean "no CVE".

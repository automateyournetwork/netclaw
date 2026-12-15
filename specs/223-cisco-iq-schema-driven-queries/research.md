# Research: Spec 223

## Schema facts (OpenAPI, fetched 2026-12-15)

| Fact | Source |
|---|---|
| "Coarse validity state of this source's own line, and the field that governs whether the coverage it grants is in force. A line can be terminated under an agreement that is still live, so prefer this over `status`." | `asset.CoverageSource.coverageLineStatus`; enum `asset.CoverageLineStatus` = `ACTIVE`, `EXPIRED`, `INACTIVE`, "new values may be added" |
| "Only ACTIVE asserts coverage outright, while EXPIRED and TERMINATED answer it negatively on their own." Read together with the row's dates. | `asset.CoverageStatus` = `ACTIVE`, `EXPIRED`, `OVERDUE`, `SIGNED`, `TERMINATED` |
| "The last covered day is included … one's start date equals the other's end date therefore overlap for that day." Start date also inclusive. | `asset.Coverage.endDate`, `startDate` |
| A row grants its template's tier when the row is ACTIVE, not WARRANTY, its source is ACTIVE and not WARRANTY, and both date windows include the current UTC date. Missing bounds are open. | `asset.Coverage.entitlementTier` |
| The item uses the highest contributing tier by catalog ordinal, with a No Support floor. Partner accounts use every brand; others only Cisco-branded templates. Null is not No Support: every finding of the asset is hidden until derived. | `asset.Item/PhysicalAsset/VirtualAsset.effectiveEntitlementTier` |
| Tiers are ordered by `ordinal`; higher is higher. | `iam.EntitlementTier` |
| Each assessment lists the tiers that permit its findings; a finding in several assessments qualifies if any accepts the tier. | `assessment.Assessment.supportTiers` |
| Physical and virtual assets declare `x-inverse-queryable: {from: entity:assessment.finding, query: AGGREGATE, via: asset}`. | `iq-asset` |
| No `list:product.product` action and no top-level products collection. | `iq-product` paths |

## Route matrix

171 documented reads across the seven specs: 66 `list:` roots, 66 single-record reads, 29 relationship sub-collections (declared with the parent's `read:` action), 10 gaps (`iam` regions and partner discovery; `system` buckets and objects).

## Decisions

- The planner is a test-suite reference implementation, not a runtime component. NetClaw's runtime is the agent with the skill. The reference planner proves that the written rules are executable and consistent.
- `explain-coverage` is an administrator tool, like `explain-error` (spec 215). It reads a saved result; it never sends a request.
- Brand and Partner rules for the effective tier cannot be checked from a single asset record (template brand is not on the row). A mismatch between the computed maximum and the returned tier is reported, not "corrected".

## Alternatives rejected

- A keyword dispatch table or per-question workflows: explicitly not wanted by the issue.
- A REST client fallback: changes the authorization and audit surface; needs its own owner decision.

## Drift since 2026-12-11

Regenerating `tests/cisco-iq/fixtures/openapi-fields.json` on 2026-12-15 showed:

- `system.QueryRequest` gained two members, `range` and `series`.
- Two new listable entities: `asset.connectedSystem` and `iam.accountAccessRequest`.

No field the skill uses was removed. Specs 224 and 226 own the query-language and contract-fixture follow-ups.
